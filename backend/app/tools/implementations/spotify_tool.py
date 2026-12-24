"""
Ferramenta do Agent: controlar a aplicação do Spotify no Windows, sem
Premium, sem conta de programador e sem iniciar sessão no JARVIS.

- pausa/continuar/seguinte/anterior: comandos de multimédia enviados só à
  janela do Spotify (não mexem no YouTube nem noutros leitores);
- tocar uma música: abre a pesquisa e carrega no botão de tocar
  (pip install -r requirements-spotify.txt);
- o título da janela ("Artista - Música") confirma o que está a tocar.
"""

import re
import sys
import time
import traceback
from collections.abc import Mapping
from urllib.parse import quote

from app.tools.base_tool import BaseTool
from app.tools.implementations.open_app_tool import default_launcher

PLAY_PAUSE, NEXT, PREVIOUS = 14, 11, 12
PLAY_VERBS = ("play ", "reproduzir ", "tocar ")


class SpotifyError(Exception):
    """Erro com uma mensagem pronta para o modelo e para o utilizador."""


class WindowsSpotify:
    """A única parte que fala com o Windows."""

    def window(self):
        """(janela, título) do Spotify, ou None."""
        if sys.platform != "win32":
            raise SpotifyError("O controlo do Spotify só funciona no Windows.")

        import ctypes
        from ctypes import wintypes

        user32, kernel32 = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        callback = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        user32.EnumWindows.argtypes = [callback, wintypes.LPARAM]
        user32.IsWindowVisible.argtypes = [wintypes.HWND]
        user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        user32.GetWindowThreadProcessId.argtypes = [
            wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.QueryFullProcessImageNameW.argtypes = [
            wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
            ctypes.POINTER(wintypes.DWORD)]
        kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        found = []

        def visit(hwnd, _):
            title = ctypes.create_unicode_buffer(512)
            user32.GetWindowTextW(hwnd, title, 512)

            if not title.value or not user32.IsWindowVisible(hwnd):
                return True

            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            process = kernel32.OpenProcess(0x1000, False, pid.value)

            if process:
                path = ctypes.create_unicode_buffer(1024)
                size = wintypes.DWORD(1024)
                kernel32.QueryFullProcessImageNameW(
                    process, 0, path, ctypes.byref(size))
                kernel32.CloseHandle(process)

                if path.value.lower().endswith("\\spotify.exe"):
                    found.append((hwnd, title.value))

            return True

        user32.EnumWindows(callback(visit), 0)

        return found[0] if found else None

    def send(self, hwnd, command: int) -> None:
        import ctypes
        from ctypes import wintypes

        post = ctypes.WinDLL("user32").PostMessageW
        post.argtypes = [
            wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
        post(hwnd, 0x0319, hwnd, command << 16)  # WM_APPCOMMAND

    def click_play(self, hwnd, words: list[str]) -> bool:
        """Carrega no primeiro botão "Tocar ..." que fale do que foi pedido."""
        try:
            import uiautomation as auto
        except ImportError as error:
            raise SpotifyError(
                "Abri a pesquisa, mas NÃO está a tocar: falta instalar uma "
                "peça. Diz ao utilizador para fechar o JARVIS e correr no "
                "PowerShell: python -m pip install uiautomation. Não corras "
                "código nem tentes instalar."
            ) from error

        import ctypes
        from ctypes import wintypes

        user32 = ctypes.WinDLL("user32")
        user32.IsIconic.argtypes = [wintypes.HWND]
        user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]

        # Só se estiver minimizada: "restaurar" tira o ecrã inteiro
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)

        with auto.UIAutomationInitializerInThread():
            root = auto.ControlFromHandle(hwnd)
            area = root.BoundingRectangle
            deadline = time.time() + 8
            buttons = []

            for control, _ in auto.WalkControl(root, maxDepth=40):
                if time.time() > deadline:
                    break

                if control.ControlTypeName != "ButtonControl":
                    continue

                box = control.BoundingRectangle

                # Sem tamanho: está escondido ou fora do ecrã
                if box.bottom > box.top:
                    buttons.append((control.Name or "", box.top, control))

            chosen = choose_button(buttons, words, (area.top + area.bottom) / 2)

            if chosen:
                print(f"[spotify] carrego em: {chosen.Name!r}")
                chosen.GetInvokePattern().Invoke()
                return True

            # Para ajustar a procura se o Spotify mudar os nomes
            seen = [name for name, _, _ in buttons if name]
            print(f"[spotify] botão não encontrado; vi: {seen[:40]}")

        return False


