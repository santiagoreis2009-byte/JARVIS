import os
import tempfile
import time
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.knowledge import graph as graph_module
from app.knowledge.graph import (
    extract_link_targets,
    parse_tags,
)
from app.main import app


client = TestClient(app)


def fix_vault(path):

    """Aponta o cofre para uma pasta de teste (sem ler o .env real)."""

    return patch.object(graph_module, "get_vault_path", lambda: path)


def write(root, folder, name, text):

    target = Path(root) / folder / f"{name}.md"

    target.parent.mkdir(parents=True, exist_ok=True)

    target.write_text(text, encoding="utf-8")

    return target


# --- o router está registado na app
paths = app.openapi()["paths"]

assert "get" in paths["/api/knowledge/graph"]
assert "get" in paths["/api/knowledge/note"]


# --- ler ligações e etiquetas (funções puras)
text = """---
tags: [a, "b c", #d]
---
Ver [[Docker]], [[Docker|o docker]], [[Pasta/Linux#Kernel]] e ![[foto.png]].
`[[no código]]`

```
[[bloco]]
```
Outra vez [[Docker]] e [[ficheiro.md]].
"""

assert extract_link_targets(text) == [
    "Docker", "Docker", "Linux", "Docker", "ficheiro",
]

assert parse_tags("tags: [a, b]\n") == ["a", "b"]
assert parse_tags("tags: a, b\n") == ["a", "b"]
assert parse_tags("tags: a b\n") == ["a", "b"]
assert parse_tags("tags:\n  - x\n  - 'y'\nupdated: 1\n") == ["x", "y"]
assert parse_tags('tags: ["a b", #c]\n') == ["a b", "c"]
assert parse_tags("title: x\n") == []


# --- sem cofre configurado
with fix_vault(""):

    data = client.get("/api/knowledge/graph").json()

    assert data["status"] == "not_configured"
    assert data["nodes"] == [] and data["edges"] == []
    assert "OBSIDIAN_VAULT_PATH" in data["message"]

    r = client.get("/api/knowledge/note", params={"title": "Docker"})

    assert r.status_code == 503 and "OBSIDIAN_VAULT_PATH" in r.json()["detail"]


# --- pasta do cofre que não existe
with tempfile.TemporaryDirectory() as folder:

    missing = str(Path(folder) / "nao-existe")

    with fix_vault(missing):

        data = client.get("/api/knowledge/graph").json()

        assert data["status"] == "missing"
        assert missing in data["message"]
        assert data["nodes"] == []


# --- cofre vazio
with tempfile.TemporaryDirectory() as folder:

    with fix_vault(folder):

        data = client.get("/api/knowledge/graph").json()

        assert data["status"] == "empty"
        assert "Conhecimento" in data["message"]
        assert data["nodes"] == [] and data["edges"] == []


# --- cofre com notas
with tempfile.TemporaryDirectory() as folder:

    write(folder, "Tecnologia", "Docker", """---
title: "Docker"
tags: [tecnologia, contentores]
updated: 2026-12-20 10:00
---

# Docker

Plataforma de contentores. Ver [[Contentores]] e [[Linux|o Linux]].
Isto não conta: [[Nao Existe]], [[Docker]] e `[[Python]]`.

```
[[Python]]
```
""")

    write(folder, "Conceitos", "Contentores", """---
tags:
  - conceitos
  - isolamento
---
Isolamento de processos. Usado pelo [[Docker]].

## Relacionado
- [[Docker]]
""")

    write(folder, "Tecnologia", "Linux", "Sistema operativo.\n[[Docker]]\n")
    write(folder, "Projetos", "Python", "Linguagem usada no JARVIS.\n")
    write(folder, "Tecnologia/Sub", "Só no Sub", "Nota numa subpasta.\n")
    # Repetida: fica a primeira pela ordem das pastas (como o Vault.locate)
    write(folder, "Conceitos", "Docker", "Repetida.\n")
    write(folder, "Índice", "Índice", "[[Docker]] [[Linux]]\n")
    write(folder, "Outras", "Ignorada", "Fora das pastas do JARVIS.\n")

    with fix_vault(folder):

        data = client.get("/api/knowledge/graph").json()

        assert data["status"] == "ok" and data["message"] is None

        nodes = {node["id"]: node for node in data["nodes"]}

        # Índice, pastas desconhecidas e títulos repetidos ficam de fora
        assert set(nodes) == {
            "Docker", "Contentores", "Linux", "Python", "Só no Sub",
        }
        assert data["stats"] == {"notes": 5, "links": 2, "skipped": 1}

        docker = nodes["Docker"]

        assert docker["title"] == "Docker"
        assert docker["category"] == "tecnologia"
        assert docker["tags"] == ["tecnologia", "contentores"]
        assert docker["updated"] == "2026-12-20 10:00"
        assert docker["links"] == ["Contentores", "Linux"]

        assert nodes["Contentores"]["category"] == "conceitos"
        assert nodes["Contentores"]["tags"] == ["conceitos", "isolamento"]
        assert nodes["Python"]["category"] == "projetos"
        assert nodes["Só no Sub"]["category"] == "tecnologia"
        assert nodes["Python"]["links"] == []

        # "updated" sem cabeçalho vem da data do ficheiro
        assert len(nodes["Linux"]["updated"]) == 16

        # Uma aresta por par, mesmo que se liguem nos dois sentidos,
        # sem ligações para notas que não existem nem para si própria
        pairs = {frozenset((e["source"], e["target"])) for e in data["edges"]}

        assert pairs == {
            frozenset(("Docker", "Contentores")),
            frozenset(("Docker", "Linux")),
        }
        assert len(data["edges"]) == 2

        # --- uma nota
        r = client.get("/api/knowledge/note", params={"title": "Docker"})

        assert r.status_code == 200

        note = r.json()

        assert note["title"] == "Docker"
        assert note["category"] == "tecnologia"
        assert note["tags"] == ["tecnologia", "contentores"]
        assert note["links"] == ["Contentores", "Linux"]
        assert sorted(note["backlinks"]) == ["Contentores", "Linux"]
        assert note["content"].startswith("# Docker")
        assert "tags:" not in note["content"]
        assert note["truncated"] is False

        # Em minúsculas e com o prefixo de pergunta também encontra
        for title in ("docker", "O que é o Docker"):
            r = client.get("/api/knowledge/note", params={"title": title})
            assert r.status_code == 200 and r.json()["title"] == "Docker"

        # Não existe, ou tenta sair do cofre
        for title in ("Nao Existe", "../../etc/passwd", "..\\..\\x"):
            r = client.get("/api/knowledge/note", params={"title": title})
            assert r.status_code == 404, title

        assert client.get("/api/knowledge/note").status_code == 422
        assert client.get(
            "/api/knowledge/note", params={"title": ""}
        ).status_code == 422

        # --- cache: sem alterações é o mesmo grafo
        def vault():
            return graph_module.open_vault()[1]

        first = graph_module.get_graph(vault())

        assert graph_module.get_graph(vault()) is first

        # Ao mudar um ficheiro, o grafo refaz-se
        target = Path(folder) / "Projetos" / "Python.md"

        target.write_text("Agora liga ao [[Linux]].\n", encoding="utf-8")

        stamp = time.time() + 5

        os.utime(target, (stamp, stamp))

        data = client.get("/api/knowledge/graph").json()

        assert data["stats"]["links"] == 3
        assert graph_module.get_graph(vault()) is not first

        # Apagar uma nota tira o nó e as suas ligações
        (Path(folder) / "Projetos" / "Python.md").unlink()

        data = client.get("/api/knowledge/graph").json()

        assert "Python" not in {node["id"] for node in data["nodes"]}
        assert data["stats"]["links"] == 2


