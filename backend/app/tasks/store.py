"""Tarefas guardadas em SQLite (ficheiro próprio, ignorado pelo Git)."""

import json
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent / "jarvis_tasks.db"


class TaskStore:

    def __init__(self, path: Path | str = DB_PATH):
        self.path = str(path)

        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS tasks ("
                "id INTEGER PRIMARY KEY AUTOINCREMENT, "
                "goal TEXT NOT NULL, "
                "status TEXT NOT NULL, "
                "steps TEXT NOT NULL, "
                "report TEXT NOT NULL DEFAULT '', "
                "error TEXT NOT NULL DEFAULT '', "
                "created_at REAL NOT NULL)"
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

    @staticmethod
    def _task(row) -> dict:
        return {**dict(row), "steps": json.loads(row["steps"])}

    def create(self, goal: str, titles: list[str]) -> dict:
        steps = [
            {"title": title, "status": "pending", "result": "", "note": ""}
            for title in titles
        ]

        with self._connect() as db:
            task_id = db.execute(
                "INSERT INTO tasks (goal, status, steps, created_at) "
                "VALUES (?, 'planned', ?, ?)",
                (goal, json.dumps(steps, ensure_ascii=False), time.time()),
            ).lastrowid

        return self.get(task_id)

    def get(self, task_id: int) -> dict | None:
        with self._connect() as db:
            row = db.execute(
                "SELECT * FROM tasks WHERE id = ?", (task_id,)
            ).fetchone()

        return self._task(row) if row else None

    def recent(self, limit: int = 30) -> list[dict]:
        with self._connect() as db:
            rows = db.execute(
                "SELECT * FROM tasks ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()

        return [self._task(row) for row in rows]

    def save(self, task: dict) -> None:
        with self._connect() as db:
            db.execute(
                "UPDATE tasks SET status = ?, steps = ?, report = ?, error = ? "
                "WHERE id = ?",
                (
                    task["status"],
                    json.dumps(task["steps"], ensure_ascii=False),
                    task["report"],
                    task["error"],
                    task["id"],
                ),
            )

    def delete(self, task_id: int) -> None:
        with self._connect() as db:
            db.execute("DELETE FROM tasks WHERE id = ?", (task_id,))

    def recover_interrupted(self) -> None:
        """O backend foi fechado a meio: a tarefa fica em pausa."""

        for task in self.recent(1000):
            if task["status"] not in ("running", "pausing"):
                continue

            task["status"] = "paused"

            for step in task["steps"]:
                if step["status"] == "running":
                    step["status"] = "pending"

            self.save(task)
