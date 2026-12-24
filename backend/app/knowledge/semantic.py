"""
Pesquisa semântica local sobre as notas, por cima da pesquisa por palavras.

As notas são divididas em excertos e cada excerto é transformado num vetor
(embedding) pelo Ollama. Os vetores ficam num ficheiro SQLite próprio,
ignorado pelo Git. As notas nunca são alteradas. Se o modelo não estiver
disponível, fica só a pesquisa por palavras.

.env / variáveis de ambiente (opcionais):
    JARVIS_SEMANTIC       0 desliga a pesquisa semântica
    JARVIS_EMBED_MODEL    por defeito: embeddinggemma
    JARVIS_SEMANTIC_MIN   semelhança mínima (por defeito: 0.35)
    JARVIS_EMBED_GPU      1 corre os embeddings na placa gráfica

Para ver as pontuações de uma pergunta (na pasta backend):
    python -m app.knowledge.semantic "como reduzir a VRAM?"
"""

import hashlib
import math
import re
import sqlite3
import sys
import threading
import time
from array import array
from contextlib import contextmanager
from pathlib import Path

from app.observability.tracing import span
from app.tools.implementations.web_search_tool import read_setting

from .vault import Hit, Vault, split_frontmatter

DEFAULT_MODEL = "embeddinggemma"
DEFAULT_MIN = 0.35
# Excertos muito atrás do melhor são ruído
MARGIN = 0.15
CHUNK_CHARS = 900
RRF_K = 60
QUERY_TIMEOUT = 15
INDEX_TIMEOUT = 120
RETRY_SECONDS = 60
DB_FOLDER = Path(__file__).resolve().parent


def model_name() -> str:
    return read_setting("JARVIS_EMBED_MODEL") or DEFAULT_MODEL


def minimum() -> float:
    try:
        return float(read_setting("JARVIS_SEMANTIC_MIN") or DEFAULT_MIN)
    except ValueError:
        return DEFAULT_MIN


def enabled() -> bool:
    return read_setting("JARVIS_SEMANTIC") != "0"


def ollama_embed(texts: list[str], timeout: float) -> list[list[float]]:
    from ollama import Client

    # Por defeito no CPU, para não tirar o modelo de conversa da VRAM
    options = {} if read_setting("JARVIS_EMBED_GPU") == "1" else {"num_gpu": 0}
    with span("embed", "embeddings", model=model_name(), texts=len(texts)):
        response = Client(timeout=timeout).embed(
            model=model_name(), input=texts, options=options
        )

    return [list(vector) for vector in response["embeddings"]]


def _prompts(texts: list[tuple[str, str]], query: bool) -> list[str]:
    """O embeddinggemma espera estes prefixos; os outros modelos não."""

    if "embeddinggemma" not in model_name():
        return [text for _, text in texts]

    if query:
        return [f"task: search result | query: {text}" for _, text in texts]

    return [f"title: {title} | text: {text}" for title, text in texts]


def _unit(vector) -> array:
    length = math.sqrt(sum(value * value for value in vector)) or 1.0

    return array("f", (value / length for value in vector))


def chunks(text: str) -> list[str]:
    """Divide por cabeçalhos e, dentro deles, por parágrafos."""

    body = split_frontmatter(text)[1]
    # A lista de ligações não diz nada sobre o conteúdo
    body = re.split(r"^## Relacionado[ \t]*$", body, flags=re.M)[0]
    body = re.sub(r"\[\[(?:[^\]|]+\|)?([^\]]+)\]\]", r"\1", body)

    result = []

    for section in re.split(r"(?m)^(?=#{1,6} )", body):
        current = ""

        for paragraph in re.split(r"\n\s*\n", section):
            paragraph = paragraph.strip()

            while paragraph:
                piece, paragraph = paragraph[:CHUNK_CHARS], paragraph[CHUNK_CHARS:]

                if current and len(current) + len(piece) > CHUNK_CHARS:
                    result.append(current)
                    current = ""

                current = f"{current}\n\n{piece}".strip()

        if current:
            result.append(current)

    # Um cabeçalho sozinho não serve de resposta
    return [c for c in result if not re.fullmatch(r"#{1,6} [^\n]*", c)]