# --- notas escritas pelo próprio JARVIS (Vault.save: etiquetas, links e
#     ligações de volta automáticas)
with tempfile.TemporaryDirectory() as folder:

    writer = graph_module.Vault(Path(folder).resolve())

    writer.save("Docker", "Docker corre aplicações em contentores.\n"
                          "- imagem\n- contentor\n- dockerfile",
                category="tecnologia", tags=["infra"])
    writer.save("Contentores", "Conceito de isolamento usado pelo Docker "
                               "para separar processos.\n- a\n- b\n- c",
                category="conceitos", links=["Linux"])

    with fix_vault(folder):

        data = client.get("/api/knowledge/graph").json()

        nodes = {node["id"]: node for node in data["nodes"]}

        assert set(nodes) == {"Docker", "Contentores"}
        assert nodes["Docker"]["category"] == "tecnologia"
        assert nodes["Contentores"]["category"] == "conceitos"
        assert nodes["Docker"]["tags"] == ["tecnologia", "infra"]
        assert nodes["Contentores"]["links"] == ["Docker"]
        assert nodes["Docker"]["links"] == ["Contentores"]
        assert len(data["edges"]) == 1

        note = client.get(
            "/api/knowledge/note", params={"title": "Contentores"}
        ).json()

        assert "[[Docker]]" in note["content"]
        assert note["backlinks"] == ["Docker"]


# --- nota enorme: o texto vem cortado, sem rebentar
with tempfile.TemporaryDirectory() as folder:

    write(folder, "Conhecimento", "Enorme", "palavra " * 40_000)

    with fix_vault(folder):

        note = client.get(
            "/api/knowledge/note", params={"title": "Enorme"}
        ).json()

        assert note["truncated"] is True
        assert len(note["content"]) == graph_module.MAX_NOTE_CHARS


# --- 2000 notas ligadas entre si
with tempfile.TemporaryDirectory() as folder:

    keys = ["Conhecimento", "Projetos", "Tecnologia", "Conceitos"]

    for index in range(2000):

        links = " ".join(
            f"[[Nota {(index * 7 + step * 13) % 2000}]]"
            for step in range(1, 4)
        )

        write(folder, keys[index % 4], f"Nota {index}",
              f"---\ntags: [t{index % 9}]\n---\nTexto {index}. {links}\n")

    with fix_vault(folder):

        started = time.perf_counter()

        data = client.get("/api/knowledge/graph").json()

        cold = time.perf_counter() - started

        started = time.perf_counter()

        again = client.get("/api/knowledge/graph").json()

        warm = time.perf_counter() - started

        assert data["stats"]["notes"] == 2000
        assert data["stats"]["links"] > 3000
        assert again["stats"] == data["stats"]

        print(f"2000 notas: {cold:.2f}s a frio, {warm:.2f}s com cache")

        assert cold < 15 and warm < 3


print("ALL OK (knowledge api)")
