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
                        "query": {},
                    },
                },
            },
        }]

    def execute(self, name, arguments):
        self.calls.append(dict(arguments))

        if arguments.get("action") == "save":
            return (
                "Memória guardada com sucesso: "
                f"{arguments['key']} = {arguments['value']} [x]"
            )

        return "Memórias relacionadas com 'quarto':\n[preferências] cor_quarto = rosa"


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


SAVE = call(
    action="save",
    key="cor_quarto",
    value="rosa",
    category="preferências",
)

SEARCH = call(action="search", query="quarto")

LEAKED = "Guardado:\naction = save\nkey = cor_quarto\nvalue = rosa"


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

    # A. Escreve os parâmetros como texto, é avisado e chama a ferramenta
    done, tools, llm = await run(
        "o meu quarto é rosa",
        [
            {"content": LEAKED},
            {"tool_calls": [SAVE]},
            {"content": "Guardei: o teu quarto é rosa."},
        ],
    )

    check("A guardou mesmo", [c["action"] for c in tools.calls] == ["save"])
    check("A resposta final é a boa", done["response"] == "Guardei: o teu quarto é rosa.")
    check(
        "A o modelo recebeu o aviso",
        llm.seen[1][-1]["role"] == "user"
        and "Aviso do sistema" in llm.seen[1][-1]["content"],
    )
    check(
        "A a resposta rejeitada e o aviso não ficam no histórico",
        "action = save" not in str(done["trace"])
        and "Aviso do sistema" not in str(done["trace"]),
    )

    # B. Insiste em escrever os parâmetros
    done, tools, _ = await run(
        "o meu quarto é rosa",
        [
            {"content": LEAKED},
            {"content": LEAKED},
        ],
    )

    check("B não guardou nada", tools.calls == [])
    check(
        "B não deixa passar a confirmação falsa",
        done["response"].startswith("Não consegui guardar"),
    )

    # C. Diz "não tenho" sem consultar a memória
    done, tools, _ = await run(
        "qual a cor do meu quarto?",
        [
            {"content": "Não tenho informação sobre isso."},
            {"tool_calls": [SEARCH]},
            {"content": "A tua cor de quarto é rosa."},
        ],
    )

    check("C pesquisou a memória", [c["action"] for c in tools.calls] == ["search"])
    check("C resposta final", done["response"] == "A tua cor de quarto é rosa.")

    # D. Pergunta sobre o JARVIS: não é corrigida
    done, tools, llm = await run(
        "qual o teu nome?",
        [{"content": "O meu nome é JARVIS."}],
    )

    check("D sem correções", tools.calls == [] and len(llm.seen) == 1)
    check("D resposta intacta", done["response"] == "O meu nome é JARVIS.")

    # E. Já consultou a memória e não havia nada: não é corrigida
    done, tools, llm = await run(
        "qual a cor do meu quarto?",
        [
            {"tool_calls": [SEARCH]},
            {"content": "Não tenho essa informação guardada."},
        ],
    )

    check("E sem aviso extra", len(llm.seen) == 2)
    check("E resposta intacta", done["response"] == "Não tenho essa informação guardada.")

    print("\nTodos os testes passaram.")


asyncio.run(main())