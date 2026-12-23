"""Ferramenta do Agent: lembretes e temporizadores (locais, em SQLite)."""

import re
from collections.abc import Mapping
from datetime import date, datetime, timedelta

from app.memory.reminder_store import ReminderStore
from app.tools.base_tool import BaseTool

MAX_TEXT_CHARS = 200
TASK_PREFIX = "Tarefa: "
MAX_MINUTES = 60 * 24 * 366

_HOUR = re.compile(r"^(\d{1,2})\s*[:hH]\s*(\d{2})?$")


class ReminderError(Exception):
    """Erro com uma mensagem pronta para o modelo e para o utilizador."""


def _when(value: float) -> str:
    return datetime.fromtimestamp(value).strftime("%d/%m/%Y às %H:%M")


class ReminderTool(BaseTool):

    name = "reminder"

    description = (
        "Lembretes e temporizadores. Usa para 'lembra-me de...', alarmes e "
        "temporizadores, e para listar ou cancelar lembretes. Também agenda "
        "ações para mais tarde: se o utilizador pedir para FAZERES algo "
        "daqui a um tempo ou a uma hora (abrir, listar, pesquisar...), usa "
        "action=create com command e NÃO faças a ação agora."
    )

    parameters = {
        "type": "object",
        "properties": {
            "action": {"type": "string", "enum": ["create", "list", "cancel"]},
            "text": {"type": "string", "description": "O que lembrar."},
            "command": {
                "type": "string",
                "description": (
                    "Ação que tu executas à hora marcada, escrita como ordem "
                    "e sem o tempo. Ex.: 'daqui a 5 min abre o discord' -> "
                    "command='abre o discord'. Não uses em lembretes."
                ),
            },
            "in_minutes": {
                "type": "number",
                "description": "Daqui a quantos minutos (2 horas = 120).",
            },
            "at": {"type": "string", "description": "Hora certa, HH:MM."},
            "date": {
                "type": "string",
                "description": "hoje, amanhã ou AAAA-MM-DD (com at).",
            },
            "id": {"type": "integer", "description": "Número a cancelar."},
        },
        "required": ["action"],
    }

    keywords = []

    def __init__(self, store=None, now=None):
        self.store = store or ReminderStore()
        self._now = now or datetime.now

    def can_handle(self, message: str) -> bool:
        return False

    def execute(self, arguments):
        if not isinstance(arguments, Mapping):
            raise ReminderError("Falta indicar a ação.")

        action = str(arguments.get("action") or "").strip().lower()

        if action == "create":
            return self._create(arguments)

        if action == "list":
            items = self.store.pending()

            if not items:
                return "Não há lembretes pendentes."

            return "\n".join(
                f"{item['id']}. {item['text']} ({_when(item['due_at'])})"
                + {"running": " [em execução]", "done": " [concluída]",
                   "failed": " [falhada]"}.get(item["status"], "")
                for item in items
            )

        if action == "cancel":
            return self._cancel(arguments)

        raise ReminderError("A ação tem de ser create, list ou cancel.")

    def _create(self, arguments) -> str:
        text = " ".join(str(arguments.get("text") or "").split())
        command = " ".join(str(arguments.get("command") or "").split())

        if command:
            text = TASK_PREFIX + command

        text = text[:MAX_TEXT_CHARS] or "Temporizador"
        due = self._due(arguments)
        number = self.store.add(text, due.timestamp())

        if command:
            return (
                f"Tarefa {number} agendada: «{command}» em "
                f"{_when(due.timestamp())}. A janela do JARVIS tem de estar "
                "aberta."
            )

        return (
            f"Lembrete {number} criado: «{text}» em {_when(due.timestamp())}. "
            "O aviso aparece na janela do JARVIS, que tem de estar aberta."
        )

    def _due(self, arguments) -> datetime:
        now = self._now()
        minutes = arguments.get("in_minutes")

        if minutes not in (None, "", 0):
            try:
                minutes = float(minutes)
            except (TypeError, ValueError):
                raise ReminderError("Os minutos têm de ser um número.") from None

            if not 0 < minutes <= MAX_MINUTES:
                raise ReminderError("Esse número de minutos não é válido.")

            return now + timedelta(minutes=minutes)

        match = _HOUR.match(str(arguments.get("at") or "").strip())

        if not match:
            raise ReminderError("Falta dizer quando: minutos ou hora (HH:MM).")

        day = str(arguments.get("date") or "").strip().lower()

        try:
            hour = now.replace(
                hour=int(match[1]), minute=int(match[2] or 0),
                second=0, microsecond=0,
            )

            if day in ("", "hoje"):
                due = hour
            elif day in ("amanhã", "amanha"):
                due = hour + timedelta(days=1)
            else:
                due = datetime.combine(date.fromisoformat(day), hour.time())

        except ValueError:
            raise ReminderError("A data ou a hora não são válidas.") from None

        if due <= now:
            if day:
                raise ReminderError("Essa data e hora já passaram.")

            due += timedelta(days=1)

        return due

    def _cancel(self, arguments) -> str:
        items = self.store.pending()
        number = arguments.get("id")
        text = str(arguments.get("text") or "").strip().lower()

        if number not in (None, ""):
            matches = [i for i in items if str(i["id"]) == str(number)]
        elif text:
            matches = [i for i in items if text in i["text"].lower()]
        else:
            matches = []

        if len(matches) != 1:
            raise ReminderError(
                "Não sei qual cancelar. Usa a ação list e indica o número."
            )

        if matches[0]["status"] == "running":
            raise ReminderError("Essa tarefa já está a ser executada.")

        self.store.done(matches[0]["id"])

        return f"Lembrete cancelado: «{matches[0]['text']}»."
