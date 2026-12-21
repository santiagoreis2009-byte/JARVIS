"""
Voz -> texto (local), com faster-whisper.

O áudio nunca sai do computador. O modelo carrega só quando é preciso
(ou em segundo plano com warmup_async) e fica em memória.

Escolha automática do modelo:
  - com placa gráfica NVIDIA:  large-v3 (o mais preciso), em float16
  - sem placa gráfica:         large-v3-turbo em CPU (int8)
Se a GPU falhar (falta de memória ou de bibliotecas CUDA), passa sozinho
para o CPU, sem estragar nada.

Afinação com variáveis de ambiente (todas opcionais):
  JARVIS_WHISPER_MODEL    large-v3 | medium | small | ...   (automático)
  JARVIS_WHISPER_DEVICE   auto | cuda | cpu                 (auto)
  JARVIS_WHISPER_COMPUTE  float16 | int8 | ...              (automático)
  JARVIS_WHISPER_LANGUAGE pt | en | ...                     (pt)
  JARVIS_WHISPER_PROMPT   texto de contexto para o modelo
  JARVIS_WHISPER_DEBUG    0 para não escrever o que ouviu   (1)
"""

import importlib.util
import inspect
import os
import re
import tempfile
import threading
import time
import unicodedata


LANGUAGE = os.environ.get("JARVIS_WHISPER_LANGUAGE", "pt")

# Contexto para o modelo: português de Portugal, falado com o Jarvis.
# Mantém-no curto e SEM listas de frases ("boa noite", "bom dia"...): isso
# empurra o modelo para essas frases quando ouve uma palavra curta.
PROMPT = os.environ.get(
    "JARVIS_WHISPER_PROMPT",
    "Conversa em português de Portugal com o assistente Jarvis.",
)

# Palavras que o modelo deve preferir quando tem dúvidas
HOTWORDS = "Jarvis, boas"

BEAM_SIZE = 5

# Áudio mais curto do que isto (segundos) é ruído. Uma palavra como "boas"
# dura uns 0,4 s, por isso não pode ser muito alto.
MIN_DURATION = 0.3

DEBUG = os.environ.get("JARVIS_WHISPER_DEBUG", "1") != "0"

# O Whisper "inventa" estas frases quando ouve silêncio ou ruído
HALLUCINATIONS = {
    "obrigado por assistir",
    "obrigado por ver",
    "obrigado por assistirem",
    "legendas pela comunidade amara org",
    "legendas em portugues",
    "legendas por amara org",
    "inscreva se no canal",
    "musica",
}

# Estas só se descartam quando o modelo não tem confiança: quem diz
# "obrigado" ao Jarvis de propósito deve ser percebido.
SOFT_HALLUCINATIONS = {
    "obrigado",
    "obrigada",
    "tchau",
    "ate a proxima",
}

# Falas inteiras que o Whisper costuma ouvir mal -> o que se disse
WHOLE_FIXES = {
    "bois": "Boas!",
    "boais": "Boas!",
    "boa ash": "Boas!",
    "boa ass": "Boas!",
}

# Variações do nome que o Whisper inventa
_NAME_RE = re.compile(
    r"\b(?:j[aá]rv[ei]s|jarbis|jarvi[sz]|charvis|jarvas)\b",
    re.IGNORECASE,
)

_GPU_ERROR_HINTS = (
    "cublas",
    "cudnn",
    "cudart",
    "nvcuda",
    "cuda",
    "out of memory",
)

_CPU_COMPUTE_TYPES = {"int8", "int8_float32", "float32", "int16"}


class SttUnavailable(Exception):
    pass


_model = None
_lock = threading.Lock()
_state = {
    "loading": False,
    "error": None,
    "model": None,
    "device": None,
    "cpu_only": False,
}
_cuda_cache = {}


# =========================================================
# ESTADO
# =========================================================

def is_installed() -> bool:

    return importlib.util.find_spec("faster_whisper") is not None


def _has_cuda() -> bool:

    if "value" not in _cuda_cache:

        try:
            import ctranslate2

            _cuda_cache["value"] = ctranslate2.get_cuda_device_count() > 0
        except Exception:
            _cuda_cache["value"] = False

    return _cuda_cache["value"]


def _plans() -> list:

    """
    Lista de (modelo, dispositivo, compute_type) por ordem de preferência.
    Se um falhar a carregar, tenta o seguinte.
    """

    device = os.environ.get("JARVIS_WHISPER_DEVICE", "auto").strip().lower()

    if _state["cpu_only"]:
        device = "cpu"
    elif device not in ("cuda", "cpu"):
        device = "cuda" if _has_cuda() else "cpu"

    model = os.environ.get("JARVIS_WHISPER_MODEL", "").strip()
    compute = os.environ.get("JARVIS_WHISPER_COMPUTE", "").strip()

    plans = []

    if device == "cuda":
        big = model or "large-v3"

        plans.append((big, "cuda", compute or "float16"))
        plans.append((big, "cuda", "int8_float16"))  # menos memória da GPU
        plans.append(("medium", "cuda", "int8_float16"))

    cpu_compute = compute if compute in _CPU_COMPUTE_TYPES else "int8"

    plans.append((model or "large-v3-turbo", "cpu", cpu_compute))
    plans.append(("small", "cpu", "int8"))

    unique = []

    for plan in plans:
        if plan not in unique:
            unique.append(plan)

    return unique


