"""Helpers for requesting and validating structured JSON replies from LLMs."""
from __future__ import annotations

import json
import re
from typing import Callable

from app.services.llm.base import LLMProvider
from app.tools.base import logger


class AgentOutputError(ValueError):
    """Raised when a model response cannot be parsed or fails validation."""


def extract_json(text: str) -> dict | None:
    cleaned = re.sub(r"```(?:json)?", "", text or "")
    start, end = cleaned.find("{"), cleaned.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(cleaned[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def ask_json(llm: LLMProvider, system: str, prompt: str, parser: Callable[[dict], object], retries: int = 1):
    last_error = ""
    for attempt in range(retries + 1):
        current_prompt = (
            prompt
            if attempt == 0
            else f"{prompt}\n\nYour previous reply was rejected: {last_error}\nReply with ONLY the corrected JSON object."
        )
        data = extract_json(llm.generate(current_prompt, system=system).text)
        if data is None:
            last_error = "it was not a valid JSON object"
            continue
        try:
            return parser(data)
        except AgentOutputError as exc:
            last_error = str(exc)
            logger.warning("agent output rejected (attempt %d): %s", attempt + 1, last_error)
    raise AgentOutputError(last_error or "invalid model output")


def fence(tag: str, content: str) -> str:
    """Wrap untrusted content in XML-like tags and escape any closing tag inside it."""
    return f"<{tag}>\n{content.replace(f'</{tag}', f'<\\/{tag}')}\n</{tag}>"
