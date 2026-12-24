from app.memory.conversation_memory import ConversationMemory

from app.tools.implementations.time_tool import TimeTool
from app.tools.implementations.memory_tool import MemoryTool
from app.tools.implementations.knowledge_tool import KnowledgeTool
from app.tools.implementations.calculator_tool import CalculatorTool
from app.tools.implementations.system_info_tool import SystemInfoTool
from app.tools.implementations.weather_tool import WeatherTool
from app.tools.implementations.web_search_tool import WebSearchTool
from app.tools.implementations.read_page_tool import ReadPageTool
from app.tools.implementations.github_tool import GitHubTool
from app.tools.implementations.docs_tool import DocsTool
from app.tools.implementations.sandbox_tool import SandboxTool
from app.tools.implementations.reminder_tool import ReminderTool
from app.tools.implementations.document_tool import DocumentTool
from app.tools.implementations.open_app_tool import OpenAppTool
from app.tools.implementations.spotify_tool import SpotifyTool

# A visão é opcional: se falhar ao carregar, o JARVIS arranca na mesma,
# só sem esta ferramenta.
try:
    from app.tools.implementations.screen_tool import ScreenAnalyzeTool
except Exception as error:  # noqa: BLE001
    ScreenAnalyzeTool = None
    print(f"[perception] visão do ecrã desativada: {error}")


class ToolRegistry:

    def __init__(self, memory: ConversationMemory):
        self.memory = memory

    def get_tools(self):

        tools = [
            TimeTool(),
            MemoryTool(self.memory),
            CalculatorTool(),
            SystemInfoTool(),
            WeatherTool(self.memory),
            KnowledgeTool(self.memory),
            WebSearchTool(),
            ReadPageTool(),
            GitHubTool(),
            DocsTool(),
            SandboxTool(),
            ReminderTool(),
            DocumentTool(),
            OpenAppTool(),
            SpotifyTool(),
        ]

        if ScreenAnalyzeTool is not None:
            tools.append(ScreenAnalyzeTool())

        return tools