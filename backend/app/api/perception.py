"""
Rotas da perceção (ecrã).

Ficam em /api/perception/... (o prefixo /api vem do main.py).
"""

import asyncio
from dataclasses import asdict

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.perception import settings
from app.perception.manager import get_perception_manager
from app.perception.models import ImageRejected, PerceptionError, VisionError
from app.perception.permissions import ScreenNotActive

router = APIRouter(prefix="/perception", tags=["perception"])


class ScreenStartBody(BaseModel):
    surface: str = "unknown"
    label: str = ""


class ScreenAnalyzeBody(BaseModel):
    question: str = Field(default="", max_length=settings.MAX_QUESTION_CHARS)


def _http_error(error: PerceptionError) -> HTTPException:

    if isinstance(error, ScreenNotActive):
        code = 409
    elif isinstance(error, ImageRejected):
        code = 400
    elif isinstance(error, VisionError):
        code = 503
    else:
        code = 409

    return HTTPException(status_code=code, detail=str(error))


@router.get("/status")
async def perception_status():

    return {"screen": get_perception_manager().screen_status()}


@router.post("/screen/start")
async def screen_start(body: ScreenStartBody):

    manager = get_perception_manager()

    manager.start_screen(body.surface, body.label)

    return {"ok": True, "screen": manager.screen_status()}


@router.post("/screen/stop")
async def screen_stop():

    manager = get_perception_manager()

    manager.stop_screen()

    return {"ok": True, "screen": manager.screen_status()}


@router.post("/screen/frame")
async def screen_frame(request: Request):

    declared = request.headers.get("content-length")

    if (
        declared
        and declared.isdigit()
        and int(declared) > settings.MAX_IMAGE_BYTES
    ):
        raise HTTPException(status_code=413, detail="Imagem demasiado grande.")

    raw = await request.body()

    manager = get_perception_manager()

    try:
        image = await asyncio.to_thread(manager.update_screen_frame, raw)

    except PerceptionError as error:
        raise _http_error(error) from error

    return {"ok": True, "width": image.width, "height": image.height}


@router.post("/screen/analyze")
async def screen_analyze(body: ScreenAnalyzeBody):

    manager = get_perception_manager()

    try:
        analysis = await asyncio.to_thread(
            manager.analyze_screen,
            body.question,
        )

    except PerceptionError as error:
        raise _http_error(error) from error

    return asdict(analysis)