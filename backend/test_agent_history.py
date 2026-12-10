from app.agent.agent import (
    Agent,
    MAX_HISTORY_CHARS,
    MAX_HISTORY_TURNS,
)


class FakeMemory:

    def __init__(self, messages):
        self.messages = messages

    def history(self):
        return self.messages


def tool_turn(question, answer):
    return [
        {"role": "user", "content": question},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [
                {"function": {"name": "time", "arguments": {}}}
            ],
        },
        {"role": "tool", "tool_name": "time", "content": "São 20:24."},
        {"role": "assistant", "content": answer},
    ]


def simple_turn(question, answer):
    return [
        {"role": "user", "content": question},
        {"role": "assistant", "content": answer},
    ]


def history_of(messages):
    return Agent(None, None, FakeMemory(messages))._recent_history()


def users(history):
    return sum(1 for message in history if message["role"] == "user")


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


# 1. O caso do screenshot: 3 pedidos com ferramenta + pergunta nova
messages = []

for index, question in enumerate(
    ["q horas sao jarvis?", "e qual o meu amigo favorito?", "e a minha gpu?"]
):
    messages += tool_turn(question, f"resposta {index}")

messages.append({"role": "user", "content": "qual foi a primeira pergunta?"})

result = history_of(messages)

check("1 a primeira pergunta continua visível", result[0]["content"] == "q horas sao jarvis?")
check("1 todas as mensagens enviadas", len(result) == 13)

# 2. Muitos pedidos curtos: só os últimos MAX_HISTORY_TURNS
messages = []

for index in range(20):
    messages += simple_turn(f"pergunta {index}", f"resposta {index}")

messages.append({"role": "user", "content": "pergunta nova"})

result = history_of(messages)

check("2 limite de pedidos", users(result) == MAX_HISTORY_TURNS)
check("2 a pergunta nova é a última", result[-1]["content"] == "pergunta nova")
check("2 começa numa pergunta do utilizador", result[0]["role"] == "user")
check("2 o pedido mais antigo mantido é o certo", result[0]["content"] == f"pergunta {20 - (MAX_HISTORY_TURNS - 1)}")

# 3. Limite de texto: pedidos grandes
big = int(MAX_HISTORY_CHARS * 0.6)

messages = []

for index in range(5):
    messages += simple_turn(f"pergunta {index}", "x" * big)

messages.append({"role": "user", "content": "nova pergunta"})

result = history_of(messages)

check("3 o limite de texto corta pedidos", users(result) == 2)
check("3 a pergunta nova fica", result[-1]["content"] == "nova pergunta")

# 4. Um pedido gigante não é cortado nem desaparece
result = history_of([{"role": "user", "content": "x" * 10000}])

check("4 o pedido atual fica sempre", len(result) == 1)

# 5. Uma chamada a ferramenta nunca fica separada do seu resultado
messages = []

for index in range(12):
    messages += tool_turn(f"pergunta {index}", f"resposta {index}")

messages.append({"role": "user", "content": "pergunta nova"})

result = history_of(messages)

check("5 começa numa pergunta do utilizador", result[0]["role"] == "user")

for position, message in enumerate(result):

    if message["role"] == "tool":

        before = result[position - 1]

        check(
            f"5 o resultado na posição {position} tem a sua chamada",
            before["role"] == "assistant" and bool(before.get("tool_calls")),
        )

# 6. Conversa vazia e histórico que começa a meio
check("6 vazio", history_of([]) == [])

result = history_of(
    [
        {"role": "assistant", "content": "solta"},
        {"role": "user", "content": "olá"},
    ]
)

check("6 ignora mensagens soltas no início", result[0]["role"] == "user" and len(result) == 1)

print("\nTodos os testes passaram.")