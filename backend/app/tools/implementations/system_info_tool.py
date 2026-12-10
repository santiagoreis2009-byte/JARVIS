from app.tools.base_tool import BaseTool
from app.tools.system_tools import SystemTools


class SystemInfoTool(BaseTool):

    name = "system_info"

    description = (
        "Devolve o estado atual do computador do utilizador: utilização "
        "do CPU, RAM, espaço em disco e GPU (utilização, VRAM e "
        "temperatura da GPU)."
    )

    keywords = [
        "estado do pc",
        "estado do computador",
        "uso do cpu",
        "uso de ram",
        "temperatura",
        "desempenho",
    ]

    def can_handle(self, message: str) -> bool:

        if not isinstance(message, str):
            return False

        message_lower = message.lower()

        return any(
            keyword in message_lower
            for keyword in self.keywords
        )

    def execute(self, message):

        # Não precisa de argumentos: ignora o que o modelo enviar
        try:

            return SystemTools.describe(SystemTools.get_metrics())

        except Exception as error:

            return f"Não consegui ler o estado do computador: {error}"