"""Solar production, read straight off a GoodWe inverter on the LAN (no cloud) through the
`goodwe` library - production only: without an energy meter on the inverter there's no grid
import/export or house consumption to read (the library's `house_consumption` just mirrors
production in that case, so it isn't used)."""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from typing import Any

import goodwe

from ..activity import Activity
from .models import SolarResponse

logger = logging.getLogger(__name__)

POLL_SECONDS = 30
# With nobody using Homie. Not off entirely: the inverter is asleep by the evening, so today's
# production has to be picked up during the day.
IDLE_POLL_SECONDS = 15 * 60
# Covers the library's own retries plus, on a fresh connection, its model detection. Without a
# cap of our own, an attempt against a sleeping inverter runs for as long as those take.
READ_TIMEOUT_SECONDS = 10


class SolarService:
    """Holds the latest reading so every client reads from one shared cache."""

    def __init__(self, host: str, tz: dt.tzinfo) -> None:
        self.host = host
        self._tz = tz
        self._inverter: goodwe.Inverter | None = None
        self._reading: dict[str, Any] | None = None
        self._updated_at: dt.datetime | None = None
        self._reachable = False
        self._attempted = False

    def get(self) -> SolarResponse:
        if not self.host:
            status = "not_configured"
        elif not self._attempted:
            status = "loading"
        else:
            status = "ok" if self._reachable else "asleep"

        reading = self._reading or {}
        is_from_today = (
            self._updated_at is not None
            and self._updated_at.astimezone(self._tz).date() == dt.datetime.now(self._tz).date()
        )
        return SolarResponse(
            status=status,
            updated_at=self._updated_at,
            # An inverter that isn't answering isn't producing - its last reading may be hours
            # old, and showing that as current would be wrong.
            power_w=(reading.get("ppv") if self._reachable else 0) if self._attempted else None,
            today_kwh=reading.get("e_day") if is_from_today else None,
            total_kwh=reading.get("e_total"),
            temperature_c=reading.get("temperature") if self._reachable else None,
        )

    async def refresh(self) -> bool:
        try:
            async with asyncio.timeout(READ_TIMEOUT_SECONDS):
                if self._inverter is None:
                    self._inverter = await goodwe.connect(self.host)
                self._reading = await self._inverter.read_runtime_data()
        except (goodwe.InverterError, TimeoutError, OSError) as exc:
            # Logged on the change only - this is the normal state all night, every 30s.
            if self._reachable or not self._attempted:
                logger.info("Solar inverter not answering (asleep?): %s", exc or type(exc).__name__)
            # Drop the connection too: after a night off the network it may come back changed.
            self._inverter = None
            self._reachable = False
            self._attempted = True
            return False
        if not self._reachable:
            logger.info("Solar inverter is answering")
        self._updated_at = dt.datetime.now(dt.UTC)
        self._reachable = True
        self._attempted = True
        return True


async def run_solar_poller(service: SolarService, activity: Activity) -> None:
    while True:
        await service.refresh()
        await activity.wait_for_next(POLL_SECONDS, IDLE_POLL_SECONDS)
