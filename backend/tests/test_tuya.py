from __future__ import annotations

import asyncio

import pytest

from app.devices import tuya
from app.devices.tuya import TuyaDeviceConfig, TuyaDriver, TuyaUnreachableError


@pytest.fixture
def hardware(monkeypatch):
    class Hardware:
        dps = {"20": False}
        write_reply = {"dps": {"20": True}}
        read_reply = None
        connections = 0

        def __call__(self, *args, **kwargs):
            self.connections += 1
            return self

        def set_socketTimeout(self, seconds): ...

        def set_socketRetryLimit(self, limit): ...

        def set_multiple_values(self, dps):
            self.dps = {**self.dps, **dps}
            return self.write_reply

        def status(self):
            return self.read_reply or {"dps": self.dps}

    hardware = Hardware()
    monkeypatch.setattr(tuya.tinytuya, "Device", hardware)
    return hardware


@pytest.fixture
def driver(hardware):
    return TuyaDriver(
        TuyaDeviceConfig(
            id="led",
            name="LED",
            room="Room",
            type="light",
            tuya_id="x",
            local_key="x",
            ip="192.0.2.1",
            dps={"is_on": "20"},
        )
    )


@pytest.mark.parametrize("reply", [{"dps": {"20": True}}, None])
def test_write_reports_what_the_device_says_afterwards(driver, hardware, reply):
    hardware.write_reply = reply  # None: acknowledged, without the new state
    assert asyncio.run(driver.apply({"is_on": True})) == {"is_on": True}


def test_write_error_is_unreachable(driver, hardware):
    hardware.write_reply = {"Error": "Network Error", "Err": "901"}
    with pytest.raises(TuyaUnreachableError):
        asyncio.run(driver.apply({"is_on": True}))


def test_acknowledged_write_still_fails_if_the_state_cannot_be_read(driver, hardware):
    hardware.write_reply = None
    hardware.read_reply = {"Error": "Network Error", "Err": "901"}
    with pytest.raises(TuyaUnreachableError):
        asyncio.run(driver.apply({"is_on": True}))


def test_conversations_do_not_share_a_connection(driver, hardware):
    asyncio.run(driver.read_state())
    asyncio.run(driver.read_state())
    assert hardware.connections == 2
