"""
Ferramenta do Agent: abrir programas, pastas e sites.

Primeiro procura na tua lista (backend/apps.json) e depois nas
aplicações do menu Iniciar do Windows. O modelo só indica um nome:
não consegue indicar caminhos, comandos nem argumentos.
"""

import difflib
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


def installed_apps() -> dict:
    """Nome -> AppID de tudo o que está no menu Iniciar do Windows."""
    if sys.platform != "win32":
        return {}

    command = (
        "[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
        "Get-StartApps | ConvertTo-Json -Compress"
    )

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command", command],
            capture_output=True,
            encoding="utf-8-sig",
            timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        data = json.loads(result.stdout)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        raise OpenAppError(
            "Não consegui ler as aplicações do Windows."
        ) from error

    if isinstance(data, dict):
        data = [data]

    return {
        app["Name"]: app["AppID"]
        for app in data
        if not _plain(app["Name"]).startswith(("uninstall", "desinstalar"))
    }


def find_app(query: str, names) -> list[str]:
    """Nomes que correspondem ao pedido (um só = certeza suficiente)."""
    wanted = _plain(query)

    if not wanted:
        return []

    plain = {name: _plain(name) for name in names}

    exact = [name for name, p in plain.items() if p == wanted]

    if exact:
        return exact[:1]

    partial = sorted((n for n, p in plain.items() if wanted in p), key=len)

    if partial:
        return partial[:5]

    close = difflib.get_close_matches(wanted, plain.values(), n=3, cutoff=0.7)

    return [name for name, p in plain.items() if p in close]


class OpenAppTool(BaseTool):

    name = "open_app"

    description = (
        "Abre qualquer aplicação instalada, ou uma pasta ou site da lista. "
        "Usa só quando o utilizador pedir para abrir algo. "
        "action=list mostra o que há."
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

    def __init__(self, config=None, launcher=None, installed=None):
        self.config = Path(config) if config else CONFIG
        self._launcher = launcher or default_launcher
        self._installed = installed or installed_apps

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
            found = ", ".join(sorted(self._installed()))
            return f"Posso abrir: {names}. Instaladas: {found}."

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

        installed = self._installed()
        matches = find_app(arguments.get("name") or "", installed)

        if not matches:
            raise OpenAppError(
                "Não encontrei essa aplicação instalada. Podes juntá-la "
                "em backend/apps.json."
            )

        if len(matches) > 1:
            raise OpenAppError(
                "Há várias, pergunta qual: " + ", ".join(matches)
            )

        try:
            self._launcher("shell:AppsFolder\\" + installed[matches[0]])
        except OSError as error:
            raise OpenAppError(f"Não consegui abrir «{matches[0]}».") from error

        return f"Aberto: {matches[0]}."
