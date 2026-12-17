from functools import lru_cache
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")   # project-root .env (backend/ is the working dir)

    app_env: str = "development"
    # PostgreSQL holds all metadata AND (via the pgvector extension) the code-chunk embeddings
    database_url: str = "postgresql://devpilot:devpilot@localhost:5432/devpilot"
    workspace_root: str = "data/workspaces"

    llm_provider: str = "gemini"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-2.5-flash"
    llm_timeout_seconds: int = 30
    # embeddings are configured separately from the chat LLM
    embedding_model: str = "gemini-embedding-001"
    embedding_dimension: int = 768   # must equal the vector(768) column (migrations/0002_pgvector.sql)
    embedding_batch_size: int = 64

    github_token: SecretStr = SecretStr("")  # backend only; never sent to the frontend
    jwt_secret: SecretStr = SecretStr("")      # required; generate with: python3 -c "import secrets;print(secrets.token_urlsafe(48))"
    allow_registration: bool = False           # the first user is always allowed (becomes admin)
    cors_origins: str = "http://localhost:5173"
    workflow_engine: str = "native"          # "native" (tested) or "langgraph"
    langsmith_tracing: bool = False          # optional monitoring


@lru_cache
def get_settings() -> Settings:
    return Settings()
