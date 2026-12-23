"""
Problemas que o JARVIS sabe resolver, mas só com autorização.

Uma ferramenta lança NeedsPermission com a pergunta a fazer e a forma de
resolver. Guarda o pedido em "pending" e, se o utilizador aceitar, o
agente chama run_confirmed(), que resolve e repete a ação.
"""

import re


class NeedsPermission(Exception):

    def __init__(
        self, question: str, fix=None, grant: str = "",
        options=(), arguments=None, remember: str = "",
    ):
        super().__init__(question)
        self.arguments = arguments  # substituem os do pedido original
        self.remember = remember    # o que "sim, sempre" autoriza
        # Botões extra: (texto do botão, mensagem que é enviada)
        self.options = [{"label": a, "reply": b} for a, b in options]
        self.question = question
        self.fix = fix          # função que resolve o problema
        self.grant = grant      # autorização válida só para este pedido


_YES = re.compile(
    r"^(sim|s|ok|okay|confirmo|claro|podes|pode|forca|avanca|autorizo|"
    r"continua|faz|abre|instala|cria|yes|bora|vai|esta bem|ta bem)\b"
)
_NO = re.compile(r"\b(nao|nunca|cancela|espera|para|depois|mas)\b|\?")


def is_approval(plain_message: str) -> bool:
    """Recebe o texto em minúsculas e sem acentos."""

    text = plain_message.strip(" .!,")

    return (
        len(text.split()) <= 12
        and bool(_YES.match(text))
        and not _NO.search(text)
    )
