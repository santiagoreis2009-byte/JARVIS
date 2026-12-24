import pytest

from app.tools.implementations.spotify_tool import SpotifyError, SpotifyTool, choose_button


class Fake:
    def __init__(self, title="Spotify Free", button=True):
        self.title, self.button, self.sent = title, button, []

    def window(self):
        return (1, self.title)

    def send(self, hwnd, command):
        self.sent.append(command)
        self.title = "Outro - Tema" if command != 14 else "Spotify Free"

    def click_play(self, hwnd, words):
        if self.button:
            self.title = "Queen - Bohemian Rhapsody"
        return self.button


def tool(fake):
    return SpotifyTool(fake, lambda uri: None, lambda s: None)


def test_toca():
    assert tool(Fake()).execute(
        {"action": "play", "query": "bohemian rhapsody"}
    ) == "A tocar: Queen - Bohemian Rhapsody."


def test_sem_botao_nao_finge():
    with pytest.raises(SpotifyError, match="NÃO consegui"):
        tool(Fake(button=False)).execute({"action": "play", "query": "abc"})


def test_controlos():
    fake = Fake("A - B")
    assert tool(fake).execute({"action": "next"}) == "A tocar: Outro - Tema."
    assert tool(fake).execute({"action": "pause"}) == "Música em pausa."
    assert tool(fake).execute({"action": "pause"}) == "O Spotify já está em pausa."
    assert fake.sent == [11, 14]


def test_escolhe_o_resultado_principal():
    buttons = [
        ("Tocar Love Me Not de Ravyn Lenae", 460, "errada"),
        ("Tocar Love Me de Lil Wayne", 180, "principal"),
        ("Tocar", 900, "leitor"),
    ]
    assert choose_button(buttons, ["love", "me"], 500) == "principal"


def test_espacos_na_pesquisa():
    opened = []
    SpotifyTool(Fake(), opened.append, lambda s: None).execute(
        {"action": "play", "query": "bohemian+rhapsody"})
    assert opened == ["spotify:search:bohemian%20rhapsody"]
