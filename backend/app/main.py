from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.voice import router as voice_router

from app.api.chat import router as chat_router
from app.knowledge.api import router as knowledge_router
from app.api.reminders import router as reminders_router
from app.api.files import router as files_router
from app.api.settings import router as settings_router

# A perceção é opcional: se falhar ao carregar, o resto do JARVIS
# continua a funcionar.
try:
    from app.api.perception import router as perception_router
except Exception as error:  # noqa: BLE001
    perception_router = None
    print(f"[perception] rotas desativadas: {error}")

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(chat_router, prefix="/api")
app.include_router(voice_router)
app.include_router(knowledge_router)
app.include_router(reminders_router, prefix="/api")
app.include_router(files_router, prefix="/api")
app.include_router(settings_router, prefix="/api")

if perception_router is not None:
    app.include_router(perception_router, prefix="/api")


@app.get("/")
async def root():
    return {
        "message": "JARVIS Backend Online 🚀"
    }