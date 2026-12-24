from app.memory.conversation_memory import ConversationMemory
from app.tools.router import ToolRouter, examples_of
from app.tools.tool_manager import ToolManager

WORDS = ["chover", "horas", "pdf", "luz"]


def fake_embed(texts, timeout):
    vectors = []

    for text in texts:
        found = [float(w in text.lower()) for w in WORDS]
        # Sem palavras conhecidas, pergunta e ferramenta não se parecem
        query = text.startswith("task:")
        other = [0.0, 0.0] if any(found) else [float(not query), float(query)]
        vectors.append(found + other)

    return vectors


def names(schemas):
    return [s["function"]["name"] for s in schemas]


class LightTool:
    name, description, keywords = "lights", "Controla a luz.", []
    examples = ["acende a luz"]


def setup():
    manager = ToolManager(ConversationMemory())
    schema = {"function": {"name": "lights", "description": "Controla a luz."}}

    return [*manager.tools, LightTool()], [*manager.schemas(), schema]


def test_every_tool_has_examples():
    tools, _ = setup()

    assert not [t.name for t in tools if not examples_of(t)]


def test_picks_relevant_and_accepts_new_tools():
    tools, schemas = setup()
    chosen = names(ToolRouter(fake_embed).select("acende a luz", [], tools, schemas))

    assert "lights" in chosen and {"memory", "knowledge"} <= set(chosen)
    assert len(chosen) < len(schemas)


def test_keeps_recently_used_tool():
    tools, schemas = setup()
    history = [
        {"role": "user", "content": "que horas são"},
        {"role": "assistant", "tool_calls": [{"function": {"name": "github"}}]},
        {"role": "user", "content": "vai chover?"},
    ]

    assert "github" in names(
        ToolRouter(fake_embed).select("vai chover?", history, tools, schemas)
    )


def test_sends_everything_when_unsure_or_broken():
    tools, schemas = setup()

    def broken(texts, timeout):
        raise ConnectionError("sem Ollama")

    for embed in (fake_embed, broken):
        assert ToolRouter(embed).select("olá", [], tools, schemas) == schemas
