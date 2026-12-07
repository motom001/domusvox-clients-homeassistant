"""DomusVox in Home Assistant: what DomusVox works out about the house, as entities.

House status, open windows and doors, lights on per room, maintenance that is
due, and, if chosen in the Workbench, planning values of the fuse box. Only
DomusVox's own results come in; sensors DomusVox reads from Home Assistant
stay Home Assistant's (one device, one source).
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DomusVoxApi
from .const import CONF_HOME, CONF_KEY
from .coordinator import DomusVoxCoordinator

PLATFORMS = [Platform.BINARY_SENSOR, Platform.SENSOR]

type DomusVoxConfigEntry = ConfigEntry[DomusVoxCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: DomusVoxConfigEntry) -> bool:
    api = DomusVoxApi(
        async_get_clientsession(hass),
        entry.data[CONF_URL],
        key=entry.data[CONF_KEY],
        home=entry.data.get(CONF_HOME),
    )
    coordinator = DomusVoxCoordinator(hass, entry, api)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.start_stream()
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DomusVoxConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
