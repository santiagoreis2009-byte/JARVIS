"""
Observabilidade: um registo por pedido (modelo, tempos, memórias e
ferramentas). Grava sempre em logs/traces.jsonl e, se o OpenTelemetry
estiver instalado, envia também para o Phoenix (Docker).

Regra de ouro: nada daqui pode partir o chat.

Variáveis de ambiente:
  JARVIS_TRACE=0           desliga tudo
  JARVIS_TRACE_CONTENT=0   não grava textos (pedido, resposta, memórias)
  JARVIS_PHOENIX=0         só o ficheiro local
  PHOENIX_ENDPOINT         por defeito http://127.0.0.1:6006/v1/traces
"""

import json
import logging
import os
import threading
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from pathlib import Path

LOG_FILE = Path(__file__).resolve().parents[2] / "logs" / "traces.jsonl"
MAX_LOG_BYTES = 5 * 1024 * 1024
PREVIEW = 500

# Passos que o agente mostra no ecrã mas que não são ferramentas
# (são medidos à parte, como leitura de memória e de anexos)
_PSEUDO_TOOLS = {"context", "attachment"}

_current: ContextVar = ContextVar("jarvis_trace", default=None)
_lock = threading.Lock()


def _enabled(name: str) -> bool:
    return os.environ.get(name, "1") != "0"


def text(value) -> str | None:
    """Pré-visualização de um texto (None se o conteúdo não for gravado)."""
    if not _enabled("JARVIS_TRACE_CONTENT"):
        return None
    value = str(value)
    return value[:PREVIEW] + ("…" if len(value) > PREVIEW else "")


def _step(kind: str, name: str, data: dict) -> dict:
    return {"kind": kind, "name": name, "start": time.time_ns(), **data}


def _close(record: dict, step: dict) -> None:
    step["ms"] = round((time.time_ns() - step["start"]) / 1e6, 1)
    record["steps"].append(step)


@contextmanager
def span(kind: str, name: str, **data):
    """Mede um passo. Devolve um dicionário onde se juntam detalhes."""
    record = _current.get()
    step = _step(kind, name, data)
    try:
        yield step
    except Exception as error:
        step["error"] = str(error)[:PREVIEW]
        raise
    finally:
        if record is not None:
            _close(record, step)


def note_tokens(count: int) -> None:
    """Junta os tokens do prompt ao pedido em curso."""
    record = _current.get()
    if record is not None:
        record["prompt_tokens"] = record.get("prompt_tokens", 0) + count


def set_route(model: str, reason: str = "") -> None:
    """Para o futuro roteador: regista o modelo escolhido e porquê."""
    record = _current.get()
    if record is not None:
        record["route"] = {"model": model, "reason": reason}


async def trace_request(events, message: str, kind: str = "chat", **data):
    """Deixa passar os eventos do agente sem os alterar e regista o pedido."""
    if not _enabled("JARVIS_TRACE"):
        async for event in events:
            yield event
        return

    record = {
        "id": uuid.uuid4().hex,
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "start": time.time_ns(),
        "kind": kind,
        "status": "interrompido",
        "route": None,
        "input": text(message),
        "steps": [],
        **data,
    }
    _current.set(record)
    running = None

    try:
        async for event in events:
            try:
                name = event.get("name")
                if event["type"] == "tool_start" and name not in _PSEUDO_TOOLS:
                    arguments = event.get("arguments") or {}
                    running = _step("tool", name, {
                        "action": arguments.get("action"),
                        "arguments": text(arguments),
                    })
                elif event["type"] == "tool_end" and running:
                    running["ok"] = event.get("ok")
                    running["result"] = text(event.get("result"))
                    _close(record, running)
                    running = None
                elif event["type"] == "done":
                    record["status"] = "ok"
                    record["output"] = text(event.get("response"))
            except Exception as error:  # noqa: BLE001
                print(f"[observabilidade] evento ignorado: {error}")

            yield event

    except Exception as error:
        record["status"] = "erro"
        record["error"] = str(error)[:PREVIEW]
        raise

    finally:
        if running:
            _close(record, running)
        _current.set(None)
        _finish(record)


def _finish(record: dict) -> None:
    record["ms"] = round((time.time_ns() - record["start"]) / 1e6, 1)

    try:
        with _lock:
            LOG_FILE.parent.mkdir(exist_ok=True)
            if LOG_FILE.exists() and LOG_FILE.stat().st_size > MAX_LOG_BYTES:
                LOG_FILE.replace(LOG_FILE.with_suffix(".jsonl.1"))
            with LOG_FILE.open("a", encoding="utf-8") as file:
                file.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")

        models = sorted({s["model"] for s in record["steps"] if s.get("model")})
        print(
            f"[trace] {record['status']} {record['ms']:.0f} ms | "
            f"modelo: {', '.join(models) or '-'} | "
            + ", ".join(f"{s['name']} {s['ms']:.0f}ms" for s in record["steps"])
        )
    except Exception as error:  # noqa: BLE001
        print(f"[observabilidade] não gravei o registo: {error}")

    try:
        _export(record)
    except Exception as error:  # noqa: BLE001
        print(f"[observabilidade] Phoenix: {error}")


# =========================================================
# PHOENIX (opcional)
# =========================================================

_tracer = None


def _phoenix():
    global _tracer

    if _tracer is None:
        _tracer = False
        if _enabled("JARVIS_PHOENIX"):
            try:
                from opentelemetry.exporter.otlp.proto.http.trace_exporter import (
                    OTLPSpanExporter,
                )
                from opentelemetry.sdk.resources import Resource
                from opentelemetry.sdk.trace import TracerProvider
                from opentelemetry.sdk.trace.export import BatchSpanProcessor
            except ImportError:
                return _tracer

            # Sem o Docker ligado, o envio falha em silêncio
            logging.getLogger("opentelemetry").setLevel(logging.CRITICAL)

            provider = TracerProvider(resource=Resource.create(
                {"openinference.project.name": "jarvis"}
            ))
            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(
                endpoint=os.environ.get(
                    "PHOENIX_ENDPOINT", "http://127.0.0.1:6006/v1/traces"
                ),
                timeout=2,
            )))
            _tracer = provider.get_tracer("jarvis")

    return _tracer


_KINDS = {"llm": "LLM", "tool": "TOOL", "memory": "RETRIEVER", "embed": "EMBEDDING"}


def _attributes(item: dict, kind: str) -> dict:
    attributes = {"openinference.span.kind": kind}
    names = {
        "input": "input.value",
        "arguments": "input.value",
        "output": "output.value",
        "result": "output.value",
        "model": "llm.model_name",
        "prompt_tokens": "llm.token_count.prompt",
    }
    for key, value in item.items():
        if value is None or key in ("steps", "start"):
            continue
        if not isinstance(value, (str, bool, int, float)):
            value = json.dumps(value, ensure_ascii=False, default=str)
        attributes[names.get(key, f"jarvis.{key}")] = value
    return attributes


def _export(record: dict) -> None:
    tracer = _phoenix()

    if not tracer:
        return

    from opentelemetry import trace

    root = tracer.start_span(
        f"pedido ({record['kind']})",
        start_time=record["start"],
        attributes=_attributes(record, "AGENT"),
    )
    parent = trace.set_span_in_context(root)

    for step in record["steps"]:
        child = tracer.start_span(
            step["name"],
            context=parent,
            start_time=step["start"],
            attributes=_attributes(step, _KINDS.get(step["kind"], "CHAIN")),
        )
        child.end(end_time=step["start"] + int(step["ms"] * 1e6))

    root.end(end_time=record["start"] + int(record["ms"] * 1e6))
