import asyncio

from app.agent.agent import Agent


class FakeMemory:

    def __init__(self, user_text):
        self.messages = [{"role": "user", "content": user_text}]

    def history(self):
        return self.messages


class FakeTools:

    tools = []

    def __init__(self):
        self.calls = []

    def schemas(self):
        return [{
            "type": "function",
            "function": {
                "name": "memory",
                "description": "memória",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "action": {},
                        "key": {},
                        "value": {},
                        "category": {},
                    },
                },
            },
        }]

    def execute(self, name, arguments):
        self.calls.append(dict(arguments))

        if arguments.get("action") == "save":
            return (
                f"Memória guardada com sucesso: "
                f"{arguments['key']} = {arguments['value']} [x]"
            )

        return f"Memória apagada com sucesso: {arguments.get('key')}"


class ScriptedLLM:

    """Modelo falso: cada passo do guião é uma resposta."""

    def __init__(self, script):
        self.script = list(script)
        self.seen = []

    async def decide_stream(self, messages, tools):
        self.seen.append([dict(m) for m in messages])

        step = self.script.pop(0)

        yield {
            "type": "final",
            "content": step.get("content", ""),
            "tool_calls": step.get("tool_calls", []),
        }

    async def generate(self, messages):
        return "(generate)"


def call(**arguments):
    return {"function": {"name": "memory", "arguments": arguments}}


DELETE = call(action="delete", key="comida_favorita")

SAVE = call(
    action="save",
    key="comida_favorita",
    value="sushi",
    category="preferências",
)


async def run(user_text, script):
    tools = FakeTools()
    llm = ScriptedLLM(script)
    agent = Agent(tools, llm, FakeMemory(user_text))

    events = [event async for event in agent.run_stream(user_text)]

    return events[-1], tools, llm


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


async def main():

    # A. O modelo tenta apagar, é avisado e depois guarda
    done, tools, llm = await run(
        "a minha comida preferida é sushi",
        [
            {"tool_calls": [DELETE]},
            {"tool_calls": [SAVE]},
            {"content": "Atualizei: sushi."},
        ],
    )

    check("A não apagou nada", all(c["action"] == "save" for c in tools.calls))
    check("A guardou o sushi", tools.calls[0]["value"] == "sushi")
    check("A resposta do modelo passa", done["response"] == "Atualizei: sushi.")
    check(
        "A o modelo recebeu o aviso com a chave",
        llm.seen[1][-1]["role"] == "user"
        and "comida_favorita" in llm.seen[1][-1]["content"],
    )
    check(
        "A o aviso e o delete não ficam no histórico",
        "Aviso do sistema" not in str(done["trace"])
        and "delete" not in str(done["trace"]),
    )

    # B. Tenta apagar, é avisado, mas responde sem guardar
    done, tools, _ = await run(
        "a minha comida preferida é sushi",
        [
            {"tool_calls": [DELETE]},
            {"content": "Atualizei!"},
        ],
    )

    check("B não guardou nada", tools.calls == [])
    check(
        "B a resposta diz a verdade",
        done["response"].startswith("Não alterei a memória")
        and "Atualizei" not in done["response"],
    )

    # C. O utilizador pediu para esquecer: apaga normalmente
    done, tools, _ = await run(
        "esquece a minha comida preferida",
        [
            {"tool_calls": [DELETE]},
            {"content": "Feito, esqueci."},
        ],
    )

    check("C apagou", tools.calls == [{"action": "delete", "key": "comida_favorita"}])
    check("C resposta normal", done["response"] == "Feito, esqueci.")

    # D. Insiste em apagar depois do aviso
    done, tools, _ = await run(
        "a minha comida preferida é sushi",
        [
            {"tool_calls": [DELETE]},
            {"tool_calls": [DELETE]},
            {"content": "Apaguei e guardei!"},
        ],
    )

    check("D não apagou nada", tools.calls == [])
    check(
        "D a resposta diz a verdade",
        done["response"].startswith("Não alterei a memória"),
    )

    print("\nTodos os testes passaram.")


asyncio.run(main())