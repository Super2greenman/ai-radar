import os
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path("backend").resolve()))
root = Path(tempfile.mkdtemp())
os.environ.update(
    DATABASE_URL="sqlite:///" + (root / "test.db").as_posix(),
    APP_SECRET="test" * 10,
    QUEUE_MODE="manual",
    LLM_ENABLED="false",
    NEWS_SUMMARY_ENABLED="false",
    DEEPSEEK_API_KEY="",
    ALLOW_REMOTE_EMBEDDING="false",
    GITHUB_TOKEN="",
    EMBEDDING_MODEL="test",
)
import pytest
from app.db import engine, seed
from app.main import app
from app.models import Base
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    seed()
    with TestClient(
        app,
        base_url="http://testserver/api/v1/",
        headers={"Authorization": "Bearer " + "test" * 10},
    ) as c:
        yield c