def status() -> dict:

    first = _plans()[0]

    return {
        "installed": is_installed(),
        "loaded": _model is not None,
        "loading": _state["loading"],
        "model": _state["model"] or first[0],
        "device": _state["device"] or first[1],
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

        errors = []

        try:

            for model_size, device, compute in _plans():

                try:

                    _model = WhisperModel(
                        model_size,
                        device=device,
                        compute_type=compute,
                    )

                except Exception as error:

                    errors.append(
                        f"{model_size}/{device}/{compute}: {error}"
                    )

                    print(
                        f"[stt] não consegui carregar {model_size} "
                        f"({device}, {compute}): {error}"
                    )

                    continue

                _state["error"] = None
                _state["model"] = model_size
                _state["device"] = device

                print(
                    f"[stt] modelo {model_size} carregado "
                    f"({device}, {compute})"
                )

                return _model

            _state["error"] = errors[-1] if errors else "sem modelo"

            raise SttUnavailable(
                "Não consegui carregar o modelo Whisper: "
                + " | ".join(errors)
            )

        finally:

            _state["loading"] = False


def _fallback_to_cpu():

    """A GPU falhou: descarrega o modelo e recarrega-o no CPU."""

    global _model

    with _lock:

        _state["cpu_only"] = True
        _state["error"] = None
        _model = None

    print("[stt] a GPU falhou, a passar para o CPU")

    return _load()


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


def clean_text(text: str, confident: bool = False) -> str:

    """
    Devolve '' se o texto for uma alucinação típica do Whisper e corrige
    erros conhecidos. `confident` diz se o modelo tinha confiança.
    """

    text = " ".join(text.split())

    plain = _plain(text)

    if plain in HALLUCINATIONS:
        return ""

    if plain in SOFT_HALLUCINATIONS and not confident:
        return ""

    # Com ruído, o Whisper às vezes devolve o próprio prompt
    if len(plain) >= 25 and plain in _plain(PROMPT):
        return ""

    if plain in WHOLE_FIXES:
        return WHOLE_FIXES[plain]

    return _NAME_RE.sub("Jarvis", text)


def _is_gpu_error(error: Exception) -> bool:

    message = str(error).lower()

    return any(hint in message for hint in _GPU_ERROR_HINTS)


def _run(model, path: str) -> dict:

    """Corre o modelo sobre um ficheiro de áudio."""

    options = {
        "language": LANGUAGE or None,
        "beam_size": BEAM_SIZE,
        "vad_filter": True,
        # threshold mais baixo: o VAD não corta falas curtas e suaves
        "vad_parameters": {
            "min_silence_duration_ms": 500,
            "threshold": 0.35,
        },
        "condition_on_previous_text": False,
        "initial_prompt": PROMPT,
    }

    # hotwords só existe nas versões mais recentes do faster-whisper
    if "hotwords" in inspect.signature(model.transcribe).parameters:
        options["hotwords"] = HOTWORDS

    try:

        segments, info = model.transcribe(path, **options)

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
    logprobs = []
    no_speech = []

    # O trabalho pesado acontece aqui, ao percorrer os segmentos
    for segment in segments:

        # Segmentos que parecem silêncio ou ruído
        if segment.no_speech_prob > 0.6 and segment.avg_logprob < -0.5:
            continue

        parts.append(segment.text.strip())
        logprobs.append(segment.avg_logprob)
        no_speech.append(segment.no_speech_prob)

    confident = bool(logprobs) and (
        min(logprobs) > -0.7 and max(no_speech) < 0.4
    )

    return {
        "text": " ".join(parts),
        "info": info,
        "confident": confident,
        "logprob": min(logprobs) if logprobs else None,
    }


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

            result = _run(model, handle.name)

        except RuntimeError as error:

            # CUDA em falta ou sem memória: repete no CPU
            if _state["device"] == "cuda" and _is_gpu_error(error):

                model = _fallback_to_cpu()
                result = _run(model, handle.name)

            else:

                raise

        info = result["info"]
        duration = float(info.duration)

        text = ""

        if duration >= MIN_DURATION:
            text = clean_text(result["text"], result["confident"])

        if DEBUG:

            logprob = result["logprob"]

            print(
                f"[stt] ouvi {result['text']!r} -> {text!r} "
                f"({duration:.1f}s, {_state['model']}, "
                f"logprob {logprob if logprob is None else round(logprob, 2)})"
            )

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