"""Rotas usadas pelo frontend para mostrar os lembretes na hora certa."""

from fastapi import APIRouter, HTTPException

from app.memory.reminder_store import ReminderStore

router = APIRouter()

store = ReminderStore()


@router.get("/reminders/due")
def due_reminders():
    """Lembretes cuja hora já chegou e ainda não foram fechados."""

    return store.due()


@router.post("/reminders/{reminder_id}/done")
def close_reminder(reminder_id: int):

    if not store.done(reminder_id):
        raise HTTPException(status_code=404, detail="Lembrete não encontrado.")

    return {"done": True}


@router.post("/reminders/{reminder_id}/retry")
def retry_task(reminder_id: int):

    if not store.retry(reminder_id):
        raise HTTPException(status_code=404, detail="Tarefa falhada não encontrada.")

    return {"retry": True}
