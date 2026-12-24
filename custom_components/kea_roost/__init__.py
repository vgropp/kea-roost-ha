"""Shows DHCP leases and WiFi clients of Kea Roost in Home Assistant."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import probatio
from homeassistant.components import websocket_api
from homeassistant.components.frontend import add_extra_js_url, async_remove_panel
from homeassistant.components.http import StaticPathConfig
from homeassistant.components.panel_custom import async_register_panel
from homeassistant.components.websocket_api import WebSocketCommandHandler
from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service import async_register_admin_service
from homeassistant.helpers.typing import ConfigType
from homeassistant.loader import async_get_integration

from .api import KeaRoostClient, KeaRoostError, normalize_mac
from .const import (
    ATTR_CONFIG_ENTRY_ID,
    ATTR_MAC,
    CONF_SIDEBAR,
    COUNTS,
    DOMAIN,
    FRONTEND_FILE,
    FRONTEND_URL,
    SERVICE_DISCONNECT,
)
from .coordinator import KeaRoostConfigEntry, KeaRoostCoordinator

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

DISCONNECT_SCHEMA = probatio.Schema(
    {
        probatio.Required(ATTR_MAC): cv.string,
        probatio.Optional(ATTR_CONFIG_ENTRY_ID): cv.string,
    }
)


def _loaded_entry(hass: HomeAssistant, entry_id: str | None) -> KeaRoostConfigEntry:
    """Return the entry with this id, or the first one without an id."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry_id in (None, entry.entry_id) and (
            entry.state is ConfigEntryState.LOADED
        ):
            return entry
    raise ServiceValidationError(
        translation_domain=DOMAIN, translation_key="not_loaded"
    )


async def _frontend_url(hass: HomeAssistant) -> str:
    """Return the address of the folder with the card and the page."""
    integration = await async_get_integration(hass, DOMAIN)
    return FRONTEND_URL.format(version=integration.version)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register what all entries share: the card, its data and the action."""
    url = await _frontend_url(hass)
    await hass.http.async_register_static_paths(
        [StaticPathConfig(url, str(Path(__file__).parent / "frontend"), True)]
    )
    add_extra_js_url(hass, f"{url}/{FRONTEND_FILE}")
    for command in (ws_devices, ws_leases, ws_overview):
        websocket_api.async_register_command(hass, command)

    async def disconnect(call: ServiceCall) -> None:
        entry = _loaded_entry(hass, call.data.get(ATTR_CONFIG_ENTRY_ID))
        try:
            mac = normalize_mac(call.data[ATTR_MAC])
        except ValueError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_mac"
            ) from err
        coordinator = entry.runtime_data
        try:
            await coordinator.client.disconnect(mac)
        except KeaRoostError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="disconnect_failed",
                translation_placeholders={"error": str(err)},
            ) from err
        await coordinator.async_request_refresh()

    async_register_admin_service(
        hass, DOMAIN, SERVICE_DISCONNECT, disconnect, DISCONNECT_SCHEMA
    )
    return True


async def async_setup_entry(hass: HomeAssistant, entry: KeaRoostConfigEntry) -> bool:
    """Start polling one Kea Roost."""
    session = async_get_clientsession(hass, verify_ssl=entry.data[CONF_VERIFY_SSL])
    client = KeaRoostClient(session, entry.data[CONF_URL], entry.data[CONF_TOKEN])
    coordinator = KeaRoostCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    if entry.options.get(CONF_SIDEBAR):
        # with the id, several entries and dashboards of any name fit next to it
        path = f"kea-roost-{entry.entry_id.lower()}"
        await async_register_panel(
            hass,
            path,
            "kea-roost-panel",
            sidebar_title=entry.title,
            sidebar_icon="mdi:lan",
            module_url=f"{await _frontend_url(hass)}/{FRONTEND_FILE}",
            config={ATTR_CONFIG_ENTRY_ID: entry.entry_id},
            require_admin=True,
        )
        entry.async_on_unload(lambda: async_remove_panel(hass, path))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: KeaRoostConfigEntry) -> bool:
    """Stop polling."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


# The lists go over these commands and not into attributes: those would fill the
# recorder, and every user could read who is at home.
type Answer = Callable[[HomeAssistant, KeaRoostConfigEntry], dict[str, Any]]


def _admin_command(name: str) -> Callable[[Answer], WebSocketCommandHandler]:
    """Make a command for administrators from what it adds to the common answer."""

    def decorate(answer: Answer) -> WebSocketCommandHandler:
        @websocket_api.websocket_command(
            {
                probatio.Required("type"): f"{DOMAIN}/{name}",
                probatio.Optional(ATTR_CONFIG_ENTRY_ID): str,
            }
        )
        @websocket_api.require_admin
        @callback
        def handle(
            hass: HomeAssistant,
            connection: websocket_api.ActiveConnection,
            msg: dict[str, Any],
        ) -> None:
            try:
                entry = _loaded_entry(hass, msg.get(ATTR_CONFIG_ENTRY_ID))
            except ServiceValidationError:
                connection.send_error(
                    msg["id"],
                    websocket_api.ERR_NOT_FOUND,
                    "Kea Roost is not set up or offline",
                )
                return
            coordinator = entry.runtime_data
            connection.send_result(
                msg["id"],
                {
                    "config_entry_id": entry.entry_id,
                    "available": coordinator.last_update_success,
                    "can_disconnect": coordinator.data.can_disconnect,
                    "warnings": coordinator.data.warnings,
                    **answer(hass, entry),
                },
            )

        return handle

    return decorate


@_admin_command("devices")
def ws_devices(hass: HomeAssistant, entry: KeaRoostConfigEntry) -> dict[str, Any]:
    """Send the devices."""
    return {"rows": entry.runtime_data.data.devices}


@_admin_command("leases")
def ws_leases(hass: HomeAssistant, entry: KeaRoostConfigEntry) -> dict[str, Any]:
    """Send the leases of both families."""
    return {"rows": entry.runtime_data.data.leases}


@_admin_command("overview")
def ws_overview(hass: HomeAssistant, entry: KeaRoostConfigEntry) -> dict[str, Any]:
    """Send what the first tab of the page shows."""
    data = entry.runtime_data.data
    registry = er.async_get(hass)
    return {
        "url": entry.data[CONF_URL],
        "outdated": data.outdated,
        "counts": {key: getattr(data, key) for key in COUNTS},
        "entities": {
            key: registry.async_get_entity_id(
                Platform.SENSOR, DOMAIN, f"{entry.entry_id}_{key}"
            )
            for key in COUNTS
        },
        "servers": list(data.servers.values()),
        "pools": list(data.pools.values()),
        "devices": data.devices,
    }
