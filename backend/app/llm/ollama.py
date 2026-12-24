import asyncio
import re
from collections.abc import AsyncIterator
from pathlib import Path

import httpx
from ollama import AsyncClient, ResponseError

from app.prompts.system_prompt import SYSTEM_PROMPT
from app.llm.base import BaseLLM, LLMError
from app.observability.tracing import note_tokens


# =========================================================
# CONFIGURAÇÃO
# =========================================================

# Variante "instruct": não raciocina, por isso não deixa o
# raciocínio vazar para a resposta. Se quiseres voltar ao modelo
# anterior, troca por "qwen3:4b".
DEFAULT_MODEL = "qwen3:4b-instruct"

# O modelo escolhido nas Definições fica neste ficheiro
MODEL_FILE = Path(__file__).resolve().parents[2] / "model.txt"

try:
    MODEL = MODEL_FILE.read_text(encoding="utf-8").strip() or DEFAULT_MODEL
except OSError:
    MODEL = DEFAULT_MODEL

# Tamanho do contexto. Tem de chegar para: system prompt + schemas
# das ferramentas + instruções permanentes + conversa + resposta.
# Se for pequeno demais, o Ollama corta o início (system prompt
# incluído) e o modelo "esquece" as regras e a pergunta.
# Com 15 ferramentas, o prompt de arranque já ocupa grande parte de
# 8192 tokens. Se o JARVIS ficar demasiado lento na GTX 1650, baixa
# para 10240.
NUM_CTX = 12288

# Máximo de tokens por resposta. Impede que um modelo descontrolado
# fique minutos a gerar texto.
NUM_PREDICT = 800

# Tempo máximo para perguntar ao Ollama pelos modelos instalados
HEALTH_TIMEOUT_SECONDS = 3

# Opções enviadas em todos os pedidos
OPTIONS = {
    "num_ctx": NUM_CTX,
    "num_predict": NUM_PREDICT,
}

# Só os modelos que raciocinam precisam de think=False.
# Os "instruct" não raciocinam e podem rejeitar o parâmetro.
def _extra(model: str) -> dict:

    thinks = model.startswith(("qwen3", "deepseek-r1"))

    return {"think": False} if thinks and "instruct" not in model else {}


EXTRA = _extra(MODEL)


def set_model(model: str) -> None:

    """Muda o modelo sem reiniciar o backend."""

    global MODEL, EXTRA

    MODEL_FILE.write_text(model, encoding="utf-8")

    MODEL, EXTRA = model, _extra(model)


def _clean(text: str) -> str:

    """
    Remove o raciocínio interno que alguns modelos (família Qwen3)
    deixam na resposta, mesmo com think=False.
    """

    if not text:
        return ""

    # Caso normal: <think> ... </think>
    text = re.sub(
        r"<think>.*?</think>",
        "",
        text,
        flags=re.DOTALL
    )

    # Caso visto nos testes: só aparece o </think> de fecho.
    # Tudo o que vem antes é raciocínio.
    if "</think>" in text:
        text = text.split("</think>", 1)[1]

    return text.strip()


def _report_usage(prompt_tokens):

    """
    Mostra quantos tokens o prompt ocupou e avisa quando o contexto
    está cheio (sinal de que o Ollama está a cortar o início).
    """

    if not prompt_tokens:
        return

    note_tokens(prompt_tokens)

    print(
        f"[ollama] prompt: {prompt_tokens} tokens "
        f"(contexto: {NUM_CTX})"
    )

    if prompt_tokens >= NUM_CTX * 0.95:

        print(
            "[ollama] AVISO: contexto cheio. O Ollama está a cortar "
            "o início da conversa (system prompt incluído)."
        )


def _read(item, field):

    """Lê um campo de um objeto ou de um dicionário."""

    value = getattr(item, field, None)

    if value is None and isinstance(item, dict):
        value = item.get(field)

    return value


def _installed_models(response) -> set[str]:

    """Nomes dos modelos instalados, seja qual for a versão do cliente."""

    names = set()

    for item in _read(response, "models") or []:

        for field in ("model", "name"):

            value = _read(item, field)

            if value:
                names.add(str(value))

    return names


