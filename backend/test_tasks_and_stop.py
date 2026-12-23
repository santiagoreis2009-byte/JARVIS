"""Estados das tarefas agendadas e respostas interrompidas."""

import asyncio
import sqlite3

from app.brain.brain import Brain
from app.memory.conversation_memory import ConversationMemory
from app.memory.conversation_store import ConversationStore, build_ui_messages
from app.memory.reminder_store import ReminderStore


def test_task_states(tmp_path):
    store = ReminderStore(tmp_path / "r.db")
    number = store.add("Tarefa: abre o discord", 0)

    assert store.claim(number)
    assert not store.claim(number)

    store.recover_interrupted()
    assert store.pending()[0]["status"] == "failed"

    assert store.retry(number)
    assert store.claim(number)
    store.finish(number, "done", "feito")
    assert store.pending()[0]["result"] == "feito"

    assert store.done(number)
    assert store.pending() == []


def test_old_database_is_migrated(tmp_path):
    db = sqlite3.connect(tmp_path / "r.db")
    db.execute(
        "CREATE TABLE reminders (id INTEGER PRIMARY KEY AUTOINCREMENT, "
        "text TEXT NOT NULL, due_at REAL NOT NULL, "
        "done INTEGER NOT NULL DEFAULT 0)"
    )
    db.execute("INSERT INTO reminders (text, due_at) VALUES ('a', 0)")
    db.commit()
    db.close()

    assert ReminderStore(tmp_path / "r.db").due()[0]["status"] == "pending"


class FakeAgent:
    async def run_stream(self, message):
        yield {"type": "tool_start", "name": "time", "arguments": {}}
        yield {"type": "tool_end", "name": "time", "ok": True, "result": "15h"}
        yield {"type": "token", "text": "São "}
        yield {"type": "token", "text": "quinze"}
        yield {"type": "done", "response": "São quinze horas", "trace": []}


def make_brain(tmp_path):
    brain = Brain.__new__(Brain)
    brain.memory = ConversationMemory.__new__(ConversationMemory)
    brain.memory.messages = []
    brain.memory.add_message = brain.memory.messages.append
    brain.store = ConversationStore(tmp_path / "c.db")
    brain.conversation_id = None
    brain._active = {}
    brain.agent = FakeAgent()
    return brain


def saved(brain):
    rows = brain.store.load(brain.conversation_id)[1]
    return build_ui_messages(brain.conversation_id, rows)


def test_stop_saves_what_is_on_screen(tmp_path):
    brain = make_brain(tmp_path)

    async def run():
        async for event in brain.process_stream("horas?", request_id="x"):
            if event["type"] == "token":
                assert brain.stop("x", "São ")

        assert not brain.stop("x", "outra")

    asyncio.run(run())

    reply = saved(brain)[-1]
    assert reply["text"] == "São \n\n(Resposta interrompida)"
    assert reply["stopped"]
    assert [step["name"] for step in reply["steps"]] == ["time"]
    assert len(saved(brain)) == 2


def test_closed_connection_keeps_partial_text(tmp_path):
    brain = make_brain(tmp_path)

    async def run():
        stream = brain.process_stream("horas?", request_id="x")

        async for event in stream:
            if event["type"] == "token":
                break

        await stream.aclose()

    asyncio.run(run())

    assert saved(brain)[-1]["text"] == "São \n\n(Resposta interrompida)"
