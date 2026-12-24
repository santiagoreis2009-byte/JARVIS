import re
from collections.abc import Mapping

from ...knowledge.router import route
from ...knowledge.semantic import hybrid_search
from ...knowledge.vault import Vault, VaultError
from ..base_tool import BaseTool


MAX_READ_CHARS = 6000


def _as_list(value) -> list[str]:

    """Aceita lista ou texto separado por vírgulas."""

    if value is None:
        return []

    if isinstance(value, str):
        value = re.split(r"[,;]", value)

    try:
        items = [str(item).strip() for item in value]
    except TypeError:
        return []

    return [item for item in items if item]


class KnowledgeTool(BaseTool):

    name = "knowledge"

    description = (
        "Base de conhecimento em notas Markdown (Obsidian): guarda e "
        "consulta explicações, documentação, conceitos e informação de "
        "projetos, com ligações entre notas."
    )

    keywords = [
        "obsidian",
        "base de conhecimento",
        "nas minhas notas",
        "nas notas",
        "documenta",
        "documentação",
    ]

    def __init__(self, memory=None):

        self.memory = memory

    # =====================================================
    # TOOL RELEVANCE
    # =====================================================

    def can_handle(self, message: str) -> bool:

        if not isinstance(message, str):
            return False

        message_lower = message.lower()

        return any(
            keyword in message_lower
            for keyword in self.keywords
        )

    # =====================================================
    # EXECUTE
    # =====================================================

    def execute(self, arguments):

        if not isinstance(arguments, Mapping):

            return (
                "Indica a ação: save, append, read, search ou list."
            )

        action = str(arguments.get("action") or "").strip().lower()

        title = str(arguments.get("title") or "").strip()
        content = str(arguments.get("content") or "").strip()
        query = str(arguments.get("query") or "").strip()
        category = arguments.get("category")
        tags = _as_list(arguments.get("tags"))
        links = _as_list(arguments.get("links"))

        try:

            vault = Vault.require()

            if action == "save":
                return self._save(
                    vault, title, content, category, tags, links
                )

            if action == "append":
                return self._append(vault, title, content, links)

            if action == "read":
                return self._read(vault, title)

            if action == "search":
                return self._search(vault, query or title)

            if action == "list":
                return self._list(vault, category)

            return (
                "Ação desconhecida. Usa: save, append, read, "
                "search ou list."
            )

        except VaultError as error:

            return str(error)

        except Exception as error:

            return f"Não consegui usar a base de conhecimento: {error}"

    # =====================================================
    # GUARDAR
    # =====================================================

    def _save(self, vault, title, content, category, tags, links):

        if not title:
            return "Falta o título da nota."

        if not content:
            return "Falta o conteúdo da nota."

        decision = route(content, title, category)

        if decision.store == "sqlite":

            return (
                f"Não guardei no Obsidian: {decision.reason}. Guarda-o "
                "com a ferramenta memory (action=save, key, value, "
                "category)."
            )

        result = vault.save(
            title,
            content,
            category=decision.category,
            tags=tags,
            links=links,
        )

        verb = "Nota criada" if result.created else "Nota atualizada"

        message = f"{verb} «{result.path.stem}» ({vault.rel(result.path)})."

        if result.related:

            message += " Ligada a: " + ", ".join(
                f"[[{item}]]" for item in result.related
            ) + "."

        return message

    # =====================================================
    # ACRESCENTAR
    # =====================================================

    def _append(self, vault, title, content, links):

        if not title:
            return "Falta o título da nota."

        result = vault.append(title, content, links=links)

        message = (
            f"Texto acrescentado à nota «{result.path.stem}» "
            f"({vault.rel(result.path)})."
        )

        if result.related:

            message += " Ligada a: " + ", ".join(
                f"[[{item}]]" for item in result.related
            ) + "."

        return message

    # =====================================================
    # LER
    # =====================================================

    def _read(self, vault, title):

        if not title:
            return "Falta o título da nota."

        path, text = vault.read(title)

        text = text.strip()

        if len(text) > MAX_READ_CHARS:
            text = text[:MAX_READ_CHARS] + "\n[...nota cortada...]"

        return f"Nota {vault.rel(path)}:\n\n{text}"

    # =====================================================
    # PESQUISAR
    # =====================================================

    def _search(self, vault, query):

        if not query:
            return "A pesquisa está vazia."

        hits = hybrid_search(vault, query, limit=5)

        if not hits:

            return (
                f"Não encontrei notas sobre '{query}' na base de "
                "conhecimento."
            )

        lines = [f"Notas encontradas para '{query}':"]

        for hit in hits:

            lines.append(
                f"\n[{vault.rel(hit.path)}] (por {hit.via})\n{hit.excerpt}"
            )

        lines.append(
            "\nPara ler uma nota inteira usa action=read com o título."
        )

        return "\n".join(lines)

    # =====================================================
    # LISTAR
    # =====================================================

    def _list(self, vault, category):

        notes = vault.recent(category)

        if not notes:
            return "Ainda não há notas na base de conhecimento."

        lines = ["Notas mais recentes:"]

        for path in notes:
            lines.append(f"- {vault.rel(path)}")

        return "\n".join(lines)