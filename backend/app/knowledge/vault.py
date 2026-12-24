"""
Base de conhecimento em Markdown (cofre Obsidian).

O SQLite continua a guardar a memória pessoal e operacional. Aqui ficam
as notas extensas: explicações, documentação, conceitos e projetos,
ligadas entre si com links internos [[Nota]].
"""

import os
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


# =========================================================
# ESTRUTURA DO COFRE (podes mudar os nomes das pastas)
# =========================================================

CATEGORIES = {
    "conhecimento": "Conhecimento",
    "projetos": "Projetos",
    "tecnologia": "Tecnologia",
    "conceitos": "Conceitos",
}

DEFAULT_CATEGORY = "conhecimento"

INDEX_FOLDER = "Índice"
INDEX_TITLE = "Índice"

RELATED_HEADING = "## Relacionado"

MAX_FILE_BYTES = 500_000

STOPWORDS = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "da", "do",
    "das", "dos", "em", "no", "na", "nos", "nas", "ao", "aos", "e", "ou",
    "que", "qual", "quais", "como", "para", "por", "com", "sem", "sobre",
    "me", "te", "se", "eu", "tu", "ele", "ela", "e", "sao", "foi", "ser",
    "ter", "tem", "tenho", "tens", "isso", "isto", "esse", "essa", "este",
    "esta", "mais", "menos", "muito", "ja", "nao", "sim", "diz", "fala",
    "explica", "mostra", "lembras", "jarvis", "ola", "pode", "podes",
    "quero", "queres", "favor", "uso", "usa", "faz", "fazer",
}


class VaultError(Exception):
    pass


# =========================================================
# TEXTO
# =========================================================

def plain(text) -> str:

    """Minúsculas, sem acentos, só letras e números separados por espaço."""

    text = unicodedata.normalize("NFD", str(text).lower())

    text = "".join(
        char for char in text
        if unicodedata.category(char) != "Mn"
    )

    return " ".join(re.findall(r"[a-z0-9]+", text))


def clean_name(text) -> str:

    """Nome seguro para ficheiro (sem caracteres proibidos)."""

    text = re.sub(r'[\\/:*?"<>|#^\[\]]', " ", str(text or ""))

    return re.sub(r"\s+", " ", text).strip(" .")[:120]

_QUESTION_PREFIX = re.compile(
    r"^(?:o que (?:é|e|são|sao)|que (?:é|e)|como funciona|sobre|"
    r"explicação d[oa]s?|explicacao d[oa]s?|"
    r"documentação d[oa]s?|documentacao d[oa]s?)\s+"
    r"(?:(?:o|a|os|as|um|uma)\s+)?",
    re.I,
)


def normalize_title(text) -> str:

    """
    Título curto que nomeia o tema: "O que é o Ollama?" -> "Ollama".
    """

    name = clean_name(text)

    short = _QUESTION_PREFIX.sub("", name).strip()

    return short or name 

def clean_tag(text) -> str:

    return plain(text).replace(" ", "-")[:40]


def significant_words(text, fallback=False) -> list[str]:

    words = plain(text).split()

    result = []

    for word in words:

        if word in STOPWORDS or len(word) < 3:
            continue

        if word not in result:
            result.append(word)

    if not result and fallback:
        result = [word for word in words if len(word) >= 2]

    return result


def _stem(word: str) -> str:

    return word[:6] if len(word) > 6 else word


def split_frontmatter(text: str) -> tuple[str, str]:

    match = re.match(
        r"^---\r?\n.*?\r?\n---[ \t]*(?:\r?\n|$)",
        text,
        re.S,
    )

    if match:
        return text[:match.end()], text[match.end():]

    return "", text


def _now() -> str:

    return datetime.now().strftime("%Y-%m-%d %H:%M")


def _touch(text: str) -> str:

    """Atualiza o campo 'updated' do cabeçalho, se existir."""

    front, body = split_frontmatter(text)

    if not front or not re.search(r"^updated:.*$", front, re.M):
        return text

    front = re.sub(
        r"^updated:.*$",
        f"updated: {_now()}",
        front,
        flags=re.M,
    )

    return front + body


