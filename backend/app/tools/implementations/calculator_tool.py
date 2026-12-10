import re

from sympy import sympify
from sympy.core.sympify import SympifyError

from app.tools.base_tool import BaseTool


class CalculatorTool(BaseTool):

    name = "calculator"

    description = (
        "Resolve expressões matemáticas. "
        "Recebe a expressão exata a calcular."
    )

    keywords = [
        "+",
        "-",
        "*",
        "/",
        "^",
        "sqrt",
        "sin",
        "cos",
        "tan",
        "log",
        "calcula",
        "quanto é",
        "mais",
        "menos",
        "vezes",
        "dividido",
        "raiz",
        "elevado",
    ]

    def can_handle(self, message: str) -> bool:

        message = message.lower()

        return any(keyword in message for keyword in self.keywords)

    def _normalize(self, expression: str):

        expression = expression.lower()

        replacements = {
            "quanto é": "",
            "calcula": "",
            "?": "",
            ",": ".",

            "mais": "+",
            "menos": "-",
            "vezes": "*",
            "dividido por": "/",
            "dividido": "/",

            "elevado a": "**",

            "raiz quadrada de": "sqrt",
            "raiz de": "sqrt",
        }

        for old, new in replacements.items():

            expression = expression.replace(old, new)

        # "x" só é multiplicação entre números (ex.: 5 x 3),
        # para não estragar palavras como "exp" ou "max".
        expression = re.sub(
            r"(?<=\d)\s*x\s*(?=\d)",
            "*",
            expression
        )

        return expression.strip()

    @staticmethod
    def _extract_text(message) -> str:

        """
        Aceita texto simples (fallback) ou o dicionário
        enviado pelo LLM: {"expression": "..."}.
        """

        if isinstance(message, dict):

            return str(
                message.get("expression")
                or message.get("message")
                or ""
            )

        return str(message)

    def execute(self, message):

        try:

            text = self._extract_text(message)

            expression = self._normalize(text)

            expression = expression.replace("^", "**")

            if not expression:
                return "Não recebi nenhuma expressão para calcular."

            result = sympify(expression).evalf()

            if float(result).is_integer():
                return str(int(result))

            return f"{float(result):.10f}".rstrip("0").rstrip(".")

        except SympifyError:
            return "Não consegui interpretar essa expressão."

        except Exception as error:
            return f"Ocorreu um erro ao calcular: {error}"