from datetime import datetime, timedelta
from types import SimpleNamespace

from app.agent import graph
from app.agent.graph import plan
from app.agent.news import (
    _cluster,
    _verified_summary_facts,
    bulletin,
    rank,
    same_story,
    summarize_events,
    wants_news,
    window,
)
from app.config import cfg
from app.db import Session
from app.ingestion import news
from app.ingestion.adapters import row
from app.ingestion.store import match, save
from app.models import Source, Topic, TopicSource, User, now
from app.workers.runner import process
from sqlalchemy import select

QUESTION = "最近有没有比较新的比较热点的AI咨询"


def test_query():
    for q in [QUESTION, "今天AI圈有什么热点？", "最近有哪些人工智能资讯", "最新AI新闻"]:
        assert wants_news(q)
    assert not wants_news("对比这两条 AI 热点的来源")
    end = datetime(2026, 2, 4, 1, 30)
    assert window("今天", 7, end) == datetime(2026, 2, 3, 16)
    assert window("近3天", 7, end) == end - timedelta(days=3)


def test_clusters_repeated_stories_but_keeps_model_versions_separate():
    a = {
        "title": "DeepSeek 发布新一代开放模型，提升推理能力",
        "url": "https://example.com/story-a",
        "source": "媒体甲",
        "date": now().isoformat() + "Z",
    }
    b = {
        **a,
        "title": "DeepSeek 发布新一代开放模型，推理能力提升",
        "url": "https://example.com/story-b",
        "source": "媒体乙",
    }
    discussion = {
        "title": a["title"],
        "url": "https://news.ycombinator.com/item?id=1",
        "source": "Hacker News",
        "date": a["date"],
        "community": {"linked_url": a["url"], "points": 130, "comments": 35},
    }
    version_a = {
        **a,
        "title": "DeepSeek V4.1 发布新一代模型",
        "url": "https://example.com/v41",
    }
    version_b = {
        **a,
        "title": "DeepSeek V4.2 发布新一代模型",
        "url": "https://example.com/v42",
    }
    assert same_story(a, b)
    assert not same_story(version_a, version_b)
    events = _cluster([a, b, discussion])
    assert len(events) == 1
    assert events[0]["publisher_count"] == 2
    assert events[0]["source_count"] == 3
    assert events[0]["heat_score"] > 0
    signals = events[0]["heat_signals"]
    assert signals["weights"] == {
        "hacker_news_engagement": 45,
        "publisher_coverage": 35,
        "freshness": 20,
    }
    assert signals["publisher_coverage_score"] == 67
    assert signals["hacker_news_engagement_score"] is not None
    assert 0 <= signals["freshness_score"] <= 100


def test_cross_language_cluster_requires_same_model_action_and_close_dates():
    instant = now()

    def article(title, source, hours_ago=0):
        return {
            "title": title,
            "url": f"https://{source}.example/story",
            "source": source,
            "date": (instant - timedelta(hours=hours_ago)).isoformat() + "Z",
        }

    positive_pairs = [
        (
            "OpenAI launches GPT-5 with stronger reasoning",
            "OpenAI 发布 GPT-5，推理能力提升",
        ),
        (
            "Anthropic releases Claude 4.2",
            "Anthropic 发布 Claude 4.2",
        ),
        (
            "OpenAI releases GPT-5.2-Codex",
            "OpenAI 发布 GPT-5.2-Codex",
        ),
        (
            "OpenAI unveils Sora Turbo",
            "OpenAI 推出 Sora Turbo",
        ),
    ]
    for english, chinese in positive_pairs:
        assert same_story(article(english, "english"), article(chinese, "chinese", 24))

    negative_pairs = [
        ("OpenAI launches GPT-5", "OpenAI announces GPT-5 pricing"),
        ("OpenAI launches GPT-5", "OpenAI 发布 GPT-5.1"),
        ("Google launches Gemini 3", "Google releases Gemma 3"),
        ("OpenAI releases its new model", "OpenAI 发布新的模型"),
        ("OpenAI launches GPT-5", "OpenAI GPT-5 模型"),
        ("OpenAI unveils Sora Turbo", "OpenAI 推出 Sora Pro"),
    ]
    for english, chinese in negative_pairs:
        assert not same_story(article(english, "english"), article(chinese, "chinese"))
    assert not same_story(
        article("OpenAI launches GPT-5", "english"),
        article("OpenAI 发布 GPT-5", "chinese", 49),
    )

    events = _cluster(
        [
            article("OpenAI launches GPT-5 with stronger reasoning", "english"),
            article("OpenAI 发布 GPT-5，推理能力提升", "chinese", 24),
        ]
    )
    assert len(events) == 1
    assert events[0]["publisher_count"] == 2
    assert events[0]["merge_reasons"] == ["跨语言同一模型、同一动作且时间相近"]


