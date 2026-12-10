from abc import ABC, abstractmethod


class BaseTool(ABC):

    name = ""
    description = ""
    keywords = []

    @abstractmethod
    def can_handle(self, message: str) -> bool:
        pass

    @abstractmethod
    def execute(self, message: str):
        pass