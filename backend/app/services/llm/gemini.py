import time

from app.core.config import Settings
from app.services.llm.base import LLMProvider, LLMResult
from app.tools.base import logger


class GeminiProvider(LLMProvider):
    def __init__(self, settings: Settings):
        key = settings.gemini_api_key.get_secret_value()
        if not key:
            raise ValueError("GEMINI_API_KEY is not set")
        from google import genai  # imported lazily so the app starts without the SDK key

        self._client = genai.Client(api_key=key)
        self._model = settings.gemini_model

    def generate(self, prompt: str, system: str | None = None) -> LLMResult:
        from google.genai import types

        config = types.GenerateContentConfig(system_instruction=system) if system else None
        last_exc: Exception | None = None
        for attempt in range(3):
            try:
                resp = self._client.models.generate_content(
                    model=self._model, contents=prompt, config=config
                )
                usage = getattr(resp, "usage_metadata", None)
                return LLMResult(
                    text=resp.text or "",
                    model=self._model,
                    input_tokens=getattr(usage, "prompt_token_count", None),
                    output_tokens=getattr(usage, "candidates_token_count", None),
                )
            except Exception as exc:
                last_exc = exc
                msg = str(exc).lower()
                transient = any(k in msg for k in ("503", "429", "unavailable", "rate", "timeout", "connect")) or isinstance(exc, (TimeoutError, ConnectionError))
                if not transient or attempt == 2:
                    raise
                logger.warning("gemini transient error (attempt %d): %s", attempt + 1, type(exc).__name__)
                time.sleep(1.0 * (attempt + 1))
        assert last_exc is not None
        raise last_exc
