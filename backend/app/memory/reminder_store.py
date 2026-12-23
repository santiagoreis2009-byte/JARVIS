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

            # "done" = fechado (já não aparece). "status" é o estado das
            # tarefas: pending, running, done ou failed.
            columns = {
                row["name"]
                for row in db.execute("PRAGMA table_info(reminders)")
            }

            if "status" not in columns:
                db.execute(
                    "ALTER TABLE reminders ADD COLUMN "
                    "status TEXT NOT NULL DEFAULT 'pending'"
                )
                db.execute("ALTER TABLE reminders ADD COLUMN result TEXT")
                db.execute(
                    "ALTER TABLE reminders ADD COLUMN "
                    "attempts INTEGER NOT NULL DEFAULT 0"
                )
                db.execute("UPDATE reminders SET status = 'done' WHERE done = 1")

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
                "SELECT id, text, due_at, status, result, attempts "
                "FROM reminders "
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

    def claim(self, reminder_id: int) -> bool:
        """Reserva uma tarefa pendente, para nunca correr duas vezes."""
        with self._connect() as db:
            return db.execute(
                "UPDATE reminders SET status = 'running', "
                "attempts = attempts + 1 "
                "WHERE id = ? AND done = 0 AND status = 'pending' "
                "AND due_at <= ?",
                (reminder_id, time.time()),
            ).rowcount == 1

    def finish(self, reminder_id: int, status: str, result: str) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE reminders SET status = ?, result = ? WHERE id = ?",
                (status, result, reminder_id),
            )

    def retry_later(self, reminder_id: int, result: str, delay: float) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE reminders SET status = 'pending', result = ?, "
                "due_at = ? WHERE id = ?",
                (result, time.time() + delay, reminder_id),
            )

    def retry(self, reminder_id: int) -> bool:
        """Nova tentativa pedida pelo utilizador."""
        with self._connect() as db:
            return db.execute(
                "UPDATE reminders SET status = 'pending', result = NULL, "
                "attempts = 0, due_at = ? "
                "WHERE id = ? AND done = 0 AND status = 'failed'",
                (time.time(), reminder_id),
            ).rowcount == 1

    def recover_interrupted(self) -> None:
        """Ao arrancar: o que ficou a meio não se sabe se foi feito."""
        with self._connect() as db:
            db.execute(
                "UPDATE reminders SET status = 'failed', result = ? "
                "WHERE done = 0 AND status = 'running'",
                (
                    "O JARVIS fechou a meio da execução. "
                    "Parte pode já ter sido feita.",
                ),
            )
