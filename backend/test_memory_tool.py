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
    ("geral", "nome", "Santiago"),
    ("hardware", "bicicleta_nome", "Thunder"),
    ("hardware", "gpu", "RTX 5070"),
    ("identidade", "nome", "Santiago"),
    ("preferências", "animal_favorito", "cão"),
]


def save(memory, **arguments):
    tool = MemoryTool(memory)
    return tool.execute({"action": "save", **arguments})


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


# 1. Categoria sem acento reaproveita a existente
m = FakeMemory(ROWS)
result = save(m, key="animal favorito", value="gato", category="preferencias")
check("1 usa 'preferências'", ("preferências", "animal_favorito", "gato") in m.rows)
check("1 sem categoria duplicada", not any(r[0] == "preferencias" for r in m.rows))
check("1 uma só entrada", sum(r[1] == "animal_favorito" for r in m.rows) == 1)
check("1 resposta confirma", "Memória guardada com sucesso" in result)

# 2. Chave existente noutra categoria: atualiza a existente
m = FakeMemory(ROWS)
save(m, key="gpu", value="RTX 5080", category="geral")
check("2 atualiza em 'hardware'", ("hardware", "gpu", "RTX 5080") in m.rows)
check("2 não cria 'gpu' em 'geral'", not any(r[:2] == ("geral", "gpu") for r in m.rows))

# 3. Chave em duas categorias: respeita a que o modelo indicou
m = FakeMemory(ROWS)
save(m, key="nome", value="Santiago R", category="Identidade")
check("3 atualiza 'identidade'", ("identidade", "nome", "Santiago R") in m.rows)
check("3 'geral' fica intacto", ("geral", "nome", "Santiago") in m.rows)

# 4. Chave nova, categoria nova
m = FakeMemory(ROWS)
save(m, key="jogo favorito", value="Zelda", category="Jogos")
check("4 cria em 'jogos'", ("jogos", "jogo_favorito", "Zelda") in m.rows)

# 5. Chave nova, sem categoria
m = FakeMemory(ROWS)
save(m, key="morada", value="Leiria")
check("5 vai para 'geral'", ("geral", "morada", "Leiria") in m.rows)

# 6. Chave existente, sem categoria
m = FakeMemory(ROWS)
save(m, key="gpu", value="RTX 5090")
check("6 atualiza em 'hardware'", ("hardware", "gpu", "RTX 5090") in m.rows)

print("\nTodos os testes passaram.")