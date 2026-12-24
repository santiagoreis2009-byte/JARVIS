import asyncio
import json

from fastapi import APIRouter, HTTPException
from fastapi.responses import StreamingResponse

from app.models.chat import ChatRequest, ConversationUpdate, StopRequest
from app.brain.brain import Brain, TaskError
from app.memory.conversation_store import build_ui_messages
from app.memory.action_recorder import ActionRecorder
from app.perception.settings import VISION_MODEL
from app.memory.reminder_store import ReminderStore
from app.tools.implementations.reminder_tool import TASK_PREFIX
from app.tools.system_tools import SystemTools

router = APIRouter()

brain = Brain()

# Tentativas automáticas, só quando nenhuma ferramenta chegou a correr
MAX_ATTEMPTS = 3
RETRY_DELAY_SECONDS = 60

ReminderStore().recover_interrupted()


def _sse(event: dict) -> str:

    """Formata um evento no formato Server-Sent Events."""

    payload = json.dumps(
        event,
        ensure_ascii=False,
        default=str
    )

    return f"data: {payload}\n\n"


# =========================================================
# CONVERSA
# =========================================================

@router.post("/chat")
async def chat(request: ChatRequest):

    response = await brain.process(request.message)

    return response


@router.post("/chat/stream")
async def chat_stream(request: ChatRequest):

    async def event_source():

        recorder = ActionRecorder(getattr(brain.llm.provider, "model", None))

        try:

            async for event in brain.process_stream(
                request.message,
                request.regenerate,
                request.request_id,
            ):

                recorder.handle(event)

                yield _sse(event)

        except Exception as error:

            print(f"Erro no streaming: {error}")

            yield _sse(
                {
                    "type": "error",
                    "message": str(error),
                }
            )

        finally:

            recorder.close()

    return StreamingResponse(
        event_source(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/chat/stop")
async def stop_chat(request: StopRequest):

    """Guarda no histórico o texto parcial que o utilizador está a ver."""

    return {"applied": brain.stop(request.request_id, request.text)}


@router.post("/reminders/{reminder_id}/run")
async def run_task(reminder_id: int):

    """Executa em segundo plano uma tarefa agendada que já está na hora."""

    store = ReminderStore()

    task = next(
        (
            item for item in store.due()
            if item["id"] == reminder_id
            and item["text"].startswith(TASK_PREFIX)
        ),
        None,
    )

    if task is None or not store.claim(reminder_id):
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")

    command = task["text"].removeprefix(TASK_PREFIX)

    try:
        result, ok = await brain.run_task(command)
        status = "done" if ok else "failed"

    except TaskError as error:
        result = f"Não consegui executar: {error}"
        status = "failed"

        # Sem ferramentas executadas, repetir não duplica ações
        if not error.acted and task["attempts"] + 1 < MAX_ATTEMPTS:
            store.retry_later(reminder_id, result, RETRY_DELAY_SECONDS)
            return {"command": command, "result": result, "status": "pending"}

    store.finish(reminder_id, status, result)

    return {"command": command, "result": result, "status": status}


@router.post("/reset")
async def reset():

    """
    Começa uma conversa nova. A anterior fica guardada no histórico
    e as memórias guardadas (SQLite) não são tocadas.
    """

    brain.new_conversation()

    return {"status": "ok"}


# =========================================================
# HISTÓRICO DE CONVERSAS
# =========================================================

@router.get("/conversations")
async def list_conversations(q: str = ""):

    return {
        "active": brain.conversation_id,
        "items": brain.store.summaries(q),
    }


@router.patch("/conversations/{conversation_id}")
async def update_conversation(
    conversation_id: str,
    changes: ConversationUpdate,
):

    """Muda o nome e/ou fixa uma conversa."""

    if changes.title is not None and not changes.title.strip():

        raise HTTPException(
            status_code=422,
            detail="O nome não pode ficar vazio."
        )

    updated = brain.store.update(
        conversation_id,
        title=changes.title,
        pinned=changes.pinned,
    )

    if updated is None:

        raise HTTPException(
            status_code=404,
            detail="Conversa não encontrada."
        )

    return updated


@router.post("/conversations/{conversation_id}/open")
async def open_conversation(conversation_id: str):

    """
    Abre uma conversa guardada: o backend passa a usá-la como contexto
    e devolve as mensagens no formato do ecrã.
    """

    loaded = brain.open_conversation(conversation_id)

    if loaded is None:

        raise HTTPException(
            status_code=404,
            detail="Conversa não encontrada."
        )

    title, rows = loaded

    return {
        "id": conversation_id,
        "title": title,
        "messages": build_ui_messages(conversation_id, rows),
    }


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(conversation_id: str):

    if not brain.store.delete(conversation_id):

        raise HTTPException(
            status_code=404,
            detail="Conversa não encontrada."
        )

    was_active = brain.conversation_id == conversation_id

    if was_active:
        brain.new_conversation()

    return {
        "deleted": True,
        "was_active": was_active,
    }


# =========================================================
# ESTADO
# =========================================================

@router.get("/health")
async def health():

    """Resposta imediata: serve para saber se o backend está vivo."""

    return {"status": "ok"}


@router.get("/status")
async def status():

    """Estado do modelo de IA (Ollama): acessível? modelo descarregado?"""

    return {
        **await brain.llm.health(),
        "vision_model": VISION_MODEL,
    }


@router.get("/system")
async def system():

    """Estado do computador: CPU, RAM, disco e GPU."""

    try:

        # Numa thread à parte: o nvidia-smi demora uma fração de segundo
        return await asyncio.to_thread(SystemTools.get_metrics)

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Não foi possível ler o estado do computador: {error}"
        )


# =========================================================
# MEMÓRIA
# =========================================================

# Nota: estas rotas são "async def" (e não "def") de propósito:
# assim correm na mesma thread que o resto da aplicação, e a ligação
# ao SQLite não é usada noutra thread.

@router.get("/memory/items")
async def memory_items():

    """Todas as memórias guardadas, ordenadas por categoria e chave."""

    items = [
        {
            "category": category,
            "key": key,
            "value": value,
        }
        for category, key, value in brain.memory.get_all_memories()
    ]

    items.sort(key=lambda item: (item["category"], item["key"]))

    return items


@router.delete("/memory/items")
async def delete_memory_item(key: str, category: str):

    """Apaga uma memória (categoria + chave exatas) e confirma."""

    if brain.memory.get_memory(key, category) is None:

        raise HTTPException(
            status_code=404,
            detail="Memória não encontrada."
        )

    brain.memory.delete_memory(key, category)

    if brain.memory.get_memory(key, category) is not None:

        raise HTTPException(
            status_code=500,
            detail="Não foi possível apagar a memória."
        )

    return {"deleted": True}