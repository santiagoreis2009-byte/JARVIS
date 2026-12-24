from app.knowledge import semantic
from app.knowledge.semantic import SemanticIndex, chunks, fuse
from app.knowledge.vault import Vault


def fake_embed(texts, timeout):
    # "gráfica" e "VRAM" significam o mesmo para este modelo falso
    return [
        [1.0, 0.1] if ("gráfica" in t or "VRAM" in t) else [0.1, 1.0]
        for t in texts
    ]


def note(root, name, text):
    folder = root / "Tecnologia"
    folder.mkdir(exist_ok=True)
    (folder / f"{name}.md").write_text(text, encoding="utf-8")


def test_finds_by_meaning_and_follows_changes(tmp_path):
    root = tmp_path / "cofre"
    root.mkdir()
    note(root, "Memória gráfica", "Como otimizar a memória gráfica.")
    note(root, "Receitas", "Bolo de cenoura.")
    index = SemanticIndex(Vault(root), fake_embed, tmp_path)

    assert index.refresh() == 2
    assert index.refresh() == 0
    assert index.scores("reduzir a VRAM")[0][1] == "Tecnologia/Memória gráfica.md"

    (root / "Tecnologia" / "Receitas.md").unlink()
    index.refresh()
    assert len(index.scores("VRAM")) == 1


def test_chunks_skip_related_and_split():
    parts = chunks("# T\n\n" + "a " * 900 + "\n\n## Relacionado\n- [[X]]")

    assert len(parts) >= 2
    assert all(len(p) <= semantic.CHUNK_CHARS + 10 for p in parts)
    assert not any("Relacionado" in p for p in parts)


def test_fuse_prefers_notes_found_both_ways(tmp_path):
    def hit(name, via):
        return semantic.Hit(tmp_path / name, name, 1, "", via)

    result = fuse(
        [hit("a", "palavras"), hit("b", "palavras")],
        [hit("b", "significado")],
        5,
    )

    assert [h.title for h in result] == ["b", "a"]
    assert result[0].via == "palavras e significado"
