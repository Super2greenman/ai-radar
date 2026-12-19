"""Offline retrieval evaluation on a frozen set of public release titles and metadata."""

import json
import re
import time
from pathlib import Path

import numpy as np
from app.retrieval.encoder import encode, version


def words(text):
    return set(re.findall("[a-z0-9]+|[\u4e00-\u9fff]", text.lower()))


def evaluate():
    data = json.loads(Path("fixtures/retrieval.json").read_text(encoding="utf8"))
    if version() == "text-only":
        raise RuntimeError("需要真实向量模型")
    start = time.monotonic()
    docs = np.array(encode([d["title"] for d in data]))
    elapsed = time.monotonic() - start
    for method in ["keyword", "vector"]:
        then = time.monotonic()
        missed = []
        for i, d in enumerate(data):
            if method == "keyword":
                scores = [len(words(d["query"]) & words(x["title"])) for x in data]
            else:
                scores = docs @ encode([d["query"]], True)[0]
            top = [
                n
                for n in np.argsort(-np.asarray(scores), kind="stable")[:5]
                if scores[n] > 0
            ]
            if i not in top:
                missed.append(i + 1)
        print(
            method,
            dict(
                n=len(data),
                recall=round(1 - len(missed) / len(data), 4),
                missed=missed,
                seconds=round(time.monotonic() - then, 3),
                index_seconds=round(elapsed, 3) if method == "vector" else 0,
            ),
        )


if __name__ == "__main__":
    evaluate()
