"""
Voz -> texto (local), com faster-whisper.

O áudio nunca sai do computador. O modelo carrega só quando é preciso
(ou em segundo plano com warmup_async) e fica em memória.

Afinação: no topo deste ficheiro, ou com variáveis de ambiente:
  JARVIS_WHISPER_MODEL    tiny | base | small | medium   (por defeito small)
  JARVIS_WHISPER_DEVICE   cpu | cuda                      (por defeito cpu)
  JARVIS_WHISPER_COMPUTE  int8 | float16 | ...            (por defeito int8)
  JARVIS_WHISPER_LANGUAGE pt | en | ...                   (por defeito pt)
"""

import importlib.util
import os
import re
import tempfile
import threading
import time
import unicodedata


MODEL_SIZE = os.environ.get("JARVIS_WHISPER_MODEL", "small")
DEVICE = os.environ.get("JARVIS_WHISPER_DEVICE", "cpu")
COMPUTE_TYPE = os.environ.get("JARVIS_WHISPER_COMPUTE", "int8")
LANGUAGE = os.environ.get("JARVIS_WHISPER_LANGUAGE", "pt")

PROMPT = "Conversa em português de Portugal com o assistente Jarvis."

# Áudio mais curto do que isto (segundos) é ruído
MIN_DURATION = 0.4

# O Whisper "inventa" estas frases quando ouve silêncio ou ruído
HALLUCINATIONS = {
    "obrigado",
    "obrigada",
    "obrigado por assistir",
    "obrigado por ver",
    "obrigado por assistirem",
    "legendas pela comunidade amara org",
    "legendas em portugues",
    "tchau",
    "ate a proxima",
    "musica",
}


class SttUnavailable(Exception):
    pass


_model = None
_lock = threading.Lock()
_state = {"loading": False, "error": None}


# =========================================================
# ESTADO
# =========================================================

def is_installed() -> bool:

    return importlib.util.find_spec("faster_whisper") is not None


def status() -> dict:

    return {
        "installed": is_installed(),
        "loaded": _model is not None,
        "loading": _state["loading"],
        "model": MODEL_SIZE,
        "device": DEVICE,
        "error": _state["error"],
    }


# =========================================================
# MODELO
# =========================================================

def _load():

    global _model

    with _lock:

        if _model is not None:
            return _model

        try:
            from faster_whisper import WhisperModel
        except ImportError:
            raise SttUnavailable(
                "Falta instalar o reconhecimento de voz: "
                "pip install faster-whisper"
            )

        _state["loading"] = True

        try:

            _model = WhisperModel(
                MODEL_SIZE,
                device=DEVICE,
                compute_type=COMPUTE_TYPE,
            )

            _state["error"] = None

        except Exception as error:

            _state["error"] = str(error)

            raise SttUnavailable(
                f"Não consegui carregar o modelo Whisper "
                f"({MODEL_SIZE}): {error}"
            )

        finally:

            _state["loading"] = False

        return _model


def warmup_async():

    """Carrega o modelo em segundo plano (na primeira vez descarrega-o)."""

    if _model is not None or _state["loading"] or not is_installed():
        return

    def work():

        try:
            _load()
        except SttUnavailable:
            pass

    threading.Thread(target=work, daemon=True).start()


# =========================================================
# TRANSCRIÇÃO
# =========================================================

def _plain(text: str) -> str:

    text = unicodedata.normalize("NFD", text.lower())

    text = "".join(c for c in text if unicodedata.category(c) != "Mn")

    return " ".join(re.findall(r"[a-z0-9]+", text))


def _suffix(content_type: str) -> str:

    kind = (content_type or "").lower()

    if "ogg" in kind:
        return ".ogg"

    if "mp4" in kind or "m4a" in kind or "aac" in kind:
        return ".mp4"

    if "wav" in kind:
        return ".wav"

    if "mpeg" in kind or "mp3" in kind:
        return ".mp3"

    return ".webm"


def clean_text(text: str) -> str:

    """Devolve '' se o texto for uma alucinação típica do Whisper."""

    text = " ".join(text.split())

    if _plain(text) in HALLUCINATIONS:
        return ""

    return text


def transcribe_bytes(data: bytes, content_type: str = "") -> dict:

    started = time.perf_counter()

    model = _load()

    handle = tempfile.NamedTemporaryFile(
        suffix=_suffix(content_type),
        delete=False,
    )

    try:

        with handle:
            handle.write(data)

        try:

            segments, info = model.transcribe(
                handle.name,
                language=LANGUAGE or None,
                beam_size=3,
                vad_filter=True,
                vad_parameters={"min_silence_duration_ms": 500},
                condition_on_previous_text=False,
                initial_prompt=PROMPT,
            )

        except TypeError as error:

            # O PyAV 19 mudou a API que o faster-whisper usa
            if "metadata_errors" in str(error):

                raise SttUnavailable(
                    "O PyAV instalado é demasiado recente para o "
                    'faster-whisper. Corre: pip install "av<19" '
                    "e reinicia o backend."
                )

            raise

        parts = []

        for segment in segments:

            # Segmentos que parecem silêncio ou ruído
            if segment.no_speech_prob > 0.6 and segment.avg_logprob < -0.5:
                continue

            parts.append(segment.text.strip())

        duration = float(info.duration)

        text = ""

        if duration >= MIN_DURATION:
            text = clean_text(" ".join(parts))

        return {
            "text": text,
            "language": info.language,
            "duration": round(duration, 2),
            "ms": round((time.perf_counter() - started) * 1000),
        }

    finally:

        try:
            os.unlink(handle.name)
        except OSError:
            pass