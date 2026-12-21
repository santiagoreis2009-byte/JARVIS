"""Tipos e erros partilhados pelo módulo de perceção."""

from dataclasses import dataclass


class PerceptionError(Exception):
    """Erro com mensagem pronta para mostrar ao utilizador."""


class ImageRejected(PerceptionError):
    """A imagem não passou a validação (formato, tamanho, corrompida)."""


class VisionError(PerceptionError):
    """O modelo de visão não está disponível ou falhou."""


@dataclass(frozen=True)
class ProcessedImage:
    """Imagem já validada e pronta a enviar ao modelo de visão."""

    data: bytes
    width: int
    height: int
    original_width: int
    original_height: int
    source: str
    mime: str = "image/png"

    @property
    def size_bytes(self) -> int:
        return len(self.data)


@dataclass(frozen=True)
class VisionResult:
    """Resposta do modelo de visão."""

    text: str
    model: str
    source: str
    elapsed_seconds: float