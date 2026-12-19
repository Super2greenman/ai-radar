from datetime import datetime

import pytest
from app.agent import graph
from app.db import Session
from app.ingestion import http
from app.ingestion.store import collect
from app.models import Source, Topic
from app.retrieval.encoder import split
from app.workers.runner import due


def test_unknown_time_not_fetched_date(client, monkeypatch):
    from app.ingestion import adapters

    monkeypatch.setattr(
        adapters,
        "request",
        lambda url, *a: (
            b"<html><title>Research</title><main>Example <script>bad()</script></main></html>",
            {},
            url,
            200,
        ),
    )
    src = client.post(
        "sources",
        json={"kind": "url", "target": "https://example.org", "name": "paper"},
    ).json()
    assert client.post("sources/" + src["id"] + "/check").json()["health"] == "正常"
    topic = client.post(
        "topics", json={"name": "test", "source_ids": [src["id"]]}
    ).json()
    with Session() as s:
        collect(s, s.get(Topic, topic["id"]), s.get(Source, src["id"]))
    items = client.get("items").json()["items"]
    assert items[0]["published_at"] is None and "bad" not in items[0]["summary"]
    assert client.get("items?days=7").json()["total"] == 0
    path = "items/" + items[0]["id"] + "/feedback"
    assert client.post(path, json={"action": "ignore"}).status_code == 200
    assert client.get("items").json()["total"] == 0
    assert client.post(path, json={"action": "favorite"}).status_code == 200
    assert client.get("items?favorite=true").json()["total"] == 1


def test_model_failure_retries_once(monkeypatch):
    seen = []

    def fail(*a):
        seen.append(1)
        raise TimeoutError("secret")

    monkeypatch.setattr(graph, "allowed", lambda _: True)
    monkeypatch.setattr(graph, "invoke", fail)
    state = {"errors": []}
    assert graph.ask(state, "plan", []) == []
    assert len(seen) == 2 and "secret" not in str(state)


def test_deepseek_model_uses_non_thinking_tool_call_mode(monkeypatch):
    from app.config import cfg
    from pydantic import SecretStr

    monkeypatch.setattr(cfg, "llm_model", "deepseek-flash")
    monkeypatch.setattr(cfg, "llm_base_url", "https://api.deepseek.com")
    options = graph.model_options(17)
    assert options["model"] == "deepseek-flash"
    assert options["extra_body"] == {"thinking": {"type": "disabled"}}

    monkeypatch.setattr(cfg, "llm_enabled", True)
    monkeypatch.setattr(cfg, "llm_api_key", SecretStr(""))
    monkeypatch.setattr(cfg, "deepseek_api_key", SecretStr("test-key"))
    assert cfg.llm_credential == "test-key"
    assert cfg.ready


def test_split_and_overlap():
    chunks = list(split("摘要", "文" * 1100))
    assert len(chunks) == 3 and sum(map(len, chunks)) >= 1260


def test_timezone():
    topic = Topic(
        id="id",
        created_at=datetime(2024, 1, 1),
        timezone="Asia/Shanghai",
        enabled=True,
        preferences={},
        schedule="08:00",
    )
    assert due(topic, datetime(2025, 2, 4, 1, 0)) == "id-20250204"
    assert not due(topic, datetime(2025, 2, 3, 23, 59))
    assert due(topic, datetime(2025, 2, 3)) == "id-20250203"


def test_capped_retry(monkeypatch):
    attempts = []

    class Client:
        def __init__(self, **kw):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

        def stream(self, *a, **kw):
            attempts.append(1)
            raise http.httpx.ReadTimeout("timeout")

    monkeypatch.setattr(http.httpx, "Client", Client)
    monkeypatch.setattr(http.time, "sleep", lambda _: None)
    with pytest.raises(http.FetchError):
        http.request("https://8.8.8.8/", {}, False)
    assert len(attempts) == 3
