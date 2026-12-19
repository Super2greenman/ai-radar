"""Exercise the actual OpenAI-compatible local endpoint on public material in a throwaway DB."""

import os
import sqlite3
import time
from pathlib import Path
from uuid import uuid4

root = Path("data")
test = root / ("model-test-" + uuid4().hex + ".db")
with sqlite3.connect(root / "radar.db") as source, sqlite3.connect(test) as target:
    source.backup(target)
os.environ.update(
    DATABASE_URL="sqlite:///" + test.as_posix(),
    LLM_ENABLED="true",
    LLM_BASE_URL="http://127.0.0.1:8188/v1",
    LLM_API_KEY=os.environ["LLM_API_KEY"],
    LLM_MODEL="qwen",
    GITHUB_TOKEN="",
    QUEUE_MODE="manual",
    EMBEDDING_MODEL="local-e5",
    ALLOW_REMOTE_EMBEDDING="false",
    LANGSMITH_TRACING="false",
    LANGCHAIN_TRACING_V2="false",
)
from app.db import Session
from app.models import Report, Run, Topic
from app.workers.runner import process, submit

with Session() as s:
    t = s.query(Topic).filter_by(name="Agent / RAG / MCP").first()
    r = submit(
        s,
        t,
        "agent",
        "检索 LangGraph 1.3.3 发布记录，引用原文列出版本号。",
        days=30,
        top_k=3,
    )
    rid = r.id
start = time.monotonic()
process(rid)
with Session() as s:
    r = s.get(Run, rid)
    print(r.status, r.error, round(time.monotonic() - start, 1))
    for row in r.progress:
        print(row["stage"], row["detail"])
    rep = s.query(Report).filter_by(run_id=rid).first()
    if rep:
        print(rep.structured_content["usage"])
        print(rep.markdown[:750])
    print("db", test)
