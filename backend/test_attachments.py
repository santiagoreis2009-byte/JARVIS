import tempfile
from pathlib import Path

from app.agent.agent import ATTACHMENT_CHARS, Agent
from app.tools.implementations.document_tool import DocumentTool


def check(name, condition):
    print(("OK    " if condition else "FALHOU"), name)
    assert condition, name


with tempfile.TemporaryDirectory() as folder:

    tool = DocumentTool(folder)

    class Manager:
        def execute(self, name, arguments):
            return tool.execute(arguments)

    agent = Agent.__new__(Agent)
    agent.tool_manager = Manager()

    for number in range(1, 8):
        Path(folder, f"f{number}.txt").write_text(
            f"inicio-{number} " + "x" * 4000, encoding="utf-8"
        )

    def message(count):
        lines = [f"[Ficheiro anexado: f{n}.txt]" for n in range(1, count + 1)]
        return "\n".join(["Resume.", *lines])

    block = agent._attachment_block(message(5), [])

    check("lê os 5", all(f"inicio-{n}" in block for n in range(1, 6)))
    check("sem aviso de limite", "NÃO foram lidos" not in block)
    check("respeita o total", block.count("x") <= ATTACHMENT_CHARS + 100)

    block = agent._attachment_block(message(7), [])

    check("não lê o 6.º nem o 7.º", "inicio-6" not in block and "inicio-7" not in block)
    check("avisa quais ficaram de fora", "NÃO foram lidos: f6.txt, f7.txt" in block)

    block = agent._attachment_block(message(1), [])

    check("um só anexo vai com a parte inteira", "[...texto cortado" not in block)

    history = [{"role": "user", "content": message(3)}]
    block = agent._attachment_block("e o primeiro?", history)

    check("pergunta seguinte mantém os anexos", "inicio-1" in block and "inicio-3" in block)

print("\nTodos os testes passaram.")
