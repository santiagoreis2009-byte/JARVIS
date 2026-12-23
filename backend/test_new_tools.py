"""Testes dos lembretes, documentos e abrir programas. Sem efeitos no PC."""

import zipfile
from datetime import datetime

import pytest

from app.memory.reminder_store import ReminderStore
from app.tools.implementations.document_tool import DocumentError, DocumentTool
from app.tools.implementations.open_app_tool import OpenAppError, OpenAppTool
from app.tools.implementations.reminder_tool import ReminderError, ReminderTool

NOW = datetime(2030, 1, 10, 15, 0)


def reminders(tmp_path):
    store = ReminderStore(tmp_path / "r.db")

    return ReminderTool(store=store, now=lambda: NOW), store


def test_reminder_times(tmp_path):
    tool, store = reminders(tmp_path)

    tool.execute({"action": "create", "text": "pizza", "in_minutes": 20})
    tool.execute({"action": "create", "text": "cedo", "at": "09:00"})

    soon, tomorrow = [datetime.fromtimestamp(i["due_at"]) for i in store.pending()]

    assert soon == datetime(2030, 1, 10, 15, 20)
    assert tomorrow == datetime(2030, 1, 11, 9, 0)


def test_reminder_due_and_cancel(tmp_path):
    tool, store = reminders(tmp_path)
    tool.execute({"action": "create", "text": "pizza", "in_minutes": 1})

    assert store.due(NOW.timestamp()) == []
    assert len(store.due(NOW.timestamp() + 61)) == 1

    tool.execute({"action": "cancel", "text": "pizza"})
    assert store.pending() == []

    with pytest.raises(ReminderError):
        tool.execute({"action": "create", "text": "sem hora"})


def test_documents(tmp_path):
    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "notas.txt").write_text("o código é azul " * 500, encoding="utf-8")
    (tmp_path / "segredo.txt").write_text("privado", encoding="utf-8")

    with zipfile.ZipFile(folder / "carta.docx", "w") as archive:
        archive.writestr(
            "word/document.xml",
            '<w:document xmlns:w="http://schemas.openxmlformats.org/'
            'wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Olá mundo'
            "</w:t></w:r></w:p></w:body></w:document>",
        )

    tool = DocumentTool(folder)

    assert "parte 1 de 3" in tool.execute({"action": "read", "name": "notas"})
    assert "Olá mundo" in tool.execute({"action": "read", "name": "carta"})
    assert "carta.docx" in tool.execute({"action": "search", "query": "mundo"})

    with pytest.raises(DocumentError):
        tool.execute({"action": "read", "name": "../segredo.txt"})


def test_open_apps(tmp_path):
    opened = []
    tool = OpenAppTool(
        config=tmp_path / "nada.json",
        launcher=opened.append,
        installed=lambda: {"Spotify": "Spotify.id"},
    )

    tool.execute({"action": "open", "name": "Calculadora"})
    assert opened == ["calc.exe"]

    tool.execute({"action": "open", "name": "spotfy"})
    assert opened[-1] == "shell:AppsFolder\\Spotify.id"

    with pytest.raises(OpenAppError):
        tool.execute({"action": "open", "name": "cmd.exe /c del"})
