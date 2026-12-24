"""Tests of the data, the card and the action."""

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import (
    HomeAssistantError,
    ServiceValidationError,
    Unauthorized,
)
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.service import async_get_all_descriptions
from homeassistant.loader import async_get_integration
from pytest_homeassistant.common import MockConfigEntry, MockUser
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant.typing import ClientSessionGenerator, WebSocketGenerator

from custom_components.kea_roost.const import DOMAIN
from custom_components.kea_roost.coordinator import server_rows

from .conftest import LAPTOP, PHONE, PRINTER, TABLET, TOKEN, URL, answers, serve, server

DISCONNECT_URL = f"{URL}/api/wifi/{PHONE}/disconnect"


async def test_sensors(hass: HomeAssistant, loaded: MockConfigEntry) -> None:
    """The sensors count, and hold no list the recorder would keep."""
    for key, value in {
        "active_leases": "3",
        "wifi_clients": "1",
        "devices_online": "2",
    }.items():
        state = hass.states.get(f"sensor.kea_roost_{key}")
        assert state is not None and state.state == value, key
        assert not [v for v in state.attributes.values() if isinstance(v, list | dict)]


async def test_devices(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """Every device is listed once, with leases of unseen devices."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "kea_roost/devices"})
    result = (await client.receive_json())["result"]
    assert result["available"] and result["can_disconnect"]
    assert result["config_entry_id"] == loaded.entry_id
    assert result["warnings"] == [{"severity": "warn", "message": "same"}]
    rows = {row["mac"]: row for row in result["rows"]}
    assert len(rows) == len(result["rows"]) == 4
    phone = rows[PHONE]
    assert (phone["name"], phone["ap"], phone["signal"], phone["lease"]) == (
        "phone.lan",
        "attic",
        -61,
        "active",
    )
    assert phone["online"]
    assert rows[PRINTER]["name"] == "printer" and rows[PRINTER]["reserved"]
    assert not rows[PRINTER]["online"]
    # its lease has another address than the one it was seen with
    assert rows[TABLET]["lease"] == "active" and rows[TABLET]["ip"] == "192.0.2.101"
    assert rows[LAPTOP]["last_seen"] is None and not rows[LAPTOP]["online"]


@pytest.mark.parametrize("name", ["devices", "leases", "overview"])
async def test_lists_only_for_admins(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    hass_ws_client: WebSocketGenerator,
    hass_read_only_access_token: str,
    name: str,
) -> None:
    """Other users do not get the lists."""
    client = await hass_ws_client(hass, hass_read_only_access_token)
    await client.send_json_auto_id({"type": f"kea_roost/{name}"})
    assert (await client.receive_json())["error"]["code"] == "unauthorized"


async def test_devices_without_entry(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """An unknown or unloaded entry is an error, not a crash."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {"type": "kea_roost/devices", "config_entry_id": "other"}
    )
    assert (await client.receive_json())["error"]["code"] == "not_found"
    assert await hass.config_entries.async_unload(loaded.entry_id)
    await client.send_json_auto_id({"type": "kea_roost/devices"})
    assert (await client.receive_json())["error"]["code"] == "not_found"


async def test_frontend_is_served(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_client: ClientSessionGenerator
) -> None:
    """The frontend loads the card, whose modules share one versioned folder."""
    url = next(
        url
        for url in hass.data["frontend_extra_module_url"].urls
        if url.startswith("/kea_roost/")
    )
    version = (await async_get_integration(hass, DOMAIN)).version
    assert url == f"/kea_roost/{version}/kea-roost.js"
    client = await hass_client()
    for file in ("kea-roost.js", "card.js", "panel.js"):
        response = await client.get(url.replace("kea-roost.js", file))
        assert response.status == 200


