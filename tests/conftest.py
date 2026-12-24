"""Shared test data. All devices and addresses are invented."""

from datetime import timedelta
from typing import Any

import pytest
from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.kea_roost.const import DOMAIN

URL = "https://roost.example.com/kea-roost"
TOKEN = "kr_test"
PHONE = "00:00:5e:00:53:01"
PRINTER = "00:00:5e:00:53:02"
TABLET = "00:00:5e:00:53:03"
LAPTOP = "00:00:5e:00:53:04"


def lease(ip: str, mac: str, active: bool = True, **more: Any) -> dict[str, Any]:
    """Return a lease as Kea Roost sends it."""
    return {
        "ipAddress": ip,
        "hwAddress": mac,
        "hostname": more.pop("hostname", ""),
        "state": "active" if active else "expired",
        "active": active,
        "expires": "2030-01-01T00:00:00Z",
        **more,
    }


def server(name: str, reachable: bool = True, **more: Any) -> dict[str, Any]:
    """Return a Kea server as Kea Roost sends it."""
    if not reachable:
        return {"name": name, "reachable": False, "severity": "crit", **more}
    return {
        "name": name,
        "reachable": True,
        "version": "3.0.3",
        "uptime": 90000,
        "haState": "hot-standby",
        "severity": "ok",
        "activeLeases": 3,
        **more,
    }


def answers() -> dict[str, Any]:
    """Return the answers of a Kea Roost."""
    now = dt_util.utcnow()
    phone_lease = lease("192.0.2.100", PHONE, hostname="phone")
    return {
        "meta": {"serverName": "primary", "version": "1.2.3", "disconnect": True},
        "devices": {
            "devices": [
                {
                    "ipAddress": "192.0.2.100",
                    "hwAddress": PHONE,
                    "hostname": "phone.lan",
                    "vendor": "Example",
                    "wifi": {
                        "accessPoint": "attic",
                        "interface": "home",
                        "signal": -61,
                        "connected": True,
                    },
                    "lastSeen": now.isoformat(),
                    "lease": phone_lease,
                },
                {
                    "ipAddress": "192.0.2.10",
                    "hwAddress": PRINTER,
                    "hostname": "printer.lan",
                    "reservation": {"hostname": "printer"},
                    "wifi": {"accessPoint": "attic", "signal": -80, "connected": False},
                    "lastSeen": (now - timedelta(hours=2)).isoformat(),
                    "lease": None,
                },
                {
                    "ipAddress": "192.0.2.101",
                    "hwAddress": TABLET,
                    "hostname": "tablet.lan",
                    "lastSeen": (now - timedelta(minutes=5)).isoformat(),
                    "lease": None,
                },
            ],
            "warnings": [{"severity": "warn", "message": "same"}],
        },
        "leases": {
            "leases": [
                phone_lease,
                lease("192.0.2.150", TABLET),
                lease("192.0.2.102", LAPTOP, hostname="laptop"),
                lease("192.0.2.103", "00:00:5e:00:53:05", active=False),
            ],
            "warnings": [{"severity": "warn", "message": "same"}],
        },
        "dhcp6/leases": {
            "leases": [
                {
                    "address": "2001:db8::100",
                    "prefixLen": 128,
                    "prefix": False,
                    "hwAddress": PHONE,
                    "hostname": "phone.lan",
                    "subnet": "2001:db8::/64",
                    "state": "active",
                    "active": True,
                    "started": now.isoformat(),
                    "expires": "2030-01-01T00:00:00Z",
                    "device": {"hostname": "phone"},
                },
                {
                    "address": "2001:db8:1::",
                    "prefixLen": 56,
                    "prefix": True,
                    "hostname": "",
                    "state": "expired",
                    "active": False,
                    "reserved": "router",
                },
            ],
            "warnings": [],
        },
        "dashboard": {
            "server": {"name": "primary", "url": "http://192.0.2.1:8051"},
            "servers": [
                server("primary", role="primary", differences=None),
                server("standby", role="peer", differences=2, severity="warn"),
            ],
            "servers6": [],
            "dhcp6": {"reachable": True, "version": "3.0.3", "activeLeases": 1},
            "subnets": [
                {
                    "subnet": "192.0.2.0/24",
                    "assigned": 3,
                    "total": 100,
                    "percent": 3.0,
                    "options": [{"name": "routers", "data": "192.0.2.1"}],
                }
            ],
            "subnets6": [
                {
                    "subnet": "2001:db8::/64",
                    "assigned": 1,
                    "total": "18446744073709551616",
                    "percent": 0,
                }
            ],
            "warnings": [],
        },
    }


def serve(
    aioclient_mock: AiohttpClientMocker, content: dict[str, Any] | None = None
) -> None:
    """Let a Kea Roost answer."""
    aioclient_mock.clear_requests()
    for path, body in (content or answers()).items():
        aioclient_mock.get(f"{URL}/api/{path}", json=body)


@pytest.fixture
def entry(hass: HomeAssistant) -> MockConfigEntry:
    """Return an entry that is not set up yet."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Kea Roost",
        data={CONF_URL: URL, CONF_TOKEN: TOKEN, CONF_VERIFY_SSL: True},
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def loaded(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> MockConfigEntry:
    """Return an entry with data."""
    serve(aioclient_mock)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
