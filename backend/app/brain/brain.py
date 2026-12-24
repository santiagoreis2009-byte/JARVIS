import asyncio
import uuid
from collections.abc import AsyncIterator

from app.agent.agent import Agent

from app.tools.tool_manager import ToolManager
from app.tools.router import router
from app.memory.conversation_memory import ConversationMemory
from app.memory.conversation_store import ConversationStore
from app.models.response import ChatResponse

from app.llm.manager import LLMManager
from app.llm.ollama import OllamaLLM
from app.observability.tracing import trace_request


STOPPED_NOTE = "(Resposta interrompida)"

# Ferramentas que só consultam: repetir a resposta não muda nada.
# Igual a REPEATABLE_STEPS em frontend/src/utils/tools.ts
READ_ONLY_TOOLS = {
    "calculator", "time", "system_info", "weather", "web_search",
    "library_docs", "document", "screen_analyze",
}


class TaskError(Exception):

    """Uma tarefa falhou. "acted": já tinha começado alguma ferramenta."""

    def __init__(self, message: str, acted: bool):
        super().__init__(message)
        self.acted = acted


class _TaskMemory:

    """A memória normal, mas o histórico é só o pedido da tarefa."""

    def __init__(self, memory, command: str):
        self._memory = memory
        self._command = command

    def history(self):
        return [{"role": "user", "content": self._command}]

    def __getattr__(self, name):
        return getattr(self._memory, name)


