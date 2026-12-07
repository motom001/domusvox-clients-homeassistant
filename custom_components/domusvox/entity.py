"""The common part of every DomusVox entity: device, name, availability."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .coordinator import DomusVoxCoordinator
from .model import DOMAIN, Entry, device_of, entity_name, language_of, platform_of, room_names, unique_id

SUPPORT_URL = "https://github.com/motom001/domusvox"


class DomusVoxEntity(CoordinatorEntity[DomusVoxCoordinator]):
    _attr_has_entity_name = True

    def __init__(self, coordinator: DomusVoxCoordinator, entry: Entry, language: str) -> None:
        super().__init__(coordinator)
        self.key = entry.key
        home = coordinator.home
        self._attr_unique_id = unique_id(home, entry.key)
        self._attr_name = entity_name(entry, language)
        if entry.diagnostic:
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        house_name = coordinator.config_entry.title
        device = device_of(entry, home, house_name, room_names(coordinator.data.values(), language), language)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, device.identifier)},
            name=device.name,
            manufacturer="DomusVox",
            model=device.model,
            configuration_url=coordinator.api.url,
            **({"suggested_area": device.suggested_area} if device.suggested_area else {}),
            **({"via_device": (DOMAIN, device.via)} if device.via else {}),
        )

    @property
    def entry(self) -> Entry | None:
        return (self.coordinator.data or {}).get(self.key)

    @property
    def available(self) -> bool:
        return super().available and self.entry is not None and self.entry.value is not None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        entry = self.entry
        if entry is None:
            return None
        return {**entry.attributes, "basis": entry.basis}


def add_entities_as_they_come(
    hass: HomeAssistant,
    coordinator: DomusVoxCoordinator,
    platform: str,
    make: Callable[[DomusVoxCoordinator, Entry, str], DomusVoxEntity],
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Adds an entity for each value of this platform, now and whenever a new one appears."""
    language = language_of(hass.config.language)
    known: set[str] = set()

    @callback
    def add_new() -> None:
        new = [
            entry
            for key, entry in (coordinator.data or {}).items()
            if key not in known and platform_of(entry) == platform
        ]
        if not new:
            return
        known.update(entry.key for entry in new)
        async_add_entities([make(coordinator, entry, language) for entry in new])

    add_new()
    coordinator.config_entry.async_on_unload(coordinator.async_add_listener(add_new))
