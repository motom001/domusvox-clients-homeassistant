"""The start view of each DomusVox tablet (plan, 3D or list)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import DomusVoxConfigEntry, DomusVoxCoordinator, add_new_entities
from .entity import DomusVoxEntity
from .model import Entries

PARALLEL_UPDATES = 1

START_VIEWS = ["plan", "3d", "list"]


def _build(coordinator: DomusVoxCoordinator, entries: Entries) -> list[SelectEntity]:
    return [
        DomusVoxStartView(coordinator, key)
        for key, entry in entries.items()
        if (entry.get("subject") or {}).get("kind") == "tablet" and key.endswith(".start_view")
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DomusVoxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add a start view select per tablet."""
    entry.async_on_unload(add_new_entities(entry.runtime_data, _build, async_add_entities))


class DomusVoxStartView(DomusVoxEntity, SelectEntity):
    """Where the tablet opens; changing it needs the hub role "setup"."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: DomusVoxCoordinator, key: str) -> None:
        """Bind to ``tablet.<id>.start_view``."""
        super().__init__(coordinator, key, "start_view")
        options = (self.entry or {}).get("options")
        self._attr_options = list(options) if options else START_VIEWS
        self.tablet_id = self.entry["subject"]["id"] if self.entry else ""

    @property
    def current_option(self) -> str | None:
        """The start view now."""
        value = self.value
        return value if value in self.options else None

    async def async_select_option(self, option: str) -> None:
        """Ask DomusVox to change it; the stream then reports the new value."""
        await self.coordinator.async_action(
            {"action": "tablet_start_view", "tablet": self.tablet_id, "view": option},
            role="setup",
        )
