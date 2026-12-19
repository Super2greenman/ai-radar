"""Run while the local service is stopped, for a consistent pair of DB snapshots."""

import sqlite3
from datetime import datetime
from pathlib import Path

from app.config import cfg

if not cfg.database_url.startswith("sqlite:///"):
    raise ValueError("PostgreSQL 请使用 pg_dump")
path = Path(cfg.database_url.split("///", 1)[1])
if not path.is_file():
    raise FileNotFoundError(path)
folder = Path("data/backups") / datetime.now().strftime("%Y%m%d-%H%M%S")
folder.mkdir(parents=True)
for src in (path, Path(str(path) + ".graph")):
    if not src.is_file():
        continue
    with sqlite3.connect(src) as db, sqlite3.connect(folder / src.name) as dest:
        db.backup(dest)
        if dest.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("备份校验失败")
print(folder)
