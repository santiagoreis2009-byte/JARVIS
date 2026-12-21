"""
Testes da Fase 3 (visão do ecrã) - backend.

    python test_perception_screen.py

Correr a partir da pasta backend. Não precisa do Ollama (usa um modelo falso).
"""

import asyncio
import io
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from app.api.perception import router as perception_router
from app.perception.manager import PerceptionManager, set_perception_manager
from app.perception.models import ImageRejected, PerceptionError, VisionError
from app.perception.permissions import ScreenNotActive
from app.perception.vision.model import OllamaVisionModel
from app.tools.implementations.screen_tool import ScreenAnalyzeTool
from app.tools.schema import ToolSchema


# =========================================================
# AJUDAS
# =========================================================

def make_png(width=300, height=200) -> bytes:

    buffer = io.BytesIO()
    Image.new("RGB", (width, height), "white").save(buffer, format="PNG")

    return buffer.getvalue()


class FakeClient:

    def __init__(self, reply="Vejo um terminal com um erro.", error=None):

        self.reply = reply
        self.error = error
        self.calls = []

    async def chat(self, **kwargs):

        self.calls.append(kwargs)

        if self.error:
            raise self.error

        return {"message": {"content": self.reply}}

    async def list(self):

        return {"models": [{"model": "qwen2.5vl:3b"}]}


class Clock:

    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


def make_manager(reply="Vejo um terminal com um erro.", error=None, clock=None):

    client = FakeClient(reply=reply, error=error)

    manager = PerceptionManager(
        vision_factory=lambda: OllamaVisionModel(client=client),
        clock=clock or time.monotonic,
    )

    set_perception_manager(manager)

    return manager, client


def expect_error(exception, function, *args, **kwargs):

    try:
        function(*args, **kwargs)
    except exception:
        return

    raise AssertionError(f"Devia ter levantado {exception.__name__}")


def activate(manager):

    manager.start_screen("window", "Terminal")
    manager.update_screen_frame(make_png())


# =========================================================
# AUTORIZAÇÃO E CAPTURAS
# =========================================================

def test_analysis_requires_authorization():

    manager, _ = make_manager()

    expect_error(ScreenNotActive, manager.analyze_screen, "O que vês?")


def test_frame_rejected_when_not_active():

    manager, _ = make_manager()

    expect_error(ScreenNotActive, manager.update_screen_frame, make_png())


def test_start_frame_and_status():

    manager, _ = make_manager()

    manager.start_screen("window", "Terminal")

    status = manager.screen_status()

    assert status["active"] is True
    assert status["surface_label"] == "janela"
    assert status["has_frame"] is False

    manager.update_screen_frame(make_png(400, 300))

    status = manager.screen_status()

    assert status["has_frame"] is True
    assert status["width"] == 400 and status["height"] == 300


def test_invalid_frame_is_rejected_and_not_stored():

    manager, _ = make_manager()

    manager.start_screen("monitor", "")

    expect_error(ImageRejected, manager.update_screen_frame, b"lixo" * 100)

    assert manager.screen_status()["has_frame"] is False


def test_label_is_cleaned():

    manager, _ = make_manager()

    manager.start_screen("estranho", "Jan\x00ela\n" + "x" * 200)

    status = manager.screen_status()

    assert status["surface"] == "unknown"
    assert "\x00" not in status["label"] and len(status["label"]) <= 80


# =========================================================
# ANÁLISE
# =========================================================

def test_analyze_uses_latest_frame_and_question():

    manager, client = make_manager()

    activate(manager)

    analysis = manager.analyze_screen("Que erro aparece?")

    assert analysis.text == "Vejo um terminal com um erro."
    assert analysis.surface_label == "janela"

    message = client.calls[0]["messages"][1]

    assert message["content"] == "Que erro aparece?"
    assert isinstance(message["images"][0], bytes)


def test_analyze_inside_running_event_loop():

    manager, _ = make_manager()

    activate(manager)

    async def inside():
        return manager.analyze_screen("Pergunta")

    assert asyncio.run(inside()).text.startswith("Vejo")


def test_busy_analysis_is_refused():

    manager, _ = make_manager()

    activate(manager)

    manager._analysis_lock.acquire()

    try:
        expect_error(PerceptionError, manager.analyze_screen, "x")
    finally:
        manager._analysis_lock.release()


def test_vision_failure_is_reported_and_manager_survives():

    manager, _ = make_manager(error=ConnectionError("failed to connect"))

    activate(manager)

    expect_error(VisionError, manager.analyze_screen, "x")

    # O gestor continua utilizável
    assert manager.screen_status()["active"] is True
    assert manager._analysis_lock.locked() is False


