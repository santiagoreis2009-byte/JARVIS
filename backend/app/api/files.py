"""
Anexos do chat: guarda o ficheiro na pasta de documentos, onde a
ferramenta document o consegue ler. As imagens são descritas pelo modelo
de visão e guarda-se o texto (nome.png.txt).
"""

import re
from pathlib import Path

from fastapi import APIRouter, File, Header, HTTPException, UploadFile

from app.tools.implementations.document_tool import (
    MAX_FILE_BYTES,
    TYPES,
    DocumentTool,
)

router = APIRouter()

IMAGE_TYPES = {".png", ".jpg", ".jpeg", ".webp"}


def _free_path(folder: Path, name: str) -> Path:
    """Nunca substitui um ficheiro que já existe."""
    path = folder / name
    number = 2

    while path.exists():
        path = folder / f"{Path(name).stem} ({number}){Path(name).suffix}"
        number += 1

    return path


async def _describe(raw: bytes, name: str) -> str:
    try:
        from app.perception.vision.image_processor import prepare_image
        from app.perception.vision.model import OllamaVisionModel

        image = prepare_image(raw, source=name)
        result = await OllamaVisionModel().analyze(image)
    except Exception as error:  # noqa: BLE001
        raise HTTPException(422, f"Não consegui ler a imagem: {error}")

    return result.text


@router.post("/files")
async def upload(
    file: UploadFile = File(...),
    # Este cabeçalho impede que outros sites enviem ficheiros para aqui
    x_jarvis: str = Header(...),
):
    name = re.split(r"[\\/]", file.filename or "")[-1]
    name = re.sub(r'[<>:"|?*\x00-\x1f]', "_", name).strip(" .")
    suffix = Path(name).suffix.lower()

    if not name or suffix not in TYPES | IMAGE_TYPES:
        raise HTTPException(415, "Tipo de ficheiro não suportado.")

    raw = await file.read(MAX_FILE_BYTES + 1)

    if len(raw) > MAX_FILE_BYTES:
        raise HTTPException(413, "O ficheiro tem mais de 20 MB.")

    if suffix in IMAGE_TYPES:
        raw = (await _describe(raw, name)).encode("utf-8")
        name += ".txt"

    folder = DocumentTool().folder()
    folder.mkdir(parents=True, exist_ok=True)

    path = _free_path(folder, name)
    path.write_bytes(raw)

    return {"name": path.name}