def test_heat_score_exposes_the_components_and_weights_used():
    events = _cluster(
        [
            {
                "title": "Google launches Gemini 3",
                "url": "https://example.com/gemini",
                "source": "Google Research",
                "date": now().isoformat() + "Z",
            }
        ]
    )
    event = events[0]
    signals = event["heat_signals"]
    assert signals["weights"] == {"publisher_coverage": 64, "freshness": 36}
    expected = (
        signals["publisher_coverage_score"] * 0.64 + signals["freshness_score"] * 0.36
    )
    assert abs(event["heat_score"] - expected) <= 1


def test_summary_facts_require_exact_quote_from_same_event_and_source():
    quote = "DeepSeek 发布新一代开放模型，版本为 4.1。"
    other = {
        "evidence_id": "E2",
        "title": "Nova 发布全新的开放模型测试版。",
        "excerpt": "",
    }
    payload = [
        {
            "event_id": "N1",
            "reports": [{"evidence_id": "E1", "title": quote, "excerpt": ""}],
        },
        {"event_id": "N2", "reports": [other]},
    ]
    good = {
        "evidence_id": "E1",
        "quote": quote,
        "text": "DeepSeek 发布 4.1 版开放模型。",
    }
    bad = [
        {**good, "evidence_id": "E2", "quote": other["title"]},
        {**good, "evidence_id": "E0"},
        {**good, "quote": "DeepSeek 发布全新模型，版本为 4.1。"},
        {**good, "text": "Nova 发布 4.1 版开放模型。"},
        {**good, "text": "DeepSeek 发布 4.2 版开放模型。"},
        {**good, "text": "DeepSeek 发布 1 版开放模型。"},
        {**good, "text": "DeepSeek 发布模型，详见 https://example.org。"},
        {**good, "text": ["DeepSeek"]},
        {**good, "text": "DeepSeek releases model 4.1."},
        {**good, "text": "DeepSeek\n发布开放模型。"},
        {**good, "text": "DeepSeek 发布新模型。[E2]"},
        {**good, "text": "DeepSeek"},
        {**good, "text": "新模型发布" * 25},
        {**good, "quote": "DeepSeek"},
        {**good, "quote": None},
        {**good, "evidence_id": ["E1"]},
        {**good, "text": "DeepSeek 发布 4.1 和 4.2。"},
        {**good, "quote": quote + "附有模型链接"},
        {},
        "无结构的摘要",
    ]
    for fact in bad:
        assert (
            _verified_summary_facts(
                {"summaries": [{"event_id": "N1", "facts": [fact]}]}, payload
            )
            == {}
        )
    assert _verified_summary_facts(
        {"summaries": [{"event_id": "N1", "facts": [good, good]}]}, payload
    ) == {"N1": [good]}


def test_bulletin_exports_the_same_source_as_the_fact(monkeypatch):
    from pydantic import SecretStr

    stamp = now().isoformat() + "Z"
    first = {
        "event_id": "N1",
        "source": "发布方",
        "title": "公司宣布计划推出新一代模型",
        "excerpt": "后续会公布发布日期。",
        "date": stamp,
        "url": "https://example.org/announcement",
    }
    second = {
        **first,
        "source": "媒体",
        "title": "公司宣布新模型仍在测试阶段",
        "url": "https://example.org/report",
    }
    facts = [
        {
            "evidence_id": "E2",
            "quote": second["title"],
            "text": "该公司的新模型仍在测试。",
        }
    ]
    monkeypatch.setattr(cfg, "news_summary_enabled", True)
    monkeypatch.setattr(cfg, "deepseek_api_key", SecretStr("test"))
    monkeypatch.setattr(
        "app.agent.news.summarize_events", lambda *a, **k: {"N1": facts}
    )
    report, markdown, _ = bulletin(
        {"errors": [], "usage": {}, "time_range": [stamp, stamp]},
        {"E1": first, "E2": second},
        allow_ai=True,
    )
    assert report["events"][0]["summary_facts"] == facts
    assert report["events"][0]["summary_evidence_id"] == "E2"
    assert "该公司的新模型仍在测试。 [E2](https://example.org/report)" in markdown
    assert "> 公司宣布新模型仍在测试阶段" in markdown


