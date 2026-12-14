from app.memory.instructions import (
    INSTRUCTIONS_CATEGORY, build_instruction_block, instruction_key,
    is_instruction_category, looks_like_instruction, select_instructions,
)


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


# Categoria
for category in ["instruções", "instrucoes", "Instruções", "INSTRUCOES", "instrucao", "regras", "instruções "]:
    check(f"1 categoria '{category}'", is_instruction_category(category))

for category in ["preferências", "geral", "", None, "instrumentos"]:
    check(f"1 categoria '{category}' não é de instruções", not is_instruction_category(category))

# Chave
check("2 chave simples", instruction_key("tratamento") == "regra_tratamento")
check("2 chave com espaços e acentos", instruction_key("Estilo da resposta") == "regra_estilo_da_resposta")
check("2 chave já com prefixo", instruction_key("regra_tratamento") == "regra_tratamento")
check("2 chave vazia", instruction_key("") == "regra_geral")
check("2 não colide com factos", instruction_key("nome") == "regra_nome")

# Deteção de instruções
yes = [
    "apartir de agora chamas me so de sr",
    "A partir de agora chama-me só Sr.",
    "de agora em diante responde sempre curto",
    "Daqui para a frente fala-me por tu",
    "chama-me de chefe",
    "passa a chamar-me Rui",
    "Trata-me por senhor",
]
no = [
    "que horas são?",
    "qual o meu nome?",
    "o meu nome é Santiago",
    "como me chamo?",
    "quanto é 25 * 8?",
    "vai chover amanhã?",
    "o chamamento do dever",
]
for text in yes:
    check(f"3 instrução: {text!r}", looks_like_instruction(text))
for text in no:
    check(f"3 não é instrução: {text!r}", not looks_like_instruction(text))

# Seleção e bloco
memories = [
    ("geral", "nome", "Santiago"),
    ("instruções", "regra_tratamento", "Trata o utilizador apenas por Sr."),
    ("preferências", "animal_favorito", "cão"),
    ("instruções", "regra_estilo", "  Responde   sempre\nde forma curta. "),
]
items = select_instructions(memories)
check("4 só as instruções", len(items) == 2)
check("4 texto limpo", items[1] == "Responde sempre de forma curta.")

block = build_instruction_block(memories)
check("4 o bloco tem as duas regras", "- Trata o utilizador apenas por Sr." in block and "- Responde sempre de forma curta." in block)
check("4 o bloco não tem factos", "Santiago" not in block and "cão" not in block)
check("4 o bloco diz que tem prioridade sobre o 'tu'", "prioridade" in block and "tu" in block)
check("4 sem instruções, bloco vazio", build_instruction_block([("geral", "nome", "x")]) == "")
check("4 sem memórias, bloco vazio", build_instruction_block([]) == "")

many = [("instruções", f"regra_{i}", f"Regra número {i}") for i in range(20)]
check("5 limite de instruções", len(select_instructions(many)) == 6)

long_rule = [("instruções", "regra_x", "a" * 500)]
check("5 limite de tamanho", len(select_instructions(long_rule)[0]) == 200 and select_instructions(long_rule)[0].endswith("…"))

check("5 valor não-texto não rebenta", select_instructions([("instruções", "k", 123)]) == ["123"])
check("5 valor vazio é ignorado", select_instructions([("instruções", "k", "   ")]) == [])

print("\nTodos os testes passaram.")