"""Yes/no results, e.g. "something open" or "cable too thin"."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DomusVoxConfigEntry
from .coordinator import DomusVoxCoordinator
from .entity import DomusVoxEntity, add_entities_as_they_come
from .model import Entry, device_class_of

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: DomusVoxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_entities_as_they_come(hass, entry.runtime_data, "binary_sensor", DomusVoxBinarySensor, async_add_entities)


class DomusVoxBinarySensor(DomusVoxEntity, BinarySensorEntity):
    def __init__(self, coordinator: DomusVoxCoordinator, entry: Entry, language: str) -> None:
        super().__init__(coordinator, entry, language)
        device_class = device_class_of(entry)
        if device_class in {c.value for c in BinarySensorDeviceClass}:
            self._attr_device_class = BinarySensorDeviceClass(device_class)

    @property
    def is_on(self) -> bool | None:
        entry = self.entry
        return None if entry is None or entry.value is None else entry.value is True
