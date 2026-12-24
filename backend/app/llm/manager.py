from collections.abc import AsyncIterator

from app.llm.base import BaseLLM
from app.observability.tracing import span


class LLMManager:

    def __init__(self, provider: BaseLLM):

        self.provider = provider

    def _span(self, name: str, messages: list):

        return span(
            "llm",
            name,
            model=getattr(self.provider, "model", type(self.provider).__name__),
            messages=len(messages),
        )

    async def generate(self, messages: list) -> str:

        with self._span("gerar", messages):
            return await self.provider.generate(messages)

    async def decide(self, messages: list, tools: list):

        with self._span("decidir", messages):
            return await self.provider.decide(
                messages,
                tools
            )

    async def decide_stream(
        self,
        messages: list,
        tools: list
    ) -> AsyncIterator[dict]:

        with self._span("decidir", messages) as step:

            async for chunk in self.provider.decide_stream(
                messages,
                tools
            ):

                if chunk["type"] == "final":
                    step["tool_calls"] = len(chunk.get("tool_calls") or [])

                yield chunk

    async def health(self) -> dict:

        check = getattr(self.provider, "health", None)

        if check is None:

            return {
                "reachable": True,
                "model": "",
                "model_available": True,
            }

        return await check()