"""
Ferramenta só de leitura para analisar um projeto. Só existe nas tarefas.

.env (opcional):
    PROJECT_DIR   pasta do projeto a analisar (por defeito: a do JARVIS)

Nunca escreve. Não lê pastas ou ficheiros escondidos (.env, .git), bases
de dados, dependências nem ficheiros com nomes de segredos.
"""

import os
from collections.abc import Mapping
from pathlib import Path

from app.tools.base_tool import BaseTool
from app.tools.implementations.web_search_tool import read_setting

DEFAULT_ROOT = Path(__file__).resolve().parents[3]

SUFFIXES = {
    ".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".css", ".html", ".md",
    ".txt", ".json", ".toml", ".yml", ".yaml", ".bat", ".ps1", ".sh",
}
SKIP_DIRS = {
    "node_modules", "dist", "build", "__pycache__", "venv", "models",
    "documents", "public",
}
SKIP_NAMES = {"package-lock.json", "pnpm-lock.yaml"}
SECRET_WORDS = ("secret", "token", "credential", "password")

MAX_FILE_BYTES = 500_000
PART_CHARS = 3000
MAX_LISTED = 80
MAX_HITS = 20


class ProjectTool(BaseTool):

    name = "project"

    description = (
        "Lê o código do projeto local, sem alterar nada. action=list mostra "
        "as pastas e ficheiros de path; action=search procura o texto de "
        "query; action=read lê o ficheiro de path (part=2, 3... para o resto)."
    )

    parameters = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["list", "search", "read"]},
            "path": {"type": "string", "description": "caminho no projeto"},
            "query": {"type": "string", "description": "texto a procurar"},
            "part": {"type": "integer", "description": "parte do ficheiro"},
        },
        "required": ["action"],
    }

    keywords = []

    def __init__(self, root: Path | str | None = None):
        self.root = Path(
            root or read_setting("PROJECT_DIR") or DEFAULT_ROOT
        ).resolve()

    def can_handle(self, message: str) -> bool:
        return False

    def _allowed(self, path: Path) -> bool:
        # Depois de resolver, para um atalho não sair da pasta
        path = path.resolve()

        if not path.is_relative_to(self.root):
            return False

        parts = path.relative_to(self.root).parts

        if any(p.startswith(".") or p in SKIP_DIRS for p in parts):
            return False

        if path.is_dir():
            return True

        name = path.name.lower()

        return (
            path.suffix.lower() in SUFFIXES
            and name not in SKIP_NAMES
            and not any(word in name for word in SECRET_WORDS)
            and path.stat().st_size <= MAX_FILE_BYTES
        )

    def _files(self):
        for folder, dirs, files in os.walk(self.root):
            dirs[:] = sorted(
                d for d in dirs
                if not d.startswith(".") and d not in SKIP_DIRS
            )

            for name in sorted(files):
                path = Path(folder) / name

                if self._allowed(path):
                    yield path

    def _name(self, path: Path) -> str:
        return path.relative_to(self.root).as_posix()

    def execute(self, arguments):
        if not isinstance(arguments, Mapping):
            raise ValueError("Indica a ação: list, search ou read.")

        action = str(arguments.get("action") or "").strip().lower()
        target = self.root / str(arguments.get("path") or "").strip().lstrip("/\\")

        if action == "search":
            return self._search(str(arguments.get("query") or "").strip())

        if not target.exists() or not self._allowed(target):
            raise ValueError("Esse caminho não existe ou não pode ser lido.")

        if action == "list":
            if not target.is_dir():
                raise ValueError("Esse caminho é um ficheiro: usa action=read.")

            entries = [
                self._name(item) + ("/" if item.is_dir() else "")
                for item in sorted(target.iterdir())
                if self._allowed(item)
            ]

            return "\n".join(entries[:MAX_LISTED]) or "Pasta vazia."

        if action == "read":
            if target.is_dir():
                raise ValueError("Esse caminho é uma pasta: usa action=list.")

            text = target.read_text(encoding="utf-8", errors="replace")
            total = max(1, -(-len(text) // PART_CHARS))

            try:
                part = int(arguments.get("part") or 1)
            except (TypeError, ValueError):
                part = 1

            part = min(max(part, 1), total)
            chunk = text[(part - 1) * PART_CHARS:part * PART_CHARS]

            return f"{self._name(target)} (parte {part} de {total})\n{chunk}"

        raise ValueError("Ação desconhecida. Usa: list, search ou read.")

    def _search(self, query: str) -> str:
        if len(query) < 2:
            raise ValueError("Indica em query o texto a procurar.")

        hits = []

        for path in self._files():
            text = path.read_text(encoding="utf-8", errors="replace")

            for number, line in enumerate(text.splitlines(), 1):
                if query.lower() in line.lower():
                    hits.append(f"{self._name(path)}:{number}: {line.strip()[:120]}")

                    if len(hits) >= MAX_HITS:
                        return "\n".join(hits)

        return "\n".join(hits) or "Nada encontrado."
