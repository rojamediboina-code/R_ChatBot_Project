from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls,
        init_settings,
        env_settings,
        dotenv_settings,
        file_secret_settings,
    ):
        # Prefer backend .env values over machine-level env vars to keep local
        # development deterministic across terminals.
        return init_settings, dotenv_settings, env_settings, file_secret_settings

    SECRET_KEY: str = ""
    JWT_EXPIRE_MINUTES: int = 480
    APP_NAME: str = "amzur-ai-chat"
    ENVIRONMENT: str = "development"

    DATABASE_URL: str = ""

    LITELLM_PROXY_URL: str = ""
    LITELLM_API_KEY: str = ""
    LITELLM_USER_ID: str = ""
    LLM_MODEL: str = ""
    LITELLM_EMBEDDING_MODEL: str = ""
    IMAGE_GEN_MODEL: str = "gemini/gemini-2.5-flash-image-preview"
    THREAD_TITLE_STYLE: str = "concise"

    RESEARCH_MCP_URL: str = ""
    RESEARCH_MCP_AUTH_TOKEN: str = ""
    RESEARCH_MCP_TOOL_SEARCH: str = "search_papers"
    RESEARCH_MCP_TOOL_ARXIV: str = ""
    RESEARCH_MCP_TOOL_CROSSREF: str = ""
    RESEARCH_MCP_TIMEOUT_SECONDS: int = 20
    MCP_ARXIV_SERVER_SCRIPT: str = str(
        Path(__file__).parent.parent.parent / "mcp_servers" / "arxiv_server.py"
    )

    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = ""

    CHROMA_PERSIST_DIR: str = ""
    RAG_TOP_K: int = 10
    RAG_MAX_CONTEXT_CHARS: int = 12000
    RAG_ENFORCE_CITATIONS: bool = True

    GOOGLE_SERVICE_ACCOUNT_JSON: str = ""

    MAX_UPLOAD_MB: int = 20
    UPLOAD_DIR: str = ""

    CORS_ORIGINS: str = Field(default="http://localhost:5173")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
