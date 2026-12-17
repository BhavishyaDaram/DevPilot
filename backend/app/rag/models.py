from __future__ import annotations

from dataclasses import dataclass, field


class VectorStoreError(RuntimeError):
    pass


class IsolationError(VectorStoreError):
    """A retrieval result belonged to a different repository. Never returned to callers."""


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    metadata: dict = field(default_factory=dict)


@dataclass(frozen=True)
class SearchHit:
    id: str
    text: str
    metadata: dict
    distance: float  # cosine distance: 0 identical, 1 unrelated, 2 opposite

    @property
    def score(self) -> float:
        return 1.0 - self.distance
