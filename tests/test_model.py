"""The mapping from DomusVox's entries to Home Assistant, without Home Assistant."""

from custom_components.domusvox.model import (
    Entry,
    SseParser,
    apply_changed,
    device_of,
    entity_name,
    entries_by_key,
    has_history,
    language_of,
    normalize_code,
    normalize_url,
    platform_of,
    room_names,
    unique_id,
)

from .fixtures import ENTRIES


def test_types_become_platforms():
    entries = entries_by_key(ENTRIES)
    assert platform_of(entries["house.something_open"]) == "binary_sensor"
    assert platform_of(entries["house.status"]) == "sensor"
    assert platform_of(entries["maintenance.smoke.next"]) == "sensor"
    assert platform_of(entries["house.doorbell"]) is None


def test_names_in_german_and_english():
    entries = entries_by_key(ENTRIES)
    assert entity_name(entries["room.kitchen.open"], "de") == "Offen"
    assert entity_name(entries["maintenance.smoke.next"], "de") == "Smoke alarm: Nächster Termin"
    assert entity_name(entries["circuit.f1.voltage_drop"], "de") == "Kitchen sockets: Spannungsfall"
    assert entity_name(Entry.from_json({**ENTRIES[0], "quantity": "new_thing"}), "en") == "new_thing"
    assert language_of("de-DE") == "de"
    assert language_of("fr") == "en"


def test_unique_ids_match_mqtt_so_imports_skip_them():
    assert unique_id("demo", "room.kitchen.open") == "domusvox-demo-room.kitchen.open"


def test_rooms_become_devices_in_their_area():
    entries = entries_by_key(ENTRIES)
    rooms = room_names(entries.values(), "de")
    assert rooms == {"kitchen": "Küche"}
    smoke = device_of(entries["maintenance.smoke.next"], "demo", "DomusVox demo", rooms, "de")
    assert smoke.identifier == "demo_room_kitchen"
    assert smoke.suggested_area == "Küche"
    assert smoke.via == "demo"
    house = device_of(entries["circuit.f1.voltage_drop"], "demo", "DomusVox demo", rooms, "en")
    assert house.identifier == "demo"
    assert house.model == "House"


def test_planning_values_keep_no_history():
    entries = entries_by_key(ENTRIES)
    assert has_history(entries["room.kitchen.open"])
    assert not has_history(entries["circuit.f1.voltage_drop"])


def test_changes_replace_and_remove():
    before = entries_by_key(ENTRIES)
    after = apply_changed(
        before,
        {"entries": [{**ENTRIES[2], "value": 0}], "removed": ["maintenance.smoke.next"]},
    )
    assert after["room.kitchen.open"].value == 0
    assert "maintenance.smoke.next" not in after
    assert before["room.kitchen.open"].value == 1


def test_server_sent_events():
    parser = SseParser()
    lines = [": keep-alive", "", "event: entries", 'data: {"entries": []}', "", "data: x", ""]
    events = [done for line in lines if (done := parser.feed(line))]
    assert events == [("entries", '{"entries": []}'), ("message", "x")]


def test_address_and_code():
    assert normalize_url(" domusvox.local:4173/ ") == "http://domusvox.local:4173"
    assert normalize_url("https://dv.example") == "https://dv.example"
    assert normalize_code("abcd-efgh ") == "ABCDEFGH"
