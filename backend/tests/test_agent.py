import pytest
from app.agent import graph
from app.agent.reports import save_report, validate
from app.agent.tools import dispatch
from app.db import Session
from app.ingestion.adapters import row
from app.ingestion.store import match, save
from app.models import Run, Source, Topic
from app.retrieval.index import rebuild
from sqlalchemy import select


def setup(s):
    t = s.scalar(select(Topic))
    src = s.scalar(select(Source))
    save(
        s,
        src,
        row(
            "v",
            "https://example.org/v",
            "Title",
            "",
            "2024-08-02T00:00:00Z",
            "sample 42",
        ),
    )
    match(s, t)
    rebuild(s, t.id)
    r = Run(
        topic_id=t.id,
        trigger="agent",
        params=dict(query="find", time_range=["2024-08-01", "2024-08-04"], top_k=3),
    )
    s.add(r)
    s.commit()
    return t, r


def test_no_key_resume(client):
    with Session() as s:
        t, r = setup(s)
        st = graph.execute(r, t, [], lambda *a: None)
        assert not st["valid"] and "E1" in st["evidence"]
        assert graph.execute(r, t, [], lambda *a: None) == st
        report = save_report(s, st, t)
        assert "非 AI" in report.markdown and "https://example.org/v" in report.markdown
        assert save_report(s, st, t).id == report.id
        with pytest.raises(PermissionError):
            dispatch(s, st, "fetch_source", {"source_id": "other"})
        with pytest.raises(ValueError):
            dispatch(s, st, "shell", {})


def test_dynamic_contract(client, monkeypatch):
    monkeypatch.setattr(graph, "available", lambda: True)
    plans = iter(
        [
            ("get_topic_profile", {}),
            ("search_archive", {"query": "find"}),
            ("assess_evidence", {"sufficient": True}),
            (
                "submit_report",
                {
                    "claims": [
                        dict(
                            kind="事实",
                            text="sample 42",
                            citations=["E1"],
                            quote="sample 42",
                        )
                    ]
                },
            ),
        ]
    )

    def fake(*args):
        name, data = next(plans)
        return [dict(name=name, args=data)]

    monkeypatch.setattr(graph, "invoke", fake)
    with Session() as s:
        t, r = setup(s)
        st = graph.execute(r, t, [], lambda *a: None)
        assert st["valid"] and st["round"] == 2
        report = save_report(s, st, t)
        assert "sample 42" in report.markdown
        for patch in [
            dict(text="sample 99"),
            dict(citations=["E9"]),
            dict(text="https://example.net"),
            dict(quote="bogus"),
        ]:
            claim = {**st["draft"]["claims"][0], **patch}
            with pytest.raises(ValueError):
                validate({**st, "draft": {"claims": [claim]}}, st["evidence"])
