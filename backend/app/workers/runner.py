import json
import logging
from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

from app.agent.graph import execute
from app.agent.reports import save_report
from app.db import ALL, OWNER, Session
from app.ingestion.store import collect, match
from app.models import Run, Source, Topic, TopicSource, now, uid
from app.retrieval.index import rebuild
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError

TERMINAL = {"failed", "cancelled", "partial", "succeeded"}
labels = {
    "news_digest": "核对发布日期与讨论热度",
    "plan": "规划检索任务",
    "gather": "调用工具",
    "review": "检查证据充分性",
    "draft": "撰写报告",
    "verify": "校验引用和原文",
    "fallback": "生成来源摘录",
}


def submit(s, t, trigger, query="", days=7, top_k=8, key=None, end=None, params=None):
    end = end or now()
    params = params or dict(
        query=query or t.goal or t.name,
        top_k=top_k,
        time_range=[(end - timedelta(days=days)).isoformat(), end.isoformat()],
    )
    key = key or uid()
    r = Run(
        topic_id=t.id, trigger=trigger, params=params, idempotency_key=key, lease=t.id
    )
    try:
        s.add(r)
        s.commit()
    except IntegrityError:
        s.rollback()
        r = s.scalar(select(Run).where(Run.idempotency_key == key))
        if not r:
            return None
    return r


class Stopped(Exception):
    pass


def progress(rid, stage, detail="", attempt=None):
    with Session() as s:
        obj = s.scalar(select(Run).filter_by(id=rid).with_for_update())
        if not obj or obj.status != "running" or (attempt and obj.attempt != attempt):
            raise Stopped()
        entry = dict(stage=stage, detail=detail, time=now().isoformat() + "Z")
        obj.progress = (obj.progress + [entry])[-75:]
        obj.heartbeat = now()
        s.commit()
        logging.getLogger("radar").info(
            json.dumps({"run_id": rid, "stage": stage}, ensure_ascii=False)
        )


def process(rid):
    with Session() as s:
        result = s.execute(
            update(Run)
            .where(Run.id == rid, Run.status == "queued")
            .values(
                status="running",
                started_at=now(),
                heartbeat=now(),
                attempt=Run.attempt + 1,
            )
        )
        s.commit()
        if not result.rowcount:
            return
        r = s.get(Run, rid)
        attempt = r.attempt

        def log(stage, detail=""):
            progress(rid, stage, detail, attempt)

        try:
            topic = s.scalar(
                select(Topic).filter_by(id=r.topic_id, owner_id=OWNER, deleted=False)
            )
            if not topic:
                raise PermissionError()
            errors = []
            collection = None
            if r.trigger == "news":
                from datetime import datetime

                from app.ingestion.news import refresh, topic_for_news

                start, end = map(datetime.fromisoformat, r.params["time_range"])
                news_topic = topic_for_news(s) if topic.id == ALL else topic
                collection, refresh_errors = refresh(s, news_topic, start, end, log)
                errors.extend(refresh_errors)
                match(s, news_topic)
                s.commit()
            elif r.trigger != "agent":
                sources = list(
                    s.scalars(
                        select(Source)
                        .join(TopicSource)
                        .where(
                            TopicSource.topic_id == topic.id, Source.owner_id == OWNER
                        )
                    )
                )
                if not sources:
                    errors.append("未关联来源")
                for src in sources:
                    log("采集来源", src.name)
                    info = collect(s, topic, src, pages=1)
                    log(
                        "采集结果",
                        f"{src.name} · {info['health']} · 更新 {info['changed']} 条",
                    )
                    if info["health"] != "正常":
                        errors.append(
                            "来源异常：" + src.name[:60] + " " + info["health"]
                        )
            log("构建证据索引")
            if topic.id != ALL:
                match(s, topic)
                s.commit()
            count = rebuild(s, topic.id)
            log("索引完成", f"新增 {count} 个片段")

            def notify(stage, st):
                detail = (
                    "、".join(c["name"] for c in st["plan"])
                    if stage == "gather"
                    else f"已检索 {len(st['evidence'])} 个片段"
                )
                log(labels[stage], detail)

            state = execute(r, topic, errors, notify)
            if collection is not None:
                state["collection"] = collection
            log("保存报告", f"检索到 {len(state['evidence'])} 个片段")
            s.expire_all()
            locked = s.scalar(select(Run).filter_by(id=rid).with_for_update())
            if locked.status != "running" or locked.attempt != attempt:
                raise Stopped()
            obj = save_report(s, state, topic)
            locked.status = obj.status
            locked.finished_at = now()
            locked.lease = None
            s.commit()
        except Stopped:
            s.rollback()
        except Exception as e:
            s.rollback()
            logging.error(json.dumps(dict(run_id=rid, error=type(e).__name__)))
            s.execute(
                update(Run)
                .where(Run.id == rid, Run.status == "running", Run.attempt == attempt)
                .values(
                    status="failed",
                    error=type(e).__name__,
                    lease=None,
                    finished_at=now(),
                )
            )
            s.commit()


def due(t, instant):
    freq = t.preferences.get("frequency", "daily")
    local = instant.replace(tzinfo=timezone.utc).astimezone(ZoneInfo(t.timezone))
    if freq == "manual" or not t.enabled:
        return
    h, m = map(int, t.schedule.split(":"))
    scheduled = local.replace(
        hour=h if freq == "daily" else local.hour, minute=m, second=0, microsecond=0
    )
    if (
        local < scheduled
        or scheduled.astimezone(timezone.utc).replace(tzinfo=None) < t.created_at
    ):
        return
    return t.id + local.strftime("-%Y%m%d" if freq == "daily" else "-%Y%m%d-%H")


def tick(instant=None):
    instant = instant or now()
    with Session() as s:
        for r in s.scalars(
            select(Run)
            .where(
                Run.status == "running", Run.heartbeat < instant - timedelta(minutes=12)
            )
            .with_for_update()
        ):
            if r.attempt >= 3:
                r.status = "failed"
                r.error = "任务中断，请重试"
                r.finished_at = instant
                r.lease = None
            else:
                r.status = "queued"
        s.commit()
        for topic in s.scalars(
            select(Topic).filter_by(owner_id=OWNER, enabled=True, deleted=False)
        ):
            key = due(topic, instant)
            if key and not s.scalar(select(Run.id).filter_by(idempotency_key=key)):
                submit(s, topic, "scheduled", days=1, key=key, end=instant)
        return list(
            s.scalars(
                select(Run.id)
                .filter_by(status="queued")
                .order_by(Run.created_at)
                .limit(20)
            )
        )


def local_loop(stop):
    while not stop.is_set():
        try:
            for rid in tick():
                if stop.is_set():
                    return
                process(rid)
        except Exception as e:
            logging.error("scheduler error=%s", type(e).__name__)
        stop.wait(2)
