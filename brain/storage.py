from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from brain.config import REPO_ROOT, resolve_path

SCHEMA_PATH = REPO_ROOT / "brain" / "db_schema.sql"


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Storage:
    """Thread-safe SQLite store for bridge messages, model calls, and world stats."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = resolve_path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._conn = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._init_schema()

    def _init_schema(self) -> None:
        sql = SCHEMA_PATH.read_text(encoding="utf-8")
        with self._lock:
            self._conn.executescript(sql)
            self._conn.commit()

    def log_message(
        self,
        direction: str,
        msg_id: str,
        msg_type: str,
        tick: int | None,
        reply_to: str | None,
        payload: dict[str, Any],
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO messages (ts_utc, direction, msg_id, msg_type, tick, reply_to, payload_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (utc_now_iso(), direction, msg_id, msg_type, tick, reply_to, json.dumps(payload, ensure_ascii=False)),
            )
            self._conn.commit()

    def log_model_call(
        self,
        *,
        call_group_id: str,
        attempt: int,
        model_key: str,
        prompt_tokens: int,
        completion_tokens: int,
        wall_s: float,
        schema_ok: bool,
        outcome: str,
        trimmed_fields: list[str],
        stripped_chars: int,
        prompt_messages: list[dict[str, str]],
        raw_response: str,
        parsed_json: dict[str, Any] | None,
        error_text: str | None,
    ) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO model_calls ("
                "ts_utc, call_group_id, attempt, model_key, prompt_tokens, completion_tokens, "
                "wall_s, schema_ok, outcome, trimmed_fields, stripped_chars, prompt_json, "
                "raw_response, parsed_json, error_text"
                ") VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    utc_now_iso(),
                    call_group_id,
                    attempt,
                    model_key,
                    prompt_tokens,
                    completion_tokens,
                    round(wall_s, 4),
                    1 if schema_ok else 0,
                    outcome,
                    json.dumps(trimmed_fields),
                    stripped_chars,
                    json.dumps(prompt_messages, ensure_ascii=False),
                    raw_response,
                    json.dumps(parsed_json, ensure_ascii=False) if parsed_json is not None else None,
                    error_text,
                ),
            )
            self._conn.commit()

    def log_world_stats(self, tick: int | None, payload: dict[str, Any]) -> None:
        with self._lock:
            self._conn.execute(
                "INSERT INTO world_stats (ts_utc, tick, tps, entities, loaded_chunks, players, dynasties, jvm_used_mb) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    utc_now_iso(),
                    tick,
                    payload.get("tps"),
                    payload.get("entities"),
                    payload.get("loaded_chunks"),
                    payload.get("players"),
                    payload.get("dynasties"),
                    payload.get("jvm_used_mb"),
                ),
            )
            self._conn.commit()

    def get_messages(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM messages ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["payload"] = json.loads(d.pop("payload_json"))
            out.append(d)
        return out

    def get_model_calls(self, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM model_calls ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["schema_ok"] = bool(d["schema_ok"])
            d["trimmed_fields"] = json.loads(d["trimmed_fields"])
            d["prompt"] = json.loads(d.pop("prompt_json"))
            d["parsed"] = json.loads(d.pop("parsed_json")) if d["parsed_json"] else None
            out.append(d)
        return out

    def close(self) -> None:
        with self._lock:
            self._conn.close()