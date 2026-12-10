from abc import ABC, abstractmethod
from collections.abc import AsyncIterator


class LLMError(RuntimeError):

    """
    Erro do fornecedor de IA, com uma mensagem pensada para o
    utilizador (por exemplo: "O Ollama não está a correr").
    """


class BaseLLM(ABC):

    @abstractmethod
    async def generate(self, messages: list) -> str:
        pass

    @abstractmethod
    async def decide(self, messages: list, tools: list):
        pass

    async def decide_stream(
        self,
        messages: list,
        tools: list
    ) -> AsyncIterator[dict]:

        """
        Versão em streaming do decide().

        Emite:
          {"type": "token", "text": "..."}            (zero ou mais)
          {"type": "final", "content": "...",
           "tool_calls": [...]}                       (sempre, no fim)

        Implementação por defeito: usa decide() e emite tudo de uma vez.
        Os providers com streaming real (Ollama) fazem override.
        """

        response = await self.decide(messages, tools)

        message = response["message"]

        content = message.get("content") or ""

        if content:
            yield {"type": "token", "text": content}

        yield {
            "type": "final",
            "content": content,
            "tool_calls": message.get("tool_calls") or [],
        }

    async def health(self) -> dict:

        """
        Estado do fornecedor. Por defeito assume que está tudo bem
        (útil para o MockLLM). O Ollama faz override.
        """

        return {
            "reachable": True,
            "model": "",
            "model_available": True,
        }