def _strip_links(text: str) -> str:

    return re.sub(
        r"\[\[([^\]|]+)(?:\|([^\]]+))?\]\]",
        lambda match: match.group(2) or match.group(1),
        text,
    )


def _describe(text: str) -> str:

    _, body = split_frontmatter(text)

    for line in body.splitlines():

        line = line.strip()

        if not line or line.startswith(("#", "---", "```")):
            continue

        line = re.sub(r"^(?:[-*>]|\d+\.)\s+", "", line)

        line = _strip_links(line).strip()

        if line:
            return line[:90]

    return ""


# =========================================================
# CONFIGURAÇÃO: caminho do cofre
# =========================================================

def get_vault_path() -> str:

    """
    Variável de ambiente OBSIDIAN_VAULT_PATH ou, se não existir, a
    linha OBSIDIAN_VAULT_PATH=... de um ficheiro .env (na pasta atual,
    em backend/ ou na pasta do projeto).
    """

    for name in ("OBSIDIAN_VAULT_PATH", "obsidian_vault_path"):

        value = os.environ.get(name)

        if value and value.strip():
            return value.strip().strip('"').strip("'")

    here = Path(__file__).resolve()

    candidates = [
        Path.cwd() / ".env",
        here.parents[2] / ".env",
        here.parents[3] / ".env",
    ]

    for env_file in candidates:

        text = None

        # utf-8-sig remove o BOM; utf-16 é o que o PowerShell cria
        for encoding in ("utf-8-sig", "utf-16"):

            try:
                text = env_file.read_text(encoding=encoding)
                break
            except (OSError, UnicodeError):
                continue

        if text is None:
            continue

        for line in text.splitlines():

            line = line.strip()

            if not line or line.startswith("#") or "=" not in line:
                continue

            key, _, value = line.partition("=")

            if key.strip().lower() == "obsidian_vault_path":
                return value.strip().strip('"').strip("'")

    return ""


# =========================================================
# CACHE DE LEITURA (só relê ficheiros que mudaram)
# =========================================================

_CACHE: dict = {}


def _read_text(path: Path) -> str:

    return path.read_text(encoding="utf-8", errors="replace")


def _load(path: Path):

    try:
        stat = path.stat()
    except OSError:
        return None

    if stat.st_size > MAX_FILE_BYTES:
        return None

    key = str(path)

    cached = _CACHE.get(key)

    if cached and cached[0] == (stat.st_mtime_ns, stat.st_size):
        return cached[1]

    text = _read_text(path)

    _, body = split_frontmatter(text)

    data = {
        "text": text,
        "title": plain(path.stem),
        "tokens": Counter(plain(body).split()),
    }

    _CACHE[key] = ((stat.st_mtime_ns, stat.st_size), data)

    return data


# =========================================================
# RESULTADOS
# =========================================================

@dataclass
class Hit:
    path: Path
    title: str
    score: float
    excerpt: str
    # Como foi encontrada (ver semantic.py)
    via: str = "palavras"


@dataclass
class SaveResult:
    path: Path
    created: bool
    related: list


# =========================================================
# COFRE
# =========================================================

