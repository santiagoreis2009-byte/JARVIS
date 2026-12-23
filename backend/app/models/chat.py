from pydantic import BaseModel


class ChatRequest(BaseModel):
    message: str
    # Pedir outra resposta à última pergunta
    regenerate: bool = False