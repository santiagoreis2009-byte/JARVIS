"""
Texto -> voz.

Por omissão usa o Piper: corre no teu computador, offline, com a voz
portuguesa de Portugal "tugão" (masculina). O texto nunca sai da máquina.

Alternativa online (voz neural da Microsoft, melhor qualidade, precisa de
internet): define a variável de ambiente  JARVIS_TTS_ENGINE=edge
e instala  pip install edge-tts
"""

import asyncio
import importlib.util
import io
import os
import threading
import wave
from collections import OrderedDict
from pathlib import Path


# ── Ajustes ──────────────────────────────────────────────────────────────

ENGINE = os.getenv("JARVIS_TTS_ENGINE", "piper").lower()  # "piper" | "edge"

# backend/models/piper/  (ver as instruções de download)
MODELS_DIR = Path(__file__).resolve().parents[2] / "models" / "piper"
PIPER_MODEL = Path(
    os.getenv("JARVIS_PIPER_MODEL", str(MODELS_DIR / "pt_PT-tugao-medium.onnx"))
)
PIPER_VOICE_NAME = "tugão (pt-PT)"

# Estilo da voz do Piper
LENGTH_SCALE = 1.1  # >1 mais devagar e calmo, <1 mais rápido
NOISE_SCALE = 0.55  # variação do tom (menos = mais firme e constante)
NOISE_W_SCALE = 0.7  # variação do ritmo

# Estilo da voz online (edge-tts)
EDGE_VOICE = "pt-PT-DuarteNeural"
EDGE_PITCH = "-8Hz"  # mais grave

MAX_CHARS = 600
CACHE_SIZE = 64


class TtsUnavailable(Exception):
    pass


_voice = None
_load_lock = threading.Lock()
_synth_lock = threading.Lock()
_state = {"loading": False, "error": None}

# Frases repetidas (cumprimentos...) saem logo da memória
_cache: "OrderedDict[tuple, tuple[bytes, str]]" = OrderedDict()


# ── Estado ───────────────────────────────────────────────────────────────

def _has(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def _problem() -> str | None:
    """Porque é que a voz não está pronta (None = está tudo bem)."""

    if ENGINE == "edge":
        if not _has("edge_tts"):
            return "Falta instalar: pip install edge-tts"
        return None

    if not _has("piper"):
        return "Falta instalar: pip install piper-tts"

    if not PIPER_MODEL.exists():
        return f"Falta o modelo de voz: {PIPER_MODEL}"

    return None


def is_installed() -> bool:
    return _problem() is None


def status() -> dict:
    return {
        "installed": is_installed(),
        "engine": ENGINE,
        "voice": EDGE_VOICE if ENGINE == "edge" else PIPER_VOICE_NAME,
        "loaded": ENGINE == "edge" or _voice is not None,
        "loading": _state["loading"],
        "error": _state["error"] or _problem(),
    }


# ── Piper ────────────────────────────────────────────────────────────────

def _load_piper():
    global _voice

    with _load_lock:

        if _voice is not None:
            return _voice

        _state["loading"] = True

        try:
            from piper import PiperVoice

            _voice = PiperVoice.load(str(PIPER_MODEL))
            _state["error"] = None

        except Exception as error:
            _state["error"] = str(error)

            raise TtsUnavailable(f"Não consegui carregar a voz: {error}")

        finally:
            _state["loading"] = False

        return _voice


def warmup_async():
    """Carrega a voz em segundo plano (a primeira frase sai mais depressa)."""

    if ENGINE != "piper" or _voice is not None or _state["loading"]:
        return

    if _problem() is not None:
        return

    def work():
        try:
            _load_piper()
        except TtsUnavailable:
            pass

    threading.Thread(target=work, daemon=True).start()


def _piper_wav(text: str, rate: float) -> bytes:
    from piper import SynthesisConfig

    voice = _load_piper()

    config = SynthesisConfig(
        length_scale=LENGTH_SCALE / rate,
        noise_scale=NOISE_SCALE,
        noise_w_scale=NOISE_W_SCALE,
    )

    buffer = io.BytesIO()

    with _synth_lock:
        with wave.open(buffer, "wb") as wav_file:
            voice.synthesize_wav(text, wav_file, syn_config=config)

    return buffer.getvalue()


# ── edge-tts (opcional) ──────────────────────────────────────────────────

async def _edge_mp3(text: str, rate: float) -> bytes:
    import edge_tts

    percent = round((rate - 1.0) * 100)

    communicate = edge_tts.Communicate(
        text,
        EDGE_VOICE,
        rate=f"{percent:+d}%",
        pitch=EDGE_PITCH,
    )

    parts = []

    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            parts.append(chunk["data"])

    return b"".join(parts)


# ── API do módulo ────────────────────────────────────────────────────────

async def synthesize(text: str, rate: float = 1.0) -> tuple[bytes, str]:
    """Devolve (áudio, tipo MIME)."""

    text = " ".join(text.split())[:MAX_CHARS]

    if not text:
        raise TtsUnavailable("Texto vazio.")

    problem = _problem()

    if problem:
        raise TtsUnavailable(problem)

    rate = min(1.6, max(0.6, rate))

    key = (ENGINE, text, round(rate, 2))

    cached = _cache.get(key)

    if cached is not None:
        _cache.move_to_end(key)
        return cached

    try:

        if ENGINE == "edge":
            result = (await _edge_mp3(text, rate), "audio/mpeg")
        else:
            result = (
                await asyncio.to_thread(_piper_wav, text, rate),
                "audio/wav",
            )

    except TtsUnavailable:
        raise

    except Exception as error:
        raise TtsUnavailable(f"Erro a gerar a voz: {error}")

    _cache[key] = result

    while len(_cache) > CACHE_SIZE:
        _cache.popitem(last=False)

    return result