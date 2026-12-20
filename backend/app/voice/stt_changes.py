# Alterações para backend/app/voice/stt.py
# (não é para correr este ficheiro: copia cada bloco para o stt.py)
#
# O índice do Graphify não guarda as constantes do topo do stt.py, por isso
# estas ficam como "troca o valor existente pelo nome". Se alguma já vem do
# config.py ou de variáveis de ambiente, muda lá.


# ═══════════════════════════════════════════════════════════════════════
# 1) CONSTANTES (topo do stt.py): troca os valores que já existem.
#    As que não existirem, acrescenta.
# ═══════════════════════════════════════════════════════════════════════

# Modelo: o maior ganho em palavras curtas como "boas" vem daqui.
#   large-v3   -> o mais preciso (GPU com ~4 GB de VRAM livres, float16)
#   medium     -> bom e mais leve (~2 GB; também aguenta CPU com "int8")
#   small      -> o mínimo aceitável
# (o large-v3-turbo é mais rápido, mas um pouco menos preciso)
MODEL_SIZE = "large-v3"

# Mantém o teu DEVICE / COMPUTE_TYPE se já funcionam.
# GPU NVIDIA: "cuda" + "float16".  CPU: "cpu" + "int8".
DEVICE = "cuda"
COMPUTE_TYPE = "float16"

LANGUAGE = "pt"

# Aceita falas curtas (uma palavra como "boas" dura uns 0,4 s)
MIN_DURATION = 0.3

BEAM_SIZE = 5

# Contexto para o Whisper. Mantém-no CURTO e sem listas de frases:
# a versão anterior listava "Boa noite", "Bom dia"... e isso empurra o
# modelo para essas frases quando ouve uma palavra curta como "boas".
PROMPT = "Conversa em português de Portugal com o assistente Jarvis."

# Palavras que o modelo deve preferir quando duvida
HOTWORDS = "Jarvis Boas"


# ═══════════════════════════════════════════════════════════════════════
# 2) clean_text: substitui a função inteira
#    Acrescenta, por baixo de "def _plain", estas duas constantes:
# ═══════════════════════════════════════════════════════════════════════

# Fala inteira que o Whisper costuma ouvir mal -> o que o utilizador disse
_WHOLE_FIXES = {
    "bois": "Boas!",
    "boi": "Boas!",
    "boais": "Boas!",
    "boaz": "Boas!",
    "boa ash": "Boas!",
    "boa as": "Boas!",
    "boa ass": "Boas!",
    "boa ace": "Boas!",
}

# Variações do nome (Jarvis) que o Whisper inventa
_NAME_RE = re.compile(
    r"\b(?:j[aá]rv[ei]s|jarbis|jarvi[sz]|charvis|jarvas)\b",
    re.IGNORECASE,
)


def clean_text(text: str) -> str:

    """Devolve '' se o texto for uma alucinação típica do Whisper."""

    text = " ".join(text.split())

    plain = _plain(text)

    if plain in HALLUCINATIONS:
        return ""

    # Com ruído, o Whisper às vezes devolve o próprio prompt
    if len(plain) >= 25 and plain in _plain(PROMPT):
        return ""

    if plain in _WHOLE_FIXES:
        return _WHOLE_FIXES[plain]

    return _NAME_RE.sub("Jarvis", text)


# ═══════════════════════════════════════════════════════════════════════
# 3) transcribe_bytes: substitui a função inteira
# ═══════════════════════════════════════════════════════════════════════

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

        options = {
            "language": LANGUAGE or None,
            "beam_size": BEAM_SIZE,
            "vad_filter": True,
            # threshold mais baixo: não deixa o VAD cortar falas curtas
            "vad_parameters": {
                "min_silence_duration_ms": 500,
                "threshold": 0.35,
            },
            "condition_on_previous_text": False,
            "initial_prompt": PROMPT,
        }

        # hotwords só existe nas versões recentes do faster-whisper
        import inspect

        if "hotwords" in inspect.signature(model.transcribe).parameters:
            options["hotwords"] = HOTWORDS

        try:

            segments, info = model.transcribe(handle.name, **options)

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