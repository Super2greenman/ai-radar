"""Run real public-source workbench checks in a temporary SQLite database."""

import os
import secrets
from pathlib import Path
from tempfile import TemporaryDirectory


def run_check(directory, check_model):
    token = secrets.token_urlsafe(32)
    os.environ.update(
        DATABASE_URL="sqlite:///" + (Path(directory) / "radar.db").as_posix(),
        APP_SECRET=token,
        QUEUE_MODE="manual",
        ALLOW_REMOTE_EMBEDDING="false",
        GITHUB_TOKEN="",
        LLM_ENABLED=str(check_model).lower(),
        NEWS_SUMMARY_ENABLED=str(check_model).lower(),
        AGENT_ROUNDS="0",
        AGENT_CALLS="4",
    )
    from alembic import command
    from alembic.config import Config
    from app.config import cfg
    from app.db import engine
    from app.main import app
    from app.workers.runner import process
    from fastapi.testclient import TestClient

    if check_model and (
        not cfg.ready
        or not cfg.deepseek_summary_ready
        or cfg.llm_base_url.rstrip("/") != "https://api.deepseek.com"
        or cfg.deepseek_base_url.rstrip("/") != "https://api.deepseek.com"
    ):
        raise SystemExit("此脚本的真实模型验收仅使用已配置的 DeepSeek 官方端点。")

    command.upgrade(Config("alembic.ini"), "head")
    with TestClient(app, headers={"Authorization": "Bearer " + token}) as client:

        def report(body):
            response = client.post("/api/v1/agent/runs", json=body)
            response.raise_for_status()
            run_id = response.json()["run_id"]
            process(run_id)
            task = client.get(f"/api/v1/runs/{run_id}").json()
            if not task.get("report_id"):
                raise RuntimeError(
                    f"任务 {task['status']}，错误类型 {task.get('error')}"
                )
            path = "/api/v1/reports/" + task["report_id"]
            result = client.get(path).json()
            assert result["markdown"] == client.get(path + "/export").text
            return task, result["structured_content"]

        try:
            task, news = report(
                {"query": "最近有没有比较新的比较热点的AI咨询", "top_k": 5}
            )
            print("热点", task["status"], "事件", len(news["events"]), news["usage"])
            print(
                "采集",
                news["collection"]["successful_sources"],
                "/",
                news["collection"]["source_count"],
                "新入库",
                news["collection"]["new_items"],
            )
            for source in news["collection"]["sources"]:
                print("来源", source["name"], source["status"], source["matched"])
            for gap in news["gaps"]:
                print("提示", gap)
            facts = [
                fact for event in news["events"] for fact in event["summary_facts"]
            ]
            for fact in facts:
                citation = news["evidence"][fact["evidence_id"]]
                assert (
                    fact["quote"] in citation["title"]
                    or fact["quote"] in citation["excerpt"]
                )
                assert fact["quote"] in citation["text"]
                print("核查", fact["text"], "|", fact["quote"], "|", citation["url"])
            if not news["collection"]["successful_sources"] or not news["evidence"]:
                raise SystemExit("未获得可复核的实时资讯。")
            if check_model:
                article = next(
                    (
                        doc
                        for doc in news["evidence"].values()
                        if not doc.get("community")
                    ),
                    None,
                )
                if article is None:
                    raise SystemExit("没有适用于普通问答的公开资讯证据。")
                task, answer = report(
                    {
                        "intent": "topic",
                        "top_k": 4,
                        "query": "据归档中的公开报道，用一句话说这篇文章报道了什么，并引用原文："
                        + article["title"],
                    }
                )
                tools = [
                    progress["detail"]
                    for progress in task["progress"]
                    if progress["stage"] == "调用工具"
                ]
                print(
                    "普通问答",
                    task["status"],
                    "工具",
                    tools,
                    "事实",
                    len(answer["claims"]),
                    answer["usage"],
                )
                for gap in answer["gaps"]:
                    print("提示", gap)
                if not facts or not tools or not answer["claims"]:
                    raise SystemExit("真实模型的摘要、工具调用或带引用报告尚未通过。")
        finally:
            engine.dispose()


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--deepseek",
        action="store_true",
        help="Use the configured paid API with public news evidence",
    )
    with TemporaryDirectory(prefix="ai-radar-live-") as directory:
        run_check(directory, parser.parse_args().deepseek)
