"""
Texto -> voz do JARVIS.

Motores (JARVIS_TTS_ENGINE = auto | edge | piper):
  edge   Voz neural da Microsoft "Duarte" (português de Portugal, masculina).
         A melhor qualidade. Precisa de internet:  pip install edge-tts
  piper  Voz local "tugão" (offline). Precisa de  pip install piper-tts
         e do modelo em backend/models/piper/ (ver instruções).
  auto   (por omissão) usa o edge e, se não houver internet ou não estiver
         instalado, passa para o piper.

Efeito JARVIS (VOICE_FX): voz mais grave, com um leve eco metálico, como
os assistentes dos filmes. Põe VOICE_FX = "off" para a voz sem efeitos.

Afinação: tudo no bloco "Ajustes" aqui em baixo.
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

ENGINE = os.getenv("JARVIS_TTS_ENGINE", "auto").strip().lower()

# Efeito JARVIS: "light" | "off"
VOICE_FX = os.getenv("JARVIS_VOICE_FX", "light").strip().lower()

# Voz online (edge-tts)
EDGE_VOICE = "pt-PT-DuarteNeural"
EDGE_PITCH_HZ = -10    # negativo = mais grave
EDGE_RATE_OFFSET = -5  # em %, soma-se à velocidade escolhida no ecrã

# Voz local (Piper)
MODELS_DIR = Path(__file__).resolve().parents[2] / "models" / "piper"
PIPER_MODEL = Path(
    os.getenv("JARVIS_PIPER_MODEL", str(MODELS_DIR / "pt_PT-tugao-medium.onnx"))
)
PIPER_VOICE_NAME = "tugão (pt-PT)"
LENGTH_SCALE = 1.1   # >1 mais devagar e calmo, <1 mais rápido
NOISE_SCALE = 0.55   # variação do tom (menos = mais firme)
NOISE_W_SCALE = 0.7  # variação do ritmo

# Efeito JARVIS
FX_BASS_BOOST = 0.30                        # reforço de graves (0 = nenhum)
FX_BASS_HZ = 220.0                          # até onde vão os graves
FX_ECHOES = ((0.030, 0.14), (0.075, 0.07))  # (atraso em s, volume)
FX_PEAK = 0.89                              # volume final (1.0 = máximo)

EDGE_TIMEOUT_S = 25
MAX_CHARS = 600
CACHE_SIZE = 64


class TtsUnavailable(Exception):
    pass


_voice = None
_load_lock = threading.Lock()
_synth_lock = threading.Lock()
_state = {"loading": False, "error": None}

# Frases repetidas (cumprimentos...) saem logo da memória
_cache: "OrderedDict[tuple, tuple]" = OrderedDict()


# ── Estado ───────────────────────────────────────────────────────────────

def _has(module: str) -> bool:
    return importlib.util.find_spec(module) is not None


def _edge_ready() -> bool:
    return _has("edge_tts")


def _piper_ready() -> bool:
    return (_has("piper_tts") or _has("piper")) and PIPER_MODEL.exists()


def _engines() -> list:

    """Motores disponíveis, por ordem de preferência."""

    order = ["piper"] if ENGINE == "piper" else ["edge", "piper"]

    ready = {"edge": _edge_ready, "piper": _piper_ready}

    return [name for name in order if ready[name]()]


def _problem() -> str:

    if ENGINE == "piper":

        if not (_has("piper_tts") or _has("piper")):
            return "Falta instalar: pip install piper-tts"

        return f"Falta o modelo de voz: {PIPER_MODEL}"

    return (
        "Falta instalar a voz: pip install edge-tts "
        "(ou o piper-tts com o modelo em backend/models/piper)"
    )


def is_installed() -> bool:
    return len(_engines()) > 0


def status() -> dict:

    engines = _engines()
    engine = engines[0] if engines else ENGINE

    return {
        "installed": len(engines) > 0,
        "engine": engine,
        "voice": EDGE_VOICE if engine == "edge" else PIPER_VOICE_NAME,
        "loaded": engine != "piper" or _voice is not None,
        "loading": _state["loading"],
        "error": None if engines else (_state["error"] or _problem()),
    }


# ── Piper ────────────────────────────────────────────────────────────────

def _piper_module():

    try:
        import piper_tts as module
    except ImportError:
        import piper as module

    if not hasattr(module, "SynthesisConfig"):
        raise TtsUnavailable(
            "O piper-tts é antigo. Corre: pip install -U piper-tts"
        )

    return module


def _load_piper():

    global _voice

    with _load_lock:

        if _voice is not None:
            return _voice

        _state["loading"] = True

        try:

            _voice = _piper_module().PiperVoice.load(str(PIPER_MODEL))
            _state["error"] = None

        except TtsUnavailable:
            raise

        except Exception as error:

            _state["error"] = str(error)

            raise TtsUnavailable(f"Não consegui carregar a voz: {error}")

        finally:
            _state["loading"] = False

        return _voice


def warmup_async():

    """Carrega a voz local em segundo plano (a primeira frase sai mais depressa)."""

    if _voice is not None or _state["loading"] or not _piper_ready():
        return

    def work():
        try:
            _load_piper()
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _piper_wav(text: str, rate: float) -> tuple:

    module = _piper_module()
    voice = _load_piper()

    config = module.SynthesisConfig(
        length_scale=LENGTH_SCALE / rate,
        noise_scale=NOISE_SCALE,
        noise_w_scale=NOISE_W_SCALE,
    )

    buffer = io.BytesIO()

    with _synth_lock:

        wav_file = wave.open(buffer, "wb")

        try:
            voice.synthesize_wav(text, wav_file, syn_config=config)
        finally:
            # Se a síntese falhou, fechar um WAV vazio dá outro erro que
            # esconderia a causa verdadeira
            try:
                wav_file.close()
            except wave.Error:
                pass

    return buffer.getvalue(), "audio/wav"


# ── Voz online (edge-tts) ────────────────────────────────────────────────

async def _edge_mp3(text: str, rate: float) -> tuple:

    import edge_tts

    percent = round((rate - 1.0) * 100) + EDGE_RATE_OFFSET

    communicate = edge_tts.Communicate(
        text,
        EDGE_VOICE,
        rate=f"{percent:+d}%",
        pitch=f"{EDGE_PITCH_HZ:+d}Hz",
    )

    async def collect() -> bytes:

        parts = []

        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                parts.append(chunk["data"])

        return b"".join(parts)

    audio = await asyncio.wait_for(collect(), timeout=EDGE_TIMEOUT_S)

    if not audio:
        raise RuntimeError("a voz online não devolveu áudio")

    return audio, "audio/mpeg"


# ── Efeito JARVIS ────────────────────────────────────────────────────────

def _decode(audio: bytes, mime: str) -> tuple:

    """Áudio -> (amostras float32 mono em [-1, 1], taxa de amostragem)."""

    import numpy as np

    if mime == "audio/wav":

        with wave.open(io.BytesIO(audio), "rb") as wav_file:

            if wav_file.getsampwidth() != 2:
                raise ValueError("WAV não é de 16 bits")

            rate = wav_file.getframerate()
            channels = wav_file.getnchannels()
            raw = wav_file.readframes(wav_file.getnframes())

        samples = np.frombuffer(raw, dtype=np.int16).astype(np.float32)

        if channels > 1:
            samples = samples.reshape(-1, channels).mean(axis=1)

        return samples / 32768.0, rate

    import av

    container = av.open(io.BytesIO(audio))

    try:

        stream = container.streams.audio[0]
        resampler = av.AudioResampler(format="s16", layout="mono", rate=24000)
        parts = []

        for frame in container.decode(stream):
            for converted in resampler.resample(frame):
                parts.append(converted.to_ndarray().reshape(-1))

        for converted in resampler.resample(None):
            parts.append(converted.to_ndarray().reshape(-1))

    finally:
        container.close()

    if not parts:
        raise ValueError("áudio vazio")

    samples = np.concatenate(parts).astype(np.float32)

    return samples / 32768.0, 24000


def _apply_fx(samples, rate: int):

    import numpy as np

    samples = samples - samples.mean()

    # Espaço no fim para o eco não ser cortado
    tail = int(rate * (max(delay for delay, _ in FX_ECHOES) + 0.08))
    padded = np.concatenate([samples, np.zeros(tail, dtype=np.float32)])

    # Reforço de graves (voz mais grave e "cheia")
    spectrum = np.fft.rfft(padded)
    freqs = np.fft.rfftfreq(len(padded), 1.0 / rate)
    gain = 1.0 + FX_BASS_BOOST / (1.0 + (freqs / FX_BASS_HZ) ** 2)
    shaped = np.fft.irfft(spectrum * gain, len(padded)).astype(np.float32)

    # Eco curto e metálico
    out = shaped.copy()

    for delay, volume in FX_ECHOES:

        shift = int(rate * delay)

        if 0 < shift < len(shaped):
            out[shift:] += volume * shaped[:-shift]

    # Volume igual em todas as frases
    peak = float(np.max(np.abs(out)))

    if peak > 0:
        out = out * (FX_PEAK / peak)

    return out


def _wav_bytes(samples, rate: int) -> bytes:

    import numpy as np

    pcm = (np.clip(samples, -1.0, 1.0) * 32767.0).astype(np.int16)

    buffer = io.BytesIO()

    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)
        wav_file.setsampwidth(2)
        wav_file.setframerate(rate)
        wav_file.writeframes(pcm.tobytes())

    return buffer.getvalue()


def _style(audio: bytes, mime: str) -> tuple:

    """Aplica o efeito JARVIS. Se algo falhar, devolve o áudio original."""

    if VOICE_FX in ("off", "0", "no", "false", ""):
        return audio, mime

    try:

        samples, rate = _decode(audio, mime)

        return _wav_bytes(_apply_fx(samples, rate), rate), "audio/wav"

    except Exception as error:

        print(f"[tts] sem efeito de voz ({error})")

        return audio, mime


# ── API do módulo ────────────────────────────────────────────────────────

async def synthesize(text: str, rate: float = 1.0) -> tuple:

    """Devolve (áudio, tipo MIME)."""

    text = " ".join(text.split())[:MAX_CHARS]

    if not text:
        raise TtsUnavailable("Texto vazio.")

    engines = _engines()

    if not engines:
        raise TtsUnavailable(_problem())

    rate = min(1.6, max(0.6, rate))

    key = (engines[0], VOICE_FX, text, round(rate, 2))

    cached = _cache.get(key)

    if cached is not None:
        _cache.move_to_end(key)
        return cached

    last_error = None

    for engine in engines:

        try:

            if engine == "edge":
                audio, mime = await _edge_mp3(text, rate)
            else:
                audio, mime = await asyncio.to_thread(_piper_wav, text, rate)

        except Exception as error:

            last_error = error

            print(f"[tts] {engine} falhou ({error})")

            continue

        result = await asyncio.to_thread(_style, audio, mime)

        _cache[key] = result

        while len(_cache) > CACHE_SIZE:
            _cache.popitem(last=False)

        return result

    raise TtsUnavailable(f"Erro a gerar a voz: {last_error}")