from __future__ import annotations

import datetime as dt
from typing import Literal

from pydantic import BaseModel

# "asleep" covers every case where the inverter doesn't answer: it powers its WiFi dongle from
# the panels, so it drops off the network every night. There's no way to tell that apart from
# a real outage from here, and at night the two look the same to the user anyway.
SolarStatus = Literal["not_configured", "loading", "ok", "asleep"]


class SolarResponse(BaseModel):
    status: SolarStatus
    # When the inverter last answered - None until it has, at least once since startup.
    updated_at: dt.datetime | None
    power_w: int | None
    # None once the last reading is from an earlier day: the inverter's own counter only
    # resets when it wakes up, so yesterday's figure would otherwise pass as today's.
    today_kwh: float | None
    total_kwh: float | None
    temperature_c: float | None
