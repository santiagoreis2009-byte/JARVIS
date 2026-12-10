from collections.abc import AsyncIterator

from app.llm.base import BaseLLM


class LLMManager:

    def __init__(self, provider: BaseLLM):

        self.provider = provider

    async def generate(self, messages: list) -> str:

        return await self.provider.generate(messages)

    async def decide(self, messages: list, tools: list):

        return await self.provider.decide(
            messages,
            tools
        )

    async def decide_stream(
        self,
        messages: list,
        tools: list
    ) -> AsyncIterator[dict]:

        async for chunk in self.provider.decide_stream(
            messages,
            tools
        ):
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