"""What DomusVox sends, as plain Python, without Home Assistant.

DomusVox serves its own results (house status, maintenance, planning values)
as a list of entries: ``GET /api/export`` and the stream
``GET /api/export/events``. This module reads them and works out how each one
looks in Home Assistant: binary sensor or sensor, name, device and area. It
imports nothing from Home Assistant, so the tests run without it.

The mapping follows DomusVox's own MQTT discovery (packages/domusvox-mqtt), so
both ways show the same entities. Use one of them, not both.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

DOMAIN = "domusvox"
#: Unique ids of DomusVox's entities start with this; DomusVox skips them on import (#535).
UNIQUE_ID_PREFIX = "domusvox-"

QUANTITIES: dict[str, dict[str, str]] = {
    "status": {"en": "Status", "de": "Status"},
    "something_open": {"en": "Something open", "de": "Etwas offen"},
    "open_windows": {"en": "Open windows", "de": "Offene Fenster"},
    "tilted_windows": {"en": "Tilted windows", "de": "Gekippte Fenster"},
    "open_doors": {"en": "Open doors", "de": "Offene Türen"},
    "open_gates": {"en": "Open gates", "de": "Offene Tore"},
    "lights_on": {"en": "Lights on", "de": "Lichter an"},
    "unavailable": {"en": "Unreachable devices", "de": "Nicht erreichbare Geräte"},
    "open": {"en": "Open", "de": "Offen"},
    "maintenance_due": {"en": "Maintenance due", "de": "Fällige Wartungen"},
    "maintenance_status": {"en": "Status", "de": "Status"},
    "maintenance_next": {"en": "Next date", "de": "Nächster Termin"},
    "voltage_drop": {"en": "Voltage drop", "de": "Spannungsfall"},
    "cable_loss": {"en": "Cable loss", "de": "Kabelverlust"},
    "cable_too_thin": {"en": "Cable too thin", "de": "Kabel zu dünn"},
}

#: Device classes beyond the ones the data type gives (enum, date).
DEVICE_CLASSES: dict[str, str] = {
    "something_open": "opening",
    "cable_too_thin": "problem",
    "cable_loss": "power",
}

ROOM_MODEL = {"en": "Room", "de": "Raum"}
HOUSE_MODEL = {"en": "House", "de": "Haus"}


def language_of(hass_language: str | None) -> str:
    """German for a German Home Assistant, English for everything else."""
    return "de" if (hass_language or "").lower().startswith("de") else "en"


def name_in(name: Any, language: str) -> str:
    """A name in the wanted language, else English, else any."""
    if isinstance(name, str):
        return name
    if isinstance(name, Mapping):
        for wanted in (language, "en"):
            if isinstance(name.get(wanted), str):
                return name[wanted]
        for value in name.values():
            if isinstance(value, str):
                return value
    return ""


@dataclass(frozen=True)
class Entry:
    """One result DomusVox shares, e.g. ``room.kitchen.open``."""

    key: str
    quantity: str
    subject: Mapping[str, Any]
    group: str
    type: str
    value: bool | int | float | str | None
    basis: str = "measured"
    unit: str | None = None
    options: tuple[str, ...] | None = None
    diagnostic: bool = False
    attributes: Mapping[str, Any] = field(default_factory=dict)

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> Entry:
        options = data.get("options")
        return cls(
            key=str(data["key"]),
            quantity=str(data.get("quantity", "")),
            subject=data.get("subject") or {"kind": "house"},
            group=str(data.get("group", "")),
            type=str(data.get("type", "text")),
            value=data.get("value"),
            basis=str(data.get("basis", "measured")),
            unit=data.get("unit"),
            options=tuple(options) if isinstance(options, list) else None,
            diagnostic=bool(data.get("diagnostic", False)),
            attributes=data.get("attributes") or {},
        )


def entries_by_key(raw: Iterable[Mapping[str, Any]]) -> dict[str, Entry]:
    """The entries of an ``entries`` event or of ``GET /api/export``, by key."""
    return {entry.key: entry for entry in (Entry.from_json(item) for item in raw)}


def apply_changed(current: Mapping[str, Entry], data: Mapping[str, Any]) -> dict[str, Entry]:
    """The entries after a ``changed`` event: ``{entries, removed}``."""
    after = dict(current)
    after.update(entries_by_key(data.get("entries") or []))
    for key in data.get("removed") or []:
        after.pop(key, None)
    return after


def platform_of(entry: Entry) -> str | None:
    """The kind of entity a value becomes; events have none yet."""
    if entry.type == "binary":
        return "binary_sensor"
    if entry.type in ("number", "enum", "text", "date"):
        return "sensor"
    return None


def device_class_of(entry: Entry) -> str | None:
    if entry.type == "enum":
        return "enum"
    if entry.type == "date":
        return "date"
    return DEVICE_CLASSES.get(entry.quantity)


def has_history(entry: Entry) -> bool:
    """Counts and readings keep a history; planning values do not (they say nothing about who is home)."""
    return entry.type == "number" and not entry.diagnostic


def entity_name(entry: Entry, language: str) -> str:
    """The entity's own name; Home Assistant puts the device (house or room) in front."""
    quantity = QUANTITIES.get(entry.quantity, {}).get(language) or entry.quantity
    if entry.subject.get("kind") in ("maintenance", "circuit"):
        return f"{name_in(entry.subject.get('name'), language)}: {quantity}"
    return quantity


