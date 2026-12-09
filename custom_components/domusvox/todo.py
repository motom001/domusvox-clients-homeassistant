"""House maintenance as a to-do list: one item per maintenance entry.

Ticking an item off tells DomusVox it was done today (action
``maintenance_done``); DomusVox then works out the next date and the stream
reports it. Items cannot be added, renamed or deleted here: they belong to
DomusVox.
"""

from __future__ import annotations

from datetime import date

from homeassistant.components.todo import (
    TodoItem,
    TodoItemStatus,
    TodoListEntity,
    TodoListEntityFeature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import DomusVoxConfigEntry, DomusVoxCoordinator, add_new_entities
from .entity import DomusVoxEntity, house_device
from .model import Entries, subject_name

PARALLEL_UPDATES = 1


def _build(coordinator: DomusVoxCoordinator, entries: Entries) -> list[TodoListEntity]:
    if "house.maintenance_due" not in entries:
        return []
    return [DomusVoxMaintenanceList(coordinator, "house.maintenance_due")]


async def async_setup_entry(
    hass: HomeAssistant,
    entry: DomusVoxConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Add the maintenance list once DomusVox shares maintenance."""
    entry.async_on_unload(add_new_entities(entry.runtime_data, _build, async_add_entities))


def _date(value: object) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


class DomusVoxMaintenanceList(DomusVoxEntity, TodoListEntity):
    """The maintenance entries of the house."""

    _attr_supported_features = TodoListEntityFeature.UPDATE_TODO_ITEM

    def __init__(self, coordinator: DomusVoxCoordinator, key: str) -> None:
        """On the house device, as long as DomusVox shares maintenance."""
        super().__init__(
            coordinator, key, "maintenance", suffix="todo", device=house_device(coordinator)
        )

    def _items(self) -> dict[str, TodoItem]:
        data = self.coordinator.data or {}
        found: dict[str, TodoItem] = {}
        for entry in data.values():
            subject = entry.get("subject") or {}
            if subject.get("kind") != "maintenance" or entry.get("quantity") != (
                "maintenance_next"
            ):
                continue
            uid = str(subject.get("id"))
            status = (data.get(f"maintenance.{uid}.status") or {}).get("value")
            found[uid] = TodoItem(
                uid=uid,
                summary=subject_name(entry, self.coordinator.language),
                due=_date(entry.get("value")),
                # ok: done for now; due, soon or not known: still to do.
                status=(
                    TodoItemStatus.COMPLETED if status == "ok" else TodoItemStatus.NEEDS_ACTION
                ),
            )
        return found

    @property
    def todo_items(self) -> list[TodoItem]:
        """Soonest first."""
        return sorted(self._items().values(), key=lambda item: (item.due or date.max, item.uid))

    async def async_update_todo_item(self, item: TodoItem) -> None:
        """Ticking an item off marks the maintenance done today; nothing else."""
        current = self._items().get(item.uid or "")
        if current is None:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="not_found")
        if item.status != TodoItemStatus.COMPLETED or current.status == TodoItemStatus.COMPLETED:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="only_mark_done")
        await self.coordinator.async_action(
            {"action": "maintenance_done", "entry": current.uid, "date": self.coordinator.today()},
            role="switch",
        )
