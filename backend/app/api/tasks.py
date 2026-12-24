"""Rotas das tarefas por etapas."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.api.chat import brain
from app.tasks.runner import Busy, TaskRunner

router = APIRouter()

runner = TaskRunner(brain.llm, brain.memory)


class NewTask(BaseModel):
    goal: str = Field(min_length=3, max_length=1000)


# Rotas "async def": o SQLite da memória é usado sempre na mesma thread

@router.get("/tasks")
async def list_tasks():
    return runner.store.recent()


@router.post("/tasks")
async def create_task(body: NewTask):
    try:
        return await runner.plan(body.goal.strip())
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"Não consegui planear a tarefa: {error}",
        ) from error


@router.post("/tasks/{task_id}/start")
async def start_task(task_id: int):
    try:
        task = runner.start(task_id)
    except Busy:
        raise HTTPException(
            status_code=409, detail="Já há uma tarefa a correr."
        ) from None

    if task is None:
        raise HTTPException(status_code=404, detail="Tarefa não encontrada.")

    return task


@router.post("/tasks/{task_id}/pause")
async def pause_task(task_id: int):
    return {"applied": runner.pause(task_id)}


@router.post("/tasks/{task_id}/cancel")
async def cancel_task(task_id: int):
    return {"applied": await runner.cancel(task_id)}


@router.delete("/tasks/{task_id}")
async def delete_task(task_id: int):
    if runner.running_id == task_id:
        raise HTTPException(status_code=409, detail="Interrompe a tarefa primeiro.")

    runner.store.delete(task_id)

    return {"deleted": True}
