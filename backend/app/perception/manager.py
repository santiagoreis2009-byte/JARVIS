"""
Gestor de perceção.

Guarda, só em memória, a autorização para ver o ecrã e a captura mais
recente. Nada é escrito em disco. Quem pede uma análise (a ferramenta
do Agent ou o botão do painel) passa sempre por aqui.
"""

import asyncio
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from app.perception import settings
from app.perception.models import PerceptionError, ProcessedImage
from app.perception.permissions import ScreenSession
from app.perception.vision.image_processor import prepare_image
from app.perception.vision.model import OllamaVisionModel


@dataclass(frozen=True)
class ScreenAnalysis:
    text: str
    model: str
    surface_label: str
    frame_age_seconds: float
    elapsed_seconds: float
    width: int
    height: int


def run_coroutine_blocking(factory):

    """
    Corre uma corrotina a partir de código normal (síncrono).
    Se já houver um ciclo de eventos nesta thread, usa outra thread.
    """

    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(factory())

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(lambda: asyncio.run(factory())).result()


class PerceptionManager:

    def __init__(self, vision_factory=None, clock=time.monotonic):

        self._clock = clock
        self._vision_factory = vision_factory or OllamaVisionModel

        self._lock = threading.Lock()
        self._analysis_lock = threading.Lock()

        self._screen = ScreenSession(clock=clock)
        self._frame: ProcessedImage | None = None
        self._frame_at: float | None = None

    # =====================================================
    # AUTORIZAÇÃO
    # =====================================================

    def _reset_locked(self) -> None:

        self._screen.stop()
        self._frame = None
        self._frame_at = None

    def _expire_locked(self) -> None:

        if self._screen.expired():
            self._reset_locked()

    def start_screen(self, surface, label) -> None:

        with self._lock:

            self._frame = None
            self._frame_at = None
            self._screen.start(surface, label)

    def stop_screen(self) -> None:

        with self._lock:
            self._reset_locked()

    # =====================================================
    # CAPTURAS
    # =====================================================

    def update_screen_frame(self, raw: bytes) -> ProcessedImage:

        with self._lock:

            self._expire_locked()
            self._screen.require_active()

            source = self._screen.surface_label

        # Trabalho pesado fora do cadeado
        image = prepare_image(raw, source=source)

        with self._lock:

            # O utilizador pode ter parado entretanto
            self._screen.require_active()

            self._frame = image
            self._frame_at = self._clock()
            self._screen.touch()

        return image

    def _current_frame(self) -> tuple[ProcessedImage, float, str]:

        with self._lock:

            self._expire_locked()
            self._screen.require_active()

            if self._frame is None or self._frame_at is None:

                raise PerceptionError(
                    "O ecrã está partilhado, mas ainda não chegou nenhuma "
                    "captura. Tenta outra vez dentro de alguns segundos."
                )

            age = self._clock() - self._frame_at

            if age > settings.SCREEN_FRAME_MAX_AGE_SECONDS:

                raise PerceptionError(
                    f"A última captura do ecrã tem {age:.0f} segundos e está "
                    "desatualizada. Mantém o separador do JARVIS aberto "
                    "enquanto partilhas o ecrã."
                )

            return self._frame, age, self._screen.surface_label

    # =====================================================
    # ESTADO
    # =====================================================

    def screen_status(self) -> dict:

        with self._lock:

            self._expire_locked()

            session = self._screen
            frame = self._frame

            age = (
                round(self._clock() - self._frame_at, 1)
                if self._frame_at is not None
                else None
            )

            return {
                "active": session.active,
                "surface": session.surface,
                "surface_label": session.surface_label,
                "label": session.label,
                "has_frame": frame is not None,
                "frame_age_seconds": age,
                "width": frame.width if frame else None,
                "height": frame.height if frame else None,
                "analyzing": self._analysis_lock.locked(),
            }

    # =====================================================
    # ANÁLISE
    # =====================================================

    async def _analyze(self, image: ProcessedImage, question):

        model = self._vision_factory()

        return await model.analyze(image, question)

    def analyze_screen(self, question=None) -> ScreenAnalysis:

        """
        Analisa a captura mais recente do ecrã (bloqueia até terminar).
        Levanta PerceptionError, com mensagem clara, se não for possível.
        """

        image, age, surface_label = self._current_frame()

        # Uma análise de cada vez: a GPU é pequena
        if not self._analysis_lock.acquire(blocking=False):

            raise PerceptionError(
                "Já existe uma análise de imagem em curso. "
                "Aguarda que termine e tenta outra vez."
            )

        try:

            result = run_coroutine_blocking(
                lambda: self._analyze(image, question)
            )

        finally:
            self._analysis_lock.release()

        return ScreenAnalysis(
            text=result.text[: settings.MAX_ANALYSIS_TEXT_CHARS],
            model=result.model,
            surface_label=surface_label,
            frame_age_seconds=round(age, 1),
            elapsed_seconds=result.elapsed_seconds,
            width=image.width,
            height=image.height,
        )


# =========================================================
# INSTÂNCIA ÚNICA
# =========================================================

_manager: PerceptionManager | None = None
_manager_lock = threading.Lock()


def get_perception_manager() -> PerceptionManager:

    global _manager

    with _manager_lock:

        if _manager is None:
            _manager = PerceptionManager()

        return _manager


def set_perception_manager(manager: PerceptionManager | None) -> None:

    """Só para testes."""

    global _manager

    with _manager_lock:
        _manager = manager