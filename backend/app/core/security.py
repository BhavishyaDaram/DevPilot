"""Authentication primitives: scrypt password hashing, HS256 JWT tokens, and rate limiting."""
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


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(encoded: str) -> bytes:
    return base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))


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
    issued_at = int(now if now is not None else time.time())
    head = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}, separators=(",", ":")).encode())
    body = _b64(json.dumps({"sub": username, "role": role, "iat": issued_at, "exp": issued_at + ttl_seconds}, separators=(",", ":")).encode())
    sig = _b64(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
    return f"{head}.{body}.{sig}"


def verify_token(secret: str, token: str, now: float | None = None) -> dict:
    try:
        head, body, sig = token.split(".")
        # Reject tokens claiming another algorithm (e.g. 'none') before signature checks.
        if json.loads(_unb64(head)).get("alg") != "HS256":
            raise AuthError("unsupported token algorithm")
        expected = _b64(hmac.new(secret.encode(), f"{head}.{body}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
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
    """Per-process sliding-window rate limiter."""

    def __init__(self, max_events: int, window_seconds: float, clock=time.monotonic):
        self.max = max_events
        self.window = window_seconds
        self.clock = clock
        self._hits = defaultdict(deque)

    def allow(self, key: str) -> bool:
        now = self.clock()
        timestamps = self._hits[key]
        while timestamps and now - timestamps[0] > self.window:
            timestamps.popleft()
        if len(timestamps) >= self.max:
            return False
        timestamps.append(now)
        return True
