"""Tests of the setup dialogs."""

import pytest
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.kea_roost.config_flow import normalize_url
from custom_components.kea_roost.const import CONF_SIDEBAR, DOMAIN

from .conftest import TOKEN, URL, serve

INPUT = {CONF_URL: f"{URL}/ ", CONF_TOKEN: f" {TOKEN}", CONF_VERIFY_SSL: True}


async def _start(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return result["flow_id"]


async def test_user(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A wrong token can be corrected in the same dialog."""
    flow = await _start(hass)
    aioclient_mock.get(f"{URL}/api/meta", status=401, json={"error": "no"})
    result = await hass.config_entries.flow.async_configure(flow, INPUT)
    assert result["errors"] == {"base": "invalid_auth"}
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{URL}/api/meta", text="<html>login</html>")
    result = await hass.config_entries.flow.async_configure(flow, INPUT)
    assert result["errors"] == {"base": "cannot_connect"}
    result = await hass.config_entries.flow.async_configure(
        flow, {**INPUT, CONF_URL: "roost.example.com"}
    )
    assert result["errors"] == {CONF_URL: "invalid_url"}
    serve(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(flow, INPUT)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {
        CONF_URL: URL,
        CONF_TOKEN: TOKEN,
        CONF_VERIFY_SSL: True,
    }


async def test_same_address_twice(
    hass: HomeAssistant, entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """One address is set up once."""
    serve(aioclient_mock)
    result = await hass.config_entries.flow.async_configure(await _start(hass), INPUT)
    assert result["reason"] == "already_configured"


async def test_reauth(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """A new token replaces the old one."""
    result = await loaded.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_TOKEN: "kr_new"}
    )
    assert result["reason"] == "reauth_successful"
    assert loaded.data == {**loaded.data, CONF_TOKEN: "kr_new", CONF_URL: URL}
    await hass.async_block_till_done()


async def test_reconfigure(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The settings can change, and the form does not reveal the token."""
    result = await loaded.start_reconfigure_flow(hass)
    shown = {
        str(key): (key.description or {}).get("suggested_value")
        for key in result["data_schema"].schema
    }
    assert shown[CONF_URL] == URL and TOKEN not in shown.values()
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**INPUT, CONF_VERIFY_SSL: False}
    )
    assert result["reason"] == "reconfigure_successful"
    assert loaded.data[CONF_VERIFY_SSL] is False
    await hass.async_block_till_done()


async def _set_sidebar(hass: HomeAssistant, entry: MockConfigEntry, on: bool) -> None:
    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_SIDEBAR: on}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()


async def test_sidebar(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """The page comes and goes with its option, and only administrators get it."""
    path = f"kea-roost-{loaded.entry_id.lower()}"
    panels = hass.data[DATA_PANELS]
    assert path not in panels
    await _set_sidebar(hass, loaded, True)
    panel = panels[path]
    assert panel.require_admin and panel.sidebar_title == "Kea Roost"
    assert panel.config["config_entry_id"] == loaded.entry_id
    assert panel.config["_panel_custom"]["module_url"].endswith("/kea-roost.js")
    assert await hass.config_entries.async_reload(loaded.entry_id)
    assert path in panels
    await _set_sidebar(hass, loaded, False)
    assert path not in panels
    await _set_sidebar(hass, loaded, True)
    assert await hass.config_entries.async_unload(loaded.entry_id)
    assert path not in panels


async def test_sidebar_of_two_entries(
    hass: HomeAssistant, loaded: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """Each Kea Roost can have its page."""
    other = MockConfigEntry(domain=DOMAIN, title="Second", data=dict(loaded.data))
    other.add_to_hass(hass)
    assert await hass.config_entries.async_setup(other.entry_id)
    for entry in (loaded, other):
        await _set_sidebar(hass, entry, True)
    titles = {panel.sidebar_title for panel in hass.data[DATA_PANELS].values()}
    assert {"Kea Roost", "Second"} <= titles


@pytest.mark.parametrize(
    ("text", "url"),
    [
        ("http://192.0.2.5:8080/", "http://192.0.2.5:8080"),
        (
            "https://roost.example.com/sub/?a=b#/devices",
            "https://roost.example.com/sub",
        ),
        ("ftp://roost.example.com", None),
        ("https://user:secret@roost.example.com", None),
        ("", None),
    ],
)
def test_normalize_url(text: str, url: str | None) -> None:
    """Only a plain web address is accepted."""
    assert normalize_url(text) == url
