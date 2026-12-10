import sqlite3
from pathlib import Path


class PersistentMemory:

    def __init__(self):

        db_path = Path(__file__).resolve().parent / "jarvis_memory.db"

        self.connection = sqlite3.connect(
            db_path,
            check_same_thread=False
        )

        self.connection.row_factory = sqlite3.Row

        self._create_table()
        self._migrate_database()

    # =========================================================
    # CRIAR TABELA
    # =========================================================

    def _create_table(self):

        self.connection.execute(
            """
            CREATE TABLE IF NOT EXISTS memories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                key TEXT NOT NULL,
                value TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'geral',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """
        )

        self.connection.commit()

    # =========================================================
    # MIGRAÇÃO
    # =========================================================

    def _migrate_database(self):

        columns = self.connection.execute(
            "PRAGMA table_info(memories)"
        ).fetchall()

        column_names = [column["name"] for column in columns]

        # -----------------------------------------------------
        # Adicionar category
        # -----------------------------------------------------

        if "category" not in column_names:

            self.connection.execute(
                """
                ALTER TABLE memories
                ADD COLUMN category TEXT
                """
            )

            self.connection.execute(
                """
                UPDATE memories
                SET category = 'geral'
                WHERE category IS NULL
                """
            )

        # -----------------------------------------------------
        # Adicionar updated_at
        # -----------------------------------------------------

        if "updated_at" not in column_names:

            self.connection.execute(
                """
                ALTER TABLE memories
                ADD COLUMN updated_at TIMESTAMP
                """
            )

            self.connection.execute(
                """
                UPDATE memories
                SET updated_at = CURRENT_TIMESTAMP
                WHERE updated_at IS NULL
                """
            )

        self.connection.commit()

    # =========================================================
    # GUARDAR / ATUALIZAR
    # =========================================================

    def save(
        self,
        key: str,
        value: str,
        category: str = "geral"
    ):

        key = key.strip().lower()
        value = value.strip()
        category = category.strip().lower()

        # Procurar memória existente
        existing = self.connection.execute(
            """
            SELECT id
            FROM memories
            WHERE key = ?
            AND category = ?
            ORDER BY id DESC
            LIMIT 1
            """,
            (key, category)
        ).fetchone()

        # -----------------------------------------------------
        # Atualizar
        # -----------------------------------------------------

        if existing:

            self.connection.execute(
                """
                UPDATE memories
                SET value = ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (value, existing["id"])
            )

        # -----------------------------------------------------
        # Criar nova
        # -----------------------------------------------------

        else:

            self.connection.execute(
                """
                INSERT INTO memories
                (
                    key,
                    value,
                    category
                )
                VALUES (?, ?, ?)
                """,
                (
                    key,
                    value,
                    category
                )
            )

        self.connection.commit()

    # =========================================================
    # OBTER UMA MEMÓRIA
    # =========================================================

    def get(
        self,
        key: str,
        category: str | None = None
    ):

        key = key.strip().lower()

        if category:

            category = category.strip().lower()

            cursor = self.connection.execute(
                """
                SELECT value
                FROM memories
                WHERE key = ?
                AND category = ?
                ORDER BY updated_at DESC, id DESC
                LIMIT 1
                """,
                (
                    key,
                    category
                )
            )

        else:

            cursor = self.connection.execute(
                """
                SELECT value
                FROM memories
                WHERE key = ?
                ORDER BY updated_at DESC, id DESC
                LIMIT 1
                """,
                (key,)
            )

        result = cursor.fetchone()

        if result:
            return result["value"]

        return None

    # =========================================================
    # OBTER TODAS AS MEMÓRIAS
    # =========================================================

    def get_all(self):

        cursor = self.connection.execute(
            """
            SELECT
                category,
                key,
                value
            FROM memories
            ORDER BY category ASC, key ASC
            """
        )

        return [
            (
                row["category"],
                row["key"],
                row["value"]
            )
            for row in cursor.fetchall()
        ]

    # =========================================================
    # APAGAR MEMÓRIA
    # =========================================================

    def delete(
        self,
        key: str,
        category: str | None = None
    ):

        key = key.strip().lower()

        if category:

            category = category.strip().lower()

            self.connection.execute(
                """
                DELETE FROM memories
                WHERE key = ?
                AND category = ?
                """,
                (
                    key,
                    category
                )
            )

        else:

            self.connection.execute(
                """
                DELETE FROM memories
                WHERE key = ?
                """,
                (key,)
            )

        self.connection.commit()

    # =========================================================
    # LIMPAR TODA A MEMÓRIA
    # =========================================================

    def clear(self):

        self.connection.execute(
            "DELETE FROM memories"
        )

        self.connection.commit()