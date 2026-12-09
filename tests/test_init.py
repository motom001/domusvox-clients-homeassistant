"""Tests of setup, the entities made from an export, and the stream."""

from __future__ import annotations

from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.domusvox.api import AuthFailed, CannotConnect
from custom_components.domusvox.const import DOMAIN
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import (
    area_registry as ar,
    device_registry as dr,
    entity_registry as er,
)

from .conftest import FakeStream
from .fixtures import HALL, HOME, KITCHEN, URL, entry, export
from .helpers import entity_id, state


async def test_entities(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    """Every entry becomes the matching entity on the matching device."""
    assert setup_integration.state is ConfigEntryState.LOADED

    assert state(hass, "sensor", "house.status").state == "attention"
    assert state(hass, "sensor", "house.status").attributes["options"] == ["ok", "attention"]
    assert state(hass, "binary_sensor", "house.something_open").state == "on"
    assert (
        state(hass, "binary_sensor", "house.something_open").attributes["device_class"] == "opening"
    )
    windows = state(hass, "sensor", "house.open_windows")
    assert windows.state == "1"
    assert windows.attributes["state_class"] == "measurement"
    assert windows.attributes["devices"] == ["w1"]
    assert "unit_of_measurement" not in windows.attributes
    assert state(hass, "sensor", "house.unavailable").state == STATE_UNKNOWN
    assert state(hass, "sensor", "house.maintenance_due").state == "1"
    assert state(hass, "sensor", "house.rooms_to_air").attributes["rooms"] == ["kitchen"]
    assert state(hass, "sensor", "house.mould_risk_rooms").state == "0"

    soonest = state(hass, "sensor", "house.maintenance_due", "next")
    assert soonest.state == "2027-03-01"
    assert soonest.attributes["device_class"] == "date"
    assert soonest.attributes["entry"] == "Smoke alarm"

    assert state(hass, "sensor", "room.kitchen.open").state == "1"
    assert state(hass, "sensor", "room.kitchen.lights_on").state == "0"
    assert state(hass, "sensor", "room.kitchen.airing").state == "air_now"
    assert state(hass, "sensor", "room.kitchen.mould").state == "watch"
    assert state(hass, "binary_sensor", "room.kitchen.airing", "advised").state == "on"

    drop = state(hass, "sensor", "circuit.c1.voltage_drop")
    assert drop.state == "2.4"
    assert drop.attributes["unit_of_measurement"] == "%"
    assert state(hass, "sensor", "circuit.c1.cable_loss").attributes["unit_of_measurement"] == "W"
    assert state(hass, "binary_sensor", "circuit.c1.cable_too_thin").state == "off"

    assert state(hass, "binary_sensor", "tablet.t1.online").state == "on"
    battery = state(hass, "sensor", "tablet.t1.battery")
    assert battery.state == "80"
    assert battery.attributes["device_class"] == "battery"
    assert battery.attributes["charging"] is True
    assert state(hass, "select", "tablet.t1.start_view").state == "plan"
    for command in ("reload", "start", "wake"):
        assert state(hass, "button", "tablet.t1.online", command)

    todo = state(hass, "todo", "house.maintenance_due", "todo")
    assert todo.state == "1"  # one open item: the smoke alarm

    ent_reg = er.async_get(hass)
    for reg_entry in er.async_entries_for_config_entry(ent_reg, setup_integration.entry_id):
        assert reg_entry.unique_id.startswith("domusvox-")
        assert reg_entry.platform == DOMAIN
    assert (
        ent_reg.async_get(entity_id(hass, "sensor", "circuit.c1.voltage_drop")).entity_category
        == "diagnostic"
    )


async def test_entity_names(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    """Names come from translations and the device; circuits carry their name."""
    assert (
        state(hass, "sensor", "house.status").attributes["friendly_name"]
        == f"DomusVox {HOME} Status"
    )
    assert state(hass, "sensor", "room.kitchen.open").attributes["friendly_name"] == "Kitchen Open"
    assert (
        state(hass, "binary_sensor", "room.kitchen.airing", "advised").attributes["friendly_name"]
        == "Kitchen Airing advised"
    )
    assert (
        state(hass, "sensor", "circuit.c1.voltage_drop").attributes["friendly_name"]
        == f"DomusVox {HOME} Kitchen sockets voltage drop"
    )
    assert (
        state(hass, "button", "tablet.t1.online", "start").attributes["friendly_name"]
        == "Hall tablet Back to start"
    )
    assert (
        state(hass, "todo", "house.maintenance_due", "todo").attributes["friendly_name"]
        == f"DomusVox {HOME} House maintenance"
    )


async def test_devices(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    """A house, a device per room in its area, a device per tablet; all below the house."""
    dev_reg = dr.async_get(hass)
    house = dev_reg.async_get_device({(DOMAIN, setup_integration.entry_id)})
    assert house is not None
    assert house.name == f"DomusVox {HOME}"
    assert house.configuration_url == URL

    kitchen = dev_reg.async_get_device({(DOMAIN, f"{setup_integration.entry_id}-room-kitchen")})
    assert kitchen is not None
    assert kitchen.name == "Kitchen"
    assert kitchen.via_device_id == house.id
    area = ar.async_get(hass).async_get_area(kitchen.area_id)
    assert area is not None
    assert area.name == "Kitchen"

    tablet = dev_reg.async_get_device({(DOMAIN, f"{setup_integration.entry_id}-tablet-t1")})
    assert tablet is not None
    assert tablet.name == "Hall tablet"
    assert tablet.via_device_id == house.id
    assert len(dr.async_entries_for_config_entry(dev_reg, setup_integration.entry_id)) == 4


async def test_german(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    stream: FakeStream,
) -> None:
    """A German Home Assistant gets the German names of rooms and tablets."""
    hass.config.language = "de"
    aioclient_mock.get(f"{URL}/api/export", json=export())
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    dev_reg = dr.async_get(hass)
    kitchen = dev_reg.async_get_device({(DOMAIN, f"{config_entry.entry_id}-room-kitchen")})
    assert kitchen is not None
    assert kitchen.name == "Küche"
    tablet = dev_reg.async_get_device({(DOMAIN, f"{config_entry.entry_id}-tablet-t1")})
    assert tablet is not None
    assert tablet.name == "Flurtablet"


async def test_changed(
    hass: HomeAssistant, setup_integration: MockConfigEntry, stream: FakeStream
) -> None:
    """A changed event updates the entities at once."""
    status = entry("house.status", {"kind": "house"}, "enum", "ok", options=["ok", "attention"])
    airing = entry("room.kitchen.airing", KITCHEN, "enum", "fan_helping")
    stream.send("changed", {"entries": [status, airing], "removed": []})
    await hass.async_block_till_done()
    assert state(hass, "sensor", "house.status").state == "ok"
    assert state(hass, "sensor", "room.kitchen.airing").state == "fan_helping"
    assert state(hass, "binary_sensor", "room.kitchen.airing", "advised").state == "off"


async def test_new_keys(
    hass: HomeAssistant, setup_integration: MockConfigEntry, stream: FakeStream
) -> None:
    """A room that shows up later gets its device and entities."""
    bath = {"kind": "room", "id": "bath", "name": "Bathroom"}
    stream.send(
        "changed",
        {
            "entries": [
                entry("room.bath.open", bath, "number", 0),
                entry("room.bath.mould", bath, "enum", "risk", options=["none", "watch", "risk"]),
            ],
            "removed": [],
        },
    )
    await hass.async_block_till_done()
    assert state(hass, "sensor", "room.bath.open").state == "0"
    assert state(hass, "sensor", "room.bath.mould").state == "risk"
    device = dr.async_get(hass).async_get_device(
        {(DOMAIN, f"{setup_integration.entry_id}-room-bath")}
    )
    assert device is not None
    assert device.name == "Bathroom"


async def test_removed_keys(
    hass: HomeAssistant, setup_integration: MockConfigEntry, stream: FakeStream
) -> None:
    """Removed keys remove their entities; a room without any loses its device."""
    eid = entity_id(hass, "sensor", "room.hall.open")
    assert eid
    stream.send("changed", {"entries": [], "removed": ["room.hall.open", "tablet.t1.start_view"]})
    await hass.async_block_till_done()
    assert entity_id(hass, "sensor", "room.hall.open") is None
    assert hass.states.get(eid) is None
    assert entity_id(hass, "select", "tablet.t1.start_view") is None
    dev_reg = dr.async_get(hass)
    assert dev_reg.async_get_device({(DOMAIN, f"{setup_integration.entry_id}-room-hall")}) is None
    assert dev_reg.async_get_device({(DOMAIN, f"{setup_integration.entry_id}-tablet-t1")})

    # It comes back.
    stream.send("changed", {"entries": [entry("room.hall.open", HALL, "number", 2)], "removed": []})
    await hass.async_block_till_done()
    assert state(hass, "sensor", "room.hall.open").state == "2"


async def test_removed_while_away(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    stream: FakeStream,
) -> None:
    """Entities whose keys are gone at the next start are removed too."""
    config_entry.add_to_hass(hass)
    er.async_get(hass).async_get_or_create(
        "sensor", DOMAIN, f"domusvox-{HOME}-room.attic.open", config_entry=config_entry
    )
    aioclient_mock.get(f"{URL}/api/export", json=export())
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    assert entity_id(hass, "sensor", "room.attic.open") is None


async def test_stream_down(
    hass: HomeAssistant, setup_integration: MockConfigEntry, stream: FakeStream
) -> None:
    """While the stream is down every entity is unavailable; the next read brings them back."""
    stream.fail(CannotConnect("gone"))
    await hass.async_block_till_done()
    assert state(hass, "sensor", "house.status").state == STATE_UNAVAILABLE
    assert state(hass, "button", "tablet.t1.online", "wake").state == STATE_UNAVAILABLE
    assert state(hass, "todo", "house.maintenance_due", "todo").state == STATE_UNAVAILABLE

    after = export()
    after["entries"][0]["value"] = "ok"
    stream.send("entries", after)
    await hass.async_block_till_done()
    assert state(hass, "sensor", "house.status").state == "ok"
    assert stream.opened == 2


async def test_stream_auth_failed(
    hass: HomeAssistant, setup_integration: MockConfigEntry, stream: FakeStream
) -> None:
    """When DomusVox no longer knows the hub, a reauth flow asks for a new code."""
    stream.fail(AuthFailed())
    await hass.async_block_till_done()
    assert state(hass, "sensor", "house.status").state == STATE_UNAVAILABLE
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_setup_auth_failed(
    hass: HomeAssistant, config_entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """401 at setup: reauth."""
    aioclient_mock.get(f"{URL}/api/export", status=401)
    config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_ERROR
    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert [flow["context"]["source"] for flow in flows] == [SOURCE_REAUTH]


async def test_setup_cannot_connect(
    hass: HomeAssistant, config_entry: MockConfigEntry, aioclient_mock: AiohttpClientMocker
) -> None:
    """DomusVox unreachable at setup: try again later."""
    aioclient_mock.get(f"{URL}/api/export", status=502)
    config_entry.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(config_entry.entry_id)
    assert config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload(hass: HomeAssistant, setup_integration: MockConfigEntry) -> None:
    """Unloading closes the stream."""
    assert await hass.config_entries.async_unload(setup_integration.entry_id)
    await hass.async_block_till_done()
    assert setup_integration.state is ConfigEntryState.NOT_LOADED
