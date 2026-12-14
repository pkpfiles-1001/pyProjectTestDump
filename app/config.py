from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    app_name: str = "IntelliSupport AI"
    api_prefix: str = ""

    genai_base_url: str = ""
    genai_api_key: str = ""
    genai_model: str = "gemini-4-neon"

    manager_api_key: str = "manager-demo-key"

    database_url: str = "sqlite:///data/intellisupport.db"
    chroma_dir: Path = Path("data/chroma_db")
    upload_dir: Path = Path("documents/uploads")
    checkpoint_path: Path = Path("data/checkpoints.db")
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    rag_max_distance: float = 1.35
    rag_top_k: int = 4

    allowed_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    langsmith_tracing: bool = False
    langsmith_api_key: str = ""
    langsmith_project: str = "intellisupport-ai"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    @property
    def cors_origins(self) -> list[str]:
        return [origin.strip() for origin in self.allowed_origins.split(",") if origin.strip()]

    def prepare_directories(self) -> None:
        for path in (self.chroma_dir, self.upload_dir, self.checkpoint_path.parent):
            path.mkdir(parents=True, exist_ok=True)

    @property
    def llm_configured(self) -> bool:
        return bool(self.genai_base_url and self.genai_api_key and self.genai_model)

    def configure_langsmith(self) -> None:
        import os

        if not self.langsmith_tracing or not self.langsmith_api_key:
            return
        os.environ.setdefault("LANGSMITH_TRACING", "true")
        os.environ.setdefault("LANGCHAIN_TRACING_V2", "true")
        os.environ.setdefault("LANGSMITH_API_KEY", self.langsmith_api_key)
        os.environ.setdefault("LANGCHAIN_API_KEY", self.langsmith_api_key)
        os.environ.setdefault("LANGSMITH_PROJECT", self.langsmith_project)
        os.environ.setdefault("LANGCHAIN_PROJECT", self.langsmith_project)


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    settings.prepare_directories()
    settings.configure_langsmith()
    return settings


settings = get_settings()
