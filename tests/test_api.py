"""Tests of the HTTP client against a mocked DomusVox."""

from __future__ import annotations

import json

import aiohttp
import pytest
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.domusvox.api import (
    ActionRefused,
    AuthFailed,
    CannotConnect,
    DomusVoxApi,
    InvalidCode,
    pair,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .fixtures import HOME, KEY, URL, export


async def test_pair(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """The code goes out normalised, with the home; the key comes back."""
    aioclient_mock.post(f"{URL}/api/pair/hub", json={"key": KEY})
    key = await pair(async_get_clientsession(hass), URL, "abcd-efgh", HOME)
    assert key == KEY
    assert aioclient_mock.mock_calls[0][2] == {"code": "ABCDEFGH", "home": HOME}


@pytest.mark.parametrize("status", [400, 403, 404, 409, 410])
async def test_pair_invalid_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    """These answers mean the code is wrong, used or expired."""
    aioclient_mock.post(f"{URL}/api/pair/hub", status=status)
    with pytest.raises(InvalidCode):
        await pair(async_get_clientsession(hass), URL, "ABCDEFGH")


async def test_pair_without_key(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """An answer without a key is no pairing."""
    aioclient_mock.post(f"{URL}/api/pair/hub", json={})
    with pytest.raises(CannotConnect):
        await pair(async_get_clientsession(hass), URL, "ABCDEFGH")


async def test_export(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Reads the export with the bearer key and the home."""
    aioclient_mock.get(f"{URL}/api/export", params={"home": HOME}, json=export())
    api = DomusVoxApi(async_get_clientsession(hass), URL, KEY, HOME)
    home, entries = await api.export()
    assert home == HOME
    assert entries["house.status"]["value"] == "attention"
    assert aioclient_mock.mock_calls[0][3]["Authorization"] == f"Bearer {KEY}"


@pytest.mark.parametrize(
    ("status", "error"), [(401, AuthFailed), (403, AuthFailed), (500, CannotConnect)]
)
async def test_export_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int, error: type
) -> None:
    """401/403: DomusVox no longer knows the hub; else it cannot be reached."""
    aioclient_mock.get(f"{URL}/api/export", status=status)
    api = DomusVoxApi(async_get_clientsession(hass), URL, KEY, None)
    with pytest.raises(error):
        await api.export()


async def test_export_unreachable(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A network error is cannot_connect."""
    aioclient_mock.get(f"{URL}/api/export", exc=aiohttp.ClientError())
    api = DomusVoxApi(async_get_clientsession(hass), URL, KEY, None)
    with pytest.raises(CannotConnect):
        await api.export()


async def test_events(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """The stream is parsed into (event, data); keep-alives and junk are skipped."""
    first = json.dumps({"home": HOME, "entries": [{"key": "house.status", "value": "ok"}]})
    body = (
        f": keep-alive\n\nevent: entries\r\ndata: {first}\r\n\r\n"
        "event: changed\ndata: not json\n\n"
        'event: changed\ndata: {"entries": [], "removed": ["room.hall.open"]}\n\n'
    ).encode()
    aioclient_mock.get(f"{URL}/api/export/events", params={"home": HOME}, content=body)
    api = DomusVoxApi(async_get_clientsession(hass), URL, KEY, HOME)
    got = [item async for item in api.events()]
    assert got == [
        ("entries", json.loads(first)),
        ("changed", {"entries": [], "removed": ["room.hall.open"]}),
    ]
    assert aioclient_mock.mock_calls[0][3]["Accept"] == "text/event-stream"


async def test_events_auth_failed(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """401 on the stream: re-pair."""
    aioclient_mock.get(f"{URL}/api/export/events", status=401)
    api = DomusVoxApi(async_get_clientsession(hass), URL, KEY, None)
    with pytest.raises(AuthFailed):
        async for _ in api.events():
            pass


@pytest.mark.parametrize("status", [400, 403, 404, 409])
async def test_action_refused(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, status: int
) -> None:
    """A refused action keeps its status."""
    aioclient_mock.post(f"{URL}/api/export/actions", status=status)
    api = DomusVoxApi(async_get_clientsession(hass), URL, KEY, None)
    with pytest.raises(ActionRefused) as err:
        await api.action({"action": "tablet_command", "tablet": "t1", "command": "wake"})
    assert err.value.status == status
