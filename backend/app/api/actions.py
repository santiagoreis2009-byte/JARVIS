"""Rotas do histórico de ações."""

from fastapi import APIRouter

from app.memory.action_store import ActionStore

router = APIRouter()


@router.get("/actions")
async def list_actions(limit: int = 100):
    return ActionStore().recent(limit)


@router.delete("/actions")
async def clear_actions():
    ActionStore().clear()

    return {"status": "ok"}
