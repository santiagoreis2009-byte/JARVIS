from pydantic import BaseModel


class ChatRequest(BaseModel):
    message: str
    # Pedir outra resposta à última pergunta
    regenerate: bool = False
    # Identifica a resposta, para a poder interromper
    request_id: str | None = None


class StopRequest(BaseModel):
    request_id: str
    # O texto parcial tal como está no ecrã
    text: str


class ConversationUpdate(BaseModel):
    title: str | None = None
    pinned: bool | None = None
