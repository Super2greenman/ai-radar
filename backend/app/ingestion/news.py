"""Fixed, public inputs for the on-demand AI bulletin. No user text in network requests."""

import json
import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import timedelta, timezone
from types import SimpleNamespace
from urllib.parse import urlencode

from app.config import cfg
from app.db import OWNER
from app.ingestion.adapters import SourceAdapter, canonical, row
from app.ingestion.http import FetchError, request
from app.ingestion.store import store_item
from app.models import Source, Topic, TopicSource, now
from sqlalchemy import select

HN = "https://hn.algolia.com/api/v1/search"
ITHOME = "https://www.ithome.com/rss/"
PUBLIC = [
    ("量子位", "rss", "https://www.qbitai.com/feed"),
    ("IT之家 · AI", "rss", ITHOME),
    ("Google DeepMind", "rss", "https://deepmind.google/blog/rss.xml"),
    ("Google Research", "rss", "https://research.google/blog/rss/"),
    ("MIT News · AI", "rss", "https://news.mit.edu/rss/topic/artificial-intelligence2"),
    (
        "TechCrunch · AI",
        "rss",
        "https://techcrunch.com/category/artificial-intelligence/feed/",
    ),
    (
        "The Verge · AI",
        "rss",
        "https://www.theverge.com/rss/ai-artificial-intelligence/index.xml",
    ),
    ("Hugging Face", "rss", "https://huggingface.co/blog/feed.xml"),
    ("OpenAI", "rss", "https://openai.com/news/rss.xml"),
    ("Hacker News", "hn", HN),
]
PUBLIC_NAMES = {target: name for name, _, target in PUBLIC}
PUBLIC_TARGETS = frozenset(PUBLIC_NAMES)
AI = re.compile(
    r"(?<![a-z])(?:ai|llms?|gpt|chatgpt|genai|gemini|codex|claude|openai|deepseek|qwen|anthropic|llama|copilot|agents?)(?![a-z])|大模型|人工智能|智能体|机器学习|深度学习|具身智能|通义千问|文心一言|豆包|芯片推理",
    re.I,
)


def topic_for_news(s):
    t = next(
        (
            t
            for t in s.scalars(select(Topic).filter_by(owner_id=OWNER, deleted=False))
            if t.id != "all" and t.preferences.get("bulletin")
        ),
        None,
    )
    if t:
        ensure_public_sources(s, t)
        s.commit()
        return t
    t = Topic(
        owner_id=OWNER,
        name="AI 热点",
        goal="追踪 AI 新闻和技术社区的近期讨论",
        timezone=cfg.app_timezone,
        enabled=False,
        preferences={"frequency": "manual", "bulletin": True},
    )
    s.add(t)
    s.flush()
    ensure_public_sources(s, t)
    s.commit()
    return t


def ensure_public_sources(s, topic):
    linked = set(
        s.scalars(select(TopicSource.source_id).where(TopicSource.topic_id == topic.id))
    )
    for name, kind, target in PUBLIC:
        src = s.scalar(
            select(Source).filter_by(owner_id=OWNER, kind=kind, target=target)
        )
        if not src:
            src = Source(name=name, kind=kind, target=target, owner_id=OWNER)
            s.add(src)
            s.flush()
        if src.id not in linked:
            s.add(TopicSource(topic_id=topic.id, source_id=src.id))
            linked.add(src.id)
    s.flush()


def discussions(since, limit):
    since = since or now() - timedelta(days=7)
    timestamp = int(since.replace(tzinfo=timezone.utc).timestamp())
    url = (
        HN
        + "?"
        + urlencode(
            dict(
                tags="story",
                query="AI",
                numericFilters=f"created_at_i>{timestamp}",
                hitsPerPage=min(100, max(limit * 2, 25)),
            )
        )
    )
    payload, _, _, _ = request(url, {}, False)
    results = []
    for hit in json.loads(payload)["hits"]:
        key = str(hit.get("objectID", ""))
        title = hit.get("title") or ""
        if not key.isdigit() or not AI.search(title):
            continue
        comments = hit.get("num_comments")
        points = hit.get("points")
        if not all(type(n) is int and n >= 0 for n in [comments, points]):
            continue
        thread = "https://news.ycombinator.com/item?id=" + key
        entry = row(key, thread, title, hit.get("author"), hit.get("created_at"), "")
        if not entry["published_at"] or entry["published_at"] < since:
            continue
        link = None
        if hit.get("url"):
            try:
                link = canonical(hit["url"])
            except ValueError:
                pass
        entry["community"] = dict(
            points=points,
            comments=comments,
            linked_url=link,
            observed=now().isoformat(timespec="seconds") + "Z",
        )
        results.append(entry)
        if len(results) >= limit:
            break
    return results


def head(kind, target, start, end):
    adapter = SourceAdapter(SimpleNamespace(kind=kind, target=target))
    items, _ = adapter.fetch({}, start, 60 if target == ITHOME else 20)
    return [
        i
        for i in items
        if i["published_at"]
        and start <= i["published_at"] < end
        and (target != ITHOME or AI.search(i["title"]))
    ]


def refresh(s, topic, start, end, log):
    sources = list(
        s.scalars(
            select(Source)
            .join(TopicSource)
            .where(TopicSource.topic_id == topic.id, Source.owner_id == OWNER)
        )
    )
    errors = []
    results = []
    if not sources:
        errors.append("热点主题没有关联来源")
    log("刷新公开资讯", f"检查 {len(sources)} 个来源")
    # Fetch concurrently, but keep ORM writes on the owning thread.
    with ThreadPoolExecutor(max_workers=4) as pool:
        tasks = {pool.submit(head, x.kind, x.target, start, end): x for x in sources}
        for task in as_completed(tasks):
            src = tasks[task]
            name = PUBLIC_NAMES.get(src.target, src.name)
            count, created, updated = 0, 0, 0
            succeeded = False
            try:
                rows = task.result()
                for record in rows:
                    outcome = store_item(s, src, record)
                    created += outcome == "created"
                    updated += outcome == "updated"
                count = len(rows)
                src.health = "正常"
                src.last_collected_at = now()
                succeeded = True
            except Exception as exc:
                s.rollback()
                created, updated = 0, 0
                src.health = (
                    str(exc) if isinstance(exc, FetchError) else type(exc).__name__
                )
                errors.append(f"{name} 刷新失败，可能使用窗口内的旧记录")
            src.checked_at = now()
            s.commit()
            results.append(
                {
                    "name": name,
                    "status": "ok" if succeeded else "failed",
                    "matched": count if succeeded else None,
                    "new_items": created,
                    "updated_items": updated,
                    "last_success_at": src.last_collected_at.isoformat() + "Z"
                    if src.last_collected_at
                    else None,
                }
            )
            log(
                "来源更新",
                f"{name} · {src.health} · 新入库 {created} 条"
                if succeeded
                else f"{name} · {src.health}",
            )
    successes = sum(result["status"] == "ok" for result in results)
    return {
        "source_count": len(results),
        "successful_sources": successes,
        "new_items": sum(result["new_items"] for result in results),
        "updated_items": sum(result["updated_items"] for result in results),
        "last_success_at": max(
            (
                result["last_success_at"]
                for result in results
                if result["last_success_at"]
            ),
            default=None,
        ),
        "sources": sorted(results, key=lambda result: result["name"]),
    }, errors
