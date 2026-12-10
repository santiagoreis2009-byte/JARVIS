class ContextManager:

    def __init__(
        self,
        memory,
        max_messages: int = 12
    ):

        self.memory = memory
        self.max_messages = max_messages

    # =====================================================
    # CONTEXTO PARA O LLM
    # =====================================================

    def get_context(self):

        # -------------------------------------------------
        # Histórico recente
        # -------------------------------------------------

        history = self.memory.history()

        recent_history = history[
            -self.max_messages:
        ]

        # -------------------------------------------------
        # Memórias persistentes
        # -------------------------------------------------

        memories = self.memory.get_all_memories()

        # -------------------------------------------------
        # Se não houver memórias, devolver apenas histórico
        # -------------------------------------------------

        if not memories:

            return recent_history

        # -------------------------------------------------
        # Transformar memórias num bloco de contexto
        # -------------------------------------------------

        memory_lines = []

        for category, key, value in memories:

            memory_lines.append(
                f"- {key}: {value}"
            )

        memory_context = (
            "Informações persistentes conhecidas "
            "sobre o utilizador:\n"
            + "\n".join(memory_lines)
        )

        # -------------------------------------------------
        # Inserir memória como mensagem de sistema
        # -------------------------------------------------

        context = [
            {
                "role": "system",
                "content": memory_context
            }
        ]

        # -------------------------------------------------
        # Adicionar conversa recente
        # -------------------------------------------------

        context.extend(
            recent_history
        )

        return context

    # =====================================================
    # LIMPAR CONTEXTO TEMPORÁRIO
    # =====================================================

    def clear_context(self):

        self.memory.clear()

    # =====================================================
    # HISTÓRICO COMPLETO
    # =====================================================

    def get_full_history(self):

        return self.memory.history()