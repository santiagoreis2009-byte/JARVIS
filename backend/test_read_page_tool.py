"""Testes da leitura de páginas. Não usam rede, Ollama nem o cofre."""

import pytest

from app.tools.implementations.read_page_tool import (
    CHUNK_CHARS,
    ReadPageError,
    ReadPageTool,
    check_url,
    extract,
    split_text,
)

PAGE = (
    "<title>Rust</title><nav>menu</nav><script>x()</script>"
    "<p>" + "Rust é rápido. " * 40 + "</p>"
    "<pre><code>fn main() {\n    println!(\"olá\");\n}</code></pre>"
)


def test_extract_text_and_code():
    title, text, code = extract(PAGE)

    assert title == "Rust"
    assert "menu" not in text and "x()" not in text
    assert code == ['fn main() {\n    println!("olá");\n}']


def test_split_text():
    chunks = split_text("a" * (CHUNK_CHARS * 2 + 10))

    assert [len(c) for c in chunks] == [CHUNK_CHARS, CHUNK_CHARS, 10]


def test_note_keeps_code_and_source():
    saved = {}

    def save(title, content):
        saved[title] = content
        return "Nota criada."

    tool = ReadPageTool(lambda url: PAGE, lambda chunk: "- resumo", save)
    result = tool.execute({"url": "https://exemplo.pt", "note_title": "Rust"})

    assert result == "Nota criada."
    assert "https://exemplo.pt" in saved["Rust"]
    assert 'println!("olá")' in saved["Rust"]


def test_read_without_note():
    text = ReadPageTool(lambda url: PAGE).execute({"url": "https://exemplo.pt"})

    assert "Rust é rápido." in text


@pytest.mark.parametrize(
    "url",
    ["file:///etc/passwd", "http://127.0.0.1:11434", "http://192.168.1.1", "ftp://x.pt"],
)
def test_private_addresses_are_refused(url):
    with pytest.raises(ReadPageError):
        check_url(url)


def test_empty_page():
    with pytest.raises(ReadPageError):
        ReadPageTool(lambda url: "<p>oi</p>").execute({"url": "https://exemplo.pt"})
