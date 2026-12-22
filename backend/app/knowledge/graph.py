"""
Grafo do cofre: cada nota é um nó e cada ligação [[ ]] é uma aresta.

Reutiliza a classe Vault (lista de notas, normalização de títulos,
cabeçalho) e a cache de leitura do vault.py: um ficheiro só é relido
quando muda. Aqui só se acrescenta o que ainda não existia: extrair as
ligações e as etiquetas e juntar tudo num grafo.
"""

import re
import threading
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

# _load e _read_text são "privados" do vault.py, mas são a cache de
# leitura que o resto do módulo já partilha (a pesquisa usa a mesma)
from .vault import (
    CATEGORIES,
    Vault,
    _load,
    _read_text,
    get_vault_path,
    normalize_title,
    plain,
    split_frontmatter,
)


MAX_TAGS = 12
MAX_NOTE_CHARS = 100_000

# Código não conta: o Obsidian também ignora ligações dentro dele
CODE = re.compile(r"```.*?```|`[^`\n]*`", re.S)

# [[Nota]], [[Nota|texto]], [[Nota#Título]], [[Pasta/Nota]].
# Os embeds ![[imagem.png]] ficam de fora.
WIKILINK = re.compile(
    r"(?<!!)\[\[([^\[\]|#\n]+)(?:#[^\[\]|\n]*)?(?:\|[^\[\]\n]*)?\]\]"
)

FOLDER_TO_CATEGORY = {folder: key for key, folder in CATEGORIES.items()}
CATEGORY_ORDER = {key: index for index, key in enumerate(CATEGORIES)}


# =========================================================
# LER ETIQUETAS, DATA E LIGAÇÕES
# =========================================================

def _clean_tag(value: str) -> str:

    return value.strip().strip("'\"").lstrip("#").strip()[:40]


def parse_tags(front: str) -> list[str]:

    """
    Etiquetas do cabeçalho. Aceita as três formas do Obsidian:
      tags: [a, b]      tags: a, b      tags:\n  - a\n  - b
    """

    lines = front.splitlines()

    tags: list[str] = []

    def add(value: str):

        tag = _clean_tag(value)

        if tag and tag not in tags:
            tags.append(tag)

    for index, line in enumerate(lines):

        match = re.match(r"^\s*tags?\s*:\s*(.*?)\s*$", line, re.I)

        if not match:
            continue

        rest = match.group(1)

        if rest:

            bracketed = rest.startswith("[") and rest.endswith("]")

            if bracketed:
                rest = rest[1:-1]

            # Com [ ] ou vírgulas separa por vírgulas; senão, por espaços
            if bracketed or "," in rest:
                pieces = rest.split(",")
            else:
                pieces = rest.split()

            for piece in pieces:
                add(piece)

        else:

            # Lista por baixo: "  - etiqueta"
            for follow in lines[index + 1:]:

                item = re.match(r"^\s*-\s+(.*?)\s*$", follow)

                if not item:
                    break

                add(item.group(1))

        break

    return tags[:MAX_TAGS]


def parse_updated(front: str, path: Path) -> str:

    match = re.search(r"^\s*updated\s*:\s*(.+?)\s*$", front, re.I | re.M)

    if match:

        value = match.group(1).strip().strip("'\"")

        if value:
            return value

    try:
        stamp = path.stat().st_mtime
    except OSError:
        return ""

    return datetime.fromtimestamp(stamp).strftime("%Y-%m-%d %H:%M")


def extract_link_targets(text: str) -> list[str]:

    """Nomes das notas ligadas, pela ordem em que aparecem."""

    found: list[str] = []

    for match in WIKILINK.finditer(CODE.sub(" ", text)):

        name = match.group(1).strip()

        if "/" in name:
            name = name.rsplit("/", 1)[-1].strip()

        if name.lower().endswith(".md"):
            name = name[:-3].strip()

        if name:
            found.append(name)

    return found


# =========================================================
# GRAFO
# =========================================================

@dataclass
class NoteInfo:
    title: str
    category: str
    tags: list
    updated: str
    path: Path
    links: list = field(default_factory=list)