def test_hot_ranking_excludes_user_sources_from_external_summary_candidates():
    stamp = now()

    def hit(item_id, source_name, target):
        meta = {
            "item_id": item_id,
            "url": "https://example.org/" + item_id,
            "title": "AI releases a new public model",
            "kind": "rss",
            "date": stamp.isoformat() + "Z",
            "trust": "test",
        }
        chunk = SimpleNamespace(id="chunk-" + item_id, meta=meta, text=meta["title"])
        item = SimpleNamespace(
            id=item_id,
            title=meta["title"],
            content="private sentinel",
            meta={},
            published_at=stamp,
        )
        source = SimpleNamespace(kind="rss", target=target, name=source_name)
        return chunk, item, source

    class SessionStub:
        def execute(self, _query):
            return [
                hit("private", "私有网页", "https://user.example/private-feed"),
                hit("public", "量子位", "https://www.qbitai.com/feed"),
            ]

    selected = rank(
        SessionStub(),
        "all",
        stamp - timedelta(days=1),
        stamp + timedelta(days=1),
        6,
    )
    assert [doc["source"] for doc in selected] == ["量子位"]


def test_deepseek_summary_is_opt_in_and_validated(monkeypatch):
    from pydantic import SecretStr
    from types import SimpleNamespace

    calls = []

    class FakeClient:
        def __init__(self, **kwargs):
            calls.append(("client", kwargs))
            self.chat = type("Chat", (), {})()
            self.chat.completions = type("Completions", (), {"create": self.create})()

        def create(self, **kwargs):
            calls.append(("request", kwargs))
            return SimpleNamespace(
                choices=[
                    SimpleNamespace(
                        message=SimpleNamespace(
                            content='{"summaries":[{"event_id":"N1","facts":[{"evidence_id":"E1","text":"DeepSeek 发布新一代开放模型。","quote":"DeepSeek 发布新一代开放模型"}]}]}'
                        )
                    )
                ],
                usage=SimpleNamespace(prompt_tokens=30, completion_tokens=8),
            )

    monkeypatch.setattr("openai.OpenAI", FakeClient)
    monkeypatch.setattr(cfg, "news_summary_enabled", True)
    monkeypatch.setattr(cfg, "deepseek_api_key", SecretStr("test-key"))
    events = [
        {
            "id": "N1",
            "pairs": [
                (
                    "E1",
                    {
                        "source": "媒体甲",
                        "title": "DeepSeek 发布新一代开放模型",
                        "text": "DeepSeek 发布新一代开放模型\n团队介绍模型推理能力的改进。",
                        "excerpt": "团队介绍模型推理能力的改进。",
                        "date": "2026-12-14T08:00:00Z",
                    },
                )
            ],
        }
    ]
    # The environment switch alone does not make a network request unless the caller consents.
    assert summarize_events(events, enabled=False) == {}
    usage = {}
    result = summarize_events(events, enabled=True, usage=usage)
    assert result["N1"][0]["evidence_id"] == "E1"
    assert usage["news_summary_calls"] == 1
    payload = calls[-1][1]["messages"][1]["content"]
    assert "user query" not in payload and "DeepSeek 发布新一代开放模型" in payload


def test_no_history_loop(monkeypatch):
    monkeypatch.setattr(
        graph,
        "ask",
        lambda *a: [{"name": "compare_history", "args": {"query": "test"}}],
    )
    st = dict(
        round=0, topic_id="all", query="test", top_k=8, tool_calls=[], evidence={}
    )
    assert plan(st)["plan"][0]["name"] == "search_archive"
    st["tool_calls"] = [{"tool": "compare_history"}]
    assert [v["name"] for v in plan(st)["plan"]] == ["search_archive"]


def report(client, body):
    result = client.post("agent/runs", json=body)
    assert result.status_code == 202, result.text
    rid = result.json()["run_id"]
    process(rid)
    state = client.get("runs/" + rid).json()
    assert state["report_id"], state
    url = "reports/" + state["report_id"]
    doc = client.get(url).json()
    assert client.get(url + "/export").text == doc["markdown"]
    return state, doc["structured_content"]