class OllamaLLM(BaseLLM):

    def __init__(self):

        self.client = AsyncClient(
            host="http://127.0.0.1:11434"
        )


    @property
    def model(self) -> str:
        return MODEL

    def _build_messages(self, messages: list) -> list:

        """
        Prompt do sistema + conversa. Mensagens de sistema no início
        (por exemplo, as instruções permanentes do utilizador) juntam-se
        ao prompt principal, para o modelo receber um só prompt de sistema.
        """

        system = SYSTEM_PROMPT

        rest = list(messages)

        while rest and rest[0].get("role") == "system":

            extra = str(rest.pop(0).get("content") or "").strip()

            if extra:
                system = f"{system}\n\n{extra}"

        return [
            {
                "role": "system",
                "content": system,
            },
            *rest,
        ]

    # =====================================================
    # ERROS COM MENSAGEM CLARA
    # =====================================================

    def _translate(self, error: Exception) -> LLMError:

        if isinstance(error, LLMError):
            return error

        if (
            isinstance(error, ResponseError)
            and getattr(error, "status_code", None) == 404
        ):

            return LLMError(
                f"O modelo '{self.model}' não está descarregado. "
                f"Corre no terminal: ollama pull {self.model}"
            )

        text = str(error).lower()

        if (
            isinstance(
                error,
                (ConnectionError, httpx.ConnectError, httpx.ConnectTimeout)
            )
            or "connection attempts failed" in text
            or "failed to connect" in text
        ):

            return LLMError(
                "Não consegui ligar ao Ollama. Confirma que está a "
                "correr (abre a aplicação Ollama ou corre 'ollama serve')."
            )

        return LLMError(f"Erro do modelo: {error}")

    # =====================================================
    # ESTADO DO OLLAMA E DO MODELO
    # =====================================================

    async def health(self) -> dict:

        result = {
            "reachable": False,
            "model": self.model,
            "model_available": False,
        }

        try:

            response = await asyncio.wait_for(
                self.client.list(),
                timeout=HEALTH_TIMEOUT_SECONDS
            )

        except Exception:

            return result

        names = _installed_models(response)

        result["reachable"] = True

        result["model_available"] = (
            self.model in names
            or (
                ":" not in self.model
                and f"{self.model}:latest" in names
            )
        )

        return result

    # =====================================================
    # GERAR RESPOSTA NORMAL
    # =====================================================

    async def generate(
        self,
        messages: list
    ) -> str:

        try:

            response = await self.client.chat(
                model=self.model,
                messages=self._build_messages(messages),
                options=OPTIONS,
                **EXTRA,
            )

        except Exception as error:

            raise self._translate(error) from error

        _report_usage(response.get("prompt_eval_count"))

        return _clean(response["message"]["content"])

    # =====================================================
    # DECIDIR SE DEVE USAR UMA TOOL
    # =====================================================

    async def decide(
        self,
        messages: list,
        tools: list
    ):

        try:

            response = await self.client.chat(
                model=self.model,
                messages=self._build_messages(messages),
                tools=tools or None,
                options=OPTIONS,
                **EXTRA,
            )

        except Exception as error:

            raise self._translate(error) from error

        _report_usage(response.get("prompt_eval_count"))

        # Limpar o raciocínio antes de o Agent ver a resposta
        response["message"]["content"] = _clean(
            response["message"].get("content") or ""
        )

        return response

    # =====================================================
    # DECIDIR EM STREAMING
    # =====================================================

    async def decide_stream(
        self,
        messages: list,
        tools: list
    ) -> AsyncIterator[dict]:

        parts = []
        tool_calls = []
        prompt_tokens = None

        try:

            stream = await self.client.chat(
                model=self.model,
                messages=self._build_messages(messages),
                tools=tools or None,
                options=OPTIONS,
                stream=True,
                **EXTRA,
            )

            async for chunk in stream:

                message = chunk["message"]

                piece = message.get("content") or ""

                if piece:

                    parts.append(piece)

                    yield {"type": "token", "text": piece}

                for call in message.get("tool_calls") or []:

                    tool_calls.append(call)

                # Só o último pedaço traz a contagem de tokens
                value = chunk.get("prompt_eval_count")

                if value:
                    prompt_tokens = value

        except Exception as error:

            raise self._translate(error) from error

        _report_usage(prompt_tokens)

        yield {
            "type": "final",
            "content": _clean("".join(parts)),
            "tool_calls": tool_calls,
        }