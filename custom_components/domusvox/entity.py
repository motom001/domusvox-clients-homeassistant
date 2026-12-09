"""Base entity and devices of the DomusVox integration."""

from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, MANUFACTURER
from .coordinator import DomusVoxCoordinator
from .model import Entry, subject_name


def house_device(coordinator: DomusVoxCoordinator) -> DeviceInfo:
    """The house: everything else hangs below it."""
    entry = coordinator.config_entry
    return DeviceInfo(
        identifiers={(DOMAIN, entry.entry_id)},
        name=f"DomusVox {coordinator.home}".strip(),
        manufacturer=MANUFACTURER,
        model="House",
        configuration_url=coordinator.api.url,
    )


def room_device(coordinator: DomusVoxCoordinator, entry: Entry) -> DeviceInfo:
    """A room; its area is suggested by its name."""
    subject = entry["subject"]
    name = subject_name(entry, coordinator.language)
    return DeviceInfo(
        identifiers={(DOMAIN, f"{coordinator.config_entry.entry_id}-room-{subject['id']}")},
        name=name,
        manufacturer=MANUFACTURER,
        model="Room",
        suggested_area=name,
        via_device=(DOMAIN, coordinator.config_entry.entry_id),
    )


def tablet_device(coordinator: DomusVoxCoordinator, entry: Entry) -> DeviceInfo:
    """A wall tablet of DomusVox."""
    subject = entry["subject"]
    return DeviceInfo(
        identifiers={(DOMAIN, f"{coordinator.config_entry.entry_id}-tablet-{subject['id']}")},
        name=subject_name(entry, coordinator.language),
        manufacturer=MANUFACTURER,
        model="Tablet",
        via_device=(DOMAIN, coordinator.config_entry.entry_id),
    )


def device_for(coordinator: DomusVoxCoordinator, entry: Entry) -> DeviceInfo:
    """The device an entry belongs to: its room, its tablet, else the house."""
    kind = (entry.get("subject") or {}).get("kind")
    if kind == "room":
        return room_device(coordinator, entry)
    if kind == "tablet":
        return tablet_device(coordinator, entry)
    return house_device(coordinator)


class DomusVoxEntity(CoordinatorEntity[DomusVoxCoordinator]):
    """An entity that shows one entry (``key``) of DomusVox."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: DomusVoxCoordinator,
        key: str,
        translation_key: str,
        suffix: str | None = None,
        device: DeviceInfo | None = None,
    ) -> None:
        """Bind to one key."""
        super().__init__(coordinator)
        self.key = key
        self._attr_translation_key = translation_key
        self._attr_unique_id = coordinator.unique_id(key, suffix)
        entry = (coordinator.data or {}).get(key, {})
        self._attr_device_info = device or device_for(coordinator, entry)

    @property
    def entry(self) -> Entry | None:
        """The current entry, or None when DomusVox no longer sends it."""
        return (self.coordinator.data or {}).get(self.key)

    @property
    def value(self) -> Any:
        """The value; None when unknown right now."""
        entry = self.entry
        return None if entry is None else entry.get("value")

    @property
    def available(self) -> bool:
        """Unavailable while the stream is down or the key is gone."""
        return super().available and self.entry is not None
