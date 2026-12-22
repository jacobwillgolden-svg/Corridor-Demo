from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from app.config import DATABASE_PATH
from app.redaction import redact_value


def _redact_value(value):
    return redact_value(value)


class EventLog:
    def __init__(self, path: Path | None = None) -> None:
        self.path = Path(path or DATABASE_PATH)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS calls (
                id TEXT PRIMARY KEY,
                started_at TEXT NOT NULL,
                ended_at TEXT,
                backend TEXT NOT NULL,
                model TEXT NOT NULL
            )
            """
        )
        self._conn.execute(
            """
            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                call_id TEXT NOT NULL,
                at TEXT NOT NULL,
                kind TEXT NOT NULL,
                payload TEXT NOT NULL
            )
            """
        )
        self._conn.commit()

    def start_call(self, call_id: str, backend: str, model: str) -> None:
        self._conn.execute(
            "INSERT INTO calls (id, started_at, ended_at, backend, model) VALUES (?, ?, NULL, ?, ?)",
            (call_id, datetime.now(timezone.utc).isoformat(), backend, model),
        )
        self._conn.commit()

    def end_call(self, call_id: str) -> None:
        self._conn.execute(
            "UPDATE calls SET ended_at = ? WHERE id = ?",
            (datetime.now(timezone.utc).isoformat(), call_id),
        )
        self._conn.commit()

    def add(self, call_id: str, kind: str, payload: dict) -> None:
        if getattr(self, "_closed", False):
            return
        clean = _redact_value(json.loads(json.dumps(payload, default=str)))
        self._conn.execute(
            "INSERT INTO events (call_id, at, kind, payload) VALUES (?, ?, ?, ?)",
            (call_id, datetime.now(timezone.utc).isoformat(), kind, json.dumps(clean)),
        )
        self._conn.commit()

    def events(self, call_id: str) -> list[dict]:
        conn = self._conn if not getattr(self, "_closed", False) else sqlite3.connect(self.path)
        try:
            rows = conn.execute(
                "SELECT kind, payload, at FROM events WHERE call_id = ? ORDER BY id",
                (call_id,),
            ).fetchall()
        finally:
            if conn is not self._conn:
                conn.close()
        return [{"kind": kind, "payload": json.loads(payload), "at": at} for kind, payload, at in rows]

    def close(self) -> None:
        self._closed = True
        self._conn.close()
