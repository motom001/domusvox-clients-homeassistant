"""What DomusVox sends for a small house: a kitchen, a smoke alarm, a circuit."""

KITCHEN = {"kind": "room", "id": "kitchen", "name": {"en": "Kitchen", "de": "Küche"}}

ENTRIES = [
    {
        "key": "house.status",
        "quantity": "status",
        "subject": {"kind": "house"},
        "group": "status",
        "type": "enum",
        "value": "attention",
        "options": ["ok", "attention"],
        "basis": "measured",
    },
    {
        "key": "house.something_open",
        "quantity": "something_open",
        "subject": {"kind": "house"},
        "group": "status",
        "type": "binary",
        "value": True,
        "basis": "measured",
    },
    {
        "key": "room.kitchen.open",
        "quantity": "open",
        "subject": KITCHEN,
        "group": "status",
        "type": "number",
        "value": 1,
        "basis": "measured",
        "attributes": {"devices": ["kitchen-window"]},
    },
    {
        "key": "maintenance.smoke.next",
        "quantity": "maintenance_next",
        "subject": {"kind": "maintenance", "id": "smoke", "name": "Smoke alarm", "roomId": "kitchen"},
        "group": "maintenance",
        "type": "date",
        "value": "2027-03-01",
        "basis": "planned",
    },
    {
        "key": "circuit.f1.voltage_drop",
        "quantity": "voltage_drop",
        "subject": {"kind": "circuit", "id": "f1", "name": {"en": "Kitchen sockets"}},
        "group": "electrical",
        "type": "number",
        "value": 2.4,
        "unit": "%",
        "basis": "planned",
        "diagnostic": True,
    },
    {
        "key": "house.doorbell",
        "quantity": "doorbell",
        "subject": {"kind": "house"},
        "group": "status",
        "type": "event",
        "value": None,
        "basis": "measured",
    },
]
