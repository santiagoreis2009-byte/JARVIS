from collections.abc import AsyncIterator

from app.agent.agent import Agent

from app.tools.tool_manager import ToolManager
from app.memory.conversation_memory import ConversationMemory
from app.memory.conversation_store import ConversationStore
from app.models.response import ChatResponse

from app.llm.manager import LLMManager
from app.llm.ollama import OllamaLLM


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
            self.memory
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

    async def run_task(self, command: str) -> str:

        """Executa uma tarefa agendada sem mexer na conversa."""

        agent = Agent(
            self.tool_manager,
            self.llm,
            _TaskMemory(self.memory, command)
        )

        return await agent.run(command)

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
        message: str
    ) -> AsyncIterator[dict]:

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

        async for event in self.agent.run_stream(message):

            if event["type"] == "done":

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