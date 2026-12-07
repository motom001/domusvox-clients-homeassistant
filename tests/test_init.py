"""Setting up DomusVox: entities per house and room, kept up to date by the stream."""

import asyncio
from unittest.mock import patch

from homeassistant.const import CONF_URL, STATE_OFF, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.domusvox.const import CONF_HOME, CONF_KEY, DOMAIN

from .fixtures import ENTRIES

URL = "http://domusvox.local:4173"


async def set_up(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, events: list) -> MockConfigEntry:
    aioclient_mock.get(f"{URL}/api/export", json={"home": "demo", "entries": ENTRIES})
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="DomusVox demo",
        unique_id=f"{URL}|demo",
        data={CONF_URL: URL, CONF_KEY: "dvx_key", CONF_HOME: "demo"},
    )
    entry.add_to_hass(hass)

    async def stream(self, on_event):
        for event, data in events:
            await on_event(event, data)
        await asyncio.Event().wait()

    with patch("custom_components.domusvox.api.DomusVoxApi.stream", stream):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    return entry


async def test_entities_per_house_and_room(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    entry = await set_up(hass, aioclient_mock, [])
    entities = er.async_get(hass)
    ids = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(entities, entry.entry_id)}
    assert set(ids) == {
        "domusvox-demo-house.status",
        "domusvox-demo-house.something_open",
        "domusvox-demo-room.kitchen.open",
        "domusvox-demo-maintenance.smoke.next",
        "domusvox-demo-circuit.f1.voltage_drop",
    }
    assert hass.states.get(ids["domusvox-demo-house.status"]).state == "attention"
    assert hass.states.get(ids["domusvox-demo-house.something_open"]).state == "on"
    kitchen = hass.states.get(ids["domusvox-demo-room.kitchen.open"])
    assert kitchen.state == "1"
    assert kitchen.attributes["devices"] == ["kitchen-window"]
    assert hass.states.get(ids["domusvox-demo-maintenance.smoke.next"]).state == "2027-03-01"
    drop = entities.async_get(ids["domusvox-demo-circuit.f1.voltage_drop"])
    assert drop.entity_category == "diagnostic"

    devices = dr.async_get(hass)
    room = devices.async_get_device(identifiers={(DOMAIN, "demo_room_kitchen")})
    assert room is not None
    assert room.name == "Kitchen"
    assert room.suggested_area == "Kitchen"
    assert entities.async_get(ids["domusvox-demo-room.kitchen.open"]).device_id == room.id


async def test_stream_changes_adds_and_removes(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    hall = {"kind": "room", "id": "hall", "name": "Hall"}
    new = {**ENTRIES[2], "key": "room.hall.open", "subject": hall, "value": 0}
    events = [
        (
            "changed",
            {
                "entries": [{**ENTRIES[1], "value": False}, new],
                "removed": ["room.kitchen.open"],
            },
        )
    ]
    entry = await set_up(hass, aioclient_mock, events)
    entities = er.async_get(hass)
    ids = {e.unique_id: e.entity_id for e in er.async_entries_for_config_entry(entities, entry.entry_id)}
    assert hass.states.get(ids["domusvox-demo-house.something_open"]).state == STATE_OFF
    assert hass.states.get(ids["domusvox-demo-room.hall.open"]).state == "0"
    assert hass.states.get(ids["domusvox-demo-room.kitchen.open"]).state == STATE_UNAVAILABLE


async def test_unload(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    entry = await set_up(hass, aioclient_mock, [])
    assert await hass.config_entries.async_unload(entry.entry_id)
