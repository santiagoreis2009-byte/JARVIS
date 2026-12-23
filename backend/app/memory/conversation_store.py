import json
import sqlite3
import time
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


# Ficheiro próprio, separado da base das memórias
DB_PATH = Path(__file__).resolve().parent / "jarvis_conversations.db"

TITLE_MAX = 60

# Resultados de ferramentas que indicam que a ferramenta falhou
# (mensagens criadas pelo Agent)
FAILED_MARKERS = (
    "Erro ao executar a ferramenta",
    "não existe ou não devolveu resultado",
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS conversations (
    id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    created_at REAL NOT NULL,
    updated_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    conversation_id TEXT NOT NULL
        REFERENCES conversations(id) ON DELETE CASCADE,
    role TEXT NOT NULL,
    payload TEXT NOT NULL,
    created_at REAL NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_conversation
    ON messages (conversation_id, id);
"""


def make_title(message: str) -> str:

    """Título de uma conversa: a primeira pergunta, numa só linha."""

    title = " ".join(str(message).split())

    if not title:
        return "Nova conversa"

    if len(title) > TITLE_MAX:
        title = title[: TITLE_MAX - 1].rstrip() + "…"

    return title


class ConversationStore:

    """
    Guarda as conversas em SQLite.

    Cada operação abre e fecha a sua própria ligação, por isso não
    há problemas com threads.
    """

    def __init__(self, path: Path = DB_PATH):

        self.path = Path(path)

        with self._session() as conn:
            conn.executescript(SCHEMA)

    @contextmanager
    def _session(self) -> Iterator[sqlite3.Connection]:

        conn = sqlite3.connect(self.path)

        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")

        try:

            # Confirma no fim; desfaz se houver erro
            with conn:
                yield conn

        finally:
            conn.close()

    # =====================================================
    # CRIAR / GUARDAR
    # =====================================================

    def create(self, first_message: str) -> str:

        conversation_id = uuid.uuid4().hex

        now = time.time()

        with self._session() as conn:

            conn.execute(
                "INSERT INTO conversations "
                "(id, title, created_at, updated_at) "
                "VALUES (?, ?, ?, ?)",
                (conversation_id, make_title(first_message), now, now),
            )

        return conversation_id

    def append(self, conversation_id: str, messages: list) -> None:

        """Acrescenta mensagens (numa só transação)."""

        if not messages:
            return

        now = time.time()

        rows = [
            (
                conversation_id,
                str(message.get("role", "")),
                json.dumps(message, ensure_ascii=False, default=str),
                now,
            )
            for message in messages
        ]

        with self._session() as conn:

            conn.executemany(
                "INSERT INTO messages "
                "(conversation_id, role, payload, created_at) "
                "VALUES (?, ?, ?, ?)",
                rows,
            )

            conn.execute(
                "UPDATE conversations SET updated_at = ? WHERE id = ?",
                (now, conversation_id),
            )

    def drop_last_turn(self, conversation_id: str, question: str) -> None:

        """Apaga a última pergunta e a resposta, se for esta pergunta."""

        with self._session() as conn:

            row = conn.execute(
                "SELECT id, payload FROM messages "
                "WHERE conversation_id = ? AND role = 'user' "
                "ORDER BY id DESC LIMIT 1",
                (conversation_id,),
            ).fetchone()

            if row and json.loads(row["payload"]).get("content") == question:

                conn.execute(
                    "DELETE FROM messages "
                    "WHERE conversation_id = ? AND id >= ?",
                    (conversation_id, row["id"]),
                )

    # =====================================================
    # LER
    # =====================================================

    def summaries(self) -> list[dict]:

        """Lista de conversas, da mais recente para a mais antiga."""

        with self._session() as conn:

            rows = conn.execute(
                "SELECT c.id, c.title, c.updated_at, "
                "  (SELECT COUNT(*) FROM messages m "
                "   WHERE m.conversation_id = c.id "
                "   AND m.role = 'user') AS turns "
                "FROM conversations c "
                "ORDER BY c.updated_at DESC"
            ).fetchall()

        return [
            {
                "id": row["id"],
                "title": row["title"],
                "updated_at": int(row["updated_at"] * 1000),
                "turns": row["turns"],
            }
            for row in rows
        ]

    def load(self, conversation_id: str):

        """
        Devolve (título, [(mensagem, momento_em_segundos), ...])
        ou None se a conversa não existir.
        """

        with self._session() as conn:

            head = conn.execute(
                "SELECT title FROM conversations WHERE id = ?",
                (conversation_id,),
            ).fetchone()

            if head is None:
                return None

            rows = conn.execute(
                "SELECT payload, created_at FROM messages "
                "WHERE conversation_id = ? ORDER BY id",
                (conversation_id,),
            ).fetchall()

        messages = []

        for row in rows:

            try:
                payload = json.loads(row["payload"])
            except json.JSONDecodeError:
                continue

            if isinstance(payload, dict):
                messages.append((payload, row["created_at"]))

        return head["title"], messages

    # =====================================================
    # APAGAR
    # =====================================================

    def delete(self, conversation_id: str) -> bool:

        with self._session() as conn:

            cursor = conn.execute(
                "DELETE FROM conversations WHERE id = ?",
                (conversation_id,),
            )

            return cursor.rowcount > 0


# =========================================================
# MENSAGENS PARA O ECRÃ
#
# O que fica guardado são as mensagens "cruas" (utilizador,
# chamadas a ferramentas, resultados, resposta). Aqui
# transformam-se no formato do ecrã: uma mensagem do utilizador
# e uma do JARVIS (com os passos das ferramentas) por pergunta.
# =========================================================

def build_ui_messages(conversation_id: str, rows: list) -> list[dict]:

    ui = []

    current = None
    pending = []

    for index, (message, created_at) in enumerate(rows):

        role = message.get("role")

        message_id = f"{conversation_id}-{index}"

        time_ms = int(created_at * 1000)

        content = str(message.get("content") or "")

        if role == "user":

            current = None
            pending = []

            ui.append(
                {
                    "id": message_id,
                    "sender": "user",
                    "text": content,
                    "time": time_ms,
                }
            )

        elif role == "assistant":

            if current is None:

                current = {
                    "id": message_id,
                    "sender": "jarvis",
                    "text": "",
                    "time": time_ms,
                    "steps": [],
                }

                ui.append(current)

            calls = message.get("tool_calls") or []

            if calls:

                for number, call in enumerate(calls):

                    function = (
                        call.get("function", {})
                        if isinstance(call, dict)
                        else {}
                    )

                    arguments = function.get("arguments")

                    step = {
                        "id": f"{message_id}-{number}",
                        "name": str(function.get("name") or ""),
                        "arguments": (
                            arguments if isinstance(arguments, dict) else {}
                        ),
                        "ok": True,
                    }

                    current["steps"].append(step)
                    pending.append(step)

            else:

                current["text"] = content
                current["time"] = time_ms
                current = None

        elif role == "tool":

            # Os resultados chegam pela ordem das chamadas
            if pending:

                step = pending.pop(0)

                step["ok"] = not any(
                    marker in content for marker in FAILED_MARKERS
                )

    return ui