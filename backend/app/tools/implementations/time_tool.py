from datetime import datetime

from app.tools.base_tool import BaseTool


class TimeTool(BaseTool):

    name = "time"
    description = "Obtém a hora atual."

    keywords = [
        "hora",
        "horas",
        "que horas",
        "horário",
        "time",
    ]

    def can_handle(self, message: str) -> bool:

        message = message.lower()

        return (
            "hora" in message
            or "horas" in message
            or "que horas" in message
            or "horário" in message
            or "time" in message
        )

    def execute(self, message: str):

        now = datetime.now()

        return f"São {now.strftime('%H:%M')}."