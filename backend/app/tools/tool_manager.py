from app.memory.conversation_memory import ConversationMemory
from app.tools.registry import ToolRegistry
from app.tools.schema import ToolSchema


class ToolManager:

    def __init__(self, memory: ConversationMemory):

        self.tools = ToolRegistry(memory).get_tools()

    # =====================================================
    # EXECUTAR TOOL
    # =====================================================

    def execute(
        self,
        tool_name: str,
        arguments
    ):

        for tool in self.tools:

            if tool.name == tool_name:

                return tool.execute(arguments)

        return None

    # =====================================================
    # SCHEMAS
    # =====================================================

    def schemas(self):

        return [
            ToolSchema.from_tool(tool)
            for tool in self.tools
        ]