class SemanticIndex:

    def __init__(self, vault: Vault, embed=ollama_embed, folder=DB_FOLDER):
        self.vault = vault
        self.embed = embed
        key = hashlib.sha1(str(vault.root).encode()).hexdigest()[:10]
        self.path = str(Path(folder) / f"jarvis_embeddings_{key}.db")

        with self._connect() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS files "
                "(path TEXT PRIMARY KEY, stamp TEXT NOT NULL)"
            )
            db.execute(
                "CREATE TABLE IF NOT EXISTS chunks "
                "(path TEXT NOT NULL, text TEXT NOT NULL, vector BLOB NOT NULL)"
            )

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=10)

        try:
            with db:
                yield db
        finally:
            db.close()

    def refresh(self) -> int:
        """Indexa só o que é novo ou mudou. Devolve quantas notas tratou."""

        notes = {}

        for path in self.vault.iter_notes():
            stat = path.stat()
            stamp = f"{model_name()}:{stat.st_mtime_ns}:{stat.st_size}"
            notes[self.vault.rel(path)] = (path, stamp)

        with self._connect() as db:
            known = dict(db.execute("SELECT path, stamp FROM files"))

            for gone in set(known) - set(notes):
                db.execute("DELETE FROM files WHERE path = ?", (gone,))
                db.execute("DELETE FROM chunks WHERE path = ?", (gone,))

        changed = 0

        for name, (path, stamp) in notes.items():
            if known.get(name) == stamp:
                continue

            parts = chunks(path.read_text(encoding="utf-8", errors="replace"))
            vectors = []

            for start in range(0, len(parts), 16):
                batch = [(path.stem, p) for p in parts[start:start + 16]]
                vectors += self.embed(_prompts(batch, False), INDEX_TIMEOUT)

            # Uma transação por nota: parar a meio não estraga o índice
            with self._connect() as db:
                db.execute("DELETE FROM chunks WHERE path = ?", (name,))
                db.executemany(
                    "INSERT INTO chunks VALUES (?, ?, ?)",
                    [
                        (name, part, _unit(vector).tobytes())
                        for part, vector in zip(parts, vectors)
                    ],
                )
                db.execute(
                    "INSERT OR REPLACE INTO files VALUES (?, ?)", (name, stamp)
                )

            changed += 1

        return changed

    def scores(self, query: str) -> list[tuple[float, str, str]]:
        """(semelhança, nota, melhor excerto), da mais à menos parecida."""

        with self._connect() as db:
            rows = db.execute(
                "SELECT chunks.path, chunks.text, chunks.vector FROM chunks "
                "JOIN files ON files.path = chunks.path "
                "WHERE files.stamp LIKE ?",
                (f"{model_name()}:%",),
            ).fetchall()

        if not rows:
            return []

        wanted = _unit(self.embed(_prompts([("", query)], True), QUERY_TIMEOUT)[0])
        best: dict[str, tuple[float, str, str]] = {}

        for path, text, blob in rows:
            vector = array("f")
            vector.frombytes(blob)

            if len(vector) != len(wanted):
                continue

            score = sum(a * b for a, b in zip(wanted, vector))

            if path not in best or score > best[path][0]:
                best[path] = (score, path, text)

        return sorted(best.values(), reverse=True)


# =========================================================
# ÍNDICE EM SEGUNDO PLANO (nunca atrasa a conversa)
# =========================================================

_lock = threading.Lock()
_state = {"indexing": False, "error": "", "failed_at": 0.0}


def refresh_in_background(index: SemanticIndex) -> None:
    with _lock:
        if _state["indexing"]:
            return

        if time.time() - _state["failed_at"] < RETRY_SECONDS:
            return

        _state["indexing"] = True

    def work():
        try:
            index.refresh()
            _state.update(error="", failed_at=0.0)
        except Exception as error:  # noqa: BLE001
            _state.update(error=str(error), failed_at=time.time())
            print(f"[semântica] índice não atualizado: {error}")
        finally:
            _state["indexing"] = False

    threading.Thread(target=work, daemon=True).start()


def warm_up() -> None:
    """Prepara o índice no arranque, para a primeira pergunta já o usar."""

    try:
        vault = Vault.from_settings()

        if vault is not None and enabled():
            refresh_in_background(SemanticIndex(vault))
    except Exception as error:  # noqa: BLE001
        print(f"[semântica] índice não preparado: {error}")


def status() -> dict:
    return {
        "enabled": enabled(),
        "model": model_name(),
        "indexing": _state["indexing"],
        "error": _state["error"],
    }


def _semantic_hits(vault: Vault, query: str, size: int) -> list[Hit]:
    if not enabled() or time.time() - _state["failed_at"] < RETRY_SECONDS:
        return []

    try:
        index = SemanticIndex(vault)
        refresh_in_background(index)
        found = index.scores(query)
    except Exception as error:  # noqa: BLE001
        _state.update(error=str(error), failed_at=time.time())
        print(f"[semântica] só pesquisa por palavras: {error}")
        return []

    if not found:
        return []

    limit = max(minimum(), found[0][0] - MARGIN)

    return [
        Hit(vault.root / path, Path(path).stem, score, text[:size], "significado")
        for score, path, text in found
        if score >= limit and (vault.root / path).is_file()
    ]


def fuse(words: list[Hit], meaning: list[Hit], limit: int) -> list[Hit]:
    """Junta as duas listas pela posição (Reciprocal Rank Fusion)."""

    found: dict[Path, Hit] = {}
    points: dict[Path, float] = {}

    for hits in (words, meaning):
        for rank, hit in enumerate(hits, 1):
            points[hit.path] = points.get(hit.path, 0) + 1 / (RRF_K + rank)

            if hit.path in found:
                # O excerto do significado costuma ser o mais certeiro
                found[hit.path] = Hit(
                    hit.path, hit.title, hit.score, hit.excerpt,
                    "palavras e significado",
                )
            else:
                found[hit.path] = hit

    order = sorted(points, key=points.get, reverse=True)

    return [found[path] for path in order[:limit]]


def hybrid_search(vault: Vault, query: str, limit=5, min_score=1.0,
                  fallback=True, size=500, words_query=None) -> list[Hit]:
    # words_query: outro texto só para a pesquisa por palavras
    words = vault.search(
        query if words_query is None else words_query, limit=10, min_score=min_score,
        fallback=fallback, excerpt_size=size,
    )

    return fuse(words, _semantic_hits(vault, query, size), limit)


if __name__ == "__main__":
    vault = Vault.require()
    index = SemanticIndex(vault)
    print(f"Notas indexadas agora: {index.refresh()} (modelo {model_name()})")

    for score, path, _ in index.scores(" ".join(sys.argv[1:]))[:8]:
        print(f"{score:.3f}  {path}")