def test_news(client, monkeypatch):
    stamp = now() - timedelta(hours=2)

    def head(kind, target, *args):
        if kind == "hn":
            return [
                dict(
                    **row(
                        str(i),
                        "https://news.ycombinator.com/item?id=" + str(i),
                        "AI 讨论 " + str(i),
                        "",
                        stamp.isoformat() + "Z",
                        "",
                    ),
                    community=dict(
                        points=p, comments=1, observed=stamp.isoformat() + "Z"
                    ),
                )
                for i, p in enumerate([55, 2, 301])
            ]
        return [
            row(
                target,
                "https://example.org/one",
                "AI 最新研究",
                "",
                stamp.isoformat() + "Z",
                "摘要",
            )
        ]

    monkeypatch.setattr(news, "head", head)
    state, doc = report(client, {"query": QUESTION})
    assert state["topic_id"] == "all" and state["trigger"] == "news"
    assert len(doc["evidence"]) == 6 and "301 分" in doc["summary"][0]
    assert len(doc["events"]) == 3
    assert max(e["source_count"] for e in doc["events"]) == 4
    assert doc["collection"]["successful_sources"] == len(news.PUBLIC)
    assert doc["collection"]["new_items"] == len(news.PUBLIC) + 2
    previous = doc["collection"]["last_success_at"]

    def unavailable(*args):
        raise news.FetchError("来源不可达")

    monkeypatch.setattr(news, "head", unavailable)
    second_state, second = report(client, {"query": QUESTION})
    assert second_state["status"] == "partial" and second["events"]
    assert second["collection"]["successful_sources"] == 0
    assert second["collection"]["last_success_at"] == previous
    assert second["collection"]["new_items"] == 0
    assert all(x["matched"] is None for x in second["collection"]["sources"])
    assert not any(t["id"] == "all" for t in client.get("topics").json())
    assert client.delete("topics/all").status_code == 404
    tid = client.get("topics").json()[0]["id"]
    state, doc = report(client, {"topic_id": tid, "query": QUESTION})
    assert state["trigger"] == "agent" and not doc["evidence"]


def test_news_distinguishes_empty_sources_from_failed_refresh(client, monkeypatch):
    monkeypatch.setattr(news, "head", lambda *args: [])
    _, doc = report(client, {"query": QUESTION})
    assert doc["collection"]["successful_sources"] == len(news.PUBLIC)
    assert doc["collection"]["new_items"] == 0 and "没有找到" in doc["summary"][0]

    def unavailable(*args):
        raise news.FetchError("来源不可达")

    monkeypatch.setattr(news, "head", unavailable)
    _, doc = report(client, {"query": QUESTION})
    assert doc["collection"]["successful_sources"] == 0
    assert "暂无法判断" in doc["summary"][0]


def test_existing_news_topic_receives_new_public_sources(client):
    with Session() as s:
        topic = news.topic_for_news(s)
        topic_id = topic.id
        linked = set(
            s.scalars(
                select(TopicSource.source_id).where(TopicSource.topic_id == topic_id)
            )
        )
        assert len(linked) == len(news.PUBLIC)
        # Removing a link simulates a database created before the new feeds existed.
        removed = next(iter(linked))
        s.query(TopicSource).filter_by(topic_id=topic_id, source_id=removed).delete()
        s.commit()
        news.topic_for_news(s)
        restored = set(
            s.scalars(
                select(TopicSource.source_id).where(TopicSource.topic_id == topic_id)
            )
        )
        assert restored == linked


def test_settings_reports_summary_state_without_returning_credentials(client):
    response = client.get("settings")
    assert response.status_code == 200
    data = response.json()
    assert data["news_summary_opt_in"] == cfg.news_summary_enabled
    assert data["news_summary_active"] == cfg.deepseek_summary_ready
    assert "deepseek_api_key" not in data
    assert "DEEPSEEK_API_KEY" not in str(data)


def test_all_ownership_and_shared_items(client):
    with Session() as s:
        t1, t2, t3, t4 = list(s.scalars(select(Topic)))
        src1, src2, src3, src4 = list(s.scalars(select(Source)))
        s.add(User(id="stranger", timezone="UTC"))
        s.flush()
        other = Topic(owner_id="stranger", name="private", timezone="UTC")
        s.add(other)
        s.flush()
        s.add_all(
            [
                TopicSource(topic_id=t2.id, source_id=src1.id),
                TopicSource(topic_id=other.id, source_id=src3.id),
            ]
        )
        date = (now() - timedelta(hours=1)).isoformat() + "Z"
        for i, src in enumerate([src1, src2, src3, src4]):
            save(
                s,
                src,
                row(
                    str(i),
                    "https://example.org/doc" + str(i),
                    "AI doc " + str(i),
                    "",
                    date,
                    "text",
                ),
            )
        for t in [t1, t2, other, t4]:
            match(s, t)
        t4.deleted = True
        s.commit()
        first = t1.id
    state, doc = report(client, {"topic_id": "all", "query": "查找 AI 文档"})
    assert sorted(e["title"] for e in doc["evidence"].values()) == [
        "AI doc 0",
        "AI doc 1",
    ]
    assert len(client.post("retrieval", json={"query": "test"}).json()) == 2
    assert (
        len(client.post("retrieval", json={"query": "test", "topic_id": first}).json())
        == 1
    )
    assert (
        client.post(
            "agent/runs", json={"query": QUESTION, "topic_id": "private"}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "agent/runs",
            json={"query": "继续", "topic_id": "all", "report_id": state["report_id"]},
        ).status_code
        == 202
    )
