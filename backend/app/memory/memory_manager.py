class MemoryManager:

    def __init__(self, memory):

        self.memory = memory

    def save(self, key: str, value: str):

        self.memory.save_memory(
            key,
            value
        )

    def get(self, key: str):

        return self.memory.get_memory(key)

    def get_all(self):

        return self.memory.get_all_memories()