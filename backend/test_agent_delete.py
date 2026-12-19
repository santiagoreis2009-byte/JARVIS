import asyncio

from app.agent.agent import Agent, DELETE_NOT_DONE_NOTE
from app.memory.instructions import find_instruction_key, resolve_instruction_key


class FakeMemory:

    def __init__(self, user_text, saved):
        self.messages = [{"role": "user", "content": user_text}]
        self.saved = saved

    def history(self):
        return self.messages

    def get_all_memories(self):
        return list(self.saved)


class FakeTools:

    """Responde como a ferramenta de memória a sério."""

    tools = []

    def __init__(self, saved):
        self.saved = saved
        self.calls = []

    def schemas(self):
        return [{"type": "function", "function": {"name": "memory", "description": "m",
                 "parameters": {"type": "object", "properties": {
                     "action": {}, "key": {}, "value": {}, "category": {}, "query": {}}}}}]

    def execute(self, name, arguments):
        self.calls.append(dict(arguments))
        key = arguments.get("key")
        if arguments.get("action") == "delete":
            if any(k == key for _c, k, _v in self.saved):
                return f"Memória apagada com sucesso: {key}"
            return f"Não encontrei a memória '{key}' para apagar."
        return "ok"


class ScriptedLLM:

    def __init__(self, script):
        self.script = list(script)
        self.seen = []

    async def decide_stream(self, messages, tools):
        self.seen.append([dict(m) for m in messages])
        step = self.script.pop(0)
        yield {"type": "final", "content": step.get("content", ""), "tool_calls": step.get("tool_calls", [])}

    async def generate(self, messages):
        return "(generate)"


def call(**arguments):
    return {"function": {"name": "memory", "arguments": arguments}}


async def run(user_text, script, saved):
    tools = FakeTools(saved)
    llm = ScriptedLLM(script)
    agent = Agent(tools, llm, FakeMemory(user_text, saved))
    events = [e async for e in agent.run_stream(user_text)]
    ends = [e for e in events if e["type"] == "tool_end"]
    return events[-1], tools, llm, ends


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


RULE = ("instruções", "regra_tratamento", "Trata o utilizador apenas por Sr.")
FACTS = [("identidade", "nome", "Santiago"), ("preferências", "animal_favorito", "cão")]

# ---------------------------------------------------------
# Procura de uma regra pelo nome
# ---------------------------------------------------------

memories = [RULE] + FACTS

for text in ["tratamento", "Tratamento", "regra_tratamento", "Regra Tratamento",
             "Regra do tratamento", "a regra do tratamento", "regras do tratamento"]:
    check(f"1 acha a regra com {text!r}", find_instruction_key(memories, text) == "regra_tratamento")

for text in ["estilo", "", "nome", "tratamento sr"]:
    check(f"1 não acha nada com {text!r}", find_instruction_key(memories, text) is None)

two = [RULE, ("instruções", "regra_tratamento_formal", "Usa 'o Senhor'.")]
check("1 com duas candidatas não adivinha", find_instruction_key(two, "formal tratamento") == "regra_tratamento_formal" and find_instruction_key(two, "regra") is None)

clash = [("identidade", "nome", "Santiago"), ("instruções", "regra_nome", "Chama-me Chefe.")]
check("2 existe um facto 'nome': não se mexe", resolve_instruction_key(clash, "nome") is None)
check("2 mas pelo nome completo da regra, sim", resolve_instruction_key(clash, "regra_nome") == "regra_nome")


