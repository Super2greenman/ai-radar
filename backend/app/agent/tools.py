import re
from datetime import datetime
from typing import Annotated

from app.db import OWNER
from app.ingestion.store import collect
from app.models import Chunk, Source, Topic, TopicSource
from app.retrieval.encoder import version
from app.retrieval.index import eligible, rebuild, search
from app.schemas import Strict
from pydantic import Field
from sqlalchemy import select

Text = Annotated[str, Field(min_length=1, max_length=250)]


class search_archive(Strict):
    """Search the current archive using a precise phrase or a new synonym."""

    query: Text
    top_k: int = Field(8, ge=1, le=25)


class get_hot_news(Strict):
    """Read recent AI news and Hacker News discussion counts from this topic only."""

    limit: int = Field(6, ge=1, le=10)


class get_topic_profile(Strict):
    """Read the user's preferences and configured source IDs."""


class fetch_source(Strict):
    """Refresh a configured source and index items. Never accepts URLs."""

    source_id: Text
    limit: int = Field(10, ge=1, le=20)


class get_evidence(Strict):
    """Read full passages for already returned citation IDs."""

    evidence_ids: list[Text] = Field(min_length=1, max_length=5)


class compare_history(Strict):
    """Retrieve evidence for the preceding equal-length window."""

    query: Text


class search_external(Strict):
    """Unavailable until a provider is authorized."""

    query: Text


class assess_evidence(Strict):
    """Assess whether retrieved evidence supports the requested scope."""

    sufficient: bool
    gaps: list[Text] = Field(default_factory=list, max_length=6)
    conflicts: list[Text] = Field(default_factory=list, max_length=4)


TOOLS = {
    x.__name__: x
    for x in (
        search_archive,
        get_hot_news,
        get_topic_profile,
        fetch_source,
        get_evidence,
        compare_history,
    )
}


def bounds(st, scope="current"):
    a, b = [datetime.fromisoformat(x) for x in st["time_range"]]
    return (a, b) if scope == "current" else (a - (b - a), a)


def profile(s, topic):
    sources = s.scalars(
        select(Source)
        .join(TopicSource)
        .where(TopicSource.topic_id == topic.id, Source.owner_id == OWNER)
    )
    return dict(
        goal=topic.goal,
        keywords=topic.keywords,
        exclude=topic.exclude_words,
        sources=[dict(id=x.id, name=x.name, health=x.health) for x in sources],
    )


def attach(st, docs):
    by_chunk = {x["chunk_id"]: k for k, x in st["evidence"].items()}
    keys = []
    for d in docs:
        if d["chunk_id"] not in by_chunk:
            if len(by_chunk) >= 50:
                break
            key = f"E{len(by_chunk) + 1}"
            st["evidence"][key] = d
            by_chunk[d["chunk_id"]] = key
        keys.append(by_chunk[d["chunk_id"]])
    return keys


def narrow_releases(query, docs):
    """Respect an exact release specified in the question when its title is present."""
    requested = set(
        re.findall(r"(?<![0-9.])[0-9]+\.[0-9]+\.[0-9]+(?![0-9.])", query.split("\n")[0])
    )
    if len(requested) != 1 or not all(d["kind"] == "github" for d in docs):
        return docs
    v = requested.pop()
    exact = [
        d
        for d in docs
        if re.search(r"(?<![0-9.])" + re.escape(v) + r"(?![0-9.])", d["title"])
    ]
    return exact or docs


def dispatch(s, st, name, args):
    if name not in TOOLS:
        raise ValueError("工具不可用")
    req = TOOLS[name].model_validate(args)
    tid = st["topic_id"]
    topic = s.scalar(select(Topic).filter_by(id=tid, owner_id=OWNER, deleted=False))
    if not topic:
        raise PermissionError()
    if name == "get_hot_news":
        from app.agent.news import rank

        if not topic.preferences.get("bulletin"):
            raise PermissionError()
        docs = rank(s, tid, *bounds(st), req.limit)
        keys = attach(st, docs)
        return dict(
            ids=keys,
            community={
                k: st["evidence"][k]["community"]
                for k in keys
                if st["evidence"][k].get("community")
            },
        )
    if name == "get_topic_profile":
        return profile(s, topic)
    if name == "get_evidence":
        if not all(k in st["evidence"] for k in req.evidence_ids):
            raise PermissionError()
        return {k: st["evidence"][k]["text"] for k in req.evidence_ids}
    if name == "fetch_source":
        src = s.scalar(
            select(Source)
            .join(TopicSource)
            .where(
                TopicSource.topic_id == tid,
                Source.id == req.source_id,
                Source.owner_id == OWNER,
            )
        )
        if not src:
            raise PermissionError()
        result = collect(s, topic, src, limit=req.limit, pages=1)
        rebuild(s, tid)
        return result
    scope = "baseline" if name == "compare_history" else "current"
    data = search(
        s,
        tid,
        *bounds(st, scope),
        req.query,
        min(st["top_k"], getattr(req, "top_k", 8)),
        scope,
    )
    if scope == "current":
        data = narrow_releases(st["query"], data)
    return dict(ids=attach(st, data), mode=version(), window=scope)


def authorized(s, st):
    result = {}
    for scope in ("current", "baseline"):
        subset = {k: v for k, v in st["evidence"].items() if v["scope"] == scope}
        if not subset:
            continue
        chunks = {
            c.id: c
            for c in s.scalars(
                eligible(st["topic_id"], *bounds(st, scope)).where(
                    Chunk.id.in_([d["chunk_id"] for d in subset.values()])
                )
            )
        }
        for k, d in subset.items():
            c = chunks.get(d["chunk_id"])
            if c and c.text == d["text"] and c.meta["url"] == d["url"]:
                result[k] = d
    return result
