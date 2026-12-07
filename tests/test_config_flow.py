"""Pairing with DomusVox from Home Assistant."""

from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.domusvox.const import CONF_CODE, CONF_HOME, CONF_KEY, DOMAIN

from .fixtures import ENTRIES

URL = "http://domusvox.local:4173"


def serve(aioclient_mock: AiohttpClientMocker, pair_status: int = 200) -> None:
    aioclient_mock.post(f"{URL}/api/pair/hub", status=pair_status, json={"tablet": {"id": "t1"}, "key": "dvx_new"})
    aioclient_mock.get(f"{URL}/api/export", json={"home": "demo", "entries": ENTRIES})


async def test_pairs_with_the_code(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    serve(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    with patch("custom_components.domusvox.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {CONF_URL: "domusvox.local:4173/", CONF_CODE: "abcd-efgh"}
        )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "DomusVox demo"
    assert result["data"] == {CONF_URL: URL, CONF_KEY: "dvx_new", CONF_HOME: "demo"}
    pair = aioclient_mock.mock_calls[0]
    assert pair[2] == {"code": "ABCDEFGH"}


async def test_wrong_code(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    serve(aioclient_mock, pair_status=404)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_CODE: "WRONG123"})
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {CONF_CODE: "invalid_code"}


async def test_no_answer(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    aioclient_mock.post(f"{URL}/api/pair/hub", exc=TimeoutError)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL, CONF_CODE: "ABCDEFGH"})
    assert result["errors"] == {"base": "cannot_connect"}


async def test_pairs_again_after_removal(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    serve(aioclient_mock)
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=f"{URL}|demo",
        data={CONF_URL: URL, CONF_KEY: "dvx_old", CONF_HOME: "demo"},
    )
    entry.add_to_hass(hass)
    result = await entry.start_reauth_flow(hass)
    assert result["step_id"] == "reauth_confirm"
    with patch("custom_components.domusvox.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: "ABCD-EFGH"})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert entry.data[CONF_KEY] == "dvx_new"
