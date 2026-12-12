"""Config flow of DomusVox.

Home Assistant finds DomusVox in the network (zeroconf, ``_domusvox._tcp``)
and asks to be let in; the flow waits until someone does so in DomusVox's
Workbench, where they choose what Home Assistant may do. By hand: the address,
and a pairing code from the Workbench or none (then it waits as well).
"""

from __future__ import annotations

import asyncio
from collections.abc import Mapping
import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_URL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .api import (
    AuthFailed,
    Busy,
    CannotConnect,
    DomusVoxApi,
    InvalidCode,
    NoRequest,
    PairingRequest,
    pair,
    pairing_state,
    request_pairing,
)
from .const import CONF_CODE, CONF_HOME, CONF_KEY, DOMAIN
from .model import normalize_url

_LOGGER = logging.getLogger(__name__)

USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_URL): str,
        vol.Optional(CONF_CODE): str,
        vol.Optional(CONF_HOME): str,
    }
)
EXAMPLE_URL = "http://192.168.1.20:8080"
REAUTH_SCHEMA = vol.Schema({vol.Optional(CONF_CODE): str})

# How often the flow asks whether DomusVox let Home Assistant in, and for how long.
ASK_EVERY_SECONDS = 3
WAIT_SECONDS = 10 * 60


class Refused(Exception):
    """DomusVox turned Home Assistant away, or nobody answered in time."""

    def __init__(self, state: str) -> None:
        """Keep why: denied or expired."""
        super().__init__(state)
        self.state = state


class DomusVoxConfigFlow(ConfigFlow, domain=DOMAIN):
    """Pair Home Assistant with DomusVox as a hub."""

    VERSION = 1

    def __init__(self) -> None:
        """Nothing found or asked yet."""
        self._url: str | None = None
        self._home: str | None = None
        self._wait_task: asyncio.Task[tuple[str, str | None]] | None = None
        self._paired: tuple[str, str] | None = None
        self._wait_error: str | None = None

    async def _pair(self, url: str, code: str, home: str | None) -> tuple[str, str]:
        """Pair, then read once with the new key: returns (key, home)."""
        key = await pair(async_get_clientsession(self.hass), url, code, home)
        return key, await self._read_home(url, key, home)

    async def _read_home(self, url: str, key: str, home: str | None) -> str:
        """Read once with the new key: the home it belongs to."""
        try:
            found_home, _entries = await DomusVoxApi(
                async_get_clientsession(self.hass), url, key, home
            ).export()
        except AuthFailed as err:
            raise CannotConnect("The new key was refused") from err
        return found_home

    async def _wait_until_let_in(self, url: str) -> tuple[str, str | None]:
        """Ask to be let in, then ask again until DomusVox answers: (key, home)."""
        session = async_get_clientsession(self.hass)
        request: PairingRequest = await request_pairing(
            session, url, self.hass.config.location_name or "Home Assistant"
        )
        until = self.hass.loop.time() + WAIT_SECONDS
        while self.hass.loop.time() < until:
            await asyncio.sleep(ASK_EVERY_SECONDS)
            answer = await pairing_state(session, url, request)
            if answer.state == "approved" and answer.key:
                return answer.key, answer.home
            if answer.state != "pending":
                raise Refused(answer.state)
        raise Refused("expired")

    # Found by itself

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """DomusVox announced itself in the network."""
        host = discovery_info.host
        if ":" in host:
            host = f"[{host}]"
        url = normalize_url(f"http://{host}:{discovery_info.port or 8080}")
        self._async_abort_entries_match({CONF_URL: url})
        server_id = discovery_info.properties.get("id")
        await self.async_set_unique_id(server_id or url)
        self._abort_if_unique_id_configured()
        self._url = url
        self.context["title_placeholders"] = {"name": discovery_info.name.split(".")[0]}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask before asking DomusVox to let Home Assistant in."""
        if user_input is not None:
            return await self.async_step_wait()
        return self.async_show_form(
            step_id="zeroconf_confirm", description_placeholders={"url": self._url or ""}
        )

    # Waiting to be let in

    async def async_step_wait(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Wait until someone lets Home Assistant in from DomusVox's Workbench."""
        assert self._url is not None
        if self._wait_task is None:
            self._wait_task = self.hass.async_create_task(
                self._wait_until_let_in(self._url), eager_start=False
            )
        if not self._wait_task.done():
            return self.async_show_progress(
                step_id="wait",
                progress_action="wait_for_approval",
                progress_task=self._wait_task,
                description_placeholders={"url": self._url},
            )
        task, self._wait_task = self._wait_task, None
        try:
            key, home = task.result()
            self._paired = (key, await self._read_home(self._url, key, home or self._home))
        except Refused as err:
            self._wait_error = err.state
        except NoRequest:
            self._wait_error = "no_request"
        except Busy:
            self._wait_error = "busy"
        except CannotConnect as err:
            _LOGGER.debug("Cannot reach DomusVox at %s: %s", self._url, err)
            self._wait_error = "cannot_connect"
        if self._paired:
            return self.async_show_progress_done(next_step_id="finish")
        back = "reauth_confirm" if self.source == "reauth" else "user"
        return self.async_show_progress_done(next_step_id=back)

    async def async_step_finish(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Let in: keep the key, or update it when pairing again."""
        assert self._url is not None
        assert self._paired is not None
        key, home = self._paired
        if self.source == "reauth":
            return self.async_update_reload_and_abort(
                self._get_reauth_entry(), data_updates={CONF_KEY: key}
            )
        await self.async_set_unique_id(f"{self._url}|{home}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=f"DomusVox {home}".strip(),
            data={CONF_URL: self._url, CONF_KEY: key, CONF_HOME: home},
        )

    # By hand

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Ask for the address and, if wanted, a code."""
        errors: dict[str, str] = {}
        if self._wait_error:
            errors["base"], self._wait_error = self._wait_error, None
        if user_input is not None:
            url = normalize_url(user_input[CONF_URL])
            wanted_home = (user_input.get(CONF_HOME) or "").strip() or None
            code = (user_input.get(CONF_CODE) or "").strip()
            if not code:
                self._url, self._home = url, wanted_home
                return await self.async_step_wait()
            try:
                key, home = await self._pair(url, code, wanted_home)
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
        suggested = user_input or ({CONF_URL: self._url} if self._url else None)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(USER_SCHEMA, suggested),
            errors=errors,
            description_placeholders={"example_url": EXAMPLE_URL},
        )

    # Pairing again

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        """DomusVox no longer knows this hub: let it in again, or enter a new code."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Pair again; keep everything else."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if self._wait_error:
            errors["base"], self._wait_error = self._wait_error, None
        if user_input is not None:
            url = entry.data[CONF_URL]
            home = entry.data.get(CONF_HOME) or None
            code = (user_input.get(CONF_CODE) or "").strip()
            if not code:
                self._url, self._home = url, home
                return await self.async_step_wait()
            try:
                key, _home = await self._pair(url, code, home)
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