def choose_button(buttons: list, words: list[str], middle: float):
    """
    Escolhe entre (nome, topo, botão): o "Tocar ..." mais acima, que é o do
    resultado principal. Primeiro os que têm todas as palavras pedidas; só
    depois os que têm alguma. Um "Tocar" sem nome só conta na metade de cima
    (em baixo está o leitor).
    """
    found = []

    for name, top, button in buttons:
        name = name.lower().strip()
        verb = next((v for v in PLAY_VERBS if name.startswith(v)), None)

        if verb:
            said = set(re.findall(r"\w+", name[len(verb):]))
            hits = sum(word in said for word in words)

            if hits:
                found.append((hits == len(words), top, button))

        elif name + " " in PLAY_VERBS and top < middle:
            found.append((True, top, button))

    if not found:
        return None

    return min(found, key=lambda item: (not item[0], item[1]))[2]


def _playing(title: str) -> bool:
    return " - " in title


class SpotifyTool(BaseTool):

    name = "spotify"

    description = (
        "Toca e controla música na aplicação do Spotify. Para tocar usa "
        "action=play com query (música e artista); abre o Spotify sozinho, "
        "não chames open_app antes. Também pause, resume, next e previous."
    )

    parameters = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["play", "pause", "resume", "next", "previous"],
            },
            "query": {
                "type": "string",
                "description": "O que tocar, por exemplo: Saturno Pluto.",
            },
        },
        "required": ["action"],
    }

    keywords = ["spotify", "toca", "tocar", "música", "musica", "canção"]

    examples = [
        "abre o spotify e toca Bohemian Rhapsody",
        "põe música dos Xutos",
        "pausa a música",
        "passa à próxima canção",
    ]

    def __init__(self, desktop=None, launcher=None, sleep=None):
        self.desktop = desktop or WindowsSpotify()
        self.launcher = launcher or default_launcher
        self.sleep = sleep or time.sleep

    def can_handle(self, message: str) -> bool:
        return False

    def _wait(self, check, seconds: int):
        """A janela do Spotify assim que cumprir a condição, ou None."""
        for _ in range(seconds * 2):
            window = self.desktop.window()

            if window and check(window[1]):
                return window

            self.sleep(0.5)

        return None

    def _play(self, query: str) -> str:
        words = re.findall(r"\w+", query.lower()) or [query.lower()]
        before = self.desktop.window()
        before = before[1] if before else ""

        # Um espaço sem codificar corta a pesquisa na primeira palavra
        self.launcher("spotify:search:" + quote(query))
        window = self._wait(lambda title: True, 15)

        if window is None:
            raise SpotifyError("Não encontrei a janela do Spotify. Está instalado?")

        # Os resultados demoram a aparecer: várias tentativas
        for _ in range(4):
            self.sleep(2)

            if self.desktop.click_play(window[0], words):
                started = self._wait(
                    lambda t: _playing(t) and (
                        t != before or any(w in t.lower() for w in words)),
                    6,
                )

                if started:
                    return f"A tocar: {started[1]}."

                break

        raise SpotifyError(
            f"Abri a pesquisa «{query}» no Spotify, mas NÃO consegui pôr a "
            "tocar. Carrega tu no play."
        )

    def _control(self, action: str) -> str:
        window = self.desktop.window()

        if window is None:
            raise SpotifyError("O Spotify não está aberto.")

        hwnd, title = window

        if action == "pause":
            if not _playing(title):
                return "O Spotify já está em pausa."
            command, check = PLAY_PAUSE, lambda t: not _playing(t)
        elif action == "resume":
            if _playing(title):
                return f"Já está a tocar: {title}."
            command, check = PLAY_PAUSE, _playing
        else:
            command = NEXT if action == "next" else PREVIOUS
            check = lambda t: t != title  # noqa: E731

        self.desktop.send(hwnd, command)
        changed = self._wait(check, 4)

        if changed is None:
            raise SpotifyError("Enviei o comando, mas o Spotify não reagiu.")

        return "Música em pausa." if action == "pause" else f"A tocar: {changed[1]}."

    def execute(self, arguments):
        if not isinstance(arguments, Mapping):
            raise SpotifyError("Falta indicar o que fazer no Spotify.")

        action = str(arguments.get("action") or "").lower()
        query = " ".join(str(arguments.get("query") or "").replace("+", " ").split())

        try:
            if action == "play":
                return self._play(query) if query else self._control("resume")

            if action in ("pause", "resume", "next", "previous"):
                return self._control(action)

        except SpotifyError:
            raise
        except Exception as error:  # noqa: BLE001 - erros do Windows/UIA
            traceback.print_exc()
            raise SpotifyError(f"Não consegui controlar o Spotify: {error}") from error

        raise SpotifyError("Ação desconhecida.")