@dataclass
class Graph:
    infos: dict          # título -> NoteInfo
    edges: list          # [{"source": ..., "target": ...}]
    backlinks: dict      # título -> [títulos que ligam para ele]
    skipped: int         # notas ignoradas por repetirem o título
    by_plain: dict = field(default_factory=dict)
    by_short: dict = field(default_factory=dict)

    def lookup(self, title) -> NoteInfo | None:

        """Procura como o Vault.locate: exato primeiro, depois sem 'O que é'."""

        key = plain(title)

        if not key:
            return None

        found = self.by_plain.get(key) or self.by_short.get(
            plain(normalize_title(title))
        )

        return self.infos.get(found) if found else None

    def payload(self) -> dict:

        nodes = [
            {
                "id": info.title,
                "title": info.title,
                "category": info.category,
                "tags": info.tags,
                "links": info.links,
                "updated": info.updated,
            }
            for info in self.infos.values()
        ]

        return {
            "nodes": nodes,
            "edges": self.edges,
            "stats": {
                "notes": len(nodes),
                "links": len(self.edges),
                "skipped": self.skipped,
            },
        }


def _category_of(vault: Vault, path: Path) -> str:

    folder = path.relative_to(vault.root).parts[0]

    return FOLDER_TO_CATEGORY.get(folder, "conhecimento")


def _signature(paths: list) -> tuple:

    """O que identifica o estado do cofre: cada ficheiro, data e tamanho."""

    parts = []

    for path in paths:

        try:
            stat = path.stat()
        except OSError:
            continue

        parts.append((str(path), stat.st_mtime_ns, stat.st_size))

    return tuple(parts)


def _build(vault: Vault, paths: list) -> Graph:

    infos: dict = {}
    raw_links: dict = {}
    by_plain: dict = {}
    by_short: dict = {}
    skipped = 0

    for path in paths:

        title = path.stem
        key = plain(title)

        # Dois ficheiros com o mesmo título: fica o primeiro
        if not key or key in by_plain:
            skipped += 1
            continue

        try:
            data = _load(path)
        except OSError:
            data = None

        text = data["text"] if data else ""

        front, _ = split_frontmatter(text)

        infos[title] = NoteInfo(
            title=title,
            category=_category_of(vault, path),
            tags=parse_tags(front),
            updated=parse_updated(front, path),
            path=path,
        )

        raw_links[title] = extract_link_targets(text)

        by_plain[key] = title
        by_short.setdefault(plain(normalize_title(title)), title)

    graph = Graph(
        infos=infos,
        edges=[],
        backlinks={title: [] for title in infos},
        skipped=skipped,
        by_plain=by_plain,
        by_short=by_short,
    )

    seen: set = set()

    for title, targets in raw_links.items():

        for target in targets:

            found = graph.lookup(target)

            # Só contam as ligações para notas que existem
            if found is None or found.title == title:
                continue

            if found.title not in infos[title].links:
                infos[title].links.append(found.title)
                graph.backlinks[found.title].append(title)

            # Uma linha por par, mesmo que as duas notas se liguem
            pair = frozenset((title, found.title))

            if pair not in seen:
                seen.add(pair)
                graph.edges.append(
                    {"source": title, "target": found.title}
                )

    return graph


_cache: dict = {}
_lock = threading.Lock()


def get_graph(vault: Vault) -> Graph:

    """O grafo do cofre; só é refeito quando algum ficheiro muda."""

    paths = sorted(
        vault.iter_notes(),
        key=lambda path: (
            CATEGORY_ORDER.get(_category_of(vault, path), 99),
            str(path).lower(),
        ),
    )

    signature = _signature(paths)

    with _lock:

        cached = _cache.get(str(vault.root))

        if cached and cached[0] == signature:
            return cached[1]

        graph = _build(vault, paths)

        _cache[str(vault.root)] = (signature, graph)

        return graph


# =========================================================
# ESTADO DO COFRE
# =========================================================

def open_vault() -> tuple[str, Vault | None, str]:

    """
    (estado, cofre, mensagem). O estado é 'ok', 'not_configured' ou
    'missing'. Nunca levanta erros: quem chama decide o que mostrar.
    """

    raw = get_vault_path()

    if not raw:

        return (
            "not_configured",
            None,
            "O Obsidian ainda não está configurado. Define "
            "OBSIDIAN_VAULT_PATH no ficheiro .env do backend com a "
            "pasta do cofre.",
        )

    path = Path(raw).expanduser()

    if not path.is_dir():

        return "missing", None, f"A pasta do cofre não existe: {path}"

    return "ok", Vault(path.resolve()), ""


def read_note_text(info: NoteInfo) -> tuple[str, bool]:

    """Texto da nota sem o cabeçalho, e se foi cortado por ser enorme."""

    _, body = split_frontmatter(_read_text(info.path))

    body = body.strip()

    if len(body) > MAX_NOTE_CHARS:
        return body[:MAX_NOTE_CHARS], True

    return body, False
