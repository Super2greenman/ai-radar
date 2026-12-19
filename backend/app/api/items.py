from datetime import timedelta, timezone
from zoneinfo import ZoneInfo

from app.agent.translation import translation_fields
from app.api.common import fields, owned, translate_article, visible
from app.config import cfg
from app.db import ALL, OWNER, session
from app.ingestion.adapters import SourceAdapter
from app.ingestion.http import FetchError
from app.models import Chunk, Feedback, Item, Match, Source, Topic, Version, now
from app.retrieval.encoder import version
from app.retrieval.index import search
from app.schemas import Ask, Reaction
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, or_, select

router = APIRouter()


@router.post("/sources/{sid}/check")
def check(sid: str, s=Depends(session)):
    src = owned(s, Source, sid)
    try:
        SourceAdapter(src).fetch({}, None, 1)
        src.health = "正常"
    except Exception as e:
        src.health = str(e) if isinstance(e, FetchError) else type(e).__name__
    src.checked_at = now()
    s.commit()
    return fields(src, "id health checked_at")


def item_data(s, item, score):
    src = s.get(Source, item.source_id)
    reaction = s.scalar(
        select(Feedback.action).filter_by(item_id=item.id, user_id=OWNER)
    )
    related = s.execute(
        select(Item.canonical_url, Source.name)
        .join(Source, Item.source_id == Source.id)
        .join(Match, Item.id == Match.item_id)
        .where(
            Source.owner_id == OWNER,
            Match.topic_id.in_(visible()),
            Item.source_id != item.source_id,
            or_(
                Item.canonical_url == item.canonical_url,
                Item.content_hash == item.content_hash,
            ),
        )
        .distinct()
    ).all()
    return {
        **fields(
            item, "id title author published_at fetched_at source_id canonical_url meta"
        ),
        "source": src.name,
        "kind": src.kind,
        "summary": item.content[:240],
        "score": score,
        "action": reaction,
        "related": [dict(url=url, name=name) for url, name in related],
    }


@router.get("/items")
def items(
    topic_id: str = "",
    source_id: str = "",
    days: int = Query(0, ge=0, le=3650),
    today: bool = False,
    min_score: int = Query(0, ge=0, le=100),
    favorite: bool = False,
    ignored: bool = False,
    offset: int = Query(0, ge=0),
    limit: int = Query(20, ge=1, le=100),
    s=Depends(session),
):
    q = select(Match.item_id, func.max(Match.score).label("score")).where(
        Match.topic_id.in_(visible()), Match.score >= min_score
    )
    if topic_id:
        q = q.where(Match.topic_id == topic_id)
    scores = q.group_by(Match.item_id).subquery()
    query = select(Item, scores.c.score).join(scores, Item.id == scores.c.item_id)
    if source_id:
        query = query.where(Item.source_id == source_id)
    if today or days:
        end = now()
        zone = ZoneInfo(cfg.app_timezone)
        midnight = (
            end.replace(tzinfo=timezone.utc)
            .astimezone(zone)
            .replace(hour=0, minute=0, second=0, microsecond=0)
            .astimezone(timezone.utc)
            .replace(tzinfo=None)
        )
        query = query.where(
            Item.published_at >= (midnight if today else end - timedelta(days=days)),
            Item.published_at < end,
        )
    actions = select(Feedback.item_id).filter_by(
        user_id=OWNER, action="favorite" if favorite else "ignore"
    )
    query = query.where(
        Item.id.in_(actions) if favorite or ignored else Item.id.not_in(actions)
    )
    total = s.scalar(select(func.count()).select_from(query.subquery()))
    rows = s.execute(
        query.order_by(
            scores.c.score.desc(), Item.published_at.desc().nullslast(), Item.id
        )
        .offset(offset)
        .limit(limit)
    )
    return dict(total=total, items=[item_data(s, i, score) for i, score in rows])


@router.get("/items/{iid}")
def detail(iid: str, s=Depends(session)):
    item = owned(s, Item, iid)
    matches = list(
        s.scalars(
            select(Match)
            .where(Match.item_id == iid, Match.topic_id.in_(visible()))
            .order_by(Match.score.desc())
        )
    )
    versions = list(
        s.scalars(
            select(Version)
            .filter_by(item_id=iid)
            .order_by(Version.observed_at.desc(), Version.id.desc())
        )
    )
    chunks = list(
        s.scalars(
            select(Chunk).filter_by(
                item_version_id=versions[0].id, embedding_version=version()
            )
        )
    )
    return dict(
        **item_data(s, item, matches[0].score),
        translation_available=bool(
            translation_fields(
                versions[0].snapshot.get("title"), versions[0].snapshot.get("content")
            )
        ),
        reasons=matches[0].reasons,
        topics=[x.topic_id for x in matches],
        versions=[fields(v, "id observed_at snapshot") for v in versions],
        chunks=[fields(c, "id text embedding_version") for c in chunks],
    )


@router.post("/items/{iid}/versions/{vid}/translation")
def translate_item(iid: str, vid: str, s=Depends(session)):
    item = owned(s, Item, iid)
    owned(s, Source, item.source_id)
    snapshot = s.scalar(select(Version).filter_by(id=vid, item_id=iid))
    if snapshot is None:
        raise HTTPException(404, "资讯版本不存在")
    return translate_article(
        s,
        translation_fields(
            snapshot.snapshot.get("title"), snapshot.snapshot.get("content")
        ),
    )


@router.post("/items/{iid}/feedback")
def feedback(iid: str, data: Reaction, s=Depends(session)):
    owned(s, Item, iid)
    f = s.scalar(select(Feedback).filter_by(item_id=iid, user_id=OWNER))
    if data.action == "clear":
        if f:
            s.delete(f)
    else:
        f = f or Feedback(user_id=OWNER, item_id=iid)
        f.action = data.action
        f.reason = data.reason
        s.add(f)
    s.commit()
    return data


@router.post("/retrieval")
def retrieve(data: Ask, s=Depends(session)):
    if data.topic_id != ALL:
        owned(s, Topic, data.topic_id)
    end = now()
    return search(
        s, data.topic_id, end - timedelta(days=data.days), end, data.query, data.top_k
    )
