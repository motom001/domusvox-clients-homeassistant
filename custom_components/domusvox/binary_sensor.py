"""Binary sensors of DomusVox: something open, airing advised, tablets online, cables."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import DomusVoxConfigEntry, DomusVoxCoordinator, add_new_entities
from .entity import DomusVoxEntity, house_device
from .model import Entries, subject_name

PARALLEL_UPDATES = 0


def _build(coordinator: DomusVoxCoordinator, entries: Entries) -> list[BinarySensorEntity]:
    entities: list[BinarySensorEntity] = []
    for key, entry in entries.items():
        kind = (entry.get("subject") or {}).get("kind")
        if key == "house.something_open":
            entities.append(
                DomusVoxBinarySensor(
                    coordinator, key, "something_open", BinarySensorDeviceClass.OPENING
                )
            )
        elif kind == "room" and key.endswith(".airing"):
            entities.append(DomusVoxAiringAdvised(coordinator, key))
        elif kind == "tablet" and key.endswith(".online"):
            entities.append(
                DomusVoxBinarySensor(
                    coordinator, key, "online", BinarySensorDeviceClass.CONNECTIVITY
                )
            )
        elif kind == "circuit" and key.endswith(".cable_too_thin"):
            entities.append(DomusVoxCableTooThin(coordinator, key))
    return entities


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DomusVoxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the binary sensors, and new ones whenever DomusVox sends new keys."""
    entry.async_on_unload(add_new_entities(entry.runtime_data, _build, async_add_entities))


class DomusVoxBinarySensor(DomusVoxEntity, BinarySensorEntity):
    """A yes/no entry of DomusVox."""

    def __init__(
        self,
        coordinator: DomusVoxCoordinator,
        key: str,
        translation_key: str,
        device_class: BinarySensorDeviceClass | None = None,
    ) -> None:
        """Bind to one key."""
        super().__init__(coordinator, key, translation_key)
        self._attr_device_class = device_class

    @property
    def is_on(self) -> bool | None:
        """On, off, or None when unknown right now."""
        value = self.value
        return None if value is None else bool(value)


class DomusVoxAiringAdvised(DomusVoxEntity, BinarySensorEntity):
    """On while DomusVox advises airing the room now (airing is ``air_now``)."""

    def __init__(self, coordinator: DomusVoxCoordinator, key: str) -> None:
        """Derived from the room's airing advice."""
        super().__init__(coordinator, key, "airing_advised", suffix="advised")

    @property
    def is_on(self) -> bool | None:
        """Whether to air now."""
        value = self.value
        return None if value is None else value == "air_now"


class DomusVoxCableTooThin(DomusVoxBinarySensor):
    """A planning value: the circuit's cable is too thin for its load."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: DomusVoxCoordinator, key: str) -> None:
        """On the house device, named after the circuit."""
        entry = coordinator.data[key]
        DomusVoxEntity.__init__(
            self, coordinator, key, "cable_too_thin", device=house_device(coordinator)
        )
        self._attr_device_class = BinarySensorDeviceClass.PROBLEM
        self._attr_translation_placeholders = {"circuit": subject_name(entry, coordinator.language)}