async def test_disconnect(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The action sends the MAC and the token."""
    aioclient_mock.post(DISCONNECT_URL, status=204)
    await hass.services.async_call(
        DOMAIN, "disconnect", {"mac": PHONE.upper().replace(":", "-")}, blocking=True
    )
    posts = [call for call in aioclient_mock.mock_calls if call[0] == "POST"]
    assert len(posts) == 1
    assert posts[0][3]["Authorization"] == f"Bearer {TOKEN}"


async def test_action_is_described(
    hass: HomeAssistant, loaded: MockConfigEntry
) -> None:
    """A broken services.yaml would keep the whole frontend from loading."""
    fields = (await async_get_all_descriptions(hass))[DOMAIN]["disconnect"]["fields"]
    assert set(fields) == {"mac", "config_entry_id"}


async def test_disconnect_refused(
    hass: HomeAssistant,
    loaded: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    hass_read_only_user: MockUser,
) -> None:
    """Bad input, other users and errors of Kea Roost do not pass."""
    for data in ({"mac": "../users"}, {"mac": PHONE, "config_entry_id": "other"}):
        with pytest.raises(ServiceValidationError):
            await hass.services.async_call(DOMAIN, "disconnect", data, blocking=True)
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN,
            "disconnect",
            {"mac": PHONE},
            blocking=True,
            context=Context(user_id=hass_read_only_user.id),
        )
    assert not [call for call in aioclient_mock.mock_calls if call[0] == "POST"]
    aioclient_mock.post(
        DISCONNECT_URL, status=403, json={"error": "the API token does not allow this"}
    )
    with pytest.raises(HomeAssistantError, match="does not allow this"):
        await hass.services.async_call(
            DOMAIN, "disconnect", {"mac": PHONE}, blocking=True
        )


async def test_leases(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """Leases of both families have the same form."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "kea_roost/leases"})
    rows = {row["ip"]: row for row in (await client.receive_json())["result"]["rows"]}
    assert len(rows) == 6
    phone, phone6 = rows["192.0.2.100"], rows["2001:db8::100"]
    assert phone.keys() == phone6.keys()
    assert (phone6["name"], phone6["ipv6"], phone6["active"]) == ("phone", True, True)
    assert not rows["192.0.2.103"]["active"]
    prefix = rows["2001:db8:1::/56"]
    assert prefix["name"] == "router" and prefix["reserved"]


async def test_overview(
    hass: HomeAssistant, loaded: MockConfigEntry, hass_ws_client: WebSocketGenerator
) -> None:
    """The page gets the state of the servers, and nothing of their configuration."""
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "kea_roost/overview"})
    answer = await client.receive_json()
    result = answer["result"]
    assert result["counts"] == {
        "active_leases": 3,
        "wifi_clients": 1,
        "devices_online": 2,
    }
    assert result["entities"]["wifi_clients"] == "sensor.kea_roost_wifi_clients"
    assert [(s["name"], s["ipv6"], s["online"]) for s in result["servers"]] == [
        ("primary", False, True),
        ("standby", False, True),
        ("primary", True, True),
    ]
    assert result["pools"][1]["total"] == "18446744073709551616"
    assert not result["outdated"]
    assert "192.0.2.1:8051" not in str(answer) and "routers" not in str(answer)


