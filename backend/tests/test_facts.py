import json
from pathlib import Path

import pytest
from app.agent.reports import validate


def read(file):
    return json.loads(Path("fixtures/" + file + ".json").read_text(encoding="utf8"))


@pytest.mark.parametrize("case", read("facts"), ids=[x[0] for x in read("facts")])
def test_fact_contract(case):
    _, idx, claim, quote, key, scope, expected = case
    d = read("retrieval")[idx - 1]
    docs = (
        {}
        if scope == "none"
        else {"E1": {"scope": scope, "text": d["title"], "date": d["date"]}}
    )
    st = {
        "draft": {
            "claims": [dict(kind="事实", text=claim, citations=[key], quote=quote)]
        }
    }
    if expected:
        assert validate(st, docs)
    else:
        with pytest.raises(ValueError):
            validate(st, docs)
