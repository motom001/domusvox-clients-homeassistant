"""Pairing: the address of DomusVox and the code from its Workbench."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import CannotConnect, DomusVoxApi, InvalidCode, NoSuchHome
from .const import CONF_CODE, CONF_HOME, CONF_KEY, DOMAIN
from .model import normalize_url

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Required(CONF_CODE): str,
        vol.Optional(CONF_HOME): str,
    }
)
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_CODE): str})


class DomusVoxConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def _pair(self, url: str, code: str, home: str | None, errors: dict[str, str]) -> tuple[str, str] | None:
        """Pairs and reads once; returns (key, home id), or None with the reason in errors."""
        api = DomusVoxApi(async_get_clientsession(self.hass), url, home=home)
        try:
            key = await api.pair(code)
            found, _ = await api.export()
        except InvalidCode:
            errors[CONF_CODE] = "invalid_code"
        except NoSuchHome:
            errors[CONF_HOME] = "no_such_home"
        except CannotConnect:
            errors["base"] = "cannot_connect"
        else:
            return key, found
        return None

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            home = (user_input.get(CONF_HOME) or "").strip() or None
            paired = await self._pair(url, user_input[CONF_CODE], home, errors)
            if paired:
                key, found = paired
                await self.async_set_unique_id(f"{url}|{found}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"DomusVox {found}",
                    data={CONF_URL: url, CONF_KEY: key, CONF_HOME: found},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input or {}),
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """The hub was removed in the Workbench: pair it again with a new code."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()
        if user_input is not None:
            paired = await self._pair(entry.data[CONF_URL], user_input[CONF_CODE], entry.data.get(CONF_HOME), errors)
            if paired:
                key, _ = paired
                return self.async_update_reload_and_abort(entry, data_updates={CONF_KEY: key})
        return self.async_show_form(step_id="reauth_confirm", data_schema=REAUTH_SCHEMA, errors=errors)
