"""Seed only public sources, exercise real adapter twice and report counts."""

from app.db import OWNER, Session, seed
from app.ingestion.store import collect
from app.models import Item, Source, Topic, TopicSource
from sqlalchemy import func, select

seed()
with Session() as s:
    for kind in ["github", "arxiv", "rss"]:
        src = s.scalar(
            select(Source)
            .filter_by(kind=kind, owner_id=OWNER)
            .order_by(Source.created_at)
        )
        t = s.scalar(
            select(Topic).join(TopicSource).where(TopicSource.source_id == src.id)
        )
        for _ in range(2):
            print(
                collect(s, t, src, limit=10, pages=1),
                s.scalar(select(func.count(Item.id)).filter_by(source_id=src.id)),
                flush=True,
            )
            if src.health != "正常":
                break
            src.cursor = {}
            s.commit()
        first = s.scalar(
            select(Item).filter_by(source_id=src.id).order_by(Item.published_at.desc())
        )
        if first:
            print(first.title[:70], first.published_at, first.canonical_url, flush=True)
