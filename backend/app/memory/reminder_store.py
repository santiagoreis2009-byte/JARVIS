"""Lembretes guardados em SQLite (ficheiro próprio, ignorado pelo Git)."""

import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "jarvis_reminders.db"


class ReminderStore:

    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(path)

        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS reminders ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "text TEXT NOT NULL, "
                "due_at REAL NOT NULL, "
                "done INTEGER NOT NULL DEFAULT 0)"
            )

    # Uma ligação por operação: é usada em threads diferentes
    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row

        try:
            with db:
                yield db
        finally:
            db.close()

    def add(self, text: str, due_at: float) -> int:
        with self._connect() as db:
            return db.execute(
                "INSERT INTO reminders (text, due_at) VALUES (?, ?)",
                (text, due_at),
            ).lastrowid

    def pending(self) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT id, text, due_at FROM reminders "
                "WHERE done = 0 ORDER BY due_at"
            ).fetchall()

        return [dict(row) for row in rows]

    def due(self, now: float | None = None) -> list[dict]:
        now = time.time() if now is None else now

        return [item for item in self.pending() if item["due_at"] <= now]

    def done(self, reminder_id: int) -> bool:
        with self._connect() as db:
            return db.execute(
                "UPDATE reminders SET done = 1 WHERE id = ? AND done = 0",
                (reminder_id,),
            ).rowcount == 1
