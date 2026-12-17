from __future__ import annotations

from typing import TYPE_CHECKING

from app.services.llm.base import LLMProvider, LLMResult

if TYPE_CHECKING:  # keep config (pydantic-settings) out of the import path of pure-logic code
    from app.core.config import Settings


def get_llm(settings: "Settings") -> LLMProvider:
    if settings.llm_provider == "gemini":
        from app.services.llm.gemini import GeminiProvider

        return GeminiProvider(settings)
    raise ValueError(f"Unsupported LLM provider: {settings.llm_provider}")


__all__ = ["LLMProvider", "LLMResult", "get_llm"]
