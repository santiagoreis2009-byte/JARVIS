"""
Validação e preparação de imagens para o modelo de visão.

- aceita só PNG, JPEG e WEBP (verificados pelo conteúdo, não pelo nome)
- limita o tamanho em bytes e em píxeis (proteção contra imagens bomba)
- corrige a rotação, achata a transparência e reduz a resolução
- volta a codificar a imagem, o que descarta metadados (EXIF, etc.)
- nada é escrito em disco
"""

import base64
import binascii
import io

from PIL import Image, ImageOps, UnidentifiedImageError

from app.perception import settings
from app.perception.models import ImageRejected, ProcessedImage

ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}

MIN_SIDE = 16


def decode_base64_image(value, max_bytes: int | None = None) -> bytes:

    """
    Converte base64 (ou um data URL: "data:image/png;base64,...") em bytes.
    """

    limit = max_bytes or settings.MAX_IMAGE_BYTES

    if not isinstance(value, str) or not value.strip():
        raise ImageRejected("A imagem recebida está vazia.")

    text = value.strip()

    if text.startswith("data:"):
        _header, _separator, text = text.partition(",")

    text = "".join(text.split())

    # Recusa antes de descodificar se já for grande de mais
    if len(text) > (limit * 4) // 3 + 16:
        raise ImageRejected(
            f"A imagem é demasiado grande (limite: "
            f"{limit / 1_048_576:.0f} MB)."
        )

    try:
        return base64.b64decode(text, validate=True)
    except (binascii.Error, ValueError) as error:
        raise ImageRejected(
            "A imagem recebida não é um base64 válido."
        ) from error


def _flatten(image: Image.Image) -> Image.Image:

    """RGB sem transparência (a transparência passa a branco)."""

    has_alpha = image.mode in ("RGBA", "LA") or (
        image.mode == "P" and "transparency" in image.info
    )

    if has_alpha:

        rgba = image.convert("RGBA")

        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.getchannel("A"))

        return background

    return image.convert("RGB")


def _encode(image: Image.Image, max_bytes: int) -> tuple[bytes, str]:

    """PNG (nítido para texto); se for grande de mais, JPEG."""

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")

    if buffer.tell() <= max_bytes:
        return buffer.getvalue(), "image/png"

    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)

    if buffer.tell() <= max_bytes:
        return buffer.getvalue(), "image/jpeg"

    raise ImageRejected(
        "A imagem continua demasiado grande depois de reduzida."
    )


def prepare_image(
    raw: bytes,
    source: str = "desconhecida",
    max_side: int | None = None,
    max_bytes: int | None = None,
) -> ProcessedImage:

    """
    Valida uma imagem e devolve-a pronta para o modelo de visão.
    Levanta ImageRejected, com mensagem clara, se não for aceitável.
    """

    side_limit = max_side or settings.MAX_IMAGE_SIDE
    byte_limit = max_bytes or settings.MAX_IMAGE_BYTES

    if not raw:
        raise ImageRejected("A imagem está vazia.")

    if len(raw) > byte_limit:
        raise ImageRejected(
            f"A imagem tem {len(raw) / 1_048_576:.1f} MB e o limite é "
            f"{byte_limit / 1_048_576:.0f} MB."
        )

    try:

        with Image.open(io.BytesIO(raw)) as opened:

            if opened.format not in ALLOWED_FORMATS:
                raise ImageRejected(
                    "Formato de imagem não suportado. "
                    "Usa PNG, JPEG ou WEBP."
                )

            width, height = opened.size

            if width < MIN_SIDE or height < MIN_SIDE:
                raise ImageRejected("A imagem é pequena de mais.")

            if width * height > settings.MAX_INPUT_PIXELS:
                raise ImageRejected(
                    "A imagem tem píxeis a mais para ser processada."
                )

            opened.load()

            rgb = _flatten(ImageOps.exif_transpose(opened))

    except ImageRejected:
        raise

    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        ValueError,
        SyntaxError,
    ) as error:

        raise ImageRejected(
            "O ficheiro não é uma imagem válida ou está corrompido."
        ) from error

    original_width, original_height = rgb.size

    biggest = max(original_width, original_height)

    if biggest > side_limit:

        scale = side_limit / biggest

        rgb = rgb.resize(
            (
                max(1, round(original_width * scale)),
                max(1, round(original_height * scale)),
            ),
            Image.Resampling.LANCZOS,
        )

    data, mime = _encode(rgb, byte_limit)

    return ProcessedImage(
        data=data,
        width=rgb.width,
        height=rgb.height,
        original_width=original_width,
        original_height=original_height,
        source=str(source)[:80],
        mime=mime,
    )