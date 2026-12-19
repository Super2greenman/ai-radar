from app.db import Session
from app.models import Topic, User


def test_owner(client):
    assert (
        client.get("topics", headers={"Authorization": "Bearer bad"}).status_code == 401
    )
    assert len(client.get("topics").json()) == 4
    with Session() as s:
        s.add(User(id="zz", timezone="UTC"))
        s.flush()
        s.add(Topic(owner_id="zz", name="hidden", id="hidden", timezone="UTC"))
        s.commit()
    assert client.delete("topics/hidden").status_code == 404
    assert (
        client.post("topics", json={"name": "test", "timezone": "invalid"}).status_code
        == 422
    )
    tid = client.post("topics", json={"name": "test"}).json()["id"]
    assert (
        client.patch("topics/" + tid, json={"enabled": False}).json()["enabled"]
        is False
    )
    assert client.delete("topics/" + tid).status_code == 200
    assert len(client.get("sources").json()) == 4
    assert "testtest" not in client.get("settings").text
