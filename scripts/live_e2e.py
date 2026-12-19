"""Full public-source test with a blank database, anonymous GitHub and on-device Qwen."""

import os
import secrets
import time
from pathlib import Path
from uuid import uuid4

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

if os.environ.get("LLM_BASE_URL") != "http://127.0.0.1:8188/v1":
    raise SystemExit("Use scripts/local_smoke.py --e2e")
os.environ.update(
    APP_SECRET=secrets.token_urlsafe(),
    DATABASE_URL="sqlite:///data/acceptance-" + uuid4().hex + ".db",
    QUEUE_MODE="local",
    GITHUB_TOKEN="",
)
command.upgrade(Config("alembic.ini"), "head")
from app.db import Session
from app.main import app
from app.models import Chunk, Citation

start = time.monotonic()
with TestClient(
    app,
    base_url="http://testserver/api/v1/",
    headers={"Authorization": "Bearer " + os.environ["APP_SECRET"]},
) as c:
    src = next(
        x for x in c.get("sources").json() if x["target"] == "langchain-ai/langgraph"
    )
    t = c.post(
        "topics",
        json={
            "name": "LangGraph 版本核查",
            "goal": "检索 LangGraph 1.3.3 发布记录，引用原文列出版本号。",
            "source_ids": [src["id"]],
            "frequency": "manual",
        },
    ).json()
    res = c.post("topics/" + t["id"] + "/runs")
    assert res.status_code == 202
    rid = res.json()["run_id"]
    while time.monotonic() - start < 230:
        status = c.get("runs/" + rid).json()
        if status["status"] not in ["queued", "running"]:
            break
        time.sleep(1.5)
    print(round(time.monotonic() - start, 1), status["status"], status["error"])
    for row in status["progress"]:
        print(row["stage"], row["detail"])
    docs = c.get("items?topic_id=" + t["id"]).json()
    assert docs["total"] > 0 and status["report_id"]
    path = "reports/" + status["report_id"]
    rep = c.get(path).json()
    data = rep["structured_content"]
    export = c.get(path + "/export")
    assert export.text == rep["markdown"]
    with Session() as s:
        print(
            "items",
            docs["total"],
            "indexed",
            s.query(Chunk).filter(Chunk.embedding.is_not(None)).count(),
            "cited",
            s.query(Citation).count(),
        )
        assert s.query(Citation).count() == len(data["evidence"]) > 0
    print(data["usage"], data["mode"], data["gaps"], data["claims"])
    assert data["claims"] and all(
        k in data["evidence"] for fact in data["claims"] for k in fact["citations"]
    )
    Path(".runtime/verified-report.md").write_bytes(export.content)
