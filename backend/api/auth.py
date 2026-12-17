"""No accounts: each browser gets a private space (its own documents and index),
identified by an HS256 signed token (stdlib only)."""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

import config

GUEST_PREFIX = "guest-"
# On your own machine a space should last as long as the browser remembers it.
LOCAL_TOKEN_TTL_SECONDS = 10 * 365 * 24 * 3600


class AuthError(Exception):
    pass


@dataclass(frozen=True)
class User:
    id: str

    @property
    def root(self) -> Path:
        return config.USERS_ROOT / self.id

    @property
    def data_dir(self) -> Path:
        return self.root / "data"

    @property
    def storage_dir(self) -> Path:
        return self.root / "storage"


def new_space() -> User:
    user = User(id=GUEST_PREFIX + uuid.uuid4().hex)
    user.data_dir.mkdir(parents=True)
    (user.root / ".created").write_text(str(time.time()))
    return user


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _unb64(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _secret() -> bytes:
    env = os.getenv("AUTH_SECRET")
    if env:
        return env.encode()
    path = config.USERS_ROOT / ".auth_secret"
    config.USERS_ROOT.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        path.write_text(secrets.token_hex(32))
        path.chmod(0o600)
    return path.read_text().strip().encode()


def issue_token(user: User, ttl: int | None = None) -> str:
    if ttl is None:
        ttl = config.DEMO_TTL_HOURS * 3600 if config.DEMO_MODE else LOCAL_TOKEN_TTL_SECONDS
    header = _b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = _b64(json.dumps({"sub": user.id, "exp": int(time.time()) + ttl}).encode())
    sig = _b64(hmac.new(_secret(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


def decode_token(token: str) -> User:
    try:
        header, payload, sig = token.split(".")
        expected = _b64(hmac.new(_secret(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(sig, expected):
            raise AuthError("invalid token")
        data = json.loads(_unb64(payload))
    except AuthError:
        raise
    except Exception as exc:
        raise AuthError("invalid token") from exc
    if data.get("exp", 0) < time.time():
        raise AuthError("token expired")
    user = User(id=data["sub"])
    if not user.root.is_dir():
        raise AuthError("this space no longer exists")
    return user
