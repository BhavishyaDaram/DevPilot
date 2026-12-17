from abc import ABC, abstractmethod
from dataclasses import dataclass


@dataclass(frozen=True)
class LLMResult:
    text: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None


class LLMProvider(ABC):
    """Provider-agnostic interface so agents never import a vendor SDK."""

    @abstractmethod
    def generate(self, prompt: str, system: str | None = None) -> LLMResult: ...
