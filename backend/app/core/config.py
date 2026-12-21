from functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    app_env: str = "development"
    database_url: str = "postgresql://devpilot:devpilot@localhost:5432/devpilot"
    workspace_root: str = "data/workspaces"

    llm_provider: str = "gemini"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: int = 30

    embedding_model: str = "gemini-embedding-001"
    embedding_dimension: int = 768  # Must match vector(768) in migrations/0002_pgvector.sql.
    embedding_batch_size: int = 64

    github_token: SecretStr = SecretStr("")
    jwt_secret: SecretStr = SecretStr("")
    allow_registration: bool = False
    cors_origins: str = "http://localhost:5173"
    workflow_engine: str = "native"
    langsmith_tracing: bool = False


@lru_cache
def get_settings() -> Settings:
    return Settings()
