"""Keep secrets out of the vector database: skip secret-bearing files, drop secret-bearing chunks."""
from __future__ import annotations

import fnmatch
import re

SECRET_FILE_GLOBS = [".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "*.keystore", "*.jks", "id_rsa*", "id_ed25519*",
                     "*.kdbx", ".npmrc", ".pypirc", ".netrc", "credentials*", "*secret*", "*.token", ".aws/*", ".ssh/*", ".git-credentials"]
SECRET_PATTERNS = [re.compile(p) for p in [
    r"ghp_[A-Za-z0-9]{30,}", r"github_pat_[A-Za-z0-9_]{30,}", r"gh[ousr]_[A-Za-z0-9]{30,}", r"AKIA[0-9A-Z]{16}",
    r"AIza[0-9A-Za-z_\-]{35}", r"-----BEGIN [A-Z ]*PRIVATE KEY-----", r"sk-[A-Za-z0-9]{32,}", r"xox[baprs]-[A-Za-z0-9-]{10,}",
    r"(?i)(api[_-]?key|secret|token|passwd|password)\s*[:=]\s*['\"][^'\"\s]{12,}['\"]",
]]


def is_secret_path(rel_path: str) -> bool:
    rel = rel_path.replace("\\", "/")
    name = rel.rsplit("/", 1)[-1].lower()
    return any(fnmatch.fnmatch(rel.lower(), g) or fnmatch.fnmatch(name, g) for g in SECRET_FILE_GLOBS)


def contains_secret(text: str) -> bool:
    return any(p.search(text) for p in SECRET_PATTERNS)
