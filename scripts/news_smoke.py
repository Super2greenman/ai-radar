"""Submit a real news request to the local personal archive without transmitting the prompt."""

import os
from pathlib import Path

os.environ.update(
    QUEUE_MODE="manual",
    LLM_ENABLED="false",
    ALLOW_REMOTE_EMBEDDING="false",
    GITHUB_TOKEN="",
)
from app.config import cfg
from app.main import app
from app.workers.runner import process
from fastapi.testclient import TestClient

with TestClient(
    app,
    base_url="http://testserver/api/v1/",
    headers={"Authorization": "Bearer " + cfg.app_secret.get_secret_value()},
) as c:
    tid = "all"
    res = c.post(
        "agent/runs",
        json={"topic_id": tid, "query": "最近有没有比较新的比较热点的AI咨询"},
    )
    assert res.status_code == 202, res.text
    rid = res.json()["run_id"]
    process(rid)
    state = c.get("runs/" + rid).json()
    print(state["status"], state["error"], state["progress"], flush=True)
    assert state["report_id"]
    path = "reports/" + state["report_id"]
    report = c.get(path).json()
    md = c.get(path + "/export")
    assert report["markdown"] == md.text
    print(md.text[:1900])
    assert report["structured_content"]["evidence"]
    Path("data/news-latest.md").write_bytes(md.content)
