"""Tests of the three actions: maintenance done, tablet commands, start view."""

from __future__ import annotations

import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from homeassistant.components.button import DOMAIN as BUTTON_DOMAIN, SERVICE_PRESS
from homeassistant.components.select import (
    ATTR_OPTION,
    DOMAIN as SELECT_DOMAIN,
    SERVICE_SELECT_OPTION,
)
from homeassistant.components.todo import DOMAIN as TODO_DOMAIN
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .fixtures import HOME, KEY, URL
from .helpers import entity_id

ACTIONS = f"{URL}/api/export/actions"

pytestmark = pytest.mark.usefixtures("setup_integration")


def _sent(aioclient_mock: AiohttpClientMocker) -> list[dict]:
    calls = [call for call in aioclient_mock.mock_calls if str(call[1]).startswith(ACTIONS)]
    for call in calls:
        assert call[1].query["home"] == HOME
        assert call[3]["Authorization"] == f"Bearer {KEY}"
    return [call[2] for call in calls]


async def test_todo_items(hass: HomeAssistant) -> None:
    """One item per maintenance entry, soonest first; ok entries are completed."""
    todo = entity_id(hass, "todo", "house.maintenance_due", "todo")
    result = await hass.services.async_call(
        TODO_DOMAIN, "get_items", {ATTR_ENTITY_ID: todo}, blocking=True, return_response=True
    )
    assert result[todo]["items"] == [
        {"uid": "smoke", "summary": "Smoke alarm", "status": "needs_action", "due": "2027-03-01"},
        {"uid": "boiler", "summary": "Boiler", "status": "completed", "due": "2027-09-15"},
    ]


async def test_todo_complete(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Ticking an item off sends maintenance_done with today's date."""
    aioclient_mock.post(ACTIONS, json={"done": "smoke", "date": "2026-12-09"})
    todo = entity_id(hass, "todo", "house.maintenance_due", "todo")
    await hass.services.async_call(
        TODO_DOMAIN,
        "update_item",
        {ATTR_ENTITY_ID: todo, "item": "Smoke alarm", "status": "completed"},
        blocking=True,
    )
    assert _sent(aioclient_mock) == [
        {"action": "maintenance_done", "entry": "smoke", "date": dt_util.now().date().isoformat()}
    ]


async def test_todo_forbidden(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A hub with the role view may not tick off: tell to pair with "switch"."""
    aioclient_mock.post(ACTIONS, status=403)
    todo = entity_id(hass, "todo", "house.maintenance_due", "todo")
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            TODO_DOMAIN,
            "update_item",
            {ATTR_ENTITY_ID: todo, "item": "smoke", "status": "completed"},
            blocking=True,
        )
    assert err.value.translation_key == "forbidden_switch"


async def test_todo_only_mark_done(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """Renaming or reopening is not possible; nothing is sent."""
    todo = entity_id(hass, "todo", "house.maintenance_due", "todo")
    for change in ({"rename": "Other"}, {"status": "needs_action"}):
        item = "boiler" if "status" in change else "smoke"
        with pytest.raises(HomeAssistantError) as err:
            await hass.services.async_call(
                TODO_DOMAIN,
                "update_item",
                {ATTR_ENTITY_ID: todo, "item": item, **change},
                blocking=True,
            )
        assert err.value.translation_key == "only_mark_done"
    assert _sent(aioclient_mock) == []


@pytest.mark.parametrize("command", ["reload", "start", "wake"])
async def test_buttons(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, command: str
) -> None:
    """Each button sends its tablet command."""
    aioclient_mock.post(ACTIONS, status=202, json={"sent": command})
    await hass.services.async_call(
        BUTTON_DOMAIN,
        SERVICE_PRESS,
        {ATTR_ENTITY_ID: entity_id(hass, "button", "tablet.t1.online", command)},
        blocking=True,
    )
    assert _sent(aioclient_mock) == [
        {"action": "tablet_command", "tablet": "t1", "command": command}
    ]


@pytest.mark.parametrize(
    ("status", "translation_key"),
    [
        (409, "tablet_offline"),
        (403, "forbidden_switch"),
        (404, "not_found"),
        (400, "action_failed"),
    ],
)
async def test_button_errors(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    status: int,
    translation_key: str,
) -> None:
    """Refusals become translated errors."""
    aioclient_mock.post(ACTIONS, status=status)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            BUTTON_DOMAIN,
            SERVICE_PRESS,
            {ATTR_ENTITY_ID: entity_id(hass, "button", "tablet.t1.online", "wake")},
            blocking=True,
        )
    assert err.value.translation_key == translation_key


async def test_select(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Choosing a start view sends tablet_start_view."""
    aioclient_mock.post(ACTIONS, json={"view": "3d"})
    await hass.services.async_call(
        SELECT_DOMAIN,
        SERVICE_SELECT_OPTION,
        {ATTR_ENTITY_ID: entity_id(hass, "select", "tablet.t1.start_view"), ATTR_OPTION: "3d"},
        blocking=True,
    )
    assert _sent(aioclient_mock) == [{"action": "tablet_start_view", "tablet": "t1", "view": "3d"}]


async def test_select_forbidden(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """The start view needs the role "setup"."""
    aioclient_mock.post(ACTIONS, status=403)
    with pytest.raises(HomeAssistantError) as err:
        await hass.services.async_call(
            SELECT_DOMAIN,
            SERVICE_SELECT_OPTION,
            {
                ATTR_ENTITY_ID: entity_id(hass, "select", "tablet.t1.start_view"),
                ATTR_OPTION: "list",
            },
            blocking=True,
        )
    assert err.value.translation_key == "forbidden_setup"
