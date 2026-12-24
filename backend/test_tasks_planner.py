import asyncio

from app.tasks import runner as runner_module
from app.tasks.project_tool import ProjectTool
from app.tasks.runner import TaskRunner, parse_plan
from app.tasks.store import TaskStore
from app.tasks.tools import ReadOnlyToolManager


class FakeLLM:
    provider = None

    async def generate(self, messages):
        text = messages[0]["content"]

        if text.startswith("Divide"):
            return '{"steps": ["um", "dois"]}'

        if text.startswith("Etapa pedida"):
            return "SIM"

        return "relatório"


class FakeRunner(TaskRunner):
    gate = None
    ran: list = []

    async def _run_step(self, task, step, retry):
        self.ran.append(step["title"])
        await self.gate.wait()
        return "ok", ""


def test_pause_resume_and_cancel(tmp_path):
    async def scenario():
        runner = FakeRunner(FakeLLM(), None, TaskStore(tmp_path / "t.db"))
        runner.gate, runner.ran = asyncio.Event(), []
        task = await runner.plan("objetivo")

        runner.start(task["id"])
        await asyncio.sleep(0)
        assert runner.pause(task["id"])
        runner.gate.set()
        await runner._job

        paused = runner.store.get(task["id"])
        assert paused["status"] == "paused"
        assert [s["status"] for s in paused["steps"]] == ["done", "pending"]

        runner.gate.clear()
        runner.start(task["id"])
        await asyncio.sleep(0)
        assert await runner.cancel(task["id"])
        assert runner.store.get(task["id"])["steps"][1]["status"] == "pending"

        runner.gate.set()
        runner.start(task["id"])
        await runner._job

        done = runner.store.get(task["id"])
        assert done["status"] == "done" and done["report"] == "relatório"
        assert runner.ran == ["um", "dois", "dois"]

    asyncio.run(scenario())


def test_plan_fallbacks():
    assert parse_plan("1. a\n2) b", "x") == ["a", "b"]
    assert parse_plan("nada", "x") == ["x"]


def test_project_tool_is_confined(tmp_path):
    (tmp_path / "a.py").write_text("valor = 1", encoding="utf-8")
    (tmp_path / ".env").write_text("valor = 2", encoding="utf-8")
    tool = ProjectTool(tmp_path)

    assert "valor = 1" in tool.execute({"action": "read", "path": "a.py"})
    assert ".env" not in tool.execute({"action": "search", "query": "valor"})

    for path in (".env", "../", "../../etc/passwd"):
        try:
            tool.execute({"action": "read", "path": path})
        except ValueError:
            continue
        raise AssertionError(path)


def test_tasks_cannot_write():
    tools = ReadOnlyToolManager(None)
    names = {t.name for t in tools.tools}

    assert not names & {"memory", "run_code", "open_app", "reminder"}

    for name, args in (
        ("github", {"action": "create_issue"}),
        ("knowledge", {"action": "save"}),
        ("read_page", {"url": "u", "note_title": "n"}),
    ):
        try:
            tools.execute(name, args)
        except ValueError:
            continue
        raise AssertionError(name)

    for schema in tools.schemas():
        function = schema["function"]

        if function["name"] == "knowledge":
            actions = function["parameters"]["properties"]["action"]["enum"]
            assert actions == ["read", "search", "list"]
