from app.memory.action_recorder import ActionRecorder
from app.memory.action_store import ActionStore


def test_records_result_and_interruption(tmp_path):
    store = ActionStore(tmp_path / "actions.db")
    recorder = ActionRecorder("modelo", store)

    recorder.handle({"type": "tool_start", "name": "time", "arguments": {}})
    recorder.handle(
        {"type": "tool_end", "name": "time", "ok": True, "result": "10:00"}
    )
    recorder.handle(
        {"type": "tool_start", "name": "weather", "arguments": {"location": "x"}}
    )
    recorder.close()

    weather, clock = store.recent()

    assert clock["status"] == "done" and clock["result"] == "10:00"
    assert weather["status"] == "interrupted"
    assert weather["arguments"] == {"location": "x"}

    store.clear()
    assert store.recent() == []


if __name__ == "__main__":
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as folder:
        test_records_result_and_interruption(Path(folder))

    print("OK")
