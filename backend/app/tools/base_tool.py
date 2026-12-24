from abc import ABC, abstractmethod


class BaseTool(ABC):

    name = ""
    description = ""
    keywords = []
    # Frases que o utilizador diria: ajudam a escolher a ferramenta
    examples: list = []
    # True: enviada ao modelo em todos os pedidos
    always = False

    @abstractmethod
    def can_handle(self, message: str) -> bool:
        pass

    @abstractmethod
    def execute(self, message: str):
        pass