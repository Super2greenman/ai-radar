from app.api.common import fields, owned, topic_data, visible
from app.config import cfg
from app.db import ALL, OWNER, session
from app.models import Run, Source, Topic, TopicSource, User
from app.retrieval.encoder import remote, version
from app.schemas import Privacy, SourceForm, TopicForm
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

router = APIRouter()


@router.get("/topics")
def topics(s=Depends(session)):
    return [
        topic_data(s, t)
        for t in s.scalars(
            select(Topic)
            .where(Topic.id.in_(visible()), Topic.id != ALL)
            .order_by(Topic.created_at)
        )
    ]


def update(s, t, data):
    for i in set(data.source_ids):
        owned(s, Source, i)
    for k, v in data.model_dump(exclude={"source_ids", "frequency"}).items():
        setattr(t, k, v)
    t.preferences = {**(t.preferences or {}), "frequency": data.frequency}
    s.add(t)
    s.flush()
    s.execute(delete(TopicSource).where(TopicSource.topic_id == t.id))
    s.add_all([TopicSource(topic_id=t.id, source_id=i) for i in set(data.source_ids)])
    from app.ingestion.store import match

    s.flush()
    match(s, t)
    s.commit()
    return topic_data(s, t)


@router.post("/topics", status_code=201)
def create(data: TopicForm, s=Depends(session)):
    return update(s, Topic(owner_id=OWNER), data)


@router.patch("/topics/{tid}")
def edit(tid: str, patch: dict, s=Depends(session)):
    t = owned(s, Topic, tid)
    old = topic_data(s, t)
    old.pop("id")
    return update(s, t, TopicForm.model_validate({**old, **patch}))


@router.delete("/topics/{tid}")
def remove(tid: str, s=Depends(session)):
    t = owned(s, Topic, tid)
    if s.scalar(
        select(Run).filter_by(topic_id=tid).where(Run.status.in_(["queued", "running"]))
    ):
        raise HTTPException(409, "请先取消运行中的任务")
    t.deleted = True
    t.enabled = False
    s.commit()
    return {"retained": "共享来源与历史快照已保留"}


@router.get("/sources")
def sources(s=Depends(session)):
    return [
        fields(src, "id name kind target health checked_at")
        for src in s.scalars(
            select(Source).filter_by(owner_id=OWNER).order_by(Source.created_at)
        )
    ]


@router.post("/sources", status_code=201)
def add_source(data: SourceForm, s=Depends(session)):
    src = Source(**data.model_dump(), owner_id=OWNER)
    s.add(src)
    try:
        s.commit()
    except IntegrityError:
        raise HTTPException(409, "来源已存在")
    return fields(src, "id kind name target health checked_at")


@router.get("/settings")
def settings(s=Depends(session)):
    user = s.get(User, OWNER)
    return dict(
        timezone=user.timezone,
        allow_ai=user.allow_ai,
        configured=cfg.ready,
        model=cfg.llm_model if cfg.ready else None,
        queue=cfg.queue_mode,
        notifications=False,
        embedding=version(),
        remote_embedding=remote(),
        deepseek_configured=bool(
            cfg.deepseek_base_url
            and cfg.deepseek_model
            and cfg.deepseek_api_key.get_secret_value()
        ),
        news_summary_opt_in=cfg.news_summary_enabled,
        news_summary_active=cfg.deepseek_summary_ready and user.allow_ai,
        news_summary_model=cfg.deepseek_model if cfg.deepseek_summary_ready else None,
    )


@router.patch("/settings")
def privacy(data: Privacy, s=Depends(session)):
    s.get(User, OWNER).allow_ai = data.allow_ai
    s.commit()
    return settings(s)
