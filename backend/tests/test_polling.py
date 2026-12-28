from __future__ import annotations

import asyncio
import logging

import httpx
import pytest

from app import activity as activity_module
from app.activity import Activity
from app.devices.models import Device
from app.devices.registry import DeviceRegistry
from app.devices.smartthings import (
    SmartThingsDeviceConfig,
    SmartThingsDriver,
    SmartThingsUnreachableError,
)
from app.logs import _FailedRequestsOnly


async def finishes(coroutine, within: float) -> bool:
    try:
        await asyncio.wait_for(coroutine, within)
    except TimeoutError:
        return False
    return True


def test_active_polls_at_the_interval():
    async def run():
        activity = Activity()
        activity.note()
        assert not await finishes(activity.wait_for_next(0.2), 0.05)
        assert await finishes(activity.wait_for_next(0.05), 0.5)

    asyncio.run(run())


def test_idle_does_not_poll_unless_asked_to():
    async def run():
        activity = Activity()
        assert not await finishes(activity.wait_for_next(0.01), 0.15)
        assert await finishes(activity.wait_for_next(0.01, idle_interval=0.05), 0.5)

    asyncio.run(run())


def test_opening_homie_wakes_every_poller():
    async def run():
        activity = Activity()
        waiting = [asyncio.create_task(activity.wait_for_next(0.01)) for _ in range(3)]
        await asyncio.sleep(0.05)
        assert not any(task.done() for task in waiting)
        activity.note()
        assert await finishes(asyncio.gather(*waiting), 0.5)

    asyncio.run(run())


def test_goes_idle_when_requests_stop(monkeypatch):
    monkeypatch.setattr(activity_module, "IDLE_AFTER_SECONDS", 0.05)

    async def run():
        activity = Activity()
        activity.note()
        assert not await finishes(activity.wait_for_next(0.1), 0.3)

    asyncio.run(run())


def test_payment_required_pauses_requests_but_keeps_the_sign_in_alive():
    calls = {"api": 0, "token": 0}

    def answer(request):
        calls["api"] += 1
        return httpx.Response(402)

    class Tokens:
        async def get_token(self):
            calls["token"] += 1
            return "x"

    async def run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(answer)) as http:
            config = SmartThingsDeviceConfig(
                id="ac", name="AC", room="Room", type="ac", smartthings_id="x"
            )
            driver = SmartThingsDriver(config, http, Tokens())
            for _ in range(3):
                with pytest.raises(SmartThingsUnreachableError, match="402"):
                    await driver.read_state()

    asyncio.run(run())
    assert calls == {"api": 1, "token": 3}


def test_offline_is_logged_once(caplog):
    caplog.set_level(logging.INFO)

    async def run():
        registry = DeviceRegistry()
        registry.seed([Device(id="led", name="LED", room="Room", type="light", state={})])
        for _ in range(3):
            await registry.set_online("led", False, "no answer")
        for _ in range(3):
            await registry.set_full_state("led", {"is_on": True})

    asyncio.run(run())
    assert [r.getMessage() for r in caplog.records if r.name == "app.devices.registry"] == [
        "Device led went offline: no answer",
        "Device led is back online",
    ]


@pytest.mark.parametrize(("status", "kept"), [(200, False), (304, False), (401, True), (502, True)])
def test_access_log_keeps_failures(status, kept):
    args = ("client", "GET", "/", "1.1", status)
    record = logging.LogRecord("uvicorn.access", 20, "", 0, '%s - "%s %s HTTP/%s" %d', args, None)
    assert _FailedRequestsOnly().filter(record) is kept
