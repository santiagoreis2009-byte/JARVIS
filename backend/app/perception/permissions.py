"""
Autorização para ver o ecrã.

O utilizador autoriza no browser (escolhe o ecrã ou a janela) e o
frontend avisa o backend. Sem esta autorização ativa, nenhuma captura é
aceite nem analisada.

A autorização termina quando o utilizador pára, ou sozinha se o browser
deixar de enviar capturas (por exemplo, se o separador fechar).
"""

import time

from app.perception import settings
from app.perception.models import PerceptionError

SURFACE_LABELS = {
    "monitor": "ecrã inteiro",
    "window": "janela",
    "browser": "separador do browser",
    "unknown": "ecrã",
}

NOT_ACTIVE_MESSAGE = (
    "O ecrã não está a ser partilhado. O utilizador tem de clicar em "
    "«Partilhar ecrã» no painel de visão do JARVIS."
)


class ScreenNotActive(PerceptionError):
    """Não há autorização ativa para ver o ecrã."""


def clean_label(value) -> str:

    """Nome da janela ou do ecrã, só para mostrar (sem caracteres estranhos)."""

    text = "".join(ch for ch in str(value or "") if ch.isprintable())

    return text.strip()[:80]


def clean_surface(value) -> str:

    text = str(value or "").strip().lower()

    return text if text in SURFACE_LABELS else "unknown"


class ScreenSession:

    def __init__(
        self,
        inactivity_seconds: float | None = None,
        clock=time.monotonic,
    ):

        self._clock = clock
        self._inactivity = (
            inactivity_seconds or settings.SCREEN_INACTIVITY_SECONDS
        )

        self.active = False
        self.surface = "unknown"
        self.label = ""
        self.started_at: float | None = None
        self.last_activity: float | None = None

    @property
    def surface_label(self) -> str:
        return SURFACE_LABELS.get(self.surface, SURFACE_LABELS["unknown"])

    def start(self, surface, label) -> None:

        now = self._clock()

        self.active = True
        self.surface = clean_surface(surface)
        self.label = clean_label(label)
        self.started_at = now
        self.last_activity = now

    def stop(self) -> None:

        self.active = False
        self.surface = "unknown"
        self.label = ""
        self.started_at = None
        self.last_activity = None

    def touch(self) -> None:

        self.last_activity = self._clock()

    def expired(self) -> bool:

        if not self.active or self.last_activity is None:
            return False

        return (self._clock() - self.last_activity) > self._inactivity

    def require_active(self) -> None:

        if not self.active:
            raise ScreenNotActive(NOT_ACTIVE_MESSAGE)