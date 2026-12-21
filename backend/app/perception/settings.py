"""
Configuração do módulo de perceção.

Tudo pode ser mudado por variáveis de ambiente, sem tocar no código.
O modelo de visão é independente do modelo de conversação.

Valores por defeito pensados para uma GPU com 4 GB de VRAM
(GTX 1650): contexto e resolução reduzidos, modelo descarregado
pouco depois de usar, e tempo limite largo porque parte do modelo
corre no CPU.
"""

import os


def _read_float(name: str, default: float) -> float:

    try:
        return float(os.getenv(name, default))
    except (TypeError, ValueError):
        return float(default)


def _read_int(name: str, default: int) -> int:

    try:
        return int(os.getenv(name, default))
    except (TypeError, ValueError):
        return int(default)


# Ollama (o mesmo servidor local que o resto do JARVIS usa)
OLLAMA_HOST = os.getenv("JARVIS_OLLAMA_HOST", "http://127.0.0.1:11434")

# Modelo de visão (independente do modelo de conversação)
VISION_MODEL = os.getenv("JARVIS_VISION_MODEL", "qwen2.5vl:3b")

# Tempo máximo para uma análise, em segundos
VISION_TIMEOUT_SECONDS = _read_float("JARVIS_VISION_TIMEOUT", 240)

# Quanto tempo o modelo fica carregado depois de uma análise.
# Curto, para libertar VRAM para o modelo de conversação.
VISION_KEEP_ALIVE = os.getenv("JARVIS_VISION_KEEP_ALIVE", "30s")

# Contexto e tamanho máximo da resposta do modelo de visão
VISION_NUM_CTX = _read_int("JARVIS_VISION_NUM_CTX", 4096)
VISION_MAX_TOKENS = _read_int("JARVIS_VISION_MAX_TOKENS", 500)

# Tempo máximo para perguntar ao Ollama se o modelo existe
HEALTH_TIMEOUT_SECONDS = _read_float("JARVIS_VISION_HEALTH_TIMEOUT", 5)

# Limites das imagens
MAX_IMAGE_BYTES = _read_int("JARVIS_MAX_IMAGE_BYTES", 10 * 1024 * 1024)
MAX_INPUT_PIXELS = _read_int("JARVIS_MAX_INPUT_PIXELS", 40_000_000)
MAX_IMAGE_SIDE = _read_int("JARVIS_MAX_IMAGE_SIDE", 1280)

# Tamanho máximo da pergunta, em caracteres
MAX_QUESTION_CHARS = 2000

# ---------------------------------------------------------
# Visão do ecrã
# ---------------------------------------------------------

# Idade máxima da captura para ser analisada (segundos).
# Mais velha do que isto, é recusada: não se descreve um ecrã antigo
# como se fosse o atual.
SCREEN_FRAME_MAX_AGE_SECONDS = _read_float("JARVIS_SCREEN_FRAME_MAX_AGE", 30)

# Se o browser deixar de enviar capturas durante este tempo (por exemplo,
# o separador fechou), a autorização termina sozinha.
SCREEN_INACTIVITY_SECONDS = _read_float("JARVIS_SCREEN_INACTIVITY", 90)

# Tamanho máximo do texto devolvido ao Agent
MAX_ANALYSIS_TEXT_CHARS = _read_int("JARVIS_MAX_ANALYSIS_CHARS", 3000)

# Tamanho máximo da pergunta que a ferramenta aceita
MAX_TOOL_QUESTION_CHARS = 500