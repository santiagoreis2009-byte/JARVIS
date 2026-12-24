import asyncio

from app.agent.agent import Agent
from app.agent.reflection import Reflection

GOOD = "```python\na = 1\nb = 2\nprint(a + b)\n```"
BAD = "```python\na = 1\nb = 2\nprint(a +)\n```"


class CodeTool:
    name, keywords, pending = "run_code", [], None

    def __init__(self):
        self.runs = 0

    def execute(self, arguments):
        self.runs += 1
        ok = "a +)" not in arguments["code"]

        return "SUCESSO (código 0)\n3" if ok else "FALHOU (código 1)\nSyntaxError"

    def take_pending(self):
        return None


class Flaky:
    name, keywords, pending = "flaky", [], None

    def execute(self, arguments):
        raise ValueError("parâmetro inválido")


class Manager:
    def __init__(self, *tools):
        self.tools = list(tools)

    def execute(self, name, arguments):
        return next(t for t in self.tools if t.name == name).execute(arguments)

    def schemas(self):
        return [
            {"function": {"name": t.name, "parameters": {"properties": {"n": {}}}}}
            for t in self.tools
        ]


class Memory:
    def history(self):
        return [{"role": "user", "content": "escreve um programa que some"}]

    def get_all(self):
        return []

    def __getattr__(self, name):
        return lambda *a, **k: []


class LLM:
    """Responde pela ordem dada; repete a última."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.seen = []

    async def decide_stream(self, messages, tools):
        self.seen.append(messages[-1]["content"])
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        calls = []

        if isinstance(answer, dict):
            calls = [{"function": {"name": "flaky", "arguments": answer}}]
            answer = ""

        yield {"type": "final", "content": answer, "tool_calls": calls}

    async def generate(self, messages):
        return "fim"


def run(llm, *tools):
    async def go():
        agent = Agent(Manager(*tools), llm, Memory())
        events = [e async for e in agent.run_stream("escreve um programa que some")]

        return events, events[-1]["response"]

    return asyncio.run(go())


def test_fixes_code_before_delivering():
    tool, llm = CodeTool(), LLM(BAD, GOOD)
    _, answer = run(llm, tool)

    assert tool.runs == 2
    assert "correu sem erros" in answer and "a +)" not in answer
    assert "SyntaxError" in llm.seen[1]


def test_admits_when_code_still_fails():
    tool = CodeTool()
    _, answer = run(LLM(BAD), tool)

    assert tool.runs == 3 and "ainda falha" in answer


def test_feeds_tool_errors_back_with_a_limit():
    llm = LLM({"n": 1}, {"n": 2}, {"n": 3}, {"n": 4}, "desisto")
    events, _ = run(llm, Flaky())

    assert "tentativa 1 de 2" in llm.seen[1]
    assert "Não a chames mais" in llm.seen[3]
    assert "já não é executada" in [
        e["result"] for e in events if e["type"] == "tool_end"
    ][-1]


def test_untestable_code_is_not_run():
    assert Reflection.untestable("python", "import tkinter\n")
    assert Reflection.untestable("javascript", "document.title = 1")
