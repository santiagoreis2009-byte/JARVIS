"""
Texto que o agente acrescenta ao prompt em cada pedido: as regras da
memória híbrida e, se houver, as notas do Obsidian relevantes.
"""

import os

from app.observability.tracing import span

from .router import looks_personal
from .semantic import hybrid_search
from .vault import Vault, normalize_title, plain, significant_words


MAX_HITS = 3
MIN_SCORE = 4.0
MAX_CHARS = 2400

# Palavras de "como pedir", que não dizem o tema: sozinhas faziam entrar
# notas sem relação (só na escolha automática, não na pesquisa pedida)
REQUEST_WORDS = {
    "escreve", "escrever", "cria", "criar", "programa", "codigo", "script",
    "funcao", "mostre", "mostra", "mostrar", "primeiro", "primeiros",
    "primeira", "primeiras", "exemplo", "lista", "ajuda", "diz", "preciso",
}


def topic_words(message) -> str:

    """O pedido sem as palavras genéricas."""

    return " ".join(
        word for word in significant_words(message)
        if word not in REQUEST_WORDS
    )

RULES = (
    "Memória híbrida do JARVIS:\n"
    "- SQLite (ferramenta memory): factos e preferências do utilizador, "
    "dados curtos e instruções permanentes.\n"
    "- Obsidian (ferramenta knowledge): conhecimento extenso em notas "
    "Markdown ligadas entre si: explicações, documentação, conceitos, "
    "projetos e tecnologia.\n"
    "- Perguntas sobre o utilizador: consulta a memory. Perguntas de "
    "conhecimento, projetos ou tecnologia: consulta a knowledge "
    "(action=search) antes de dizer que não sabes.\n"
    "- Se o utilizador pedir para documentar, registar ou guardar "
    "conhecimento, usa knowledge (action=save) com título e conteúdo "
    "completo.\n"
    "- Os títulos das notas são curtos e nomeiam o tema (por exemplo "
    "«Ollama»), nunca perguntas (nunca «O que é o Ollama»). Para "
    "acrescentar a uma nota que já existe usa action=append."
)


def _mentioned_titles(vault, message) -> list[str]:

    """Títulos de notas que o utilizador escreveu no pedido."""

    padded = f" {plain(message)} "

    found = []

    for title in vault.titles():

        name = plain(normalize_title(title))

        if len(name) >= 3 and f" {name} " in padded and title not in found:
            found.append(title)

    return found


def build_knowledge_block(message) -> str:

    """Devolve '' se o Obsidian não estiver configurado ou se algo falhar."""

    return build_knowledge(message)[0]


def build_knowledge(message) -> tuple[str, list]:

    """O mesmo texto e as notas (Hit) que foram mesmo incluídas nele."""

    if os.environ.get("JARVIS_KNOWLEDGE_CONTEXT", "1") == "0":
        return "", []

    used_hits = []

    try:

        vault = Vault.from_settings()

        if vault is None:
            return "", []

        lines = [RULES]

        mentioned = _mentioned_titles(vault, message) if message else []

        if mentioned:

            names = ", ".join(f"«{title}»" for title in mentioned)

            lines.append(
                "\nO utilizador falou nas notas: " + names + ". Se for "
                "acrescentar, ler ou atualizar uma delas, usa EXATAMENTE "
                "esse título em title e não o de outra nota."
            )

        if message and not looks_personal(message):

            with span("memory", "obsidian") as step:

                hits = hybrid_search(
                    vault,
                    message,
                    limit=MAX_HITS,
                    min_score=MIN_SCORE,
                    fallback=False,
                    words_query=topic_words(message),
                )

                step["notes"] = [f"{hit.title} ({hit.via})" for hit in hits]

            if hits:

                lines.append(
                    "\nNotas do Obsidian possivelmente relevantes para "
                    "este pedido (usa-as se ajudarem e refere o título):"
                )

                used = 0

                for hit in hits:

                    block = f"\n### {hit.title}\n{hit.excerpt}"

                    if used + len(block) > MAX_CHARS:
                        break

                    used += len(block)

                    lines.append(block)

                    used_hits.append(hit)

        return "\n".join(lines), used_hits

    except Exception:

        return "", []