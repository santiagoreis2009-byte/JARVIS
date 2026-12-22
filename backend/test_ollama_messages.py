import sys, types
from unittest import mock

# O pacote ollama e o httpx não são precisos para este teste
ollama = types.ModuleType("ollama")
class AsyncClient:
    def __init__(self, *a, **k): pass
class ResponseError(Exception): pass
ollama.AsyncClient, ollama.ResponseError = AsyncClient, ResponseError

httpx = types.ModuleType("httpx")
class ConnectError(Exception): pass
class ConnectTimeout(Exception): pass
httpx.ConnectError, httpx.ConnectTimeout = ConnectError, ConnectTimeout

# Os módulos falsos só existem durante o import: depois são repostos, para
# não estragarem os outros testes
with mock.patch.dict(sys.modules, {"ollama": ollama, "httpx": httpx}):
    from app.llm.ollama import OllamaLLM
    from app.prompts.system_prompt import SYSTEM_PROMPT


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


llm = OllamaLLM()

out = llm._build_messages([{"role": "user", "content": "boas"}])
check("1 sem instruções: prompt + conversa", out == [{"role": "system", "content": SYSTEM_PROMPT}, {"role": "user", "content": "boas"}])

out = llm._build_messages([
    {"role": "system", "content": "INSTRUÇÕES PERMANENTES\n- Trata por Sr."},
    {"role": "user", "content": "boas"},
])
check("2 só um prompt de sistema", [m["role"] for m in out] == ["system", "user"])
check("2 o prompt principal vem primeiro", out[0]["content"].startswith(SYSTEM_PROMPT))
check("2 as instruções vêm no fim do prompt", out[0]["content"].endswith("- Trata por Sr."))

out = llm._build_messages([
    {"role": "system", "content": "   "},
    {"role": "user", "content": "boas"},
])
check("3 mensagem de sistema vazia é ignorada", out[0]["content"] == SYSTEM_PROMPT and len(out) == 2)

msgs = [{"role": "system", "content": "x"}, {"role": "user", "content": "boas"}]
llm._build_messages(msgs)
check("4 não altera a lista original", len(msgs) == 2)

print("\nTodos os testes passaram.")