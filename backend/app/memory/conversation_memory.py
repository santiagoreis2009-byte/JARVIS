from app.memory.persistent_memory import PersistentMemory


class ConversationMemory:

    def __init__(self):

        self.messages = []

        self.persistent = PersistentMemory()

    # =========================================================
    # CONVERSAÇÃO
    # =========================================================

    def add(
        self,
        role: str,
        content: str
    ):

        self.messages.append(
            {
                "role": role,
                "content": content
            }
        )

    def add_message(
        self,
        message: dict
    ):

        """
        Guarda uma mensagem já completa (por exemplo, uma chamada a
        uma ferramenta ou o seu resultado), para o modelo ver no
        histórico o que foi feito e não só o texto final.
        """

        self.messages.append(message)

    def history(self):

        return self.messages

    def clear(self):

        self.messages = []

    # =========================================================
    # MEMÓRIA PERSISTENTE
    # =========================================================

    def save_memory(
        self,
        key: str,
        value: str,
        category: str = "geral"
    ):

        self.persistent.save(
            key,
            value,
            category
        )

    def get_memory(
        self,
        key: str,
        category: str | None = None
    ):

        return self.persistent.get(
            key,
            category
        )

    def get_all_memories(self):

        return self.persistent.get_all()

    def delete_memory(
        self,
        key: str,
        category: str | None = None
    ):

        self.persistent.delete(
            key,
            category
        )

    def clear_memories(self):

        self.persistent.clear()