class Vault:

    def __init__(self, root: Path):

        self.root = root

    # =====================================================
    # LIGAÇÃO AO COFRE
    # =====================================================

    @classmethod
    def from_settings(cls):

        """Devolve o cofre, ou None se não estiver configurado."""

        raw = get_vault_path()

        if not raw:
            return None

        path = Path(raw).expanduser()

        if not path.is_dir():
            return None

        return cls(path.resolve())

    @classmethod
    def require(cls):

        raw = get_vault_path()

        if not raw:

            raise VaultError(
                "O Obsidian ainda não está configurado: define "
                "OBSIDIAN_VAULT_PATH no ficheiro .env com a pasta "
                "do cofre."
            )

        path = Path(raw).expanduser()

        if not path.is_dir():
            raise VaultError(f"A pasta do cofre não existe: {path}")

        return cls(path.resolve())

    # =====================================================
    # PASTAS E FICHEIROS
    # =====================================================

    @staticmethod
    def category_key(category):

        """Chave da categoria ('projetos'...) ou None se não existir."""

        key = plain(category).replace(" ", "")

        return key if key in CATEGORIES else None

    def rel(self, path: Path) -> str:

        return str(path.relative_to(self.root)).replace("\\", "/")

    def iter_notes(self, category=None):

        keys = [category] if category else list(CATEGORIES)

        for key in keys:

            base = self.root / CATEGORIES[key]

            if not base.is_dir():
                continue

            for folder, dirs, files in os.walk(base):

                dirs[:] = [d for d in dirs if not d.startswith(".")]

                for file in files:

                    if file.lower().endswith(".md"):
                        yield Path(folder) / file

    def titles(self) -> list[str]:

        return [path.stem for path in self.iter_notes()]

    def locate(self, title):

        """Nota com esse título (ignora prefixos como 'O que é')."""

        wanted = plain(title)

        if not wanted:
            return None

        wanted_short = plain(normalize_title(title))

        candidate = None

        for path in self.iter_notes():

            if plain(path.stem) == wanted:
                return path

            if (
                candidate is None
                and plain(normalize_title(path.stem)) == wanted_short
            ):
                candidate = path

        return candidate

    def find(self, title):

        """
        Como locate, mas também aceita um nome contido no título da
        nota (se for só uma). Várias possibilidades: pede o título exato.
        """

        path = self.locate(title)

        if path is not None:
            return path

        wanted = plain(normalize_title(title))

        if len(wanted) < 3:
            return None

        padded = f" {wanted} "

        candidates = [
            note for note in self.iter_notes()
            if padded in f" {plain(normalize_title(note.stem))} "
        ]

        if len(candidates) == 1:
            return candidates[0]

        if len(candidates) > 1:

            names = ", ".join(f"«{note.stem}»" for note in candidates[:5])

            raise VaultError(
                f"Há várias notas com esse nome: {names}. "
                "Indica o título exato."
            )

        return None

    def _note_path(self, name: str, key: str) -> Path:

        path = (self.root / CATEGORIES[key] / f"{name}.md").resolve()

        if self.root not in path.parents:
            raise VaultError("Caminho fora do cofre.")

        return path

    # =====================================================
    # LIGAÇÕES INTERNAS [[...]]
    # =====================================================

    def _auto_link(self, content: str, own_title: str):

        """
        Transforma em [[links]] a primeira menção de cada nota que já
        existe. Não mexe em código nem em links que já existam.
        """

        own = plain(own_title)

        titles = sorted(
            {t for t in self.titles() if len(t) >= 4 and plain(t) != own},
            key=len,
            reverse=True,
        )

        if not titles:
            return content, []

        canonical = {plain(title): title for title in titles}

        pattern = re.compile(
            r"(?<!\w)(" + "|".join(re.escape(t) for t in titles) + r")(?!\w)",
            re.I,
        )

        linked: list[str] = []

        def replace(match):

            title = canonical.get(plain(match.group(0)))

            if not title or title in linked:
                return match.group(0)

            linked.append(title)

            if match.group(0) == title:
                return f"[[{title}]]"

            return f"[[{title}|{match.group(0)}]]"

        parts = re.split(
            r"(```.*?```|`[^`\n]*`|\[\[.*?\]\])",
            content,
            flags=re.S,
        )

        for index in range(0, len(parts), 2):
            parts[index] = pattern.sub(replace, parts[index])

        return "".join(parts), linked

    def _resolve_links(self, links, own_title: str) -> list[str]:

        result: list[str] = []

        for item in links or []:

            name = clean_name(item)

            if not name or plain(name) == plain(own_title):
                continue

            found = self.locate(name)

            title = found.stem if found else name

            if title not in result:
                result.append(title)

        return result

    @staticmethod
    def _add_related(text: str, title: str) -> str:

        if re.search(r"\[\[" + re.escape(title) + r"(?:\||\]\])", text):
            return text

        link = f"- [[{title}]]"

        if re.search(r"^## Relacionado[ \t]*$", text, re.M):
            return text.rstrip("\n") + "\n" + link + "\n"

        return text.rstrip("\n") + f"\n\n{RELATED_HEADING}\n{link}\n"

    def _backlink(self, target_title: str, from_title: str):

        """Acrescenta à nota ligada uma ligação de volta."""

        path = self.locate(target_title)

        if path is None:
            return

        text = _read_text(path)

        new = self._add_related(text, from_title)

        if new != text:
            path.write_text(_touch(new), encoding="utf-8")

    # =====================================================
    # GUARDAR
    # =====================================================

    def save(self, title, content, category=None, tags=None, links=None):

        name = normalize_title(title)

        if not name:
            raise VaultError("Falta o título da nota.")

        content = str(content or "").strip()

        if not content:
            raise VaultError("Falta o conteúdo da nota.")

        # Se o conteúdo repete o título como cabeçalho, tira-o
        first = content.splitlines()[0].strip().lower()

        if first in (f"# {name}".lower(), f"# {clean_name(title)}".lower()):
            content = "\n".join(content.splitlines()[1:]).strip()        

        existing = self.locate(name)

        body, auto = self._auto_link(content, name)

        explicit = self._resolve_links(links, name)

        related = list(explicit)

        for title_found in auto:
            if title_found not in related:
                related.append(title_found)

        if existing is not None:

            self._append_to(existing, body, related)

            path, created = existing, False

        else:

            key = self.category_key(category) or DEFAULT_CATEGORY

            path = self._note_path(name, key)

            path.parent.mkdir(parents=True, exist_ok=True)

            path.write_text(
                self._new_note(name, key, body, tags, related),
                encoding="utf-8",
            )

            created = True

        for target in related:
            self._backlink(target, path.stem)

        self.rebuild_index()

        return SaveResult(path=path, created=created, related=related)

    @staticmethod
    def _new_note(name, key, body, tags, related) -> str:

        tag_list = []

        for tag in [key] + list(tags or []):

            tag = clean_tag(tag)

            if tag and tag not in tag_list:
                tag_list.append(tag)

        now = _now()

        lines = [
            "---",
            f'title: "{name}"',
            f"type: {key}",
            f"tags: [{', '.join(tag_list)}]",
            f"created: {now}",
            f"updated: {now}",
            "source: jarvis",
            "---",
            "",
            f"# {name}",
            "",
            body,
            "",
        ]

        if related:

            lines.append(RELATED_HEADING)

            lines.extend(f"- [[{title}]]" for title in related)

            lines.append("")

        return "\n".join(lines)

    # =====================================================
    # ACRESCENTAR A UMA NOTA
    # =====================================================

    def append(self, title, content, links=None):

        path = self.find(title)

        if path is None:

            similar = [hit.title for hit in self.search(title, limit=3)]

            message = f"Não existe nenhuma nota chamada '{title}'."

            if similar:

                names = ", ".join(f"«{name}»" for name in similar)

                message += (
                    f" Notas parecidas: {names}. Se era uma destas, "
                    "repete com o título exato."
                )

            message += (
                " Só crias uma nota nova (action=save) se o utilizador "
                "pediu uma nota nova."
            )

            raise VaultError(message)

        content = str(content or "").strip()

        if not content:
            raise VaultError("Falta o texto a acrescentar.")

        body, auto = self._auto_link(content, path.stem)

        related = self._resolve_links(links, path.stem)

        for title_found in auto:
            if title_found not in related:
                related.append(title_found)

        self._append_to(path, body, related)

        for target in related:
            self._backlink(target, path.stem)

        return SaveResult(path=path, created=False, related=related)

    def _append_to(self, path: Path, body: str, related: list):

        text = _read_text(path)

        section = (
            f"\n## Atualização {datetime.now().strftime('%Y-%m-%d')}"
            f"\n\n{body}\n"
        )

        matches = list(
            re.finditer(r"^## Relacionado[ \t]*$", text, re.M)
        )

        if matches:

            position = matches[-1].start()

            text = (
                text[:position].rstrip("\n")
                + "\n"
                + section
                + "\n"
                + text[position:]
            )

        else:

            text = text.rstrip("\n") + "\n" + section

        for title in related:
            text = self._add_related(text, title)

        path.write_text(_touch(text), encoding="utf-8")

    # =====================================================
    # LER E LISTAR
    # =====================================================

    def read(self, title):

        path = self.find(title)

        if path is None:
            raise VaultError(f"Não encontrei nenhuma nota chamada '{title}'.")

        return path, _read_text(path)

    def recent(self, category=None, limit=20):

        notes = []

        for path in self.iter_notes(self.category_key(category)):

            try:
                notes.append((path.stat().st_mtime, path))
            except OSError:
                continue

        notes.sort(key=lambda item: item[0], reverse=True)

        return [path for _, path in notes[:limit]]

    # =====================================================
    # PESQUISAR
    # =====================================================

    def search(self, query, limit=5, min_score=1.0, fallback=True,
               excerpt_size=500):

        words = significant_words(query, fallback=fallback)

        if not words:
            return []

        hits = []

        for path in self.iter_notes():

            data = _load(path)

            if data is None:
                continue

            title_tokens = data["title"].split()

            score = 0.0
            matched = 0

            for word in words:

                stem = _stem(word)

                in_title = any(t.startswith(stem) for t in title_tokens)

                count = sum(
                    amount
                    for token, amount in data["tokens"].items()
                    if token.startswith(stem)
                )

                if in_title or count:

                    matched += 1

                    score += (5 if in_title else 0) + min(count, 5)

            coverage = matched / len(words)

            if coverage < 0.5:
                continue

            score *= coverage

            if score < min_score:
                continue

            hits.append(
                Hit(
                    path=path,
                    title=path.stem,
                    score=score,
                    excerpt=self._excerpt(
                        data["text"],
                        words,
                        excerpt_size,
                    ),
                )
            )

        hits.sort(key=lambda hit: hit.score, reverse=True)

        return hits[:limit]

    @staticmethod
    def _excerpt(text: str, words: list, size: int) -> str:

        _, body = split_frontmatter(text)

        lines = [line.rstrip() for line in body.splitlines()]

        stems = [_stem(word) for word in words]

        start = 0

        for index, line in enumerate(lines):

            tokens = plain(line).split()

            if any(t.startswith(s) for t in tokens for s in stems):
                start = index
                break

        chunk = "\n".join(
            line for line in lines[start:start + 8] if line.strip()
        )

        return _strip_links(chunk)[:size]

    # =====================================================
    # ÍNDICE (Índice/Índice.md)
    # =====================================================

    def rebuild_index(self):

        lines = [
            "---",
            f'title: "{INDEX_TITLE}"',
            "tags: [indice]",
            f"updated: {_now()}",
            "source: jarvis",
            "---",
            "",
            f"# {INDEX_TITLE}",
            "",
            "> Gerado automaticamente pelo JARVIS. Alterações manuais "
            "são substituídas quando o índice for atualizado.",
            "",
        ]

        for key, folder in CATEGORIES.items():

            notes = sorted(
                self.iter_notes(key),
                key=lambda path: path.stem.lower(),
            )

            if not notes:
                continue

            lines.append(f"## {folder}")

            for path in notes:

                try:
                    description = _describe(_read_text(path))
                except OSError:
                    description = ""

                entry = f"- [[{path.stem}]]"

                if description:
                    entry += f" — {description}"

                lines.append(entry)

            lines.append("")

        target = self.root / INDEX_FOLDER / f"{INDEX_TITLE}.md"

        target.parent.mkdir(parents=True, exist_ok=True)

        target.write_text("\n".join(lines), encoding="utf-8")