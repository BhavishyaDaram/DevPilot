"""Embedding service. Configured separately from the chat LLM."""
from __future__ import annotations

import hashlib
import math
import re
import time
from typing import Callable, Protocol

MAX_TEXT_CHARS = 8000
GEMINI_MAX_BATCH = 100


class EmbeddingError(RuntimeError):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


class Embedder(Protocol):
    model_name: str
    dimension: int

    def embed_documents(self, texts: list) -> list: ...
    def embed_query(self, text: str) -> list: ...


def _normalise(vec: list) -> list:
    n = math.sqrt(sum(x * x for x in vec))
    return [x / n for x in vec] if n else list(vec)


def split_identifier_words(text: str) -> list:
    words = []
    for tok in re.findall(r"[A-Za-z_][A-Za-z0-9_]*|\d+", text):
        parts = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", tok).replace("_", " ").lower().split()
        words.append(tok.lower())
        if len(parts) > 1:
            words.extend(parts)
    return words


class HashingEmbedder:
    """Deterministic OFFLINE lexical embedder (feature hashing). NOT semantic: it exists so the RAG
    pipeline can be tested and run without an API key. Production uses GeminiEmbedder."""

    def __init__(self, dimension: int = 256):
        self.model_name, self.dimension = f"hashing-{dimension}", dimension

    def _vec(self, text: str) -> list:
        v = [0.0] * self.dimension
        for w in split_identifier_words(text[:MAX_TEXT_CHARS]):
            h = int(hashlib.sha1(w.encode()).hexdigest(), 16)
            v[h % self.dimension] += 1.0 if (h >> 64) & 1 else -1.0
        return _normalise([math.copysign(math.log1p(abs(x)), x) for x in v])

    def embed_documents(self, texts: list) -> list:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list:
        return self._vec(text)


def _is_retryable(exc: Exception) -> bool:
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    msg = str(exc).upper()
    return code in (429, 500, 503, 504) or any(k in msg for k in ("RESOURCE_EXHAUSTED", "UNAVAILABLE", "RATE", "TIMEOUT", "DEADLINE"))


class GeminiEmbedder:
    """Google Gemini embeddings via google-genai, with batching, backoff on rate limits and
    dimension verification. `client`/`config_factory`/`sleep` are injectable for tests."""

    def __init__(self, api_key: str = "", model: str = "gemini-embedding-001", dimension: int = 768,
                 batch_size: int = 64, max_retries: int = 5, client=None, config_factory: Callable | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        if client is None:
            if not api_key:
                raise EmbeddingError("GEMINI_API_KEY is not set")
            from google import genai
            client = genai.Client(api_key=api_key)
        if config_factory is None:
            from google.genai import types
            config_factory = lambda task: types.EmbedContentConfig(task_type=task, output_dimensionality=dimension)  # noqa: E731
        self._client, self._config, self._sleep = client, config_factory, sleep
        self.model_name, self.dimension = model, dimension
        self._batch, self._retries = max(1, min(batch_size, GEMINI_MAX_BATCH)), max_retries

    def _call(self, texts: list, task: str) -> list:
        for attempt in range(self._retries + 1):
            try:
                resp = self._client.models.embed_content(model=self.model_name, contents=texts, config=self._config(task))
                vecs = [list(e.values) for e in resp.embeddings]
                break
            except Exception as exc:
                if not _is_retryable(exc):
                    raise EmbeddingError(f"embedding request failed: {type(exc).__name__}: {str(exc)[:200]}") from exc
                if attempt == self._retries:
                    raise EmbeddingError(f"embedding rate limit/availability: gave up after {attempt + 1} tries", True) from exc
                self._sleep(min(2 ** attempt, 30))
        if len(vecs) != len(texts):
            raise EmbeddingError(f"expected {len(texts)} embeddings, got {len(vecs)}")
        for v in vecs:
            if len(v) != self.dimension:
                raise EmbeddingError(f"embedding dimension {len(v)} != configured {self.dimension}; re-index after changing models")
        return [_normalise(v) for v in vecs]

    def embed_documents(self, texts: list) -> list:
        out = []
        clipped = [t[:MAX_TEXT_CHARS] or " " for t in texts]
        for i in range(0, len(clipped), self._batch):
            out += self._call(clipped[i:i + self._batch], "RETRIEVAL_DOCUMENT")
        return out

    def embed_query(self, text: str) -> list:
        return self._call([text[:MAX_TEXT_CHARS] or " "], "RETRIEVAL_QUERY")[0]
