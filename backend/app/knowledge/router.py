"""
Decide o que vai para o SQLite (memória pessoal e operacional) e o que
vai para o Obsidian (conhecimento extenso e organizado).
"""

import re
from dataclasses import dataclass

from .vault import CATEGORIES, DEFAULT_CATEGORY, plain


# Limites (em caracteres)
SHORT_FACT = 100
PERSONAL_MAX = 300


# Texto já sem acentos (ver plain)
PERSONAL = re.compile(
    r"\b(?:o meu|a minha|os meus|as minhas|meu|minha|meus|minhas|"
    r"chamo me|me chamo|eu gosto|gosto de|prefiro|moro|vivo em|"
    r"tenho um|tenho uma|eu sou|sou o|sou a|a partir de agora|"
    r"lembra te que|nao te esqueces|nao te esquecas)\b"
)

DOCUMENTATION = re.compile(
    r"\b(?:explica|explicacao|documenta|documentacao|conceito|"
    r"definicao|como funciona|resumo|guia|tutorial|apontamentos|"
    r"arquitetura|passo a passo|o que e|significa|serve para|"
    r"diferenca entre)\b"
)

CATEGORY_HINTS = {
    "conceitos": re.compile(
        r"\b(?:conceito|conceitos|definicao|significa|teoria|"
        r"principio|o que e|termo)\b"
    ),
    "projetos": re.compile(
        r"\b(?:projeto|projetos|jarvis|repositorio|roadmap|"
        r"funcionalidade|backend|frontend|tarefa|versao|release)\b"
    ),
    "tecnologia": re.compile(
        r"\b(?:hardware|software|gpu|cpu|ram|linux|windows|python|"
        r"javascript|typescript|api|modelo|ollama|ia|"
        r"inteligencia artificial|rede|servidor|docker|git|"
        r"programacao|codigo|base de dados|sql)\b"
    ),
}


@dataclass
class Decision:
    store: str      # "sqlite" ou "obsidian"
    reason: str
    category: str   # chave da pasta (só para o Obsidian)


def looks_personal(text) -> bool:

    """O texto fala do próprio utilizador (nome, gostos, hardware dele)?"""

    return bool(PERSONAL.search(plain(text)))


def pick_category(title, content) -> str:

    text = plain(f"{title or ''} {title or ''} {content or ''}")

    best, best_count = DEFAULT_CATEGORY, 0

    for key in ("conceitos", "projetos", "tecnologia"):

        count = len(CATEGORY_HINTS[key].findall(text))

        if count > best_count:
            best, best_count = key, count

    return best


def route(content, title=None, category=None) -> Decision:

    content = str(content or "").strip()

    length = len(content)

    full = plain(f"{title or ''} {content}")

    lines = [line for line in content.splitlines() if line.strip()]

    structured = len(lines) >= 3 or bool(
        re.search(r"(?m)^\s*(?:#|[-*]\s|\d+\.\s)|```|\[\[", content)
    )

    documentation = bool(DOCUMENTATION.search(full))

    explicit = None

    if category:

        key = plain(category).replace(" ", "")

        if key in CATEGORIES:
            explicit = key

    # Facto pessoal curto: vai para o SQLite
    if looks_personal(content) and length < PERSONAL_MAX and not structured:

        return Decision(
            "sqlite",
            "é um facto pessoal curto",
            DEFAULT_CATEGORY,
        )

    # Informação mínima sem categoria nem estrutura: SQLite
    if (
        length < SHORT_FACT
        and not documentation
        and not structured
        and explicit is None
    ):

        return Decision(
            "sqlite",
            "é uma informação muito curta",
            DEFAULT_CATEGORY,
        )

    return Decision(
        "obsidian",
        "é conhecimento que merece uma nota",
        explicit or pick_category(title, content),
    )