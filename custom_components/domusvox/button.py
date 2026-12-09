"""Buttons of each DomusVox tablet: reload, back to start, wake."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import DomusVoxConfigEntry, DomusVoxCoordinator, add_new_entities
from .entity import DomusVoxEntity
from .model import Entries

PARALLEL_UPDATES = 1

# Command sent to DomusVox → translation key.
COMMANDS = {"reload": "reload", "start": "back_to_start", "wake": "wake"}


def _build(coordinator: DomusVoxCoordinator, entries: Entries) -> list[ButtonEntity]:
    return [
        DomusVoxTabletButton(coordinator, key, command)
        for key, entry in entries.items()
        if (entry.get("subject") or {}).get("kind") == "tablet" and key.endswith(".online")
        for command in COMMANDS
    ]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DomusVoxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the buttons of each tablet."""
    entry.async_on_unload(add_new_entities(entry.runtime_data, _build, async_add_entities))


class DomusVoxTabletButton(DomusVoxEntity, ButtonEntity):
    """Sends a command to a tablet; needs the hub role "switch"."""

    def __init__(self, coordinator: DomusVoxCoordinator, key: str, command: str) -> None:
        """Bind to the tablet whose ``tablet.<id>.online`` DomusVox sends."""
        super().__init__(coordinator, key, COMMANDS[command], suffix=command)
        self.command = command
        self.tablet_id = self.entry["subject"]["id"] if self.entry else ""

    async def async_press(self) -> None:
        """Send the command."""
        await self.coordinator.async_action(
            {"action": "tablet_command", "tablet": self.tablet_id, "command": self.command},
            role="switch",
        )