class Brain:

    def __init__(self):

        # =====================================================
        # MEMÓRIA
        # =====================================================

        self.memory = ConversationMemory()

        # =====================================================
        # HISTÓRICO DE CONVERSAS (ficheiro próprio)
        # =====================================================

        self.store = ConversationStore()

        # Conversa em curso (None até à primeira mensagem)
        self.conversation_id = None

        # Respostas em curso: id -> função que as guarda como interrompidas
        self._active = {}

        # =====================================================
        # TOOLS
        # =====================================================

        self.tool_manager = ToolManager(
            self.memory
        )

        # =====================================================
        # LLM
        # =====================================================

        self.llm = LLMManager(
            OllamaLLM()
        )

        # =====================================================
        # AGENT
        # =====================================================

        self.agent = Agent(
            self.tool_manager,
            self.llm,
            self.memory,
            router
        )

    # =========================================================
    # CONVERSAS
    # =========================================================

    def new_conversation(self) -> None:

        """Começa uma conversa nova (a anterior fica guardada)."""

        self.memory.clear()

        self.conversation_id = None

    def open_conversation(self, conversation_id: str):

        """
        Abre uma conversa guardada: o contexto do modelo passa a ser
        o dela. Devolve (título, mensagens) ou None se não existir.
        """

        loaded = self.store.load(conversation_id)

        if loaded is None:
            return None

        self.memory.clear()

        for message, _ in loaded[1]:

            self.memory.add_message(message)

        self.conversation_id = conversation_id

        return loaded

    def _persist(self, conversation_id, messages: list) -> None:

        """Guarda mensagens no histórico. Se falhar, o chat continua."""

        if conversation_id is None:
            return

        try:

            self.store.append(conversation_id, messages)

        except Exception as error:

            print(
                "[historico] Não foi possível guardar a conversa: "
                f"{error}"
            )

    def stop(self, request_id: str, text: str) -> bool:

        """Interrompe uma resposta. False se já não estava em curso."""

        close = self._active.pop(request_id, None)

        if close is None:
            return False

        close(text)

        return True

    async def run_task(self, command: str) -> tuple[str, bool]:

        """
        Executa uma tarefa agendada sem mexer na conversa.
        Devolve (resposta, correu_bem).
        """

        agent = Agent(
            self.tool_manager,
            self.llm,
            _TaskMemory(self.memory, command)
        )

        response = ""
        acted = False
        ok = True

        try:

            async for event in trace_request(
                agent.run_stream(command), command, "tarefa"
            ):

                if event["type"] == "tool_start":
                    acted = True

                elif event["type"] == "tool_end":
                    # Conta a última: o modelo pode recuperar de um erro
                    ok = event["ok"]

                elif event["type"] == "done":
                    response = event["response"]

        except Exception as error:

            raise TaskError(str(error), acted) from error

        return response, ok

    def _drop_last_turn(self, message: str) -> bool:

        """
        Retira a última pergunta e resposta, para a repetir sem ficar
        duplicada. Recusa se essa resposta usou ferramentas que fazem
        ações (guardar, apagar, abrir, executar...), porque repetir voltaria a fazer as ações.
        """

        history = self.memory.history()

        for index in range(len(history) - 1, -1, -1):

            if history[index].get("role") != "user":
                continue

            if history[index].get("content") != message:
                break

            if any(
                m.get("role") == "tool"
                and m.get("tool_name") not in READ_ONLY_TOOLS
                for m in history[index:]
            ):
                return False

            del history[index:]

            if self.conversation_id is not None:
                self.store.drop_last_turn(self.conversation_id, message)

            break

        return True

    # =========================================================
    # PROCESSAR MENSAGEM (resposta completa)
    # =========================================================

    async def process(
        self,
        message: str
    ) -> ChatResponse:

        response = ""

        async for event in self.process_stream(message):

            if event["type"] == "done":
                response = event["response"]

        return ChatResponse(
            response=response
        )

    # =========================================================
    # PROCESSAR MENSAGEM (eventos em tempo real)
    # =========================================================

    async def process_stream(
        self,
        message: str,
        regenerate: bool = False,
        request_id: str | None = None
    ) -> AsyncIterator[dict]:

        if regenerate and not self._drop_last_turn(message):

            yield {
                "type": "error",
                "message": "Essa resposta fez ações, por isso não a repito.",
            }
            return

        # A conversa é criada na primeira mensagem
        if self.conversation_id is None:

            try:

                self.conversation_id = self.store.create(message)

            except Exception as error:

                print(
                    "[historico] Não foi possível criar a conversa: "
                    f"{error}"
                )

        conversation_id = self.conversation_id

        # Guardar mensagem do utilizador
        user_message = {
            "role": "user",
            "content": message,
        }

        self.memory.add_message(user_message)

        self._persist(conversation_id, [user_message])

        request_id = request_id or uuid.uuid4().hex

        # O que já foi feito, caso a resposta seja interrompida
        partial = ""
        steps: list[dict] = []
        running = None

        def close(shown: str | None) -> None:

            """Guarda a resposta interrompida tal como aparece no ecrã."""

            text = partial if shown is None else shown
            trace = list(steps)

            if running:

                trace.append({
                    "role": "tool",
                    "tool_name": running,
                    "content": (
                        f"Erro ao executar a ferramenta '{running}': "
                        "interrompida, resultado desconhecido."
                    ),
                })

            final = {
                "role": "assistant",
                "content": (
                    f"{text}\n\n{STOPPED_NOTE}" if text else STOPPED_NOTE
                ),
                "stopped": True,
            }

            if self.conversation_id == conversation_id:

                for item in [*trace, final]:

                    self.memory.add_message(item)

            self._persist(conversation_id, [*trace, final])

        self._active[request_id] = close

        try:

            async for event in trace_request(
                self.agent.run_stream(message),
                message,
                conversation_id=conversation_id,
            ):

                # Parada entretanto: já está guardada
                if request_id not in self._active:
                    return

                if event["type"] == "token":
                    partial += event["text"]

                elif event["type"] == "reset":
                    partial = ""

                elif event["type"] == "tool_start":

                    running = event["name"]

                    steps.append({
                        "role": "assistant",
                        "content": "",
                        "tool_calls": [{
                            "function": {
                                "name": running,
                                "arguments": event["arguments"],
                            }
                        }],
                    })

                elif event["type"] == "tool_end":

                    running = None

                    steps.append({
                        "role": "tool",
                        "tool_name": event["name"],
                        "content": event["result"],
                    })

                elif event["type"] == "done":

                    self._active.pop(request_id, None)

                    # O histórico guarda o que o JARVIS fez (ferramentas
                    # usadas e resultados) e só depois a resposta final.
                    trace = event.pop("trace", [])

                    final = {
                        "role": "assistant",
                        "content": event["response"],
                    }

                    # Se entretanto se abriu outra conversa, o contexto
                    # em memória já não é este: não se lhe acrescenta nada.
                    if self.conversation_id == conversation_id:

                        for step in trace:

                            self.memory.add_message(step)

                        self.memory.add_message(final)

                    self._persist(conversation_id, [*trace, final])

                yield event

        except (asyncio.CancelledError, GeneratorExit):

            # Ligação fechada sem passar por stop() (ex.: fechar a janela)
            pending = self._active.pop(request_id, None)

            if pending:
                pending(None)

            raise

        finally:

            self._active.pop(request_id, None)
