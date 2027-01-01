"""Unified SQLite session history shared across API Mode, Chrome, and Edge."""
from __future__ import annotations

import contextlib
import sqlite3
import threading
import time
import uuid
from collections.abc import Iterator
from typing import Any

from .paths import ensure_app_dirs, get_history_db_path

_LOCK = threading.Lock()
SCHEMA_VERSION = 1


@contextlib.contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    ensure_app_dirs()
    db_path = get_history_db_path()
    conn = sqlite3.connect(str(db_path), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create the sessions table and index if they do not exist."""
    with _LOCK:
        with _connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL DEFAULT '',
                    created_at INTEGER NOT NULL,
                    updated_at INTEGER NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_sessions_updated ON sessions(updated_at DESC)"
            )
            cur_ver = conn.execute("PRAGMA user_version").fetchone()[0]
            if int(cur_ver or 0) < SCHEMA_VERSION:
                conn.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            conn.commit()


def _row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "title": row["title"],
        "content": row["content"],
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def list_sessions() -> list[dict[str, Any]]:
    init_db()
    with _LOCK:
        with _connect() as conn:
            rows = conn.execute(
                "SELECT id, title, content, created_at, updated_at "
                "FROM sessions ORDER BY updated_at DESC"
            ).fetchall()
            return [_row_to_dict(r) for r in rows]


def get_session(session_id: str) -> dict[str, Any] | None:
    init_db()
    with _LOCK:
        with _connect() as conn:
            row = conn.execute(
                "SELECT id, title, content, created_at, updated_at "
                "FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            return _row_to_dict(row) if row else None


def create_session(
    title: str = "New Dictation",
    content: str = "",
    session_id: str | None = None,
) -> dict[str, Any]:
    init_db()
    now_ms = int(time.time() * 1000)
    sid = session_id.strip() if isinstance(session_id, str) and session_id.strip() else f"sess-{now_ms}-{uuid.uuid4().hex[:6]}"
    clean_title = (title or "New Dictation").strip() or "New Dictation"
    clean_content = content if isinstance(content, str) else ""

    with _LOCK:
        with _connect() as conn:
            conn.execute(
                "INSERT INTO sessions (id, title, content, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (sid, clean_title, clean_content, now_ms, now_ms),
            )
            conn.commit()
    return {
        "id": sid,
        "title": clean_title,
        "content": clean_content,
        "created_at": now_ms,
        "updated_at": now_ms,
    }


def update_session(
    session_id: str,
    title: str | None = None,
    content: str | None = None,
) -> dict[str, Any] | None:
    init_db()
    now_ms = int(time.time() * 1000)
    with _LOCK:
        with _connect() as conn:
            row = conn.execute(
                "SELECT id, title, content, created_at, updated_at "
                "FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
            if not row:
                return None

            new_title = row["title"]
            if title is not None and isinstance(title, str):
                stripped = title.strip()
                if stripped:
                    new_title = stripped

            new_content = row["content"] if content is None else (content if isinstance(content, str) else row["content"])

            conn.execute(
                "UPDATE sessions SET title = ?, content = ?, updated_at = ? WHERE id = ?",
                (new_title, new_content, now_ms, session_id),
            )
            conn.commit()
            return {
                "id": row["id"],
                "title": new_title,
                "content": new_content,
                "created_at": row["created_at"],
                "updated_at": now_ms,
            }


def delete_session(session_id: str) -> bool:
    init_db()
    with _LOCK:
        with _connect() as conn:
            cursor = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
            conn.commit()
            return cursor.rowcount > 0


def clear_all_sessions() -> int:
    """Delete all dictation sessions from history.db."""
    init_db()
    with _LOCK:
        with _connect() as conn:
            cursor = conn.execute("DELETE FROM sessions")
            conn.commit()
            return cursor.rowcount


def import_sessions(sessions_list: list[dict[str, Any]]) -> int:
    """Idempotently import legacy localStorage sessions into SQLite."""
    init_db()
    if not isinstance(sessions_list, list):
        return 0
    now_ms = int(time.time() * 1000)
    inserted = 0
    with _LOCK:
        with _connect() as conn:
            for item in sessions_list:
                if not isinstance(item, dict):
                    continue
                sid = str(item.get("id") or "").strip()
                if not sid:
                    continue
                title = str(item.get("title") or "New Dictation").strip() or "New Dictation"
                content = item.get("content") if isinstance(item.get("content"), str) else ""
                created_at = int(item.get("created_at") or now_ms)
                updated_at = int(item.get("updated_at") or created_at)
                cur = conn.execute(
                    "INSERT OR IGNORE INTO sessions (id, title, content, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (sid, title, content, created_at, updated_at),
                )
                if cur.rowcount > 0:
                    inserted += 1
            conn.commit()
    return inserted


def get_schema_version() -> int:
    init_db()
    with _LOCK:
        with _connect() as conn:
            row = conn.execute("PRAGMA user_version").fetchone()
            return int(row[0] if row else 0)


def export_all_sessions() -> dict[str, Any]:
    """Export all sessions in a versioned JSON backup envelope."""
    return {
        "schema_version": SCHEMA_VERSION,
        "app_version": "3.0.0",
        "exported_at": int(time.time() * 1000),
        "sessions": list_sessions(),
    }


def import_backup_sessions(sessions_list: list[dict[str, Any]]) -> int:
    """Validate and upsert backup sessions without deleting existing unrelated sessions."""
    init_db()
    if not isinstance(sessions_list, list):
        return 0
    now_ms = int(time.time() * 1000)
    upserted = 0
    with _LOCK:
        with _connect() as conn:
            for item in sessions_list:
                if not isinstance(item, dict):
                    continue
                sid = str(item.get("id") or "").strip() or f"sess-{now_ms}-{uuid.uuid4().hex[:6]}"
                title = str(item.get("title") or "New Dictation").strip() or "New Dictation"
                content = item.get("content") if isinstance(item.get("content"), str) else ""
                try:
                    created_at = int(item.get("created_at") or now_ms)
                except (TypeError, ValueError):
                    created_at = now_ms
                try:
                    updated_at = int(item.get("updated_at") or created_at)
                except (TypeError, ValueError):
                    updated_at = created_at
                conn.execute(
                    "INSERT INTO sessions (id, title, content, created_at, updated_at) "
                    "VALUES (?, ?, ?, ?, ?) "
                    "ON CONFLICT(id) DO UPDATE SET title=excluded.title, content=excluded.content, updated_at=excluded.updated_at",
                    (sid, title, content, created_at, updated_at),
                )
                upserted += 1
            conn.commit()
    return upserted
