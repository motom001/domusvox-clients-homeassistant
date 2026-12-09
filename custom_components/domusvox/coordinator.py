"""Keeps the DomusVox stream open and hands its entries to the entities.

No polling: one read of ``GET /api/export`` at setup, then the stream
``GET /api/export/events`` stays open. When it breaks, every entity is
unavailable until it is back; it is tried again after 1 s, doubling up to 60 s.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import ActionRefused, AuthFailed, CannotConnect, DomusVoxApi
from .const import DOMAIN, RETRY_FIRST_SECONDS, RETRY_MAX_SECONDS, UNIQUE_ID_PREFIX
from .model import Entries, apply_changed, entries_by_key, language_of

_LOGGER = logging.getLogger(__name__)

type DomusVoxConfigEntry = ConfigEntry[DomusVoxCoordinator]


class DomusVoxCoordinator(DataUpdateCoordinator[Entries]):
    """The entries DomusVox shares, by key, kept current by the stream."""

    config_entry: DomusVoxConfigEntry

    def __init__(
        self, hass: HomeAssistant, entry: DomusVoxConfigEntry, api: DomusVoxApi, home: str
    ) -> None:
        """Set up without an update interval: the stream pushes."""
        super().__init__(
            hass, _LOGGER, config_entry=entry, name=f"DomusVox {home}", update_interval=None
        )
        self.api = api
        self.home = home
        self.language = language_of(hass.config.language)
        # Unique ids of the entities made so far; platforms add the missing ones.
        self.known: set[str] = set()
        self._stopped = False

    # Unique ids -------------------------------------------------------------

    def unique_id(self, key: str, suffix: str | None = None) -> str:
        """``domusvox-<home>-<key>``; derived entities add ``/<suffix>``."""
        base = f"{UNIQUE_ID_PREFIX}{self.home}-{key}"
        return f"{base}/{suffix}" if suffix else base

    def source_of(self, unique_id: str) -> str | None:
        """The entry key an entity's unique id stands for."""
        prefix = f"{UNIQUE_ID_PREFIX}{self.home}-"
        if not unique_id.startswith(prefix):
            return None
        return unique_id[len(prefix) :].split("/", 1)[0]

    # Reading ----------------------------------------------------------------

    async def _async_update_data(self) -> Entries:
        """The one read at setup (and on a manual refresh)."""
        try:
            _home, entries = await self.api.export()
        except AuthFailed as err:
            raise ConfigEntryAuthFailed from err
        except CannotConnect as err:
            raise UpdateFailed(str(err)) from err
        self._remove_gone(entries)
        return entries

    @callback
    def _set(self, entries: Entries) -> None:
        self._remove_gone(entries)
        self.async_set_updated_data(entries)

    @callback
    def start(self) -> None:
        """Keep the stream open in the background until the entry unloads."""
        self._stopped = False
        self.config_entry.async_create_background_task(
            self.hass, self._run(), f"{DOMAIN} stream {self.home}"
        )

    @callback
    def stop(self) -> None:
        """Stop trying again."""
        self._stopped = True

    async def _run(self) -> None:
        wait = RETRY_FIRST_SECONDS
        while not self._stopped:
            got = False
            try:
                got = await self._stream()
                reason: Exception = CannotConnect("The stream ended")
            except AuthFailed:
                _LOGGER.warning("DomusVox no longer knows this hub; pair it again")
                self.async_set_update_error(UpdateFailed("DomusVox no longer knows this hub"))
                self.config_entry.async_start_reauth(self.hass)
                return
            except CannotConnect as err:
                reason = err
            if self._stopped:
                return
            if self.last_update_success:
                _LOGGER.info("DomusVox stream lost: %s", reason)
            self.async_set_update_error(UpdateFailed(str(reason)))
            if got:
                wait = RETRY_FIRST_SECONDS
            await asyncio.sleep(wait)
            wait = min(wait * 2, RETRY_MAX_SECONDS)

    async def _stream(self) -> bool:
        """Read the stream until it ends; returns whether anything came."""
        got = False
        async for event, data in self.api.events():
            if self._stopped:
                break
            if not isinstance(data, dict):
                continue
            got = True
            if event == "entries":
                self._set(entries_by_key(data.get("entries")))
            elif event == "changed":
                self._set(apply_changed(self.data or {}, data))
        return got

    # Entities that are gone -------------------------------------------------

    @callback
    def _remove_gone(self, entries: Entries) -> None:
        """Remove entities whose key DomusVox no longer sends, and empty devices."""
        ent_reg = er.async_get(self.hass)
        entry_id = self.config_entry.entry_id
        for reg_entry in er.async_entries_for_config_entry(ent_reg, entry_id):
            source = self.source_of(reg_entry.unique_id)
            if source is not None and source not in entries:
                ent_reg.async_remove(reg_entry.entity_id)
                self.known.discard(reg_entry.unique_id)
        dev_reg = dr.async_get(self.hass)
        for device in dr.async_entries_for_config_entry(dev_reg, entry_id):
            if (DOMAIN, entry_id) in device.identifiers:
                continue  # the house stays
            if not er.async_entries_for_device(ent_reg, device.id, include_disabled_entities=True):
                dev_reg.async_update_device(device.id, remove_config_entry_id=entry_id)

    # Actions ----------------------------------------------------------------

    async def async_action(self, body: dict[str, Any], role: str) -> None:
        """Send an action; a refusal becomes a translated error."""
        try:
            await self.api.action(body)
        except ActionRefused as err:
            key = {
                403: f"forbidden_{role}",
                404: "not_found",
                409: "tablet_offline",
            }.get(err.status, "action_failed")
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key=key) from err
        except AuthFailed as err:
            self.config_entry.async_start_reauth(self.hass)
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from err
        except CannotConnect as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err

    @staticmethod
    def today() -> str:
        """Today in Home Assistant's time zone, YYYY-MM-DD."""
        return dt_util.now().date().isoformat()


def add_new_entities(
    coordinator: DomusVoxCoordinator,
    build: Callable[[DomusVoxCoordinator, Entries], list[Any]],
    add: Callable[[list[Any]], None],
) -> Callable[[], None]:
    """Add entities for keys that show up, now and on every update."""

    @callback
    def _add() -> None:
        if not coordinator.data:
            return
        new = [
            entity
            for entity in build(coordinator, coordinator.data)
            if entity.unique_id not in coordinator.known
        ]
        if new:
            coordinator.known.update(entity.unique_id for entity in new)
            add(new)

    _add()
    return coordinator.async_add_listener(_add)
