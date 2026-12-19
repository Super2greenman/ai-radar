import asyncio
import json

from app.agent.news import wants_news, window
from app.agent.translation import evidence_translation_fields
from app.api.common import fields, owned, translate_article, visible
from app.db import ALL, Session, all_scope, session
from app.models import Report, Run, Topic, now
from app.schemas import Ask, NewsAsk
from app.workers.runner import TERMINAL, submit
from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import select, update

router = APIRouter()


def accepted(r):
    if not r:
        raise HTTPException(409, "该主题已有进行中的任务")
    return {"run_id": r.id, "status": r.status}


@router.post("/topics/{tid}/runs", status_code=202)
def run(tid: str, s=Depends(session)):
    return accepted(submit(s, owned(s, Topic, tid), "manual"))


@router.post("/agent/news", status_code=202)
def news(data: NewsAsk, s=Depends(session)):
    return request_news(s, all_scope(s), data)


def request_news(s, t, data):
    end = now()
    start = window(data.query, data.days, end)
    params = dict(
        query=data.query,
        time_range=[start.isoformat(), end.isoformat()],
        top_k=data.top_k,
    )
    return accepted(submit(s, t, "news", params=params))


@router.post("/agent/runs", status_code=202)
def ask(data: Ask, s=Depends(session)):
    topic = all_scope(s) if data.topic_id == ALL else owned(s, Topic, data.topic_id)
    query = data.query
    if (
        (topic.id == ALL or topic.preferences.get("bulletin"))
        and not data.report_id
        and (data.intent == "news" or (data.intent == "auto" and wants_news(query)))
    ):
        return request_news(
            s,
            topic,
            NewsAsk(
                query=query,
                days=min(90, data.days),
                top_k=min(10, data.top_k) if "top_k" in data.model_fields_set else 6,
            ),
        )
    if data.report_id:
        rep = owned(s, Report, data.report_id)
        if rep.topic_id != topic.id:
            raise HTTPException(422, "追问需选择同一主题")
        titles = [d["title"] for d in rep.structured_content["evidence"].values()]
        query += "\n追问背景（仅作检索词）：" + " / ".join(titles[:3])[:400]
    return accepted(submit(s, topic, "agent", query, data.days, data.top_k))


def status(s, r):
    rep = s.scalar(select(Report.id).filter_by(run_id=r.id))
    return {
        **fields(
            r,
            "id topic_id trigger status attempt created_at started_at finished_at progress error",
        ),
        "report_id": rep,
    }


@router.get("/runs")
def recent(s=Depends(session)):
    return [
        status(s, r)
        for r in s.scalars(
            select(Run)
            .where(Run.topic_id.in_(visible()))
            .order_by(Run.created_at.desc())
            .limit(30)
        )
    ]


@router.get("/runs/{rid}")
def get_run(rid: str, s=Depends(session)):
    return status(s, owned(s, Run, rid))


@router.post("/runs/{rid}/cancel")
def cancel(rid: str, s=Depends(session)):
    owned(s, Run, rid)
    s.execute(
        update(Run)
        .where(Run.id == rid, Run.status.in_(["queued", "running"]))
        .values(status="cancelled", finished_at=now(), lease=None)
    )
    s.commit()
    return get_run(rid, s)


@router.post("/runs/{rid}/retry", status_code=202)
def retry(rid: str, s=Depends(session)):
    r = owned(s, Run, rid)
    if r.status not in ("failed", "cancelled", "partial"):
        raise HTTPException(409, "当前状态不可重试")
    return accepted(
        submit(
            s,
            all_scope(s) if r.topic_id == ALL else owned(s, Topic, r.topic_id),
            r.trigger,
            params=r.params,
        )
    )


@router.get("/runs/{rid}/events")
def stream(rid: str):
    with Session() as s:
        owned(s, Run, rid)

    async def events():
        while True:
            with Session() as s:
                data = get_run(rid, s)
            yield (
                "data: "
                + json.dumps(jsonable_encoder(data), ensure_ascii=False)
                + "\n\n"
            )
            if data["status"] in TERMINAL:
                break
            await asyncio.sleep(1)

    return StreamingResponse(
        events(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"}
    )


@router.get("/reports")
def reports(topic_id: str | None = None, offset: int = 0, s=Depends(session)):
    q = select(Report).where(Report.topic_id.in_(visible()))
    if topic_id:
        q = q.where(Report.topic_id == topic_id)
    return [
        dict(
            **fields(r, "id topic_id status created_at coverage_range"),
            title=r.structured_content["title"],
            mode=r.structured_content["mode"],
            count=len(r.structured_content["evidence"]),
        )
        for r in s.scalars(
            q.order_by(Report.created_at.desc()).offset(max(0, offset)).limit(50)
        )
    ]


@router.get("/reports/{rid}")
def report(rid: str, s=Depends(session)):
    data = fields(
        owned(s, Report, rid),
        "id topic_id status created_at coverage_range structured_content markdown",
    )
    content = data["structured_content"]
    data["structured_content"] = {
        **content,
        "evidence": {
            key: {
                **doc,
                "translation_available": bool(evidence_translation_fields(doc)),
            }
            for key, doc in content["evidence"].items()
        },
    }
    return data


@router.post("/reports/{rid}/evidence/{key}/translation")
def translate_evidence(rid: str, key: str, s=Depends(session)):
    obj = owned(s, Report, rid)
    doc = obj.structured_content["evidence"].get(key)
    if doc is None:
        raise HTTPException(404, "证据不存在")
    return translate_article(s, evidence_translation_fields(doc))


@router.get("/reports/{rid}/export")
def export(rid: str, s=Depends(session)):
    obj = owned(s, Report, rid)
    return Response(
        obj.markdown,
        media_type="text/markdown",
        headers={"Content-Disposition": f'attachment; filename="radar-{obj.id}.md"'},
    )
