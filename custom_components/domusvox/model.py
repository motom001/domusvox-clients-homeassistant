"""What DomusVox sends, as plain Python without Home Assistant.

DomusVox serves its own results (house status, maintenance, airing advice,
tablets) as a list of entries: ``GET /api/export`` and the stream
``GET /api/export/events``. This module reads them; it mirrors
``lib/model.js`` of the Homey app.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
import re
from typing import Any

Entry = dict[str, Any]
Entries = dict[str, Entry]


def entries_by_key(raw: Iterable[Any] | None) -> Entries:
    """The entries of an ``entries`` event or of ``GET /api/export``, by key."""
    result: Entries = {}
    for entry in raw or ():
        if isinstance(entry, dict) and isinstance(entry.get("key"), str):
            result[entry["key"]] = entry
    return result


def apply_changed(current: Mapping[str, Entry], data: Mapping[str, Any] | None) -> Entries:
    """The entries after a ``changed`` event: ``{entries, removed}``."""
    after = dict(current)
    data = data or {}
    after.update(entries_by_key(data.get("entries")))
    for key in data.get("removed") or ():
        after.pop(key, None)
    return after


def language_of(language: str | None) -> str:
    """``de`` for a German Home Assistant, ``en`` for everything else."""
    return "de" if str(language or "").startswith("de") else "en"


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


def subject_name(entry: Entry, language: str) -> str:
    """The name of what an entry is about, or its id."""
    subject = entry.get("subject") or {}
    return name_in(subject.get("name"), language) or str(subject.get("id", ""))


def normalize_url(url: str | None) -> str:
    """``domusvox.local:4173/`` → ``http://domusvox.local:4173``."""
    clean = str(url or "").strip().rstrip("/")
    if "://" not in clean:
        clean = f"http://{clean}"
    return clean


def normalize_code(code: str | None) -> str:
    """The pairing code as DomusVox wants it: ``abcd-efgh`` → ``ABCDEFGH``."""
    return re.sub(r"[\s-]", "", str(code or "").upper())


@dataclass
class SseParser:
    """Reads Server-Sent Events line by line; a blank line ends one event."""

    _event: str = "message"
    _data: list[str] = field(default_factory=list)

    def feed(self, line: str) -> tuple[str, str] | None:
        """Feed one line without its line break; returns (event, data) when complete."""
        if line == "":
            if not self._data:
                self._event = "message"
                return None
            done = (self._event, "\n".join(self._data))
            self._event = "message"
            self._data = []
            return done
        if line.startswith(":"):
            return None
        name, colon, value = line.partition(":")
        if colon and value.startswith(" "):
            value = value[1:]
        if name == "event":
            self._event = value
        elif name == "data":
            self._data.append(value)
        return None
