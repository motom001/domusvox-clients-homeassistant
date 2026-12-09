"""Tests of pairing and re-pairing."""

from __future__ import annotations

import aiohttp
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.domusvox.const import CONF_CODE, CONF_HOME, CONF_KEY, DOMAIN
from homeassistant.config_entries import SOURCE_USER
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from .conftest import FakeStream
from .fixtures import HOME, KEY, URL, export


async def _start(hass: HomeAssistant) -> str:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    return result["flow_id"]


async def test_user_flow(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stream: FakeStream
) -> None:
    """Address and code pair the hub; the home comes from the export."""
    aioclient_mock.post(f"{URL}/api/pair/hub", json={"key": KEY})
    aioclient_mock.get(f"{URL}/api/export", json=export())
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_URL: "dvx.test:8080/", CONF_CODE: "abcd-efgh"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"DomusVox {HOME}"
    assert result["data"] == {CONF_URL: URL, CONF_KEY: KEY, CONF_HOME: HOME}
    assert result["result"].unique_id == f"{URL}|{HOME}"
    assert aioclient_mock.mock_calls[0][2] == {"code": "ABCDEFGH"}
    await hass.async_block_till_done()


async def test_user_flow_with_home(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stream: FakeStream
) -> None:
    """With several homes, the home id goes along when pairing and reading."""
    aioclient_mock.post(f"{URL}/api/pair/hub", json={"key": KEY})
    aioclient_mock.get(f"{URL}/api/export", params={"home": HOME}, json=export())
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_URL: URL, CONF_CODE: "ABCDEFGH", CONF_HOME: HOME}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert aioclient_mock.mock_calls[0][2] == {"code": "ABCDEFGH", "home": HOME}
    await hass.async_block_till_done()


async def test_user_flow_invalid_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """A used code shows invalid_code and the form again."""
    aioclient_mock.post(f"{URL}/api/pair/hub", status=410)
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_URL: URL, CONF_CODE: "ABCDEFGH"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_code"}


async def test_user_flow_cannot_connect(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    """An unreachable address shows cannot_connect."""
    aioclient_mock.post(f"{URL}/api/pair/hub", exc=aiohttp.ClientConnectionError())
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_URL: URL, CONF_CODE: "ABCDEFGH"}
    )
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_user_flow_already_configured(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
) -> None:
    """The same home on the same server is set up once."""
    config_entry.add_to_hass(hass)
    aioclient_mock.post(f"{URL}/api/pair/hub", json={"key": "dvx_other"})
    aioclient_mock.get(f"{URL}/api/export", json=export())
    flow_id = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        flow_id, {CONF_URL: URL, CONF_CODE: "ABCDEFGH"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_reauth(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    stream: FakeStream,
) -> None:
    """A new code gives a new key; nothing else changes."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"

    aioclient_mock.post(f"{URL}/api/pair/hub", status=409)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CODE: "ABCDEFGH"}
    )
    assert result["errors"] == {"base": "invalid_code"}

    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{URL}/api/pair/hub", json={"key": "dvx_new"})
    aioclient_mock.get(f"{URL}/api/export", params={"home": HOME}, json=export())
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CODE: "IJKL-MNOP"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_KEY] == "dvx_new"
    assert config_entry.data[CONF_HOME] == HOME
    assert aioclient_mock.mock_calls[0][2] == {"code": "IJKLMNOP", "home": HOME}
    await hass.async_block_till_done()


async def test_reauth_cannot_connect(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, config_entry: MockConfigEntry
) -> None:
    """DomusVox unreachable while re-pairing."""
    config_entry.add_to_hass(hass)
    result = await config_entry.start_reauth_flow(hass)
    aioclient_mock.post(f"{URL}/api/pair/hub", status=500)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_CODE: "ABCDEFGH"}
    )
    assert result["errors"] == {"base": "cannot_connect"}
