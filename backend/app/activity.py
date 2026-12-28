"""Knows whether anyone has Homie open, so the pollers can rest while nobody does."""

from __future__ import annotations

import asyncio
import time

from starlette.requests import HTTPConnection

# An open screen asks for something every 30 seconds and a hidden one stops asking
# (frontend/src/utils/pollWhileVisible.ts), so this allows for a few lost requests.
IDLE_AFTER_SECONDS = 120


class Activity:
    def __init__(self) -> None:
        self._last_request: float | None = None
        self._woken = asyncio.Event()

    @property
    def is_active(self) -> bool:
        return (
            self._last_request is not None
            and time.monotonic() - self._last_request < IDLE_AFTER_SECONDS
        )

    def note(self) -> None:
        self._last_request = time.monotonic()
        self._woken.set()

    async def wait_for_next(self, interval: float, idle_interval: float | None = None) -> None:
        """Wait until it's time to poll again: `interval` after the last poll while someone is
        using Homie, otherwise `idle_interval` (None: not at all). Someone opening it ends the
        idle wait, so an overdue poll runs right away."""
        started = time.monotonic()
        while True:
            elapsed = time.monotonic() - started
            if self.is_active:
                if elapsed >= interval:
                    return
                await asyncio.sleep(interval - elapsed)
                continue
            if idle_interval is not None and elapsed >= idle_interval:
                return
            self._woken.clear()
            try:
                async with asyncio.timeout(
                    None if idle_interval is None else idle_interval - elapsed
                ):
                    await self._woken.wait()
            except TimeoutError:
                return


async def note_activity(connection: HTTPConnection) -> None:
    """Dependency for the routes behind the PIN. The WebSocket doesn't count: a hidden tab
    keeps it open."""
    if connection.scope["type"] == "http":
        connection.app.state.activity.note()
