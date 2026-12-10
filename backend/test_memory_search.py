from app.tools.implementations.memory_tool import MemoryTool


class FakeMemory:

    """Memória em RAM, com a mesma interface da real."""

    def __init__(self, rows):
        self.rows = list(rows)

    def get_all_memories(self):
        return list(self.rows)

    def get_memory(self, key, category=None):
        for c, k, v in self.rows:
            if k == key and (category is None or c == category):
                return v
        return None

    def save_memory(self, key, value, category="geral"):
        self.rows = [
            r for r in self.rows if not (r[0] == category and r[1] == key)
        ]
        self.rows.append((category, key, value))

    def delete_memory(self, key, category=None):
        self.rows = [
            r for r in self.rows
            if not (r[1] == key and (category is None or r[0] == category))
        ]


ROWS = [
    ("geral", "cor_favorita", "azul"),
    ("identidade", "nome", "Santiago"),
    ("preferências", "amigo_favorito", "José"),
    ("preferências", "animal_favorito", "cão"),
    ("preferências", "cor_quarto", "rosa"),
]


tool = MemoryTool(FakeMemory(ROWS))


def run(**arguments):
    return tool.execute(arguments)


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


r = run(action="search", query="cor do quarto")
check("pesquisa 'cor do quarto' encontra cor_quarto", "cor_quarto = rosa" in r)
check("e não traz cor_favorita", "cor_favorita" not in r)

r = run(action="search", query="amigo favorito")
check("pesquisa 'amigo favorito' encontra José", "amigo_favorito = José" in r)

r = run(action="search", query="jose")
check("pesquisa sem acento encontra José", "José" in r)

r = run(action="search", query="cor do quarto do meu irmão")
check("pesquisa sem correspondência diz que não encontrou", "Não encontrei" in r)

r = run(action="get", key="cor do quarto")
check("get com chave aproximada usa a pesquisa", "cor_quarto = rosa" in r)

r = run(action="get", key="amigo_favorito")
check("get exato continua igual", r == "amigo_favorito = José")

r = run(action="get", key="inexistente")
check("get inexistente diz que não encontrou", "Não encontrei" in r)

print("\nTodos os testes passaram.")