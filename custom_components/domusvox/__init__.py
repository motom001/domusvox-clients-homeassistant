"""DomusVox: the house status, maintenance, airing advice and tablets of DomusVox."""

from __future__ import annotations

from homeassistant.const import CONF_URL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DomusVoxApi
from .const import CONF_HOME, CONF_KEY, DOMAIN
from .coordinator import DomusVoxConfigEntry, DomusVoxCoordinator

PLATFORMS = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.TODO,
]


async def async_setup_entry(hass: HomeAssistant, entry: DomusVoxConfigEntry) -> bool:
    """Read once, add the entities, then keep the stream open."""
    home = entry.data.get(CONF_HOME) or ""
    api = DomusVoxApi(
        async_get_clientsession(hass), entry.data[CONF_URL], entry.data[CONF_KEY], home
    )
    coordinator = DomusVoxCoordinator(hass, entry, api, home)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    coordinator.start()
    entry.async_on_unload(coordinator.stop)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: DomusVoxConfigEntry) -> bool:
    """Close the stream and remove the entities."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: DomusVoxConfigEntry, device: dr.DeviceEntry
) -> bool:
    """A room or tablet DomusVox no longer sends may be deleted; the house may not."""
    if (DOMAIN, entry.entry_id) in device.identifiers:
        return False
    coordinator = entry.runtime_data
    prefix = f"{entry.entry_id}-"
    in_use = {
        f"{prefix}{subject['kind']}-{subject.get('id')}"
        for item in (coordinator.data or {}).values()
        if (subject := item.get("subject") or {}).get("kind") in ("room", "tablet")
    }
    return not any(
        domain == DOMAIN and identifier in in_use for domain, identifier in device.identifiers
    )
