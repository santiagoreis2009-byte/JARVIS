import asyncio
import os
from unittest import mock

from app.agent.agent import Agent, INSTRUCTION_NOT_SAVED_NOTE


class FakeMemory:

    def __init__(self, user_text, saved=None, broken=False):
        self.messages = [{"role": "user", "content": user_text}]
        self.saved = saved or []
        self.broken = broken

    def history(self):
        return self.messages

    def get_all_memories(self):
        if self.broken:
            raise RuntimeError("base de dados indisponível")
        return self.saved


class FakeTools:

    tools = []

    def __init__(self):
        self.calls = []

    def schemas(self):
        return [{"type": "function", "function": {"name": "memory", "description": "m",
                 "parameters": {"type": "object", "properties": {
                     "action": {}, "key": {}, "value": {}, "category": {}, "query": {}}}}}]

    def execute(self, name, arguments):
        self.calls.append(dict(arguments))
        action = arguments.get("action")
        if action == "save":
            return f"Memória guardada com sucesso: {arguments['key']} = {arguments['value']} [{arguments.get('category')}]"
        if action == "delete":
            return f"Memória apagada com sucesso: {arguments.get('key')}"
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


async def run(user_text, script, saved=None, broken=False):
    tools = FakeTools()
    llm = ScriptedLLM(script)
    agent = Agent(tools, llm, FakeMemory(user_text, saved, broken))
    events = [e async for e in agent.run_stream(user_text)]
    return events[-1], tools, llm


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


SR = [("instruções", "regra_tratamento", "Trata o utilizador apenas por Sr.")]


async def main():

    # A. As instruções guardadas entram no prompt, como mensagem do sistema
    done, tools, llm = await run("boas", [{"content": "Boas, Sr."}], saved=SR + [("geral", "nome", "Santiago")])
    first = llm.seen[0][0]
    check("A a primeira mensagem é do sistema", first["role"] == "system")
    check("A tem a instrução", "Trata o utilizador apenas por Sr." in first["content"])
    check("A não tem factos", "Santiago" not in first["content"])
    check("A a pergunta do utilizador vem a seguir", llm.seen[0][1] == {"role": "user", "content": "boas"})
    check("A não fica no histórico (rasto)", all(m["role"] != "system" for m in done["trace"]))
    check("A resposta normal", done["response"] == "Boas, Sr.")

    # B. Sem instruções, não há mensagem do sistema
    done, tools, llm = await run("boas", [{"content": "Boas!"}], saved=[("geral", "nome", "Santiago")])
    check("B sem instruções, sem mensagem do sistema", llm.seen[0][0]["role"] == "user")

    # C. Memória avariada: continua sem instruções
    done, tools, llm = await run("boas", [{"content": "Boas!"}], broken=True)
    check("C memória avariada não impede a resposta", done["response"] == "Boas!" and llm.seen[0][0]["role"] == "user")

    # D. Dá uma regra, o modelo responde sem guardar, é avisado e guarda
    text = "apartir de agora chamas me so de sr"
    done, tools, llm = await run(text, [
        {"content": "Claro, Sr."},
        {"tool_calls": [call(action="save", key="nome", value="Trata o utilizador por Sr.", category="instrucoes")]},
        {"content": "Feito, Sr."},
    ])
    check("D guardou uma vez", len(tools.calls) == 1)
    check("D categoria corrigida (com acentos)", tools.calls[0]["category"] == "instruções")
    check("D chave com prefixo: não colide com o facto 'nome'", tools.calls[0]["key"] == "regra_nome")
    check("D o modelo recebeu o aviso", "instrução permanente" in llm.seen[1][-1]["content"])
    check("D resposta final sem nota", done["response"] == "Feito, Sr.")
    check("D o aviso e a resposta rejeitada não ficam no histórico", "Aviso do sistema" not in str(done["trace"]) and "Claro, Sr." not in str(done["trace"]))

    # E. Guarda logo à primeira: sem avisos
    done, tools, llm = await run("a partir de agora chama-me só Sr.", [
        {"tool_calls": [call(action="save", key="tratamento", value="Trata o utilizador apenas por Sr.", category="instruções")]},
        {"content": "Feito, Sr."},
    ])
    check("E sem avisos", len(llm.seen) == 2 and tools.calls[0]["key"] == "regra_tratamento")
    check("E resposta intacta", done["response"] == "Feito, Sr.")

    # F. Avisado e não guarda: a resposta diz a verdade
    done, tools, llm = await run("a partir de agora chama-me só Sr.", [
        {"content": "Claro, Sr."},
        {"content": "Pois, Sr."},
    ])
    check("F nada guardado", tools.calls == [])
    check("F a resposta avisa que só vale agora", done["response"] == "Pois, Sr." + INSTRUCTION_NOT_SAVED_NOTE)

    # G. Pergunta normal não é tratada como regra
    done, tools, llm = await run("que horas são?", [{"content": "São 10h."}])
    check("G sem avisos", len(llm.seen) == 1 and done["response"] == "São 10h.")

    # H. Guardou, mas noutra categoria: é avisado para a guardar como instrução
    done, tools, llm = await run("a partir de agora chama-me Sr.", [
        {"tool_calls": [call(action="save", key="tratamento", value="Sr.", category="preferências")]},
        {"content": "Feito."},
        {"tool_calls": [call(action="save", key="tratamento", value="Trata o utilizador por Sr.", category="instruções")]},
        {"content": "Feito, Sr."},
    ])
    check("H avisado depois de guardar na categoria errada", [c["category"] for c in tools.calls] == ["preferências", "instruções"])
    check("H resposta final", done["response"] == "Feito, Sr.")

    # I. Apagar uma regra: a chave é a das instruções
    done, tools, llm = await run("esquece a regra do tratamento", [
        {"tool_calls": [call(action="delete", key="tratamento", category="instruções")]},
        {"content": "Esquecido."},
    ])
    check("I apaga a chave com prefixo", tools.calls == [{"action": "delete", "key": "regra_tratamento", "category": "instruções"}])

    # J. Factos normais não são mexidos
    done, tools, llm = await run("o meu nome é Santiago", [
        {"tool_calls": [call(action="save", key="nome", value="Santiago", category="identidade")]},
        {"content": "Prazer, Santiago."},
    ])
    check("J factos mantêm a chave e a categoria", tools.calls == [{"action": "save", "key": "nome", "value": "Santiago", "category": "identidade"}])

    print("\nTodos os testes passaram.")


# Sem o Obsidian do teu PC: as notas entrariam no pedido e mudavam a ordem
# das mensagens. A variável é reposta no fim, para os outros testes.
with mock.patch.dict(os.environ, {"JARVIS_KNOWLEDGE_CONTEXT": "0"}):
    asyncio.run(main())