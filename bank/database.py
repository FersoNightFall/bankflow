"""При каждом запросе SQLite даёт согласованный снимок данных."""

import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path


@contextmanager
def transaction(path, *, write=False):
    with closing(sqlite3.connect(path, timeout=5)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        # Писатель получает блокировку до проверки номера версии.
        with db:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db


def initialize(path, demo=True):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path)) as db:
        db.execute("PRAGMA journal_mode = WAL")
        db.executescript(
            Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        )
    with transaction(path, write=True) as db:
        if not db.execute("PRAGMA user_version").fetchone()[0]:
            if demo:
                from .seed import seed

                seed(db)
            db.execute("PRAGMA user_version = 1")
