"""What DomusVox sends for a small house: a kitchen, a hall, a smoke alarm, a tablet."""

from __future__ import annotations

from typing import Any

URL = "http://dvx.test:8080"
HOME = "demo"
KEY = "dvx_testkey"

HOUSE = {"kind": "house"}
KITCHEN = {"kind": "room", "id": "kitchen", "name": {"en": "Kitchen", "de": "Küche"}}
HALL = {"kind": "room", "id": "hall", "name": "Hall"}
SMOKE = {
    "kind": "maintenance",
    "id": "smoke",
    "name": {"en": "Smoke alarm", "de": "Rauchmelder"},
    "roomId": "kitchen",
}
BOILER = {"kind": "maintenance", "id": "boiler", "name": "Boiler"}
SOCKETS = {"kind": "circuit", "id": "c1", "name": "Kitchen sockets"}
TABLET = {"kind": "tablet", "id": "t1", "name": {"en": "Hall tablet", "de": "Flurtablet"}}


def entry(key: str, subject: dict[str, Any], type_: str, value: Any, **extra: Any) -> dict:
    """One export entry."""
    return {
        "key": key,
        "quantity": key.rsplit(".", 1)[-1],
        "subject": subject,
        "group": extra.pop("group", "status"),
        "type": type_,
        "value": value,
        "basis": extra.pop("basis", "measured"),
        **extra,
    }


def entries() -> list[dict[str, Any]]:
    """A fresh copy of the whole export."""
    return [
        entry("house.status", HOUSE, "enum", "attention", options=["ok", "attention"]),
        entry("house.something_open", HOUSE, "binary", True),
        entry("house.open_windows", HOUSE, "number", 1, attributes={"devices": ["w1"]}),
        entry("house.lights_on", HOUSE, "number", 0, attributes={"devices": []}),
        entry("house.unavailable", HOUSE, "number", None),
        entry("room.kitchen.open", KITCHEN, "number", 1, attributes={"devices": ["w1"]}),
        entry("room.kitchen.lights_on", KITCHEN, "number", 0),
        entry("room.hall.open", HALL, "number", 0),
        entry(
            "room.kitchen.airing",
            KITCHEN,
            "enum",
            "air_now",
            group="climate",
            options=["none", "air_now", "fan_running", "fan_helping"],
        ),
        entry(
            "room.kitchen.mould",
            KITCHEN,
            "enum",
            "watch",
            group="climate",
            basis="assumed",
            options=["none", "watch", "risk"],
        ),
        entry(
            "house.rooms_to_air",
            HOUSE,
            "number",
            1,
            group="climate",
            attributes={"rooms": ["kitchen"]},
        ),
        entry(
            "house.mould_risk_rooms", HOUSE, "number", 0, group="climate", attributes={"rooms": []}
        ),
        {
            **entry(
                "maintenance.smoke.status",
                SMOKE,
                "enum",
                "due",
                group="maintenance",
                basis="planned",
                options=["ok", "soon", "due"],
            ),
            "quantity": "maintenance_status",
        },
        {
            **entry(
                "maintenance.smoke.next",
                SMOKE,
                "date",
                "2027-03-01",
                group="maintenance",
                basis="planned",
            ),
            "quantity": "maintenance_next",
        },
        {
            **entry(
                "maintenance.boiler.status",
                BOILER,
                "enum",
                "ok",
                group="maintenance",
                basis="planned",
                options=["ok", "soon", "due"],
            ),
            "quantity": "maintenance_status",
        },
        {
            **entry(
                "maintenance.boiler.next",
                BOILER,
                "date",
                "2027-09-15",
                group="maintenance",
                basis="planned",
            ),
            "quantity": "maintenance_next",
        },
        entry(
            "house.maintenance_due",
            HOUSE,
            "number",
            1,
            group="maintenance",
            basis="planned",
            attributes={"entries": ["smoke"]},
        ),
        entry(
            "circuit.c1.voltage_drop",
            SOCKETS,
            "number",
            2.4,
            unit="%",
            group="electrical",
            basis="planned",
            diagnostic=True,
        ),
        entry(
            "circuit.c1.cable_loss",
            SOCKETS,
            "number",
            31,
            unit="W",
            group="electrical",
            basis="planned",
            diagnostic=True,
        ),
        entry(
            "circuit.c1.cable_too_thin",
            SOCKETS,
            "binary",
            False,
            group="electrical",
            basis="planned",
            diagnostic=True,
        ),
        entry("tablet.t1.online", TABLET, "binary", True, group="tablets"),
        entry(
            "tablet.t1.battery",
            TABLET,
            "number",
            80,
            unit="%",
            group="tablets",
            attributes={"charging": True},
        ),
        entry(
            "tablet.t1.start_view",
            TABLET,
            "enum",
            "plan",
            group="tablets",
            options=["plan", "3d", "list"],
        ),
    ]


def export() -> dict[str, Any]:
    """The answer of GET /api/export."""
    return {"home": HOME, "entries": entries()}
