"""FastAPI application factory and dependency wiring."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import health, routes
from app.core.config import Settings, get_settings
from app.core.logging import setup_logging
from app.database import open_store
from app.orchestration.pipeline import Pipeline
from app.rag.embeddings import EmbeddingError, GeminiEmbedder
from app.rag.pgvector_store import PgVectorStore
from app.rag.vector_service import VectorService
from app.sandbox.docker_manager import DockerManager
from app.services.app_service import AppService, ServiceError
from app.services.llm import get_llm
from app.services.llm.base import LLMProvider, LLMResult
from app.tools.base import ToolError, logger
from app.tools.github_tools import GitHubClient
from app.tools.test_runner import execute_tests

REPO_ROOT = Path(__file__).resolve().parents[2]


class UnavailableLLM(LLMProvider):
    def __init__(self, reason: str):
        self.reason = reason

    def generate(self, prompt: str, system: str | None = None) -> LLMResult:
        raise RuntimeError(self.reason)


class UnavailableEmbedder:
    def __init__(self, model: str, dimension: int, reason: str):
        self.model_name, self.dimension, self.reason = model, dimension, reason

    def embed_documents(self, texts):
        raise EmbeddingError(self.reason)

    embed_query = embed_documents


def build_service(s: Settings) -> AppService:
    key = s.gemini_api_key.get_secret_value()
    try:
        llm = get_llm(s)
    except Exception as exc:
        llm = UnavailableLLM(f"LLM not configured: {exc}")
    try:
        embedder = GeminiEmbedder(key, s.embedding_model, s.embedding_dimension, s.embedding_batch_size)
    except EmbeddingError as exc:
        embedder = UnavailableEmbedder(s.embedding_model, s.embedding_dimension, str(exc))
    store = open_store(s)
    vectors = VectorService(PgVectorStore(s.database_url), embedder)
    token = s.github_token.get_secret_value()
    github = GitHubClient(token or None)
    manager = DockerManager()
    pipeline = Pipeline(store=store, github=github, llm=llm, vectors=vectors, workspace_root=s.workspace_root, github_token=token,
                        run_tests=lambda ws, attempt, run_id: execute_tests(manager, ws, run_id, attempt),
                        workflow_engine=s.workflow_engine)
    return AppService(
        store=store, pipeline=pipeline, vectors=vectors, github=github, jwt_secret=s.jwt_secret.get_secret_value(),
        workspace_root=s.workspace_root, allow_registration=s.allow_registration, executor=ThreadPoolExecutor(max_workers=2),
        reports_dir=REPO_ROOT / "benchmarks" / "results", docker_check=manager.check_available,
        info={"llm_model": s.gemini_model, "embedding_model": s.embedding_model, "embedding_dimension": s.embedding_dimension,
              "workflow_engine": s.workflow_engine, "gemini_key_configured": bool(key), "github_token_configured": bool(token),
              "max_retries": 3, "langsmith_tracing": s.langsmith_tracing})


def create_app(settings: Settings | None = None, service: AppService | None = None) -> FastAPI:
    s = settings or get_settings()
    setup_logging()
    app = FastAPI(title="DevPilot", version="1.0.0")
    app.add_middleware(CORSMiddleware, allow_origins=[o.strip() for o in s.cors_origins.split(",") if o.strip()],
                       allow_methods=["GET", "POST", "DELETE"], allow_headers=["Authorization", "Content-Type"])
    app.state.service = service or build_service(s)
    try:
        n = app.state.service.recover_orphans()
        if n:
            logger.warning("marked %d interrupted run(s) as failed", n)
    except Exception as exc:  # database not migrated yet: surfaced by /health/db
        logger.warning("startup recovery skipped: %s", type(exc).__name__)

    @app.exception_handler(ServiceError)
    async def service_error(_: Request, exc: ServiceError):
        return JSONResponse(status_code=exc.status, content={"detail": str(exc)})

    @app.exception_handler(ToolError)
    async def tool_error(_: Request, exc: ToolError):
        return JSONResponse(status_code=400, content={"detail": exc.message})

    @app.exception_handler(Exception)
    async def unexpected(_: Request, exc: Exception):
        logger.error("unhandled %s", type(exc).__name__)
        return JSONResponse(status_code=500, content={"detail": "internal error"})   # never leak internals

    app.include_router(health.router)
    app.include_router(routes.router)
    return app


def app_factory() -> FastAPI:
    """uvicorn app.main:app_factory --factory"""
    return create_app()
