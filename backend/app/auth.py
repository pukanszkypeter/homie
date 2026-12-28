"""PIN sign-in: one shared PIN, a signed session cookie, and a lockout against guessing."""

from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import time
from pathlib import Path

from fastapi import HTTPException, WebSocketException, status
from starlette.requests import HTTPConnection

SESSION_COOKIE = "homie_session"
SESSION_SECONDS = 180 * 24 * 60 * 60

FREE_ATTEMPTS = 5
FIRST_LOCK_SECONDS = 30
MAX_LOCK_SECONDS = 15 * 60


class PinLocked(Exception):
    def __init__(self, retry_after: int) -> None:
        super().__init__(f"Locked for {retry_after}s")
        self.retry_after = retry_after


class PinAuth:
    """Checks the PIN and issues sessions. An empty PIN turns the whole gate off.

    Sessions are signed rather than stored, so they survive a restart. The signing key is a
    random secret kept in a file, mixed with the PIN: changing the PIN signs everyone out, and
    a leaked cookie can't be used to work out the PIN offline.
    """

    def __init__(self, pin: str, secret_file: Path) -> None:
        self._pin = pin
        self._key = (
            hmac.digest(_load_or_create_secret(secret_file), pin.encode(), hashlib.sha256)
            if pin
            else b""
        )
        self._failures = 0
        self._locked_until = 0.0

    @property
    def is_required(self) -> bool:
        return bool(self._pin)

    def sign_in(self, pin: str) -> str | None:
        """Return a new session token, or None for a wrong PIN. Raises PinLocked.

        The lockout is shared by all clients on purpose: behind Docker's network every client
        can appear under the same address, and a per-address limit is easy to get around on a
        LAN. Devices that are already signed in aren't affected by it.
        """
        remaining = self._locked_until - time.monotonic()
        if remaining > 0:
            raise PinLocked(int(remaining) + 1)
        if not hmac.compare_digest(pin.encode(), self._pin.encode()):
            self._failures += 1
            if self._failures >= FREE_ATTEMPTS:
                doublings = min(self._failures - FREE_ATTEMPTS, 10)
                lock = min(FIRST_LOCK_SECONDS * 2**doublings, MAX_LOCK_SECONDS)
                self._locked_until = time.monotonic() + lock
            return None
        self._failures = 0
        expires = str(int(time.time()) + SESSION_SECONDS)
        return f"{expires}.{self._sign(expires)}"

    def is_valid(self, token: str | None) -> bool:
        if not self.is_required:
            return True
        expires, _, signature = (token or "").partition(".")
        if not hmac.compare_digest(signature.encode(), self._sign(expires).encode()):
            return False
        return int(expires) > time.time()

    def _sign(self, expires: str) -> str:
        return hmac.new(self._key, expires.encode(), hashlib.sha256).hexdigest()


def _load_or_create_secret(path: Path) -> bytes:
    if not path.exists():
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as file:
            file.write(secrets.token_hex(32).encode())
    secret = path.read_bytes()
    if len(secret) < 64:
        raise RuntimeError(f"{path.name} is damaged - delete it to create a new one")
    return secret


async def require_session(connection: HTTPConnection) -> None:
    """Dependency for everything behind the PIN - works for REST routes and the WebSocket."""
    auth: PinAuth = connection.app.state.auth
    if auth.is_valid(connection.cookies.get(SESSION_COOKIE)):
        return
    if connection.scope["type"] == "websocket":
        raise WebSocketException(status.WS_1008_POLICY_VIOLATION)
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Sign in with the PIN first")
