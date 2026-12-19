import numpy as np
from app.db import ALL, OWNER
from app.models import Chunk, Feedback, Item, Match, Source, Topic, Version
from app.retrieval.encoder import encode, split, version
from pgvector.sqlalchemy import Vector
from sqlalchemy import cast, func, select


def current():
    return (
        select(Version.id)
        .where(Version.item_id == Item.id)
        .order_by(Version.observed_at.desc(), Version.id.desc())
        .limit(1)
        .correlate(Item)
        .scalar_subquery()
    )


def membership(tid):
    if tid != ALL:
        return Match.topic_id == tid
    # A shared item must not occupy multiple places in the global top-k.
    single = (
        select(func.min(Match.id))
        .join(Topic, Match.topic_id == Topic.id)
        .where(Topic.owner_id == OWNER, Topic.deleted.is_(False), Topic.id != ALL)
        .group_by(Match.item_id)
        .correlate(None)
    )
    return Match.id.in_(single)


def rebuild(s, tid):
    model = version()
    indexed = select(Chunk.item_version_id).where(Chunk.embedding_version == model)
    q = (
        select(Item, Source.kind, current())
        .join(Source, Item.source_id == Source.id)
        .join(Match, Match.item_id == Item.id)
        .where(membership(tid), Source.owner_id == OWNER, current().not_in(indexed))
    )
    count = 0
    for item, kind, vid in s.execute(q).all():
        parts = list(split(item.title, item.content))
        for text, vector in zip(parts, encode(parts), strict=True):
            info = dict(
                item_id=item.id,
                url=item.canonical_url,
                title=item.title,
                kind=kind,
                date=item.published_at.isoformat() + "Z" if item.published_at else None,
                trust=item.meta["trust"],
            )
            s.add(
                Chunk(
                    item_version_id=vid,
                    text=text,
                    embedding=vector,
                    embedding_version=model,
                    meta=info,
                )
            )
            count += 1
    s.commit()
    return count


def eligible(tid, start, end):
    ignored = select(Feedback.item_id).filter_by(user_id=OWNER, action="ignore")
    return (
        select(Chunk)
        .join(Version, Chunk.item_version_id == Version.id)
        .join(Item, Version.item_id == Item.id)
        .join(Match, Match.item_id == Item.id)
        .join(Topic, Match.topic_id == Topic.id)
        .join(Source, Item.source_id == Source.id)
        .where(
            membership(tid),
            Topic.owner_id == OWNER,
            Topic.deleted.is_(False),
            Source.owner_id == OWNER,
            Item.published_at >= start,
            Item.published_at < end,
            Item.id.not_in(ignored),
            Version.id == current(),
            Chunk.embedding_version == version(),
        )
    )


def evidence(chunk, scope="current"):
    return dict(**chunk.meta, chunk_id=chunk.id, text=chunk.text, scope=scope)


def search(s, tid, start, end, query, k=8, scope="current"):
    q = eligible(tid, start, end)
    if version() == "text-only" or not query:
        chunks = s.scalars(
            q.order_by(Match.score.desc(), Item.published_at.desc()).limit(k)
        )
    else:
        vec = encode([query], True)[0]
        if s.get_bind().dialect.name == "postgresql":
            distance = cast(Chunk.embedding, Vector()).cosine_distance(vec)
            chunks = s.scalars(q.order_by(distance).limit(k))
        else:
            import heapq

            chunks = heapq.nlargest(
                k,
                s.scalars(q.execution_options(yield_per=200)),
                key=lambda c: float(np.dot(c.embedding, vec)),
            )
    return [evidence(c, scope) for c in chunks]
