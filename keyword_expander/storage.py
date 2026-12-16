"""Persistent local archive for Keyword Expander research runs."""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


def database_path() -> Path:
    """Keep user research data outside the source repository."""
    if os.name == "nt":
        base = Path(os.getenv("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        folder = base / "KeywordExpander"
    else:
        folder = Path.home() / ".local" / "share" / "keyword-expander"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / "keyword_expander.sqlite3"


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(database_path(), timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA journal_mode = WAL")
    return connection


def init_storage() -> None:
    with _connect() as connection:
        connection.execute(
            """
            CREATE TABLE IF NOT EXISTS research_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                created_at TEXT NOT NULL,
                seeds_json TEXT NOT NULL,
                settings_json TEXT NOT NULL,
                results_json TEXT NOT NULL,
                keyword_count INTEGER NOT NULL DEFAULT 0,
                api_calls INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        connection.execute(
            "CREATE INDEX IF NOT EXISTS idx_research_runs_created "
            "ON research_runs(created_at DESC)"
        )


def save_run(
    seeds: list[str],
    settings: dict[str, Any],
    results: list[dict[str, Any]],
    api_calls: int = 0,
    title: str | None = None,
) -> int:
    init_storage()
    clean_seeds = [str(seed) for seed in seeds]
    run_title = (title or (", ".join(clean_seeds[:2]) if clean_seeds else "Дослідження"))[:120]
    with _connect() as connection:
        cursor = connection.execute(
            """
            INSERT INTO research_runs
                (title, created_at, seeds_json, settings_json, results_json, keyword_count, api_calls)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_title,
                datetime.now(timezone.utc).isoformat(timespec="seconds"),
                json.dumps(clean_seeds, ensure_ascii=False),
                json.dumps(settings, ensure_ascii=False, default=str),
                json.dumps(results, ensure_ascii=False, default=str),
                len(results),
                max(0, int(api_calls)),
            ),
        )
        return int(cursor.lastrowid)


def list_runs(limit: int = 100, search: str = "") -> list[dict[str, Any]]:
    init_storage()
    query = (
        "SELECT id, title, created_at, seeds_json, settings_json, keyword_count, api_calls "
        "FROM research_runs"
    )
    params: list[Any] = []
    if search.strip():
        query += " WHERE title LIKE ? OR seeds_json LIKE ?"
        pattern = f"%{search.strip()}%"
        params.extend([pattern, pattern])
    query += " ORDER BY created_at DESC, id DESC LIMIT ?"
    params.append(max(1, min(int(limit), 500)))
    with _connect() as connection:
        rows = connection.execute(query, params).fetchall()
    output = []
    for row in rows:
        item = dict(row)
        item["seeds"] = json.loads(item.pop("seeds_json"))
        item["settings"] = json.loads(item.pop("settings_json"))
        output.append(item)
    return output


def get_run(run_id: int) -> dict[str, Any] | None:
    init_storage()
    with _connect() as connection:
        row = connection.execute(
            "SELECT * FROM research_runs WHERE id = ?", (int(run_id),)
        ).fetchone()
    if row is None:
        return None
    item = dict(row)
    item["seeds"] = json.loads(item.pop("seeds_json"))
    item["settings"] = json.loads(item.pop("settings_json"))
    item["results"] = json.loads(item.pop("results_json"))
    return item


def delete_runs(run_ids: list[int]) -> int:
    """Delete selected archive entries and return the number of rows removed."""
    clean_ids = sorted({int(run_id) for run_id in run_ids})
    if not clean_ids:
        return 0
    init_storage()
    placeholders = ",".join("?" for _ in clean_ids)
    with _connect() as connection:
        cursor = connection.execute(
            f"DELETE FROM research_runs WHERE id IN ({placeholders})",
            clean_ids,
        )
        return max(0, int(cursor.rowcount))


def delete_run(run_id: int) -> None:
    delete_runs([run_id])


def rename_run(run_id: int, title: str) -> None:
    clean_title = " ".join(str(title).split())[:120]
    if not clean_title:
        raise ValueError("Назва архівного дослідження не може бути порожньою.")
    init_storage()
    with _connect() as connection:
        connection.execute(
            "UPDATE research_runs SET title = ? WHERE id = ?",
            (clean_title, int(run_id)),
        )
