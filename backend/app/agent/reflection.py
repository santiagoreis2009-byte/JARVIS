"""
Ciclo de auto-correção.

1. Uma ferramenta falha (ou faltam parâmetros): o erro volta ao modelo com
   o pedido para corrigir, até um limite por ferramenta.
2. O utilizador pede código: antes de a resposta ser entregue, o código
   corre na sandbox (Docker). Se falhar, o modelo corrige-o.

.env (opcional):
    JARVIS_MAX_RETRIES   tentativas de correção (por defeito: 2; máximo: 3)
    JARVIS_VERIFY_CODE   0 desliga o teste automático do código
"""

import re

from app.tools.implementations.web_search_tool import read_setting

DEFAULT_RETRIES = 2
MAX_RETRIES_ALLOWED = 3
MIN_CODE_LINES = 3

_BLOCK = re.compile(r"```[ \t]*(python|py|javascript|js)[ \t]*\n(.*?)```", re.S | re.I)
_TESTS = re.compile(r"(?m)^\s*(def test_|class Test)")

# Código que não dá para testar sozinho num contentor sem ecrã nem rede:
# daria uma falha falsa
_UNTESTABLE = {
    "python": re.compile(
        r"\b(tkinter|turtle|uvicorn|serve_forever|mainloop)\b"
        r"|\bapp\.run\(|while True:"
    ),
    "javascript": re.compile(
        r"\b(document|window)\.|\.listen\(|from ['\"]react|while \(true\)"
    ),
}


def max_retries() -> int:
    try:
        value = int(read_setting("JARVIS_MAX_RETRIES") or DEFAULT_RETRIES)
    except ValueError:
        value = DEFAULT_RETRIES

    return min(max(value, 0), MAX_RETRIES_ALLOWED)


def missing_arguments(schemas: list, name: str, arguments: dict) -> list[str]:
    """Parâmetros obrigatórios que o modelo não preencheu."""

    for schema in schemas:
        function = schema.get("function", {})

        if function.get("name") == name:
            required = function.get("parameters", {}).get("required", [])

            return [r for r in required if arguments.get(r) in (None, "")]

    return []


class Reflection:
    """O que já falhou num pedido."""

    def __init__(self):
        self.limit = max_retries()
        self.failures: dict[str, int] = {}
        self.code_failures = 0

    def exhausted(self, name: str) -> bool:
        # A primeira tentativa mais as correções
        return self.failures.get(name, 0) > self.limit

    def tool_failed(self, name: str, error: str) -> str:
        """Conta a falha e devolve o aviso para o modelo."""

        self.failures[name] = self.failures.get(name, 0) + 1
        short = error.strip()[-600:]

        if self.exhausted(name):
            return (
                f"[Aviso do sistema] A ferramenta {name} continua a falhar: "
                f"{short}\nNão a chames mais neste pedido. Diz ao utilizador "
                "o que falhou e não inventes o resultado."
            )

        return (
            f"[Aviso do sistema] A ferramenta {name} devolveu um erro: {short}\n"
            "Corrige os parâmetros (ou o código) e tenta novamente. Se o erro "
            "não se resolver assim, explica-o ao utilizador sem inventar. "
            f"(tentativa {self.failures[name]} de {self.limit})"
        )

    @staticmethod
    def code_in(answer: str) -> tuple[str, str] | None:
        """(linguagem, código) do maior bloco da resposta."""

        if read_setting("JARVIS_VERIFY_CODE") == "0":
            return None

        blocks = [
            ("python" if language.lower() in ("python", "py") else "javascript",
             code.strip())
            for language, code in _BLOCK.findall(answer)
        ]
        blocks = [b for b in blocks if len(b[1].splitlines()) >= MIN_CODE_LINES]

        return max(blocks, key=lambda b: len(b[1]), default=None)

    @staticmethod
    def untestable(language: str, code: str) -> bool:
        return bool(_UNTESTABLE[language].search(code))

    @staticmethod
    def arguments_for(language: str, code: str) -> dict:
        action = "test" if language == "python" and _TESTS.search(code) else "run"

        return {"action": action, "language": language, "code": code}

    def retry_code(self) -> bool:
        self.code_failures += 1

        return self.code_failures <= self.limit


CODE_NUDGE = (
    "[Aviso do sistema] Testei o teu código e falhou:\n{error}\n"
    "Corrige-o e responde outra vez com o código completo."
)
CODE_OK = "\n\n*Código testado na sandbox: correu sem erros.*"
CODE_NOT_TESTED = "\n\n*Código não testado: {reason}*"
CODE_FAILED = (
    "\n\n**Atenção:** este código ainda falha no teste da sandbox:\n\n"
    "```\n{error}\n```"
)
