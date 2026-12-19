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

# Palavras que não ajudam a identificar uma regra ("apaga a regra do tratamento")
_NOISE_WORDS = {
    "regra", "regras", "instrucao", "instrucoes",
    "de", "do", "da", "dos", "das", "o", "a", "os", "as",
    "para", "sobre", "essa", "esta", "isso", "aquela",
}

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


def _slug(text) -> str:
    """"Regra do Tratamento" -> "regra_do_tratamento"."""

    return re.sub(r"[^a-z0-9]+", "_", _plain(text)).strip("_")


def find_instruction_key(memories, key):
    """
    Chave de uma instrução já guardada, a partir do que o modelo (ou o
    utilizador) escreveu. Devolve None se não houver uma só correspondência.

        "tratamento"          -> "regra_tratamento"
        "Regra do tratamento" -> "regra_tratamento"
        "regra_tratamento"    -> "regra_tratamento"
    """

    stored_keys = [
        str(stored_key)
        for category, stored_key, _value in memories
        if is_instruction_category(category)
    ]

    if not stored_keys or not str(key or "").strip():
        return None

    exact = instruction_key(key)

    if exact in stored_keys:
        return exact

    wanted = [
        word
        for word in re.findall(r"[a-z0-9]+", _plain(key))
        if word not in _NOISE_WORDS
    ]

    if not wanted:
        return None

    matches = []

    for stored in stored_keys:

        words = [
            word
            for word in re.findall(r"[a-z0-9]+", _plain(stored))
            if word != "regra"
        ]

        if all(word in words for word in wanted):
            matches.append(stored)

    return matches[0] if len(matches) == 1 else None


def resolve_instruction_key(memories, key):
    """
    Como find_instruction_key, mas só quando é seguro: se existir um FACTO
    com o mesmo nome (por exemplo, a chave "nome"), não se mexe, para
    apagar ou consultar o facto e não a regra.
    """

    found = find_instruction_key(memories, key)

    if found is None:
        return None

    wanted = _slug(key)

    for category, stored_key, _value in memories:

        if not is_instruction_category(category) and _slug(stored_key) == wanted:
            return None

    return found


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