"""
Modelo para uma ferramenta nova. Copia este ficheiro, muda o nome e:

1. Preenche name, description, examples e parameters.
2. Escreve execute.
3. Acrescenta-a à lista em app/tools/registry.py (import + NomeTool()).

O roteamento indexa-a sozinho. Ações que enviam, apagam ou gastam
dinheiro devem pedir confirmação antes (ver github_tool.py).
"""

from app.tools.base_tool import BaseTool


class ExampleTool(BaseTool):

    name = "example"

    # O que faz e quando usar, numa ou duas frases
    description = "Acende e apaga as luzes da casa."

    # 2 a 5 frases como as dirias: é o que mais ajuda a escolha
    examples = ["acende a luz da sala", "está escuro no quarto"]

    # Palavras que obrigam a incluir a ferramenta (opcional)
    keywords = []

    # True: vai em todos os pedidos (usa muito pouco)
    always = False

    parameters = {
        "type": "object",
        "properties": {
            "room": {"type": "string", "description": "Divisão da casa"},
        },
        "required": ["room"],
    }

    def can_handle(self, message: str) -> bool:
        return False

    def execute(self, arguments):
        return f"Luz ligada em {arguments['room']}."
