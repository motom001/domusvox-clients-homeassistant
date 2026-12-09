"""Config flow of DomusVox: the address and a pairing code from the Workbench."""

from __future__ import annotations

from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import AuthFailed, CannotConnect, DomusVoxApi, InvalidCode, pair
from .const import CONF_CODE, CONF_HOME, CONF_KEY, DOMAIN
from .model import normalize_url

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Required(CONF_CODE): str,
        vol.Optional(CONF_HOME): str,
    }
)
EXAMPLE_URL = "http://192.168.1.20:8080"
REAUTH_SCHEMA = vol.Schema({vol.Required(CONF_CODE): str})


class DomusVoxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pair Home Assistant with DomusVox as a hub."""

    VERSION = 1

    async def _pair(self, url: str, code: str, home: str | None) -> tuple[str, str]:
        """Pair, then read once with the new key: returns (key, home)."""
        session = async_get_clientsession(self.hass)
        key = await pair(session, url, code, home)
        try:
            found_home, _entries = await DomusVoxApi(session, url, key, home).export()
        except AuthFailed as err:
            raise CannotConnect("The new key was refused") from err
        return key, found_home

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the address and the code."""
        errors: dict[str, str] = {}
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            wanted_home = (user_input.get(CONF_HOME) or "").strip() or None
            try:
                key, home = await self._pair(url, user_input[CONF_CODE], wanted_home)
            except InvalidCode:
                errors["base"] = "invalid_code"
            except CannotConnect as err:
                _LOGGER.debug("Cannot reach DomusVox at %s: %s", url, err)
                errors["base"] = "cannot_connect"
            else:
                await self.async_set_unique_id(f"{url}|{home}")
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=f"DomusVox {home}".strip(),
                    data={CONF_URL: url, CONF_KEY: key, CONF_HOME: home},
                )
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, user_input),
            errors=errors,
            description_placeholders={"example_url": EXAMPLE_URL},
        )

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """DomusVox no longer knows this hub: ask for a new code."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pair again with a new code; keep everything else."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            url = entry.data[CONF_URL]
            home = entry.data.get(CONF_HOME) or None
            try:
                key, _home = await self._pair(url, user_input[CONF_CODE], home)
            except InvalidCode:
                errors["base"] = "invalid_code"
            except CannotConnect as err:
                _LOGGER.debug("Cannot reach DomusVox at %s: %s", url, err)
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(entry, data_updates={CONF_KEY: key})
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"url": entry.data[CONF_URL]},
        )