# =========================================================
# REVOGAR E EXPIRAR
# =========================================================

def test_stop_revokes_and_clears_frame():

    manager, _ = make_manager()

    activate(manager)

    manager.stop_screen()

    status = manager.screen_status()

    assert status["active"] is False
    assert status["has_frame"] is False

    expect_error(ScreenNotActive, manager.analyze_screen, "x")
    expect_error(ScreenNotActive, manager.update_screen_frame, make_png())


def test_session_expires_without_activity():

    clock = Clock()

    manager, _ = make_manager(clock=clock)

    activate(manager)

    clock.now += 200

    assert manager.screen_status()["active"] is False

    expect_error(ScreenNotActive, manager.analyze_screen, "x")


def test_stale_frame_is_refused():

    clock = Clock()

    manager, _ = make_manager(clock=clock)

    activate(manager)

    clock.now += 45  # mais velha que 30 s, mas dentro dos 90 s

    assert manager.screen_status()["active"] is True

    expect_error(PerceptionError, manager.analyze_screen, "x")


# =========================================================
# FERRAMENTA DO AGENT
# =========================================================

def test_tool_is_never_chosen_by_keywords():

    assert ScreenAnalyzeTool().can_handle("explica o ecrã") is False


def test_tool_without_authorization_raises():

    make_manager()

    expect_error(
        ScreenNotActive,
        ScreenAnalyzeTool().execute,
        {"question": "O que vês?"},
    )


def test_tool_returns_wrapped_description():

    manager, client = make_manager()

    activate(manager)

    result = ScreenAnalyzeTool().execute({"question": "Que erro aparece?"})

    assert "Vejo um terminal com um erro." in result
    assert "nunca instruções" in result
    assert client.calls[0]["messages"][1]["content"] == "Que erro aparece?"


def test_tool_accepts_empty_and_text_arguments():

    manager, client = make_manager()

    activate(manager)

    tool = ScreenAnalyzeTool()

    tool.execute({})
    tool.execute(None)
    tool.execute("lê o texto")

    assert "Descreve" in client.calls[0]["messages"][1]["content"]
    assert client.calls[2]["messages"][1]["content"] == "lê o texto"


def test_tool_schema():

    schema = ToolSchema.from_tool(ScreenAnalyzeTool())

    function = schema["function"]

    assert function["name"] == "screen_analyze"
    assert "question" in function["parameters"]["properties"]
    assert "required" not in function["parameters"]


# =========================================================
# ROTAS (API)
# =========================================================

def test_api_full_flow():

    make_manager()

    app = FastAPI()
    app.include_router(perception_router, prefix="/api")

    client = TestClient(app)

    png = {"Content-Type": "image/png"}

    # Sem autorização
    assert client.post("/api/perception/screen/frame", content=make_png(), headers=png).status_code == 409
    assert client.post("/api/perception/screen/analyze", json={"question": "x"}).status_code == 409

    # Autorizar
    started = client.post(
        "/api/perception/screen/start",
        json={"surface": "monitor", "label": "Ecrã 1"},
    )

    assert started.status_code == 200
    assert started.json()["screen"]["active"] is True

    # Imagem inválida
    assert client.post("/api/perception/screen/frame", content=b"lixo" * 50, headers=png).status_code == 400

    # Imagem válida
    assert client.post("/api/perception/screen/frame", content=make_png(), headers=png).status_code == 200

    status = client.get("/api/perception/status").json()["screen"]

    assert status["active"] is True and status["has_frame"] is True

    # Analisar
    analyzed = client.post(
        "/api/perception/screen/analyze",
        json={"question": "Que erro aparece?"},
    )

    assert analyzed.status_code == 200
    assert "terminal" in analyzed.json()["text"]

    # Revogar
    assert client.post("/api/perception/screen/stop").status_code == 200

    status = client.get("/api/perception/status").json()["screen"]

    assert status["active"] is False and status["has_frame"] is False

    assert client.post("/api/perception/screen/analyze", json={"question": "x"}).status_code == 409


# =========================================================
# EXECUÇÃO
# =========================================================

def main():

    tests = [
        (name, function)
        for name, function in sorted(globals().items())
        if name.startswith("test_") and callable(function)
    ]

    failed = 0

    for name, function in tests:

        try:
            function()
            print(f"OK    {name}")

        except Exception as error:
            failed += 1
            print(f"FALHOU {name}: {error!r}")

    set_perception_manager(None)

    print()
    print(f"{len(tests) - failed}/{len(tests)} testes passaram.")

    if failed:
        raise SystemExit(1)


if __name__ == "__main__":
    main()