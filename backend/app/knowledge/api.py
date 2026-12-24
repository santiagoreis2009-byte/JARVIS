"""
Rotas HTTP do cofre Obsidian, para a vista do grafo 3D.

  GET /api/knowledge/graph        as notas (nós) e as ligações (arestas)
  GET /api/knowledge/note?title=  uma nota, com as notas ligadas

Só leem o cofre. Se o cofre não existir ou estiver vazio, respondem com
um estado e uma mensagem claros em vez de dar erro.
"""

from fastapi import APIRouter, HTTPException, Query

from .graph import get_graph, open_vault, read_note_text
from .semantic import status as semantic_status
from .vault import CATEGORIES


router = APIRouter(prefix="/api/knowledge", tags=["knowledge"])


def _empty(status: str, message: str) -> dict:

    return {
        "status": status,
        "message": message,
        "nodes": [],
        "edges": [],
        "stats": {"notes": 0, "links": 0, "skipped": 0},
    }


@router.get("/graph")
def knowledge_graph():

    """O cofre como grafo: { nodes, edges } mais o estado."""

    status, vault, message = open_vault()

    if vault is None:
        return _empty(status, message)

    payload = get_graph(vault).payload()

    if not payload["nodes"]:

        folders = ", ".join(CATEGORIES.values())

        return _empty(
            "empty",
            f"O cofre ainda não tem notas nas pastas {folders}. "
            "Pede ao JARVIS para documentar alguma coisa.",
        )

    return {"status": "ok", "message": None, **payload}


@router.get("/semantic")
def knowledge_semantic():

    """Estado da pesquisa semântica (modelo, a indexar, último erro)."""

    return semantic_status()


@router.get("/note")
def knowledge_note(title: str = Query(..., min_length=1, max_length=200)):

    """Uma nota: texto em Markdown, etiquetas e ligações nos dois sentidos."""

    status, vault, message = open_vault()

    if vault is None:
        raise HTTPException(status_code=503, detail=message)

    graph = get_graph(vault)

    # Procura só entre as notas conhecidas: o título nunca vira um caminho
    info = graph.lookup(title)

    if info is None:

        raise HTTPException(
            status_code=404,
            detail=f"Não encontrei nenhuma nota chamada '{title}'.",
        )

    try:
        content, truncated = read_note_text(info)
    except OSError as error:

        raise HTTPException(
            status_code=500,
            detail=f"Não consegui ler a nota: {error}",
        )

    return {
        "title": info.title,
        "category": info.category,
        "tags": info.tags,
        "content": content,
        "links": info.links,
        "backlinks": graph.backlinks.get(info.title, []),
        "updated": info.updated,
        "truncated": truncated,
    }
