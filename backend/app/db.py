"""Small SQLite history store. Only parameterised queries are used."""
import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone

from .config import db_path

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    target TEXT NOT NULL,
    score INTEGER,
    verdict TEXT NOT NULL,
    data TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_scans_kind_target ON scans (kind, target, id);
"""


@contextmanager
def connect():
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        conn.executescript(SCHEMA)
        with conn:
            yield conn
    finally:
        conn.close()


def save(kind: str, target: str, score: int | None, verdict: str, data: dict) -> int:
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO scans (kind, target, score, verdict, data, created_at) VALUES (?,?,?,?,?,?)",
            (kind, target, score, verdict, json.dumps(data),
             datetime.now(timezone.utc).isoformat(timespec="seconds")),
        )
        return cur.lastrowid


def _row(row: sqlite3.Row, with_data: bool) -> dict:
    out = {k: row[k] for k in ("id", "kind", "target", "score", "verdict", "created_at")}
    if with_data:
        out["data"] = json.loads(row["data"])
    return out


def get(scan_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute("SELECT * FROM scans WHERE id = ?", (scan_id,)).fetchone()
    return _row(row, True) if row else None


def previous(kind: str, target: str, before_id: int) -> dict | None:
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM scans WHERE kind=? AND target=? AND id<? ORDER BY id DESC LIMIT 1",
            (kind, target, before_id),
        ).fetchone()
    return _row(row, True) if row else None


def history(kind: str = "", query: str = "", limit: int = 100) -> list[dict]:
    sql, args = "SELECT * FROM scans WHERE 1=1", []
    if kind:
        sql += " AND kind = ?"
        args.append(kind)
    if query:
        sql += " AND instr(lower(target), lower(?)) > 0"
        args.append(query)
    sql += " ORDER BY id DESC LIMIT ?"
    args.append(limit)
    with connect() as conn:
        return [_row(r, False) for r in conn.execute(sql, args)]


def delete(scan_id: int | None = None) -> int:
    with connect() as conn:
        if scan_id is None:
            return conn.execute("DELETE FROM scans").rowcount
        return conn.execute("DELETE FROM scans WHERE id = ?", (scan_id,)).rowcount


def stats() -> dict:
    with connect() as conn:
        counts = {r["kind"]: r["n"] for r in
                  conn.execute("SELECT kind, COUNT(*) n FROM scans GROUP BY kind")}
        avg = conn.execute("SELECT AVG(score) FROM scans WHERE kind='website'").fetchone()[0]
        grades = {r["verdict"]: r["n"] for r in conn.execute(
            "SELECT verdict, COUNT(*) n FROM scans WHERE kind='website' GROUP BY verdict")}
        trend = [_row(r, False) for r in conn.execute(
            "SELECT * FROM scans WHERE kind='website' ORDER BY id DESC LIMIT 20")]
    return {"counts": counts, "total": sum(counts.values()),
            "average_website_score": round(avg) if avg is not None else None,
            "grades": grades, "recent_websites": list(reversed(trend))}
