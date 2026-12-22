"""Testes do GitHub. Não usam rede nem token verdadeiro."""

import asyncio

import pytest

from app.agent.agent import Agent
from app.tools.implementations.github_tool import GitHubError, GitHubTool
from app.tools.schema import ToolSchema


def make_tool(write="1", calls=None):
    calls = [] if calls is None else calls
    values = {
        "GITHUB_TOKEN": "segredo",
        "GITHUB_REPO": "eu/projeto",
        "GITHUB_ALLOW_WRITE": write,
    }

    class Client:
        def __init__(self, url, token, read_only):
            self.read_only = read_only

        def call(self, requested):
            calls.extend((name, params, self.read_only) for name, params in requested)
            return [{"content": [{"type": "text", "text": '{"number": 7}'}]}]

    return GitHubTool(lambda name: values.get(name, ""), Client), calls


def test_read_uses_read_only():
    tool, calls = make_tool()
    tool.execute({"action": "commits"})

    assert calls == [("list_commits", {"owner": "eu", "repo": "projeto", "perPage": 8}, True)]


def test_write_waits_for_confirmation():
    tool, calls = make_tool()
    text = tool.execute({"action": "create_issue", "title": "Bug"})

    assert "confirmo" in text and calls == []


def test_write_disabled():
    tool, _ = make_tool(write="")

    with pytest.raises(GitHubError):
        tool.execute({"action": "create_issue", "title": "Bug"})


class Tools:
    def __init__(self, tool):
        self.tools = [tool]

    def schemas(self):
        return [ToolSchema.from_tool(self.tools[0])]

    def execute(self, name, arguments):
        return self.tools[0].execute(arguments)


class Memory:
    def __init__(self):
        self.messages = []

    def history(self):
        return self.messages


class LLM:
    def __init__(self, script):
        self.script = script

    async def decide_stream(self, messages, tools):
        yield {"type": "final", **self.script.pop(0)}

    async def generate(self, messages):
        return "resposta"


def ask(agent, message):
    agent.memory.messages.append({"role": "user", "content": message})
    return asyncio.run(agent.run(message))


def agent_with_pending():
    tool, calls = make_tool()
    call = {"function": {"name": "github", "arguments": {"action": "create_issue", "title": "Bug"}}}
    llm = LLM([{"content": "", "tool_calls": [call]}, {"content": "ok", "tool_calls": []}])
    agent = Agent(Tools(tool), llm, Memory())

    assert "confirmo" in ask(agent, "cria uma issue Bug")
    assert calls == []

    return agent, calls


def test_confirm_executes_once():
    agent, calls = agent_with_pending()

    assert "Feito" in ask(agent, "Confirmo.")
    assert [(c[0], c[2]) for c in calls] == [("issue_write", False)]


def test_other_message_cancels():
    agent, calls = agent_with_pending()

    ask(agent, "não")

    assert calls == [] and agent.tool_manager.tools[0].pending is None
