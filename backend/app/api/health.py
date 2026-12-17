from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.database import open_store
from app.services.llm import get_llm

router = APIRouter(prefix="/health", tags=["health"])


@router.get("")
def liveness() -> dict:
    return {"status": "ok"}


@router.get("/db")
def db() -> dict:
    """PostgreSQL reachable + migrations applied."""
    try:
        s = open_store(get_settings())
        s.check()
        return {"status": "ok", "schema_version": s.schema_version()}
    except Exception as exc:  # report the type only, never the connection string
        raise HTTPException(503, f"database unavailable: {type(exc).__name__}")


@router.get("/vector")
def vector() -> dict:
    """pgvector extension installed and code_chunks table present."""
    try:
        import psycopg
        with psycopg.connect(get_settings().database_url) as conn:
            ext = conn.execute("SELECT extversion FROM pg_extension WHERE extname = 'vector'").fetchone()
            conn.execute("SELECT 1 FROM code_chunks LIMIT 1")
        if ext is None:
            raise RuntimeError("pgvector extension missing")
        return {"status": "ok", "pgvector": ext[0]}
    except Exception as exc:
        raise HTTPException(503, f"pgvector unavailable: {type(exc).__name__}")


@router.get("/llm")
def llm() -> dict:
    """Makes one real, tiny LLM call."""
    try:
        result = get_llm(get_settings()).generate("Reply with exactly one word: pong")
    except Exception as exc:
        raise HTTPException(503, f"llm unavailable: {type(exc).__name__}")
    return {"status": "ok", "model": result.model, "reply": result.text.strip()}
