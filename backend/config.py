from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime settings with safe local defaults."""

    app_name: str = "Enterprise RAG Intelligence Platform"
    environment: str = "local"
    database_url: str = "sqlite+aiosqlite:///./enterprise_rag.db"
    jwt_secret: str = Field(default="dev-only-change-me", min_length=16)
    jwt_issuer: str = "enterprise-rag-demo"
    jwt_audience: str = "enterprise-rag-users"
    access_token_minutes: int = 60
    rate_limit_per_minute: int = 120
    log_level: str = "INFO"
    openai_api_key: str = Field(default="", validation_alias=AliasChoices("OPENAI_API_KEY", "RAG_OPENAI_API_KEY"))
    openai_model: str = Field(default="gpt-4o", validation_alias=AliasChoices("OPENAI_MODEL", "RAG_OPENAI_MODEL"))
    openai_embedding_model: str = Field(
        default="text-embedding-3-large",
        validation_alias=AliasChoices("OPENAI_EMBEDDING_MODEL", "RAG_OPENAI_EMBEDDING_MODEL"),
    )

    model_config = SettingsConfigDict(
        env_prefix="RAG_",
        env_file=".env",
        extra="ignore",
        populate_by_name=True,
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
