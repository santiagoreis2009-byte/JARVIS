import sqlite3
import tempfile
import time
from pathlib import Path

from app.memory.conversation_store import (
    ConversationStore,
    build_ui_messages,
)


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


with tempfile.TemporaryDirectory() as folder:

    path = Path(folder) / "test.db"

    store = ConversationStore(path)

    # Uma conversa com duas perguntas: uma com ferramenta bem sucedida
    # e outra com uma ferramenta que falhou
    cid = store.create("que horas são?")

    store.append(cid, [{"role": "user", "content": "que horas são?"}])

    store.append(cid, [
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"function": {"name": "time", "arguments": {}}}],
        },
        {"role": "tool", "tool_name": "time", "content": "São 13:20."},
        {"role": "assistant", "content": "São 13:20, José."},
    ])

    store.append(cid, [{"role": "user", "content": "e 25 * 8?"}])

    store.append(cid, [
        {
            "role": "assistant",
            "content": "texto de pré-visualização",
            "tool_calls": [{
                "function": {
                    "name": "calculator",
                    "arguments": {"expression": "25 * 8"},
                }
            }],
        },
        {
            "role": "tool",
            "tool_name": "calculator",
            "content": "Erro ao executar a ferramenta 'calculator': x",
        },
        {"role": "assistant", "content": "Não consegui."},
    ])

    title, rows = store.load(cid)
    ui = build_ui_messages(cid, rows)

    check("título guardado", title == "que horas são?")
    check("quatro mensagens no ecrã", len(ui) == 4)
    check("ids únicos", len({m["id"] for m in ui}) == 4)
    check("1 é do utilizador", ui[0]["sender"] == "user" and ui[0]["text"] == "que horas são?")
    check("2 é do JARVIS, com um passo", ui[1]["sender"] == "jarvis" and len(ui[1]["steps"]) == 1)
    check("2 passo: time, ok", ui[1]["steps"][0]["name"] == "time" and ui[1]["steps"][0]["ok"] is True)
    check("2 texto com acentos intacto", ui[1]["text"] == "São 13:20, José.")
    check("4 passo: argumentos guardados", ui[3]["steps"][0]["arguments"] == {"expression": "25 * 8"})
    check("4 passo falhado", ui[3]["steps"][0]["ok"] is False)
    check("4 o texto de pré-visualização não aparece", ui[3]["text"] == "Não consegui.")

    check("as mensagens guardam-se pela ordem", [r[0]["role"] for r in rows][:3] == ["user", "assistant", "tool"])

    # Lista
    summary = store.summaries()

    check("uma conversa na lista", len(summary) == 1)
    check("2 perguntas", summary[0]["turns"] == 2)

    # Título longo
    time.sleep(0.02)

    long_id = store.create("palavra " * 30)

    long_title = store.summaries()[0]["title"]

    check("título longo é cortado", len(long_title) <= 60 and long_title.endswith("…"))
    check("a mais recente vem primeiro", store.summaries()[0]["id"] == long_id)

    # Apagar
    check("conversa inexistente devolve None", store.load("nao-existe") is None)
    check("apagar devolve True", store.delete(cid) is True)
    check("apagar outra vez devolve False", store.delete(cid) is False)
    check("já não se carrega", store.load(cid) is None)

    conn = sqlite3.connect(path)

    orphans = conn.execute(
        "SELECT COUNT(*) FROM messages WHERE conversation_id = ?", (cid,)
    ).fetchone()[0]

    conn.close()

    check("as mensagens foram apagadas com a conversa", orphans == 0)

print("\nTodos os testes passaram.")