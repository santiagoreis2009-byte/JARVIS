from app.llm.base import BaseLLM


class MockLLM(BaseLLM):

    async def generate(self, prompt: str) -> str:

        return f"[Mock LLM] Recebi: {prompt}"