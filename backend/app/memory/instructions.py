"""
Instruções permanentes do utilizador.

Algumas frases não são factos sobre o utilizador, são regras sobre o modo
como o JARVIS deve falar ou comportar-se. Por exemplo:

    "A partir de agora chama-me só Sr."

Estas regras guardam-se na memória de sempre (SQLite), na categoria
"instruções", e são juntas ao prompt do modelo em todos os pedidos. Assim
não dependem de o modelo se lembrar de consultar a memória.

Este módulo não toca na base de dados nem no modelo: só trabalha com listas
de (categoria, chave, valor). Por isso é fácil de testar.
"""

import re
import unicodedata

# Categoria onde as instruções ficam guardadas na memória
INSTRUCTIONS_CATEGORY = "instruções"

# Todas as chaves das instruções começam por isto. Evita que uma instrução
# apague um facto com o mesmo nome (por exemplo, a chave "nome").
KEY_PREFIX = "regra_"

# Quantas instruções entram no prompt, e o tamanho máximo de cada uma.
# O contexto do modelo é pequeno: estes limites protegem-no.
MAX_INSTRUCTIONS = 6
MAX_INSTRUCTION_CHARS = 200

# Nomes que o modelo costuma dar a esta categoria (sem acentos)
_CATEGORY_ALIASES = {"instrucoes", "instrucao", "regras", "regra"}

HEADER = (
    "INSTRUÇÕES PERMANENTES DO UTILIZADOR\n"
    "O utilizador definiu as regras abaixo para o modo como falas com ele. "
    "Cumpre-as em todas as respostas, mesmo que a conversa não as mencione."
)

FOOTER = (
    "Estas regras mudam o tratamento, o tom e o formato das respostas e têm "
    "prioridade sobre o estilo por defeito (incluindo tratar por \"tu\"). "
    "Não alteram as regras sobre ferramentas."
)

# Frases que costumam introduzir uma regra permanente
_INSTRUCTION_INTENT = re.compile(
    r"\ba ?partir de agora\b"
    r"|\bde agora em diante\b"
    r"|\bdaqui (para a frente|em diante)\b"
    r"|\b(chama|chamas|trata|tratas|chames|trates)(-| )me (so |apenas |somente )?(de|por|como)\b"
    r"|\bpassa a (me )?(chamar|tratar|responder|falar|usar|dizer)\b"
)


def _plain(text) -> str:
    """Minúsculas e sem acentos, para comparar texto."""

    text = unicodedata.normalize("NFD", str(text).lower())

    return "".join(char for char in text if unicodedata.category(char) != "Mn")


def is_instruction_category(category) -> bool:
    """A categoria é a das instruções (com ou sem acentos, no plural...)?"""

    if category is None:
        return False

    return _plain(category).strip().replace("_", " ") in _CATEGORY_ALIASES


def instruction_key(key) -> str:
    """
    Chave de uma instrução, sempre com o prefixo.
    "tratamento" -> "regra_tratamento"; "Estilo da resposta" -> "regra_estilo_da_resposta"
    """

    slug = re.sub(r"[^a-z0-9]+", "_", _plain(key)).strip("_") or "geral"

    if slug.startswith(KEY_PREFIX):
        return slug

    return KEY_PREFIX + slug


def looks_like_instruction(message) -> bool:
    """A mensagem parece uma regra permanente ("a partir de agora...")?"""

    return bool(_INSTRUCTION_INTENT.search(_plain(message)))


def select_instructions(
    memories,
    max_items: int = MAX_INSTRUCTIONS,
    max_chars: int = MAX_INSTRUCTION_CHARS,
) -> list[str]:
    """Textos das instruções guardadas, já limpos e com o tamanho limitado."""

    items = []

    for category, _key, value in memories:
        if not is_instruction_category(category):
            continue

        text = " ".join(str(value).split())

        if not text:
            continue

        if len(text) > max_chars:
            text = text[: max_chars - 1].rstrip() + "…"

        items.append(text)

    return items[:max_items]


def build_instruction_block(memories) -> str:
    """Texto a juntar ao prompt do modelo. Vazio se não houver instruções."""

    items = select_instructions(memories)

    if not items:
        return ""

    lines = "\n".join(f"- {text}" for text in items)

    return f"{HEADER}\n{lines}\n{FOOTER}"