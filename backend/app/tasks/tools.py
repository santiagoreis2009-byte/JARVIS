"""As ferramentas que uma tarefa pode usar: só as que consultam."""

import copy
from collections.abc import Mapping

from app.tasks.project_tool import ProjectTool
from app.tools.implementations.github_tool import READ_ACTIONS
from app.tools.tool_manager import ToolManager
from app.tools.schema import ToolSchema

# None: qualquer pedido é de leitura
ALLOWED = {
    "time": None,
    "calculator": None,
    "system_info": None,
    "weather": None,
    "web_search": None,
    "library_docs": None,
    "document": None,
    "read_page": None,
    "project": None,
    "github": set(READ_ACTIONS),
    "knowledge": {"read", "search", "list"},
}


class ReadOnlyToolManager:

    def __init__(self, memory):
        # Instâncias próprias: uma confirmação pendente na conversa
        # nunca pode ser apanhada por uma tarefa
        self.tools = []

        for tool in [*ToolManager(memory).tools, ProjectTool()]:
            if tool.name not in ALLOWED:
                continue

            self.tools.append(tool)

    def execute(self, tool_name: str, arguments):
        tool = next((t for t in self.tools if t.name == tool_name), None)

        if tool is None:
            raise ValueError("Essa ferramenta não está disponível em tarefas.")

        actions = ALLOWED[tool_name]
        data = arguments if isinstance(arguments, Mapping) else {}

        if actions is not None:
            if str(data.get("action") or "").strip().lower() not in actions:
                raise ValueError("As tarefas só podem consultar, não alterar.")

        # read_page com note_title grava uma nota
        if tool_name == "read_page" and data.get("note_title"):
            raise ValueError("As tarefas não podem criar notas.")

        return tool.execute(arguments)

    def schemas(self):
        schemas = []

        for tool in self.tools:
            # Cópia: algumas ferramentas partilham o dicionário na classe
            schema = copy.deepcopy(ToolSchema.from_tool(tool))
            actions = ALLOWED[tool.name]

            if actions is not None:
                # O modelo nem sequer vê as ações de escrita
                action = schema["function"]["parameters"]["properties"]["action"]
                action["enum"] = [a for a in action["enum"] if a in actions]

            schemas.append(schema)

        return schemas
