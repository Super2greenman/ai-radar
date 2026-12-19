from app.db import OWNER, Session
from app.models import Topic
from app.retrieval.index import rebuild, version

with Session() as s:
    for t in s.query(Topic).filter_by(owner_id=OWNER, deleted=False):
        print(t.name, version(), rebuild(s, t.id), flush=True)
