"""Authentication primitives using only the standard library: scrypt password hashing, HS256 tokens, rate limiting."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import time
from collections import defaultdict, deque


class AuthError(Exception):
    pass


def _b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def _unb64(s: str) -> bytes:
    return base64.urlsafe_b64decode(s + "=" * (-len(s) % 4))


def hash_password(password: str, n: int = 2 ** 14) -> str:
    if len(password) < 8:
        raise AuthError("password must be at least 8 characters")
    salt = os.urandom(16)
    dk = hashlib.scrypt(password.encode(), salt=salt, n=n, r=8, p=1, dklen=32)
    return f"scrypt${n}${_b64(salt)}${_b64(dk)}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, n, salt, dk = stored.split("$")
        if scheme != "scrypt":
            return False
        calc = hashlib.scrypt(password.encode(), salt=_unb64(salt), n=int(n), r=8, p=1, dklen=32)
        return hmac.compare_digest(calc, _unb64(dk))
    except (ValueError, TypeError):
        return False


def validate_secret(secret: str) -> None:
    if len(secret or "") < 32 or secret.lower().startswith(("change", "secret", "dev")):
        raise AuthError("JWT_SECRET must be a random string of at least 32 characters (see .env.example)")


def create_token(secret: str, username: str, role: str, ttl_seconds: int = 8 * 3600, now: float | None = None) -> str:
    validate_secret(secret)
    now = int(now if now is not None else time.time())
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps({"sub": username, "role": role, "iat": now, "exp": now + ttl_seconds}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def verify_token(secret: str, token: str, now: float | None = None) -> dict:
    try:
        head, body, sig = token.split(".")
        if json.loads(_unb64(head)).get("alg") != "HS256":          # never trust the token's own algorithm claim ('none' etc.)
            raise AuthError("unsupported token algorithm")
        good = _b64(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, good):
            raise AuthError("bad signature")
        claims = json.loads(_unb64(body))
    except AuthError:
        raise
    except Exception as exc:
        raise AuthError("malformed token") from exc
    if int(claims.get("exp", 0)) < (now if now is not None else time.time()):
        raise AuthError("token expired")
    if claims.get("role") not in ("admin", "user") or not claims.get("sub"):
        raise AuthError("invalid claims")
    return claims


class RateLimiter:
    """Sliding-window limiter (per process)."""

    def __init__(self, max_events: int, window_seconds: float, clock=time.monotonic):
        self.max, self.window, self.clock, self._hits = max_events, window_seconds, clock, defaultdict(deque)

    def allow(self, key: str) -> bool:
        now, q = self.clock(), self._hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        if len(q) >= self.max:
            return False
        q.append(now)
        return True
