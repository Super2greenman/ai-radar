import json

import httpx
from app.agent import translation
from app.config import cfg
from app.db import OWNER, Session
from app.ingestion.adapters import row
from app.ingestion.store import match, store_item
from app.models import Report, Run, Source, Topic, User, Version
from langchain_openai import ChatOpenAI
from pydantic import SecretStr
from sqlalchemy import select


def test_translation_selects_only_foreign_fields():
    assert translation.translation_fields("OpenAI 发布 GPT-5 模型", "中文正文") == {}
    assert translation.translation_fields("NVIDIA 发布 CUDA 13", "") == {}
    assert translation.translation_fields(
        "中文标题", "A new model (新模型) ships."
    ) == {
        "excerpt": "A new model (新模型) ships.",
    }
    assert translation.translation_fields("新しいモデルを公開", "") == {
        "title": "新しいモデルを公開",
    }
    assert translation.translation_fields("新機能を公開", "") == {
        "title": "新機能を公開",
    }


def test_manual_translation_uses_saved_versions_and_honors_model_switch(
    client, monkeypatch
):
    requests = []
    replies = [
        {"title": "新推理模型发布", "excerpt": "工具更新为 2.0 版。"},
        {"title": "此前发布的版本"},
        {"title": "invalid response"},
    ]

    def provider(request):
        payload = json.loads(request.content)
        assert payload["response_format"] == {"type": "json_object"}
        assert request.url.path == "/v1/chat/completions"
        requests.append(json.loads(payload["messages"][1]["content"]))
        return httpx.Response(
            200,
            json={
                "id": "translation-test",
                "object": "chat.completion",
                "created": 1,
                "model": "deepseek-test",
                "choices": [
                    {
                        "index": 0,
                        "message": {
                            "role": "assistant",
                            "content": json.dumps(replies[len(requests) - 1]),
                        },
                        "finish_reason": "stop",
                    }
                ],
            },
        )

    monkeypatch.setattr(cfg, "llm_base_url", "https://translation.test/v1")
    monkeypatch.setattr(cfg, "llm_model", "deepseek-test")
    monkeypatch.setattr(cfg, "llm_api_key", SecretStr("test-key"))
    with httpx.Client(transport=httpx.MockTransport(provider)) as transport:
        monkeypatch.setattr(
            translation,
            "ChatOpenAI",
            lambda **options: ChatOpenAI(http_client=transport, **options),
        )
        with Session() as s:
            source = s.scalar(select(Source).filter_by(target="langchain-ai/langgraph"))
            topic = s.scalar(select(Topic).filter_by(name="Agent / RAG / MCP"))
            data = row(
                "release-translation",
                "https://example.org/release",
                "New inference model released",
                "",
                "2026-12-01T00:00:00Z",
                "The tools were updated to version 2.0.",
            )
            store_item(s, source, data)
            match(s, topic)
            record = s.scalar(select(Version))
            item_id, version_id = record.item_id, record.id
            run = Run(topic_id=topic.id, trigger="news")
            s.add(run)
            s.flush()
            report = Report(
                run_id=run.id,
                topic_id=topic.id,
                structured_content={
                    "evidence": {
                        "E1": {"title": "Earlier release", "excerpt": ""},
                        "E2": {"title": "中文标题", "excerpt": "中文摘录"},
                    },
                },
            )
            s.add(report)
            s.commit()
            report_id = report.id

        article_path = f"items/{item_id}"
        translation_path = f"{article_path}/versions/{version_id}/translation"
        report_path = f"reports/{report_id}"
        assert client.get(article_path).json()["translation_available"] is True
        evidence = client.get(report_path).json()["structured_content"]["evidence"]
        assert [evidence[key]["translation_available"] for key in ("E1", "E2")] == [
            True,
            False,
        ]
        assert client.post(translation_path).status_code == 503

        updated_title = "New inference model updated"
        with Session() as s:
            source = s.scalar(select(Source).filter_by(target="langchain-ai/langgraph"))
            store_item(s, source, {**data, "title": updated_title})
            s.commit()

        monkeypatch.setattr(cfg, "llm_enabled", True)
        assert client.post(f"{report_path}/evidence/E2/translation").status_code == 422
        assert client.post(f"{report_path}/evidence/E3/translation").status_code == 404
        assert (
            client.post(f"{article_path}/versions/unknown/translation").status_code
            == 404
        )
        assert (
            client.post(translation_path, headers={"Authorization": ""}).status_code
            == 401
        )
        assert not requests

        assert client.post(translation_path).json() == {
            "title": "新推理模型发布",
            "excerpt": "工具更新为 2.0 版。",
        }
        assert client.post(f"{report_path}/evidence/E1/translation").json() == {
            "title": "此前发布的版本",
        }
        assert requests == [
            {"title": data["title"], "excerpt": data["content"]},
            {"title": "Earlier release"},
        ]
        assert client.post(translation_path).status_code == 502

        with Session() as s:
            s.get(User, OWNER).allow_ai = False
            s.commit()
        assert client.post(translation_path).status_code == 503
        assert len(requests) == 3
        assert client.get(article_path).json()["title"] == updated_title
