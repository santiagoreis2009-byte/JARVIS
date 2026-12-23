"""Testes da sandbox e do Context7. Não usam Docker nem a rede."""

import io
import tarfile

import pytest

from app.agent.agent import Agent
from app.tools.implementations.docs_tool import DocsTool
from app.tools.implementations.sandbox_tool import SandboxError, SandboxTool


class FakeDocker:

    def __init__(self, code=0, output="ok", timed_out=False):
        self.result = (code, output, timed_out)
        self.calls = []

    def __call__(self, command, data, timeout):
        self.calls.append((command, data))
        return self.result


def test_run_is_isolated():
    docker = FakeDocker()
    result = SandboxTool(runner=docker).execute({"code": "print('ok')"})
    command, data = docker.calls[0]

    assert result.startswith("SUCESSO")
    assert command[command.index("--network") + 1] == "none"
    assert "--read-only" in command and "--volume" not in command

    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        assert tar.getnames() == ["main.py"]


def test_errors_and_timeout():
    failed = SandboxTool(runner=FakeDocker(1, "ZeroDivisionError"))
    slow = SandboxTool(runner=FakeDocker(-9, "", True))

    assert "ZeroDivisionError" in failed.execute({"code": "1/0"})
    assert "limite" in slow.execute({"code": "while True: pass"})


def test_install_disabled_and_bad_names():
    off = SandboxTool(runner=FakeDocker(), allow_install=False)
    on = SandboxTool(runner=FakeDocker(), allow_install=True)

    # Desligado: já não falha, pede autorização
    assert "Posso avançar" in off.execute({"code": "x", "packages": ["numpy"]})
    assert off.pending is not None

    for bad in ("--index-url=x", "../pasta", "git+https://x"):
        with pytest.raises(SandboxError):
            on.execute({"code": "x", "packages": [bad]})


def test_install_then_run_offline():
    docker = FakeDocker()
    SandboxTool(runner=docker, allow_install=True).execute(
        {"code": "x", "packages": ["requests==2.32.3"]}
    )
    install, run, remove = [command for command, _ in docker.calls]

    assert install[install.index("--network") + 1] == "bridge"
    assert run[run.index("--network") + 1] == "none"
    assert remove[:3] == ["docker", "volume", "rm"]


def test_project_cannot_escape(tmp_path):
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "main.py").write_text("print(1)")
    (tmp_path / "demo" / ".env").write_text("SEGREDO=1")
    docker = FakeDocker()
    tool = SandboxTool(runner=docker, projects_dir=tmp_path)

    tool.execute({"project": "demo"})

    with tarfile.open(fileobj=io.BytesIO(docker.calls[0][1])) as tar:
        assert tar.getnames() == ["main.py"]

    for bad in ("..", "../demo", "/etc"):
        with pytest.raises(SandboxError):
            tool.execute({"project": bad})


def test_indentation_fix_is_a_new_call():
    broken = Agent._call_key("run_code", {"code": "if 1:\nprint(1)"})
    fixed = Agent._call_key("run_code", {"code": "if 1:\n    print(1)"})

    assert broken != fixed


def test_docs_through_mcp():
    called = []

    class FakeSession:

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return None

        def call_tool(self, name, arguments):
            called.append(name)

            if name == "resolve-library-id":
                return "- Context7-compatible library ID: /fastapi/fastapi"

            return "Exemplo: app = FastAPI()"

    output = DocsTool(FakeSession).execute(
        {"library": "fastapi", "question": "routing"}
    )

    assert called == ["resolve-library-id", "query-docs"]
    assert "FastAPI()" in output
