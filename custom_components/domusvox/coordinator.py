"""Keeps DomusVox's results up to date: one read, then the stream of changes."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import AuthFailed, DomusVoxApi, DomusVoxError
from .model import DOMAIN, Entry, apply_changed, entries_by_key

_LOGGER = logging.getLogger(__name__)

RETRY_FIRST = 1
RETRY_MAX = 60


class DomusVoxCoordinator(DataUpdateCoordinator[dict[str, Entry]]):
    """The entries by key. No polling: DomusVox pushes every change."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, api: DomusVoxApi) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry, name=DOMAIN, update_interval=None)
        self.api = api
        self.home = api.home or ""

    async def _async_update_data(self) -> dict[str, Entry]:
        try:
            home, raw = await self.api.export()
        except AuthFailed as err:
            raise ConfigEntryAuthFailed("DomusVox no longer knows this hub") from err
        except DomusVoxError as err:
            raise UpdateFailed(f"DomusVox does not answer: {err}") from err
        self.home = home
        return entries_by_key(raw)

    def start_stream(self) -> None:
        self.config_entry.async_create_background_task(self.hass, self._stream(), f"{DOMAIN} stream")

    async def _on_event(self, event: str, data: dict[str, Any]) -> None:
        if event == "entries":
            self.async_set_updated_data(entries_by_key(data.get("entries") or []))
        elif event == "changed":
            self.async_set_updated_data(apply_changed(self.data or {}, data))

    async def _stream(self) -> None:
        wait = RETRY_FIRST
        while True:
            try:
                await self.api.stream(self._on_event)
                wait = RETRY_FIRST
            except AuthFailed:
                _LOGGER.warning("DomusVox no longer knows this hub; pair it again")
                self.async_set_update_error(ConfigEntryAuthFailed("DomusVox no longer knows this hub"))
                self.config_entry.async_start_reauth(self.hass)
                return
            except DomusVoxError as err:
                self.async_set_update_error(UpdateFailed(f"Lost DomusVox: {err}"))
                _LOGGER.debug("DomusVox stream lost, trying again in %s s: %s", wait, err)
            await asyncio.sleep(wait)
            wait = min(wait * 2, RETRY_MAX)
