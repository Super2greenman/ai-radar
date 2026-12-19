from datetime import datetime

from app.db import Session
from app.ingestion.adapters import row
from app.ingestion.store import match, save
from app.models import Source, Topic
from app.retrieval.index import rebuild, search
from sqlalchemy import select


def test_scope(client):
    with Session() as s:
        src = s.scalar(select(Source))
        first, other = list(s.scalars(select(Topic)))[:2]
        for i, date in enumerate(
            [
                "2025-01-01T00:00:00Z",
                "2025-01-02T00:00:00Z",
                None,
                "2024-01-01T00:00:00Z",
            ]
        ):
            save(
                s,
                src,
                row(
                    str(i),
                    "https://example.org/" + str(i),
                    "doc" + str(i),
                    "",
                    date,
                    "data",
                ),
            )
        match(s, first)
        assert rebuild(s, first.id) == 4
        assert rebuild(s, first.id) == 0
        args = datetime(2025, 1, 1), datetime(2025, 1, 2), "doc"
        result = search(s, first.id, *args)
        assert (
            len(result) == 1 and result[0]["title"] == "doc0" and result[0]["chunk_id"]
        )
        assert search(s, other.id, *args) == []
