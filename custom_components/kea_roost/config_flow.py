"""Setup of the Kea Roost integration."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import probatio
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from yarl import URL

from .api import KeaRoostAuthError, KeaRoostClient, KeaRoostError
from .const import CONF_SIDEBAR, DOMAIN

TOKEN_FIELD = {probatio.Required(probatio.Secret(CONF_TOKEN)): str}
SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_URL): str,
        **TOKEN_FIELD,
        probatio.Required(CONF_VERIFY_SSL, default=True): bool,
    }
)
# translations may not hold URLs
PLACEHOLDERS = {"example": "https://example.com/kea-roost"}
OPTIONS_SCHEMA = probatio.Schema({probatio.Required(CONF_SIDEBAR, default=False): bool})


def normalize_url(text: str) -> str | None:
    """Return the base address of Kea Roost, or None if it is none."""
    try:
        url = URL(text.strip())
    except ValueError:
        return None
    if url.scheme not in ("http", "https") or not url.host or url.user or url.password:
        return None
    return str(url.with_query(None).with_fragment(None)).rstrip("/")


class KeaRoostConfigFlow(ConfigFlow, domain=DOMAIN):
    """Asks for the address and the API token."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> KeaRoostOptionsFlow:
        """Return the dialog of the options."""
        return KeaRoostOptionsFlow()

    async def _check(self, data: Mapping[str, Any]) -> dict[str, str]:
        """Try the settings and return the errors of the form."""
        session = async_get_clientsession(self.hass, verify_ssl=data[CONF_VERIFY_SSL])
        try:
            await KeaRoostClient(session, data[CONF_URL], data[CONF_TOKEN]).meta()
        except KeaRoostAuthError:
            return {"base": "invalid_auth"}
        except KeaRoostError:
            return {"base": "cannot_connect"}
        return {}

    async def _settings(
        self, user_input: dict[str, Any]
    ) -> tuple[dict[str, Any], dict[str, str]]:
        url = normalize_url(user_input[CONF_URL])
        if url is None:
            return user_input, {CONF_URL: "invalid_url"}
        data = {
            **user_input,
            CONF_URL: url,
            CONF_TOKEN: user_input[CONF_TOKEN].strip(),
        }
        return data, await self._check(data)

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Set up a new Kea Roost."""
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await self._settings(user_input)
            self._async_abort_entries_match({CONF_URL: data[CONF_URL]})
            if not errors:
                return self.async_create_entry(title="Kea Roost", data=data)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, user_input),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or the token."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data, errors = await self._settings(user_input)
            if data[CONF_URL] != entry.data[CONF_URL]:
                self._async_abort_entries_match({CONF_URL: data[CONF_URL]})
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        shown = user_input or {
            CONF_URL: entry.data[CONF_URL],
            CONF_VERIFY_SSL: entry.data[CONF_VERIFY_SSL],
        }
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(SCHEMA, shown),
            errors=errors,
            description_placeholders=PLACEHOLDERS,
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """Start over after Kea Roost refused the token."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for a new token."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            data = {**entry.data, CONF_TOKEN: user_input[CONF_TOKEN].strip()}
            errors = await self._check(data)
            if not errors:
                return self.async_update_reload_and_abort(entry, data=data)
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=probatio.Schema(TOKEN_FIELD),
            errors=errors,
        )


class KeaRoostOptionsFlow(OptionsFlowWithReload):
    """Asks what else to show."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Switch the page in the sidebar on or off."""
        if user_input is not None:
            return self.async_create_entry(data=user_input)
        return self.async_show_form(
            step_id="init",
            data_schema=self.add_suggested_values_to_schema(
                OPTIONS_SCHEMA, self.config_entry.options
            ),
        )
