from datetime import datetime, timedelta

from app.db import Session
from app.models import Run, now
from app.workers.runner import process, tick


def test_jobs(client):
    client.post("topics", json={"name": "工作台"}).json()
    assert tick(datetime(2025, 5, 1, 0, 0)) == []
    future = (now() + timedelta(days=1)).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    assert tick(future) == tick(future + timedelta(minutes=5))
    with Session() as s:
        r = s.query(Run).one()
        r.status = "running"
        r.heartbeat = now() - timedelta(hours=1)
        r.attempt = 1
        s.commit()
        rid = r.id
    assert rid in tick(now() + timedelta(minutes=1))
    process(rid)
    process(rid)
    run = client.get("runs/" + rid).json()
    assert run["status"] == "partial" and run["attempt"] == 2
    assert "data:" in client.get("runs/" + rid + "/events").text
    key = "reports/" + run["report_id"]
    assert client.get(key + "/export").text == client.get(key).json()["markdown"]
    assert "暂无符合条件" in client.get(key + "/export").text
    assert len(client.get("reports").json()) == 1
    retry = client.post("runs/" + rid + "/retry").json()
    assert (
        client.post("runs/" + retry["run_id"] + "/cancel").json()["status"]
        == "cancelled"
    )


def test_cancel(client):
    tid = client.get("topics").json()[0]["id"]
    path = "topics/" + tid + "/runs"
    run = client.post(path)
    assert run.status_code == 202 and client.post(path).status_code == 409
    rid = run.json()["run_id"]
    client.post("runs/" + rid + "/cancel")
    process(rid)
    assert client.get("runs/" + rid).json()["status"] == "cancelled"
