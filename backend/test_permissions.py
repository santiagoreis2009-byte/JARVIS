import asyncio
import io
import os
import subprocess
import sys
import tarfile

from app.agent.agent import Agent
from app.tools.implementations import sandbox_tool
from app.tools.implementations.sandbox_tool import SandboxTool
from app.tools.permission import is_approval


class Docker:
    """Docker falso: desligado até "started" passar a True."""

    started = False
    installs = 0

    def __call__(self, command, data, timeout):
        if not self.started:
            return 1, "failed to connect to the docker api", False
        if "pip" in command:
            self.installs += 1
        return 0, "jogo ok", False


def test_yes_and_no():
    for text in ("sim", "ok podes abrir e tentar novemente ent", "confirmo"):
        assert is_approval(text), text
    for text in ("nao", "ok mas espera", "sim?", "que horas sao"):
        assert not is_approval(text), text


def test_asks_then_fixes_and_retries(monkeypatch):
    monkeypatch.setattr(sandbox_tool, "docker_desktop", lambda: "docker.exe")
    docker = Docker()
    tool = SandboxTool(runner=docker, allow_install=False)
    tool._start_docker = lambda: setattr(docker, "started", True)
    arguments = {"action": "run", "code": "print(1)", "packages": ["pygame"]}

    # 1.º problema: instalar pacotes
    assert "pygame" in tool.execute(arguments)
    # 2.º: Docker fechado (a autorização anterior mantém-se)
    assert "Docker Desktop" in tool.run_confirmed(tool.take_pending())
    assert not docker.started
    assert tool.run_confirmed(tool.take_pending()).startswith("SUCESSO")
    assert docker.installs == 1 and tool.pending is None
    # A autorização era só para aquele pedido
    assert "pygame" in tool.execute(arguments)


def test_agent_continues_after_yes(monkeypatch):
    monkeypatch.setattr(sandbox_tool, "docker_desktop", lambda: "docker.exe")
    docker = Docker()
    tool = SandboxTool(runner=docker)
    tool._start_docker = lambda: setattr(docker, "started", True)

    class Manager:
        tools = [tool]

        def schemas(self):
            return []

        def execute(self, name, arguments):
            return tool.execute(arguments)

    class LLM:
        async def decide_stream(self, messages, tools):
            assert messages[-1]["content"].startswith("SUCESSO")
            yield {"type": "final", "content": "O jogo passou o teste."}

    agent = Agent.__new__(Agent)
    agent.tool_manager, agent.llm = Manager(), LLM()
    agent._recent_history = lambda: [{"role": "user", "content": "sim"}]
    agent._instruction_block = lambda: ""
    agent._attachment_block = lambda *a: ""
    agent._needs_correction = lambda *a: None
    tool.execute({"action": "run", "code": "print(1)"})

    async def run():
        return [event async for event in agent.run_stream("sim, podes")]

    events = asyncio.run(run())

    assert docker.started
    assert events[-1]["response"] == "O jogo passou o teste."
    assert any(e["type"] == "tool_end" and e["ok"] for e in events)


def test_finds_per_user_install(monkeypatch, tmp_path):
    program = tmp_path / "Programs/DockerDesktop/Docker Desktop.exe"
    program.parent.mkdir(parents=True)
    program.write_text("")

    for name in ("ProgramFiles", "ProgramW6432", "ProgramData", "APPDATA"):
        monkeypatch.delenv(name, raising=False)

    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(sandbox_tool.shutil, "which", lambda _: None)
    # Só o nome do sistema é simulado: os caminhos continuam os daqui
    fake_os = type("Os", (), {"name": "nt", "environ": sandbox_tool.os.environ})
    monkeypatch.setattr(sandbox_tool, "os", fake_os)

    assert sandbox_tool.docker_desktop() == program


def test_offers_missing_module_and_options(monkeypatch):
    class Missing(Docker):
        started = True

        def __call__(self, command, data, timeout):
            if "pip" in command:
                self.installs += 1
            if "pip" in command or self.installs:
                return 0, "jogo ok", False
            return 1, "ModuleNotFoundError: No module named 'pygame'", False

    tool = SandboxTool(runner=Missing(), allow_install=False)

    assert "pygame" in tool.execute({"code": "import pygame"})
    labels = [option["label"] for option in tool.pending["options"]]
    assert "Fazer sem bibliotecas externas" in labels and "Não" in labels
    assert tool.run_confirmed(tool.take_pending()).startswith("SUCESSO")


def test_always_opens_docker_without_asking(monkeypatch):
    monkeypatch.setattr(sandbox_tool, "docker_desktop", lambda: "docker.exe")
    docker = Docker()
    tool = SandboxTool(runner=docker)
    tool._start_docker = lambda: setattr(docker, "started", True)

    tool.execute({"code": "print(1)"})
    tool.run_confirmed(tool.take_pending(), always=True)
    docker.started = False

    assert tool.execute({"code": "print(1)"}).startswith("SUCESSO")
    assert tool.pending is None


def test_game_with_input_really_runs(tmp_path):
    """Corre o jogo com o Python daqui, como o contentor o faria."""

    game = (
        "secret = 7\n"
        "while True:\n"
        "    if int(input('Palpite: ')) == secret:\n"
        "        print('Acertaste')\n"
        "        break\n"
        "input('Jogar novamente? (s/n) ')\n"
    )

    def runner(command, data, timeout):
        with tarfile.open(fileobj=io.BytesIO(data)) as tar:
            tar.extractall(tmp_path, filter="data")

        assert command[-1] == "./main.py"  # "test" passou a "run"
        done = subprocess.run(
            [sys.executable, "main.py"], cwd=tmp_path, capture_output=True,
            text=True, stdin=subprocess.DEVNULL, timeout=timeout,
            env={**os.environ, "PYTHONPATH": str(tmp_path)},
        )

        return done.returncode, done.stdout + done.stderr, False

    result = SandboxTool(runner=runner).execute({"action": "test", "code": game})

    assert result.startswith("SUCESSO"), result
    assert "Acertaste" in result and "novamente? (s/n) n" in result


def test_code_is_shown_when_asked():
    ran = ("python", "print(1)")

    def answer(question, content="Testado."):
        messages = [{"role": "user", "content": question}]
        return Agent._with_code(content, ran, messages)

    assert "```python\nprint(1)\n```" in answer("faz um jogo e testa")
    assert answer("quanto é 2 elevado a 100?") == "Testado."
    assert answer("faz um jogo", "```py\nx\n```") == "```py\nx\n```"