async def test_server_entities(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """A server that fails turns off, and new servers and subnets get entities."""
    server_id = "binary_sensor.kea_roost_server_standby"
    assert hass.states.get(server_id).state == STATE_ON
    assert hass.states.get("binary_sensor.kea_roost_problem").state == STATE_ON
    assert hass.states.get("sensor.kea_roost_pool_usage_192_0_2_0_24").state == "3.0"
    before = len(er.async_get(hass).entities)

    content = answers()
    dashboard = content["dashboard"]
    dashboard["servers"][1] = server("standby", False)
    dashboard["servers"].append(server("third"))
    dashboard["subnets"].append(
        {"subnet": "198.51.100.0/24", "assigned": 9, "total": 10, "percent": 90}
    )
    content["devices"]["warnings"] = content["leases"]["warnings"] = []
    serve(aioclient_mock, content)
    await loaded.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(server_id).state == STATE_OFF
    assert hass.states.get("binary_sensor.kea_roost_problem").state == STATE_OFF
    assert hass.states.get("binary_sensor.kea_roost_server_third").state == STATE_ON
    assert hass.states.get("sensor.kea_roost_pool_usage_198_51_100_0_24").state == "90"
    assert len(er.async_get(hass).entities) == before + 2


async def test_kea_is_down(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Counts are unknown then, not low, and the servers show why."""
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/meta", json=answers()["meta"])
    aioclient_mock.get(
        f"{URL}/api/dashboard",
        json={
            "server": {"name": "primary", "reachable": False, "error": "refused"},
            "servers": [server("primary", False), server("standby", False)],
            "warnings": [{"severity": "crit", "message": "refused"}],
        },
    )
    for path in ("devices", "leases", "dhcp6/leases"):
        aioclient_mock.get(
            f"{URL}/api/{path}", status=502, json={"error": "Kea unreachable"}
        )
    await loaded.runtime_data.async_refresh()
    data = loaded.runtime_data.data
    assert data.devices is None and data.leases is None
    assert [w["severity"] for w in data.warnings] == ["crit", "warn", "warn", "warn"]
    states = hass.states
    for key in ("active_leases", "wifi_clients", "devices_online"):
        assert states.get(f"sensor.kea_roost_{key}").state == STATE_UNAVAILABLE
    assert (
        states.get("sensor.kea_roost_pool_usage_192_0_2_0_24").state
        == STATE_UNAVAILABLE
    )
    assert states.get("binary_sensor.kea_roost_server_primary").state == STATE_OFF
    assert states.get("binary_sensor.kea_roost_problem").state == STATE_ON


def test_single_server() -> None:
    """Kea Roost does not list a server without others, but it is one."""
    rows = server_rows(
        {
            "server": {"name": "kea", "reachable": True, "version": "3.0.3"},
            "ha": [],
            "servers": [],
            "activeLeases": 4,
        },
        "kea",
    )
    assert list(rows) == ["server_v4_kea"]
    row = rows["server_v4_kea"]
    assert (row["online"], row["severity"], row["active_leases"]) == (True, "ok", 4)
    down = server_rows({"server": {"name": "kea", "reachable": False}}, "kea")
    assert down["server_v4_kea"]["severity"] == "crit"


async def test_ipv6_server_keeps_its_name(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """While the standby stands in, the overview has its name."""
    before = set(loaded.runtime_data.data.servers)
    content = answers()
    content["dashboard"]["server"]["name"] = "standby"
    content["dashboard"]["servers"][0] = server("primary", False)
    serve(aioclient_mock, content)
    await loaded.runtime_data.async_refresh()
    assert set(loaded.runtime_data.data.servers) == before
    state = hass.states.get("binary_sensor.kea_roost_server_primary_ipv6")
    assert state.state == STATE_ON


async def test_older_kea_roost_names_the_cause(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The refused IPv6 leases do not hide why the leases are missing."""
    content = answers()
    for path in ("dashboard", "dhcp6/leases", "leases"):
        del content[path]
    serve(aioclient_mock, content)
    for path in ("dashboard", "dhcp6/leases"):
        aioclient_mock.get(
            f"{URL}/api/{path}", status=403, json={"error": "not allowed"}
        )
    aioclient_mock.get(f"{URL}/api/leases", status=502, json={"error": "Kea is down"})
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert "Kea is down" in entry.reason


async def test_leases_alone_are_enough(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Without a source of devices and without DHCPv6 Kea Roost answers 404."""
    content = answers()
    del content["devices"], content["dhcp6/leases"]
    serve(aioclient_mock, content)
    for path in ("devices", "dhcp6/leases"):
        aioclient_mock.get(
            f"{URL}/api/{path}", status=404, json={"error": "not configured"}
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    assert len(entry.runtime_data.data.devices) == 3


async def test_older_kea_roost(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """One that does not open its overview to tokens still shows the lists."""
    content = answers()
    del content["dashboard"], content["dhcp6/leases"]
    serve(aioclient_mock, content)
    for path in ("dashboard", "dhcp6/leases"):
        aioclient_mock.get(
            f"{URL}/api/{path}", status=403, json={"error": "not allowed"}
        )
    assert await hass.config_entries.async_setup(entry.entry_id)
    data = entry.runtime_data.data
    assert data.outdated and data.active_leases == 3 and not data.servers
    assert data.warnings == [{"severity": "warn", "message": "same"}]
    problem = hass.states.get("binary_sensor.kea_roost_problem")
    assert problem.state == STATE_UNAVAILABLE


PATHS = ("meta", "dashboard", "devices", "leases", "dhcp6/leases")


@pytest.mark.parametrize("status", [302, 404, 500, 502])
async def test_not_ready(
    hass: HomeAssistant,
    entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    status: int,
) -> None:
    """Without a useful answer Home Assistant tries again later."""
    for path in PATHS:
        aioclient_mock.get(f"{URL}/api/{path}", status=status, text="<html>")
    assert not await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_deleted_token(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """A refused token asks for a new one."""
    for path in PATHS:
        aioclient_mock.get(
            f"{URL}/api/{path}", status=401, json={"error": "invalid API token"}
        )
    assert not await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    flows = hass.config_entries.flow.async_progress()
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]
