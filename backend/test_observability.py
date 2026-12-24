import asyncio
import json
import os
import tempfile
from pathlib import Path

os.environ["JARVIS_PHOENIX"] = "0"

from app.llm.manager import LLMManager
from app.observability import tracing


class FakeLLM:
    model = "falso:1b"

    async def decide_stream(self, messages, tools):
        yield {"type": "final", "content": "olá", "tool_calls": []}


async def agent():
    async for _ in LLMManager(FakeLLM()).decide_stream([], []):
        pass
    yield {"type": "tool_start", "name": "time", "arguments": {}}
    yield {"type": "tool_end", "name": "time", "ok": True, "result": "10:00"}
    yield {"type": "done", "response": "olá", "trace": []}


async def run():
    return [e async for e in tracing.trace_request(agent(), "que horas são?")]


def test_regista_sem_alterar_os_eventos():
    tracing.LOG_FILE = Path(tempfile.mkdtemp()) / "traces.jsonl"
    events = asyncio.run(run())
    record = json.loads(tracing.LOG_FILE.read_text(encoding="utf-8"))

    assert [e["type"] for e in events] == ["tool_start", "tool_end", "done"]
    assert record["status"] == "ok"
    assert [s["name"] for s in record["steps"]] == ["decidir", "time"]
    assert record["steps"][0]["model"] == "falso:1b"


def test_falha_a_gravar_nao_parte_o_chat():
    tracing.LOG_FILE = Path(__file__) / "impossivel" / "traces.jsonl"
    assert asyncio.run(run())[-1]["type"] == "done"
