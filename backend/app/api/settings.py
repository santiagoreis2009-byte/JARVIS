"""
Definições que dependem do computador: modelo de IA e arranque com o
Windows. As preferências do ecrã ficam no browser.
"""

import os
import sys
from pathlib import Path

from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel

from app.llm import ollama

router = APIRouter()

ROOT = Path(__file__).resolve().parents[3]


class SettingsUpdate(BaseModel):
    model: str | None = None
    autostart: bool | None = None


def startup_file() -> Path | None:
    appdata = os.environ.get("APPDATA")

    if os.name != "nt" or not appdata:
        return None

    return (
        Path(appdata)
        / "Microsoft/Windows/Start Menu/Programs/Startup/JARVIS.bat"
    )


def startup_script(root: Path, python: str) -> str:
    def quoted(value) -> str:
        return '"' + str(value).replace("%", "%%") + '"'

    app = root / "desktop/node_modules/electron/dist/electron.exe"

    # Com a aplicação instalada, é ela que arranca o resto
    if app.exists():
        lines = [
            "@echo off",
            "chcp 65001 >nul",
            f'start "" {quoted(app)} {quoted(root / "desktop")}',
        ]

        return "\r\n".join(lines) + "\r\n"

    lines = [
        "@echo off",
        "chcp 65001 >nul",
        f"cd /d {quoted(root / 'backend')}",
        f'start "JARVIS backend" /min {quoted(python)} '
        "-m uvicorn app.main:app --port 8000",
        f"cd /d {quoted(root / 'frontend')}",
        'start "JARVIS frontend" /min cmd /c '
        '"npm run dev -- --port 5173 --strictPort --open"',
    ]

    return "\r\n".join(lines) + "\r\n"


async def _installed() -> list[str]:
    try:
        response = await ollama.AsyncClient(timeout=3).list()
    except Exception:  # noqa: BLE001 - Ollama desligado
        return []

    return sorted(ollama._installed_models(response))


async def _current() -> dict:
    path = startup_file()

    return {
        "model": ollama.MODEL,
        "models": await _installed(),
        "autostart": bool(path and path.exists()),
        "autostartSupported": path is not None,
    }


@router.get("/settings")
async def read_settings():
    return await _current()


@router.put("/settings")
async def update_settings(
    changes: SettingsUpdate,
    # Este cabeçalho impede que outros sites mudem as definições
    x_jarvis: str = Header(...),
):
    if changes.model is not None:
        if changes.model not in await _installed():
            raise HTTPException(422, "Esse modelo não está no Ollama.")

        ollama.set_model(changes.model)

    if changes.autostart is not None:
        path = startup_file()

        if path is None:
            raise HTTPException(422, "Só está disponível no Windows.")

        if changes.autostart:
            path.write_bytes(
                startup_script(ROOT, sys.executable).encode("utf-8")
            )
        else:
            path.unlink(missing_ok=True)

    return await _current()