def unique_id(home: str, key: str) -> str:
    """The same unique id DomusVox's MQTT discovery uses, so an import skips it."""
    return f"{UNIQUE_ID_PREFIX}{home}-{key}"


def room_id_of(entry: Entry) -> str | None:
    """The room a value belongs to, if any: the room itself or the room of a part."""
    kind = entry.subject.get("kind")
    if kind == "room":
        return entry.subject.get("id")
    if kind in ("maintenance", "circuit"):
        return entry.subject.get("roomId")
    return None


def room_names(entries: Iterable[Entry], language: str) -> dict[str, str]:
    """Room names, from the entries about rooms."""
    names: dict[str, str] = {}
    for entry in entries:
        if entry.subject.get("kind") == "room":
            room = str(entry.subject.get("id"))
            names[room] = name_in(entry.subject.get("name"), language) or room
    return names


@dataclass(frozen=True)
class DeviceSpec:
    """The Home Assistant device a value belongs to: the house, or its room."""

    identifier: str
    name: str
    model: str
    suggested_area: str | None = None
    via: str | None = None


def house_identifier(home: str) -> str:
    return home


def device_of(entry: Entry, home: str, house_name: str, rooms: Mapping[str, str], language: str) -> DeviceSpec:
    room = room_id_of(entry)
    if room:
        name = rooms.get(room, room)
        return DeviceSpec(
            identifier=f"{home}_room_{room}",
            name=name,
            model=ROOM_MODEL[language],
            suggested_area=name,
            via=house_identifier(home),
        )
    return DeviceSpec(identifier=house_identifier(home), name=house_name, model=HOUSE_MODEL[language])


class SseParser:
    """Reads Server-Sent Events line by line: ``event:``, ``data:``, blank line ends one."""

    def __init__(self) -> None:
        self._event = "message"
        self._data: list[str] = []

    def feed(self, line: str) -> tuple[str, str] | None:
        """Feeds one line without its line break; returns (event, data) when one is complete."""
        if line == "":
            if not self._data:
                self._event = "message"
                return None
            done = (self._event, "\n".join(self._data))
            self._event, self._data = "message", []
            return done
        if line.startswith(":"):
            return None  # a comment, e.g. the keep-alive
        name, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if name == "event":
            self._event = value
        elif name == "data":
            self._data.append(value)
        return None


def normalize_url(url: str) -> str:
    """``domusvox.local:4173/`` → ``http://domusvox.local:4173``."""
    url = url.strip().rstrip("/")
    if "://" not in url:
        url = f"http://{url}"
    return url


def normalize_code(code: str) -> str:
    """The pairing code as DomusVox wants it: ``abcd-efgh`` → ``ABCDEFGH``."""
    return "".join(ch for ch in code.upper() if not ch.isspace() and ch != "-")
