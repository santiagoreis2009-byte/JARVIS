"""
Ferramenta do Agent: abrir programas, pastas e sites de uma lista tua.

A lista está em backend/apps.json. O modelo só pode escolher um nome da
lista: não consegue indicar caminhos, comandos nem argumentos.
"""

import json
import os
import subprocess
import sys
import unicodedata
from collections.abc import Mapping
from pathlib import Path

from app.tools.base_tool import BaseTool

CONFIG = Path(__file__).resolve().parents[3] / "apps.json"

DEFAULT_APPS = [
    {"name": "bloco de notas", "target": "notepad.exe", "aliases": ["notepad"]},
    {"name": "calculadora", "target": "calc.exe", "aliases": []},
    {"name": "explorador", "target": "explorer.exe", "aliases": ["ficheiros"]},
    {"name": "transferências", "target": "~/Downloads", "aliases": ["downloads"]},
]


class OpenAppError(Exception):
    """Erro com uma mensagem pronta para o modelo e para o utilizador."""


def _plain(text) -> str:
    text = unicodedata.normalize("NFD", str(text).lower().strip())

    return "".join(c for c in text if unicodedata.category(c) != "Mn")


def default_launcher(target: str):
    if sys.platform == "win32":
        os.startfile(target)  # noqa: S606 - só alvos definidos pelo utilizador
    else:
        opener = "open" if sys.platform == "darwin" else "xdg-open"
        subprocess.Popen([opener, target])


class OpenAppTool(BaseTool):

    name = "open_app"

    description = (
        "Abre um programa, pasta ou site no computador. Usa só quando o "
        "utilizador pedir para abrir algo. action=list mostra o que há."
    )

    parameters = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["open", "list"]},
            "name": {"type": "string", "description": "Nome a abrir."},
        },
        "required": ["action"],
    }

    keywords = []

    def __init__(self, config=None, launcher=None):
        self.config = Path(config) if config else CONFIG
        self._launcher = launcher or default_launcher

    def can_handle(self, message: str) -> bool:
        return False

    def _apps(self) -> list[dict]:
        if not self.config.is_file():
            return DEFAULT_APPS

        try:
            apps = json.loads(self.config.read_text(encoding="utf-8-sig"))

            return [a for a in apps if a["name"] and a["target"]]

        except (OSError, ValueError, KeyError, TypeError) as error:
            raise OpenAppError(
                "O ficheiro backend/apps.json tem um erro de escrita."
            ) from error

    def execute(self, arguments):
        if not isinstance(arguments, Mapping):
            raise OpenAppError("Falta indicar o que abrir.")

        apps = self._apps()
        names = ", ".join(app["name"] for app in apps)

        if str(arguments.get("action") or "").lower() == "list":
            return f"Posso abrir: {names}."

        wanted = _plain(arguments.get("name") or "")

        for app in apps:
            known = [app["name"], *app.get("aliases", [])]

            if wanted and wanted in map(_plain, known):
                target = os.path.expanduser(os.path.expandvars(app["target"]))

                # Caminhos com as barras do sistema (os sites ficam iguais)
                if "://" not in target and ("/" in target or "\\" in target):
                    target = os.path.normpath(target)

                try:
                    self._launcher(target)
                except OSError as error:
                    raise OpenAppError(
                        f"Não consegui abrir «{app['name']}». Confirma o "
                        "caminho em backend/apps.json."
                    ) from error

                return f"Aberto: {app['name']}."

        raise OpenAppError(
            f"Isso não está na lista. Posso abrir: {names}. Para juntar mais, "
            "edita backend/apps.json."
        )
