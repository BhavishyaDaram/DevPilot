"""Deterministic relevant-file identification from issue text (no LLM, no execution).

Issue text is untrusted: it is only mined for search terms, never interpreted
as instructions.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from app.tools.base import logger
from app.tools.repository import _is_binary, _is_test_file, _walk

STOPWORDS = frozenset("""
this that with from have when then than into over also should would could there their
about which where while after before returns return error issue please fix add make
user users the and for are not but you your can does doesn't dont just only some more
""".split())
FILE_RE = re.compile(r"[\w./-]+\.(?:py|js|jsx|ts|tsx|java|go|rs|rb|cs|cpp|c|php|json|toml|ya?ml|md)\b")
IDENT_RE = re.compile(r"\b(?:[a-z]+(?:_[a-z0-9]+)+|[A-Z][a-z0-9]+(?:[A-Z][a-z0-9]+)+|[a-z]+(?:[A-Z][a-z0-9]+)+)\b")
WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9]{3,}")
MAX_SCAN_FILES = 3000
MAX_SCAN_BYTES = 200_000


def extract_terms(text: str, max_terms: int = 40) -> tuple[dict[str, float], list[str]]:
    """Return (term -> weight, explicit file mentions)."""
    mentions = sorted({m.group(0).lstrip("./") for m in FILE_RE.finditer(text)})
    terms: dict[str, float] = {}

    def add(t: str, w: float) -> None:
        t = t.lower()
        if len(t) >= 3 and t not in STOPWORDS:
            terms[t] = max(terms.get(t, 0), w)

    for ident in IDENT_RE.findall(text):
        add(ident, 3.0)
        for part in re.split(r"_|(?<=[a-z0-9])(?=[A-Z])", ident):
            add(part, 1.0)
    for word in WORD_RE.findall(text):
        add(word, 1.0)
        if word.endswith("s") and len(word) > 4:
            add(word[:-1], 1.0)
    top = sorted(terms.items(), key=lambda kv: (-kv[1], kv[0]))[:max_terms]
    return dict(top), mentions


def find_relevant_files(
    root: str | Path, issue_title: str, issue_body: str = "", max_results: int = 10
) -> list[dict]:
    root_r = Path(root).resolve()
    terms, mentions = extract_terms(f"{issue_title}\n{issue_body}")
    docs: list[tuple[str, str, dict[str, int]]] = []
    for i, p in enumerate(_walk(root_r)):
        if i >= MAX_SCAN_FILES:
            break
        try:
            if p.stat().st_size > MAX_SCAN_BYTES:
                continue
            data = p.read_bytes()
        except OSError:
            continue
        if _is_binary(data):
            continue
        text = data.decode("utf-8", errors="replace").lower()
        docs.append((p.relative_to(root_r).as_posix(), text, {t: text.count(t) for t in terms}))

    n = max(len(docs), 1)
    df = {t: sum(1 for _, _, c in docs if c[t] > 0) for t in terms}
    results = []
    for rel, _text, counts in docs:
        rel_l, score, hits = rel.lower(), 0.0, []
        for m in mentions:
            if rel_l == m.lower() or rel_l.endswith("/" + m.lower()) or rel_l.rsplit("/", 1)[-1] == m.lower():
                score += 20
                hits.append(f"mentioned:{m}")
        for t, w in terms.items():
            idf = math.log(1 + n / (df[t] or n))
            if t in rel_l:
                score += 3 * w * idf
                hits.append(f"path:{t}")
            if counts[t]:
                score += w * (1 + math.log(counts[t])) * idf
                hits.append(t)
                # Definition sites matter more than call sites for named identifiers.
                if w >= 3 and re.search(rf"\b(?:def|class|function|func|fn)\s+{re.escape(t)}\b", _text):
                    score += 4 * w * idf
                    hits.append(f"defines:{t}")
        if score > 0:
            results.append({
                "path": rel, "score": round(score, 2), "is_test": _is_test_file(rel),
                "reasons": sorted(set(hits))[:6],
            })
    results.sort(key=lambda r: (-r["score"], r["path"]))
    logger.info("find_relevant_files terms=%d candidates=%d", len(terms), len(results))
    return results[:max_results]
