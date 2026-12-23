"""Testes da pesquisa na Internet. Não usam a rede nem a chave real."""

import sys
from types import SimpleNamespace

import pytest

from app.tools.implementations import web_search_tool as module
from app.tools.implementations.web_search_tool import (
    WebSearchError,
    WebSearchTool,
)
from app.tools.schema import ToolSchema


def test_schema():
    function = ToolSchema.from_tool(WebSearchTool())["function"]

    assert function["name"] == "web_search"
    assert function["parameters"]["required"] == ["query"]
    assert set(function["parameters"]["properties"]) == {"query", "topic"}


def test_results_are_formatted_and_key_is_not_shown():
    sent = {}

    def fetch(key, payload):
        sent.update(payload)
        return {
            "results": [
                {"title": "Título", "url": "https://exemplo.pt", "content": "x " * 900}
            ]
        }

    text = WebSearchTool("tvly-segredo", fetch).execute({"query": "teste"})

    assert "https://exemplo.pt" in text and "Título" in text
    assert "tvly-segredo" not in text
    assert len(text) < 800
    assert sent["topic"] == "general"


def test_no_results():
    empty = {"results": []}
    tool = WebSearchTool("k", lambda key, payload: empty, lambda q, t: empty)

    assert "não devolveu resultados" in tool.execute({"query": "abc"})


def fail_free(query, topic):
    raise WebSearchError("motor gratuito indisponível")


def free_result(query, topic):
    return {"results": [{"title": "Livre", "url": "https://livre.pt", "content": "c"}]}


def test_missing_query():
    with pytest.raises(WebSearchError):
        WebSearchTool("k").execute({})


def test_without_key_uses_free_search():
    text = WebSearchTool("", free_search=free_result).execute({"query": "a"})

    assert "https://livre.pt" in text


def test_tavily_failure_uses_free_search():
    def no_credits(key, payload):
        raise WebSearchError("sem créditos")

    tool = WebSearchTool("k", no_credits, free_result)

    assert "https://livre.pt" in tool.execute({"query": "a"})


class FakeTimeout(Exception):
    pass


class FakeHTTPError(Exception):
    pass


def fake_httpx(monkeypatch, post):
    # Outro teste substitui o httpx em sys.modules: aqui usa-se um próprio
    monkeypatch.setattr(
        module,
        "httpx",
        SimpleNamespace(
            post=post,
            TimeoutException=FakeTimeout,
            HTTPError=FakeHTTPError,
        ),
    )


@pytest.mark.parametrize("status", [401, 429, 432, 500])
def test_http_errors(monkeypatch, status):
    fake_httpx(monkeypatch, lambda *a, **k: SimpleNamespace(status_code=status))

    with pytest.raises(WebSearchError):
        WebSearchTool("k", free_search=fail_free).execute({"query": "a"})


def test_timeout(monkeypatch):
    def slow(*args, **kwargs):
        raise FakeTimeout("lento")

    fake_httpx(monkeypatch, slow)

    with pytest.raises(WebSearchError, match="gratuito"):
        WebSearchTool("k", free_search=fail_free).execute({"query": "a"})


def test_free_search_tries_another_region(monkeypatch):
    tried = []

    class FakeDDGS:
        def __init__(self, timeout):
            pass

        def text(self, query, region, max_results):
            tried.append(region)

            if region == "pt-pt":
                raise Exception("No results found.")

            return [{"title": "Rust", "href": "https://rust-lang.org", "body": "b"}]

    monkeypatch.setitem(sys.modules, "ddgs", SimpleNamespace(DDGS=FakeDDGS))

    data = module.default_free_search("rust", "general")

    assert tried == ["pt-pt", "us-en"]
    assert data["results"][0]["url"] == "https://rust-lang.org"