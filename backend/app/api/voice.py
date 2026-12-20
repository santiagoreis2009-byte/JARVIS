import asyncio

from fastapi import APIRouter, HTTPException, Request

from app.voice import stt
from fastapi import Response
from pydantic import BaseModel

from app.voice import tts


router = APIRouter(prefix="/api/voice", tags=["voice"])

# Uma frase falada pesa uns KB; isto só protege contra ficheiros enormes
MAX_AUDIO_BYTES = 20 * 1024 * 1024


@router.get("/status")
async def voice_status():

    """O reconhecimento de voz está instalado e carregado?"""

    return stt.status()


@router.post("/warmup")
async def voice_warmup():

    """Começa a carregar o modelo em segundo plano."""

    stt.warmup_async()

    return stt.status()


@router.post("/transcribe")
async def voice_transcribe(request: Request):

    """
    Recebe o áudio gravado no browser (corpo do pedido, sem formulário)
    e devolve o texto.
    """

    audio = await request.body()

    if not audio:
        raise HTTPException(status_code=400, detail="Áudio vazio.")

    if len(audio) > MAX_AUDIO_BYTES:
        raise HTTPException(status_code=413, detail="Áudio demasiado grande.")

    content_type = request.headers.get("content-type", "")

    try:

        # Numa thread à parte: transcrever demora segundos
        return await asyncio.to_thread(
            stt.transcribe_bytes,
            audio,
            content_type,
        )

    except stt.SttUnavailable as error:

        raise HTTPException(status_code=503, detail=str(error))

    except Exception as error:

        raise HTTPException(
            status_code=500,
            detail=f"Erro a transcrever o áudio: {error}",
        )
class TtsRequest(BaseModel):
    text: str
    rate: float = 1.0


@router.get("/tts/status")
async def tts_status():

    """A voz do JARVIS está instalada e carregada?"""

    tts.warmup_async()

    return tts.status()


@router.post("/tts")
async def voice_tts(request: TtsRequest):

    """Recebe texto e devolve áudio."""

    if not request.text.strip():
        raise HTTPException(status_code=400, detail="Texto vazio.")

    try:

        audio, mime = await tts.synthesize(request.text, request.rate)

    except tts.TtsUnavailable as error:

        raise HTTPException(status_code=503, detail=str(error))

    return Response(content=audio, media_type=mime)