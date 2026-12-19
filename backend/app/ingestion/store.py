import hashlib
import re

from app.ingestion.adapters import SourceAdapter
from app.ingestion.http import FetchError
from app.models import Item, Match, TopicSource, Version, now
from sqlalchemy import delete, or_, select


def save(s, src, data):
    return int(store_item(s, src, data) != "unchanged")


def store_item(s, src, data):
    text = data["title"] + "\n" + data["content"]
    digest = hashlib.sha256(text.encode()).hexdigest()
    same = s.scalar(
        select(Item)
        .where(
            Item.source_id == src.id,
            or_(
                Item.external_id == data["external_id"],
                Item.canonical_url == data["canonical_url"],
                Item.content_hash == digest,
            ),
        )
        .order_by((Item.external_id == data["external_id"]).desc())
    )
    if (
        same
        and same.content_hash == digest
        and same.published_at == data["published_at"]
    ):
        if "community" in data:
            same.meta = {**same.meta, "community": data["community"]}
            same.fetched_at = now()
        return "unchanged"
    item = same or Item(source_id=src.id)
    for key, val in data.items():
        if key != "community":
            setattr(item, key, val)
    item.language = "zh" if re.search(r"[\u4e00-\u9fff]", text) else "und"
    item.meta = dict(
        category={
            "hn": "社区讨论",
            "github": "版本发布",
            "arxiv": "论文",
            "rss": "订阅动态",
            "url": "网页",
        }[src.kind],
        trust={
            "hn": "社区讨论 · 非独立核实",
            "github": "项目方发布",
            "arxiv": "论文预印本",
            "rss": "订阅源 · 待核实",
            "url": "网页 · 待核实",
        }[src.kind],
    )
    if "community" in data:
        item.meta["community"] = data["community"]
    item.fetched_at = now()
    item.content_hash = digest
    s.add(item)
    s.flush()
    snap = {
        **data,
        "published_at": data["published_at"].isoformat() + "Z"
        if data["published_at"]
        else None,
        **item.meta,
    }
    s.add(Version(item_id=item.id, content_hash=digest, snapshot=snap))
    s.flush()
    return "updated" if same else "created"


def match(s, t):
    sources = select(TopicSource.source_id).where(TopicSource.topic_id == t.id)
    s.execute(delete(Match).where(Match.topic_id == t.id))
    for item in s.scalars(select(Item).where(Item.source_id.in_(sources))):
        text = (item.title + " " + item.content).casefold()
        hits = [k for k in t.keywords if k.casefold() in text]
        if (t.keywords and not hits) or any(
            w.casefold() in text for w in t.exclude_words
        ):
            continue
        age = (
            max(0, (now() - item.published_at).total_seconds() / 86400)
            if item.published_at
            else None
        )
        known = s.scalar(
            select(Item.id).where(
                Item.content_hash == item.content_hash,
                Item.created_at < item.created_at,
                Item.source_id.in_(sources),
            )
        )
        factors = {
            "相关性": min(1, 0.6 + len(hits) * 0.2) if t.keywords else 0.7,
            "新颖性": 0.3 if known else 1,
            "潜在影响": 0.8 if re.search("breaking|security|重大|安全", text) else 0.45,
            "时效性": round(1 / (1 + age / 7), 3) if age is not None else 0,
        }
        score = round(sum(a * b for a, b in zip(factors.values(), [40, 25, 20, 15])))
        s.add(
            Match(
                topic_id=t.id,
                item_id=item.id,
                score=score,
                reasons={**factors, "命中": hits},
            )
        )
    s.flush()


def collect(s, t, src, since=None, limit=20, pages=3):
    total = 0
    try:
        adapter = SourceAdapter(src)
        cursor = src.cursor or {}
        # Revisit the head while backfilling older pages.
        if cursor.get("offset") and cursor.get("limit") == limit:
            fresh, head = adapter.fetch(cursor.get("first") or {}, None, limit)
            for entry in fresh:
                total += save(s, src, entry)
            cursor = {**cursor, "first": head.get("first", head)}
            s.commit()
        elif cursor.get("offset"):
            cursor = {}
        for _ in range(pages):
            data, cursor = adapter.fetch(cursor, None, limit)
            if cursor.get("offset"):
                cursor["limit"] = limit
            with s.begin_nested():
                for entry in data:
                    total += save(s, src, entry)
                src.cursor = cursor
            s.commit()
            if not cursor.get("offset"):
                break
        src.health = "正常"
        src.last_collected_at = now()
    except Exception as e:
        s.rollback()
        src.health = str(e) if isinstance(e, FetchError) else type(e).__name__
    src.checked_at = now()
    s.commit()
    match(s, t)
    s.commit()
    return {"name": src.name, "changed": total, "health": src.health}