async def main():

    # -----------------------------------------------------
    # A. O caso do ecrã: o modelo apaga com a chave "tratamento"
    # -----------------------------------------------------
    saved = [RULE] + FACTS
    done, tools, llm, ends = await run("apaga a regra do tratamento", [
        {"tool_calls": [call(action="delete", key="tratamento")]},
        {"content": "Feito, Sr."},
    ], saved)
    check("A apaga a regra certa", tools.calls == [{"action": "delete", "key": "regra_tratamento", "category": "instruções"}])
    check("A o cartão diz que correu bem", ends[0]["ok"] is True)
    check("A resposta intacta", done["response"] == "Feito, Sr.")

    done, tools, llm, ends = await run("apaga Regra do tratamento", [
        {"tool_calls": [call(action="delete", key="Regra do tratamento", category="preferências")]},
        {"content": "Feito."},
    ], saved)
    check("A2 mesmo com a categoria errada e a chave 'Regra do tratamento'", tools.calls[0]["key"] == "regra_tratamento" and tools.calls[0]["category"] == "instruções")

    # Um facto continua a ser um facto
    done, tools, llm, ends = await run("esquece o meu animal favorito", [
        {"tool_calls": [call(action="delete", key="animal_favorito", category="preferências")]},
        {"content": "Esquecido."},
    ], saved)
    check("A3 factos não são mexidos", tools.calls == [{"action": "delete", "key": "animal_favorito", "category": "preferências"}])

    clash_saved = [("identidade", "nome", "Santiago"), ("instruções", "regra_nome", "Chama-me Chefe.")]
    done, tools, llm, ends = await run("esquece o meu nome", [
        {"tool_calls": [call(action="delete", key="nome")]},
        {"content": "Esquecido."},
    ], clash_saved)
    check("A4 com um facto e uma regra 'nome', apaga o facto", tools.calls == [{"action": "delete", "key": "nome"}])

    # -----------------------------------------------------
    # B. O cartão não diz "feito" quando nada foi apagado
    # -----------------------------------------------------
    done, tools, llm, ends = await run("esquece a minha cor favorita", [
        {"tool_calls": [call(action="delete", key="cor_favorita")]},
        {"content": "Não tenho isso guardado."},
    ], FACTS)
    check("B apagar o que não existe: o cartão falha", ends[0]["ok"] is False)
    check("B sem aviso extra (o modelo tentou)", len(llm.seen) == 2 and done["response"] == "Não tenho isso guardado.")

    # -----------------------------------------------------
    # C. Diz "feito" sem chamar a ferramenta
    # -----------------------------------------------------
    done, tools, llm, ends = await run("esquece a regra do tratamento", [
        {"content": "Feito, Sr."},
        {"tool_calls": [call(action="delete", key="tratamento")]},
        {"content": "Feito, Sr. A regra foi removida."},
    ], saved)
    check("C avisado, apagou mesmo", tools.calls == [{"action": "delete", "key": "regra_tratamento", "category": "instruções"}])
    check("C o modelo recebeu o aviso", "não chamaste a ferramenta" in llm.seen[1][-1]["content"])
    check("C resposta final sem nota", done["response"] == "Feito, Sr. A regra foi removida.")
    check("C a resposta rejeitada e o aviso não ficam no histórico", "Aviso do sistema" not in str(done["trace"]) and "Feito, Sr." not in str(done["trace"][:1]))

    # -----------------------------------------------------
    # D. Continua sem tentar: a resposta diz a verdade
    # -----------------------------------------------------
    done, tools, llm, ends = await run("esquece a regra do tratamento", [
        {"content": "Feito, Sr."},
        {"content": "Feito, Sr. Removida."},
    ], saved)
    check("D nada apagado", tools.calls == [])
    check("D a resposta avisa", done["response"] == "Feito, Sr. Removida." + DELETE_NOT_DONE_NOTE)

    # -----------------------------------------------------
    # E. Pedidos que não são para apagar não são tocados
    # -----------------------------------------------------
    done, tools, llm, ends = await run("boas", [{"content": "Boas, Sr."}], saved)
    check("E sem avisos", len(llm.seen) == 1 and done["response"] == "Boas, Sr.")

    done, tools, llm, ends = await run("não te esqueças do meu aniversário", [{"content": "Não esqueço."}], saved)
    check("E 'não te esqueças' é para guardar, não para apagar", len(llm.seen) == 1)

    print("\nTodos os testes passaram.")


asyncio.run(main())