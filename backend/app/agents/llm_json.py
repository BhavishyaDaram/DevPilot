"""Structured LLM output: ask for JSON, validate with a strict parser, re-ask once with the error."""
from __future__ import annotations

import json
import re
from typing import Callable

from app.services.llm.base import LLMProvider
from app.tools.base import logger


class AgentOutputError(ValueError):
    """The model's reply could not be turned into a valid structured result."""


def extract_json(text: str) -> dict | None:
    text = re.sub(r"```(?:json)?", "", text or "")
    start, end = text.find("{"), text.rfind("}")
    if start == -1 or end <= start:
        return None
    try:
        data = json.loads(text[start:end + 1])
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def ask_json(llm: LLMProvider, system: str, prompt: str, parser: Callable[[dict], object], retries: int = 1):
    """parser(dict) must raise AgentOutputError on invalid content."""
    last = ""
    for attempt in range(retries + 1):
        p = prompt if attempt == 0 else f"{prompt}\n\nYour previous reply was rejected: {last}\nReply with ONLY the corrected JSON object."
        data = extract_json(llm.generate(p, system=system).text)
        if data is None:
            last = "it was not a valid JSON object"
            continue
        try:
            return parser(data)
        except AgentOutputError as exc:
            last = str(exc)
            logger.warning("agent output rejected (attempt %d): %s", attempt + 1, last)
    raise AgentOutputError(last or "invalid model output")


def fence(tag: str, content: str) -> str:
    """Wrap untrusted content so it is clearly data. A closing tag inside the content is defused."""
    return f"<{tag}>\n{content.replace(f'</{tag}', f'<\\/{tag}')}\n</{tag}>"
