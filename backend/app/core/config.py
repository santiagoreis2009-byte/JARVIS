from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    assistant_name: str
    backend_host: str
    backend_port: int
    ollama_url: str
    openai_api_key: str = ""
    obsidian_vault_path: str = ""

    class Config:
        env_file = ".env"


settings = Settings()