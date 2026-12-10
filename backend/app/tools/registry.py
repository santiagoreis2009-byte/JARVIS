from app.memory.conversation_memory import ConversationMemory

from app.tools.implementations.time_tool import TimeTool
from app.tools.implementations.memory_tool import MemoryTool
from app.tools.implementations.calculator_tool import CalculatorTool
from app.tools.implementations.system_info_tool import SystemInfoTool


class ToolRegistry:

    def __init__(self, memory: ConversationMemory):
        self.memory = memory

    def get_tools(self):

        return [
            TimeTool(),
            MemoryTool(self.memory),
            CalculatorTool(),
            SystemInfoTool(),
        ]