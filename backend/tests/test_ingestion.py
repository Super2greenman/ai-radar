import pytest
from app.db import Session
from app.ingestion import adapters
from app.ingestion.adapters import SourceAdapter, feed, row, utc
from app.ingestion.http import FetchError, validate_url
from app.ingestion.store import collect, match, save
from app.models import Item, Match, Source, Topic, Version
from sqlalchemy import select


@pytest.mark.parametrize(
    "bad",
    [
        "file:///etc",
        "http://[::1]",
        "http://127.0.0.1",
        "https://169.254.169.254/",
        "http://192.168.0.1",
        "https://u:p@example.com",
        "http://[::ffff:127.0.0.1]",
        "https://example.org:3000",
    ],
)
def test_block(bad):
    with pytest.raises(ValueError):
        validate_url(bad)


def test_feed():
    a = list(
        feed(
            b"<rss><channel><item><title>ok</title><link>https://example.com/x?utm_source=a</link><description>&lt;script&gt;bad&lt;/script&gt;hello</description></item></channel></rss>",
            "https://example.com",
        )
    )[0]
    assert (
        a["content"] == "hello"
        and a["published_at"] is None
        and a["canonical_url"] == "https://example.com/x"
    )
    assert utc("2025-02-02") is None
    assert utc("2025-02-02T08:00:00+08:00").hour == 0


def test_snapshots(client):
    with Session() as s:
        src = s.scalar(select(Source))
        t = s.scalar(select(Topic))
        d = row("a", "https://example.com/a", "Topic", "", "", "v1")
        assert save(s, src, d) == 1
        assert save(s, src, d) == 0
        assert save(s, src, {**d, "content": "v2"}) == 1
        assert s.query(Item).count() == 1 and s.query(Version).count() == 2
        match(s, t)
        assert s.query(Match).count() == 1
        t.exclude_words = ["topic"]
        match(s, t)
        assert not s.query(Match).count()


def test_failure_and_etag(client, monkeypatch):
    with Session() as s:
        t = s.scalar(select(Topic))
        a, b = list(s.scalars(select(Source).filter_by(kind="github")))

        def fetch(url, headers, *args):
            if "langgraph" in url:
                raise FetchError("HTTP 429")
            if "If-None-Match" in headers:
                return b"", {}, url, 304
            return b"[]", {"etag": "v1"}, url, 200

        monkeypatch.setattr(adapters, "request", fetch)
        assert collect(s, t, a)["health"] == "HTTP 429"
        assert collect(s, t, b)["health"] == "正常"
        assert SourceAdapter(b).fetch(b.cursor, None)[1]["etag"] == "v1"
