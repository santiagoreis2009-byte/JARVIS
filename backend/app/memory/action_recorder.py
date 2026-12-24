"""Regista as ferramentas a partir dos eventos do streaming."""

from app.memory.action_store import ActionStore
from app.perception.settings import VISION_MODEL


class ActionRecorder:
    """Uma falha no registo nunca interrompe a conversa."""

    def __init__(self, model: str | None, store: ActionStore | None = None):
        self.model = model
        self.open: list[tuple[str, int]] = []

        try:
            self.store = store or ActionStore()
        except Exception as error:  # noqa: BLE001
            print(f"[ações] histórico desativado: {error}")
            self.store = None

    def handle(self, event: dict) -> None:
        if self.store is None:
            return

        try:
            if event.get("type") == "tool_start":
                name = event["name"]
                model = VISION_MODEL if name == "screen_analyze" else self.model

                self.open.append(
                    (name, self.store.start(name, event.get("arguments"), model))
                )

            elif event.get("type") == "tool_end":
                for index in range(len(self.open) - 1, -1, -1):
                    if self.open[index][0] == event["name"]:
                        _, action_id = self.open.pop(index)
                        self.store.finish(
                            action_id,
                            "done" if event.get("ok") else "error",
                            event.get("result", ""),
                        )
                        break

        except Exception as error:  # noqa: BLE001
            print(f"[ações] não foi possível registar: {error}")

    def close(self) -> None:
        """O que ficou a meio (erro ou "parar") fica como interrompido."""

        try:
            for _, action_id in self.open:
                self.store.finish(action_id, "interrupted")
        except Exception as error:  # noqa: BLE001
            print(f"[ações] não foi possível fechar: {error}")

        self.open = []
