import os
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as folder:

    os.environ["OBSIDIAN_VAULT_PATH"] = folder

    from app.tools.implementations.knowledge_tool import KnowledgeTool
    from app.knowledge.context import build_knowledge_block
    from app.knowledge.router import route

    tool = KnowledgeTool()
    root = Path(folder)

    def run(**a):
        return tool.execute(a)

    # facto pessoal curto -> recusado (vai para o SQLite)
    r = run(action="save", title="GPU", content="A minha GPU é uma RTX 4070")
    assert "memory" in r and not (root / "Tecnologia").exists()

    # conhecimento -> Obsidian, pasta automática
    docker = (
        "Docker é uma plataforma que empacota aplicações em contentores.\n"
        "- Imagem: modelo só de leitura\n- Contentor: instância em execução\n"
        "- Dockerfile: receita para construir a imagem"
    )
    run(action="save", title="Docker", content=docker)
    assert (root / "Tecnologia" / "Docker.md").is_file()

    # auto-link + link explícito
    run(action="save", title="Contentores",
        content="Um conceito de isolamento. Explica como funciona o isolamento "
                "de processos, usado pelo Docker para correr aplicações separadas.",
        links=["Linux"], tags="isolamento, infra")
    cont = (root / "Conceitos" / "Contentores.md").read_text(encoding="utf-8")
    assert "[[Docker]]" in cont and "[[Linux]]" in cont

    # backlink e índice
    dk = (root / "Tecnologia" / "Docker.md").read_text(encoding="utf-8")
    assert "[[Contentores]]" in dk
    idx = (root / "Índice" / "Índice.md").read_text(encoding="utf-8")
    assert "[[Docker]]" in idx and "[[Contentores]]" in idx

    # append mantém "Relacionado" no fim
    run(action="append", title="docker", content="Compose orquestra vários contentores.")
    dk = (root / "Tecnologia" / "Docker.md").read_text(encoding="utf-8")
    assert dk.index("## Atualização") < dk.index("## Relacionado")

    # pesquisa e injeção no prompt
    assert "Contentores" in run(action="search", query="como funciona o isolamento")
    assert "Docker" in build_knowledge_block("Explica-me o que é o Docker")
    assert "### " not in build_knowledge_block("Qual é a minha GPU?")

    assert route("Gosto de café", "Café").store == "sqlite"
    assert route("x" * 500, "Algo").store == "obsidian"

    print("ALL OK")