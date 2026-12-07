"""Counts, states and dates, e.g. "open windows", "status" or "next date"."""

from __future__ import annotations

from datetime import date

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorStateClass
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import DomusVoxConfigEntry
from .coordinator import DomusVoxCoordinator
from .entity import DomusVoxEntity, add_entities_as_they_come
from .model import Entry, device_class_of, has_history

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: DomusVoxConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    add_entities_as_they_come(hass, entry.runtime_data, "sensor", DomusVoxSensor, async_add_entities)


class DomusVoxSensor(DomusVoxEntity, SensorEntity):
    def __init__(self, coordinator: DomusVoxCoordinator, entry: Entry, language: str) -> None:
        super().__init__(coordinator, entry, language)
        device_class = device_class_of(entry)
        if device_class in {c.value for c in SensorDeviceClass}:
            self._attr_device_class = SensorDeviceClass(device_class)
        if entry.options:
            self._attr_options = list(entry.options)
        if entry.unit:
            self._attr_native_unit_of_measurement = entry.unit
        if has_history(entry):
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> str | int | float | date | None:
        entry = self.entry
        if entry is None or entry.value is None or isinstance(entry.value, bool):
            return None
        if entry.type == "date":
            try:
                return date.fromisoformat(str(entry.value))
            except ValueError:
                return None
        return entry.value
