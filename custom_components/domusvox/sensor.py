"""Sensors of DomusVox: house status, counts, rooms, circuits, tablet batteries."""

from __future__ import annotations

from datetime import date
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.const import PERCENTAGE, EntityCategory, UnitOfPower
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import DomusVoxConfigEntry, DomusVoxCoordinator, add_new_entities
from .entity import DomusVoxEntity, house_device
from .model import Entries, subject_name

PARALLEL_UPDATES = 0

HOUSE_STATUS = ["ok", "attention"]
AIRING = ["none", "air_now", "fan_running", "fan_helping"]
MOULD = ["none", "watch", "risk"]

# House values that count something: key → translation key.
HOUSE_COUNTS = {
    "house.open_windows": "open_windows",
    "house.tilted_windows": "tilted_windows",
    "house.open_doors": "open_doors",
    "house.open_gates": "open_gates",
    "house.lights_on": "lights_on",
    "house.unavailable": "unavailable",
    "house.maintenance_due": "maintenance_due",
    "house.rooms_to_air": "rooms_to_air",
    "house.mould_risk_rooms": "mould_risk_rooms",
}
ROOM_COUNTS = {"open": "room_open", "lights_on": "room_lights_on"}
ROOM_ENUMS = {"airing": ("airing", AIRING), "mould": ("mould", MOULD)}
CIRCUIT_VALUES = {"voltage_drop": "voltage_drop", "cable_loss": "cable_loss"}


def _parts(key: str) -> tuple[str, str, str] | None:
    """``room.kitchen.open`` → (room, kitchen, open)."""
    kind, _, rest = key.partition(".")
    subject, _, quantity = rest.rpartition(".")
    if not subject or not quantity:
        return None
    return kind, subject, quantity


def _build(coordinator: DomusVoxCoordinator, entries: Entries) -> list[SensorEntity]:
    entities: list[SensorEntity] = []
    for key, entry in entries.items():
        if key == "house.status":
            entities.append(DomusVoxEnumSensor(coordinator, key, "status", HOUSE_STATUS))
        elif key in HOUSE_COUNTS:
            entities.append(DomusVoxCountSensor(coordinator, key, HOUSE_COUNTS[key]))
            if key == "house.maintenance_due":
                entities.append(DomusVoxNextMaintenanceSensor(coordinator, key))
        elif (parts := _parts(key)) is None:
            continue
        elif parts[0] == "room" and parts[2] in ROOM_COUNTS:
            entities.append(DomusVoxCountSensor(coordinator, key, ROOM_COUNTS[parts[2]]))
        elif parts[0] == "room" and parts[2] in ROOM_ENUMS:
            translation_key, options = ROOM_ENUMS[parts[2]]
            entities.append(DomusVoxEnumSensor(coordinator, key, translation_key, options))
        elif parts[0] == "circuit" and parts[2] in CIRCUIT_VALUES:
            entities.append(
                DomusVoxCircuitSensor(coordinator, key, CIRCUIT_VALUES[parts[2]], entry)
            )
        elif parts[0] == "tablet" and parts[2] == "battery":
            entities.append(DomusVoxBatterySensor(coordinator, key, "battery"))
    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DomusVoxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the sensors, and new ones whenever DomusVox sends new keys."""
    entry.async_on_unload(add_new_entities(entry.runtime_data, _build, async_add_entities))


class DomusVoxSensor(DomusVoxEntity, SensorEntity):
    """A sensor showing one entry's value."""

    @property
    def native_value(self) -> Any:
        """The value; None when DomusVox does not know it right now."""
        return self.value

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Small extras, e.g. the ids of the open windows."""
        entry = self.entry
        attributes = entry.get("attributes") if entry else None
        return dict(attributes) if isinstance(attributes, dict) else None


class DomusVoxCountSensor(DomusVoxSensor):
    """A number of things: open windows, lights on, rooms to air."""

    _attr_state_class = SensorStateClass.MEASUREMENT


class DomusVoxEnumSensor(DomusVoxSensor):
    """One of a fixed set of values: house status, airing advice, mould risk."""

    _attr_device_class = SensorDeviceClass.ENUM

    def __init__(
        self,
        coordinator: DomusVoxCoordinator,
        key: str,
        translation_key: str,
        options: list[str],
    ) -> None:
        """Bind to one key with its options."""
        super().__init__(coordinator, key, translation_key)
        self._attr_options = options

    @property
    def native_value(self) -> str | None:
        """The value if it is one of the options."""
        value = self.value
        return value if value in self.options else None


class DomusVoxBatterySensor(DomusVoxSensor):
    """A tablet's battery."""

    _attr_device_class = SensorDeviceClass.BATTERY
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_state_class = SensorStateClass.MEASUREMENT


class DomusVoxCircuitSensor(DomusVoxSensor):
    """A planning value of a circuit (voltage drop in %, cable loss in W)."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: DomusVoxCoordinator,
        key: str,
        translation_key: str,
        entry: dict[str, Any],
    ) -> None:
        """Bind to one circuit's value; it sits on the house device."""
        super().__init__(coordinator, key, translation_key, device=house_device(coordinator))
        self._attr_translation_placeholders = {"circuit": subject_name(entry, coordinator.language)}
        unit = entry.get("unit")
        if unit == "W":
            self._attr_device_class = SensorDeviceClass.POWER
            self._attr_native_unit_of_measurement = UnitOfPower.WATT
        elif unit == "%":
            self._attr_native_unit_of_measurement = PERCENTAGE
        elif isinstance(unit, str):
            self._attr_native_unit_of_measurement = unit


class DomusVoxNextMaintenanceSensor(DomusVoxEntity, SensorEntity):
    """The soonest maintenance date of all entries, with the entry's name."""

    _attr_device_class = SensorDeviceClass.DATE

    def __init__(self, coordinator: DomusVoxCoordinator, key: str) -> None:
        """Lives as long as DomusVox sends maintenance."""
        super().__init__(coordinator, key, "next_maintenance", suffix="next")

    def _soonest(self) -> dict[str, Any] | None:
        soonest: dict[str, Any] | None = None
        for entry in (self.coordinator.data or {}).values():
            if entry.get("quantity") != "maintenance_next":
                continue
            value = entry.get("value")
            if not isinstance(value, str):
                continue
            if soonest is None or value < soonest["value"]:
                soonest = entry
        return soonest

    @property
    def native_value(self) -> date | None:
        """The soonest date; None without any."""
        soonest = self._soonest()
        if soonest is None:
            return None
        try:
            return date.fromisoformat(soonest["value"])
        except ValueError:
            return None

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Which entry it is."""
        soonest = self._soonest()
        if soonest is None:
            return None
        return {
            "entry": subject_name(soonest, self.coordinator.language),
            "entry_id": (soonest.get("subject") or {}).get("id"),
        }
