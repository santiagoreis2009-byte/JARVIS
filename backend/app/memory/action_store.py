"""Histórico das ações do JARVIS (ficheiro SQLite próprio, ignorado pelo Git)."""

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "jarvis_actions.db"

MAX_ACTIONS = 500
MAX_ARGUMENT_CHARS = 300
MAX_RESULT_CHARS = 4000


class ActionStore:

    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(path)

        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS actions ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "name TEXT NOT NULL, "
                "arguments TEXT NOT NULL, "
                "model TEXT, "
                "status TEXT NOT NULL DEFAULT 'running', "
                "result TEXT, "
                "started_at REAL NOT NULL, "
                "finished_at REAL)"
            )

    # Uma ligação por operação
    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row

        try:
            with db:
                yield db
        finally:
            db.close()

    def start(self, name: str, arguments: dict, model: str | None) -> int:
        short = {
            key: value[:MAX_ARGUMENT_CHARS] if isinstance(value, str) else value
            for key, value in (arguments or {}).items()
        }

        with self._connect() as db:
            action_id = db.execute(
                "INSERT INTO actions (name, arguments, model, started_at) "
                "VALUES (?, ?, ?, ?)",
                (
                    name,
                    json.dumps(short, ensure_ascii=False, default=str),
                    model,
                    time.time(),
                ),
            ).lastrowid

            db.execute(
                "DELETE FROM actions WHERE id <= ?",
                (action_id - MAX_ACTIONS,),
            )

        return action_id

    def finish(self, action_id: int, status: str, result: str = "") -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE actions SET status = ?, result = ?, finished_at = ? "
                "WHERE id = ?",
                (status, str(result)[:MAX_RESULT_CHARS], time.time(), action_id),
            )

    def recent(self, limit: int = 100) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM actions ORDER BY id DESC LIMIT ?",
                (max(1, min(limit, MAX_ACTIONS)),),
            ).fetchall()

        return [
            {**dict(row), "arguments": json.loads(row["arguments"])}
            for row in rows
        ]

    def clear(self) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM actions")
