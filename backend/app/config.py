from functools import lru_cache
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    app_secret_key: str = "dev-only-change-me"
    token_encryption_key: str = ""
    database_url: str = "postgresql+psycopg://user:password@localhost:5432/mailpilot"
    checkpoint_database_url: str = "postgresql://user:password@localhost:5432/mailpilot"
    qdrant_url: str = "http://localhost:6333"
    qdrant_api_key: str | None = None
    qdrant_collection: str = "mailpilot_emails"
    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-20b"
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    google_client_id: str = ""
    google_client_secret: str = ""
    google_redirect_uri: str = "http://localhost:8000/api/auth/google/callback"
    frontend_url: str = "http://localhost:5173"
    email_sync_interval_minutes: int = Field(5, ge=1)
    initial_email_sync_limit: int = Field(100, ge=1, le=500)
    max_concurrent_llm_requests: int = Field(2, ge=1, le=10)
    rag_top_k: int = Field(5, ge=1, le=20)
    enable_scheduler: bool = True
    session_cookie_secure: bool = False

    def require_google(self) -> None:
        if not self.google_client_id or not self.google_client_secret:
            raise RuntimeError("Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET.")

    def require_ai(self) -> None:
        if not self.groq_api_key:
            raise RuntimeError("AI is not configured. Set GROQ_API_KEY after accepting the privacy notice.")

    @property
    def production_warnings(self) -> list[str]:
        warnings: list[str] = []
        if self.app_env == "production" and self.app_secret_key == "dev-only-change-me":
            warnings.append("APP_SECRET_KEY must be changed in production")
        if self.app_env == "production" and not self.token_encryption_key:
            warnings.append("TOKEN_ENCRYPTION_KEY is required in production")
        return warnings


@lru_cache
def get_settings() -> Settings:
    return Settings()

