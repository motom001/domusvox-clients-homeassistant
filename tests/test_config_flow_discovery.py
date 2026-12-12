"""Tests of finding DomusVox in the network and waiting to be let in."""

from __future__ import annotations

from ipaddress import ip_address

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.domusvox import config_flow
from custom_components.domusvox.const import CONF_CODE, CONF_HOME, CONF_KEY, DOMAIN
from homeassistant.config_entries import SOURCE_USER, SOURCE_ZEROCONF
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

from .conftest import FakeStream
from .fixtures import HOME, KEY, URL, export

REQUEST = f"{URL}/api/pair/hub/request"
FOUND = ZeroconfServiceInfo(
    ip_address=ip_address("192.168.1.20"),
    ip_addresses=[ip_address("192.168.1.20")],
    hostname="domusvox-abc.local.",
    name="DomusVox on nas._domusvox._tcp.local.",
    port=4173,
    properties={"id": "abc123", "version": "0.5.0"},
    type="_domusvox._tcp.local.",
)
FOUND_URL = "http://192.168.1.20:4173"


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ask again at once instead of every few seconds."""
    monkeypatch.setattr(config_flow, "ASK_EVERY_SECONDS", 0)


def _let_in(aioclient_mock: AiohttpClientMocker, url: str, status: int = 201) -> None:
    aioclient_mock.post(f"{url}/api/pair/hub/request", status=202, json={"id": "r1", "token": "t"})
    aioclient_mock.post(
        f"{url}/api/pair/hub/request/r1",
        status=status,
        json={"tablet": {"id": "h1", "kind": "hub", "home": HOME}, "key": KEY}
        if status == 201
        else {"state": "denied"},
    )


async def _until_done(hass: HomeAssistant, result: dict) -> dict:
    """Let the waiting task run, then go on like the frontend does."""
    assert result["type"] is FlowResultType.SHOW_PROGRESS
    assert result["progress_action"] == "wait_for_approval"
    await hass.async_block_till_done()
    return await hass.config_entries.flow.async_configure(result["flow_id"])


async def test_found_and_let_in(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stream: FakeStream
) -> None:
    """Found by zeroconf, confirmed, let in from the Workbench: no address, no code."""
    _let_in(aioclient_mock, FOUND_URL)
    aioclient_mock.get(f"{FOUND_URL}/api/export", params={"home": HOME}, json=export())
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=FOUND
    )
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "zeroconf_confirm"
    assert result["description_placeholders"] == {"url": FOUND_URL}

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _until_done(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"] == {CONF_URL: FOUND_URL, CONF_KEY: KEY, CONF_HOME: HOME}
    assert result["result"].unique_id == f"{FOUND_URL}|{HOME}"
    # The request names this Home Assistant; the token goes along when asking again.
    assert aioclient_mock.mock_calls[0][2] == {"name": hass.config.location_name}
    assert aioclient_mock.mock_calls[1][2] == {"token": "t"}
    await hass.async_block_till_done()


async def test_found_already_set_up(hass: HomeAssistant) -> None:
    """A DomusVox that is set up already is not offered again."""
    MockConfigEntry(domain=DOMAIN, data={CONF_URL: FOUND_URL, CONF_KEY: KEY}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=FOUND
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"


async def test_turned_away(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """Turned away in the Workbench: back to the form with the address and the reason."""
    _let_in(aioclient_mock, FOUND_URL, status=403)
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_ZEROCONF}, data=FOUND
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    result = await _until_done(hass, result)
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"
    assert result["errors"] == {"base": "denied"}


async def test_by_hand_without_code(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stream: FakeStream
) -> None:
    """An address without a code waits to be let in as well."""
    _let_in(aioclient_mock, URL)
    aioclient_mock.get(f"{URL}/api/export", params={"home": HOME}, json=export())
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL})
    result = await _until_done(hass, result)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_KEY] == KEY
    await hass.async_block_till_done()


async def test_older_domusvox(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    """A DomusVox before pairing requests asks for a code."""
    aioclient_mock.post(REQUEST, status=404)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_URL: URL})
    result = await _until_done(hass, result)
    assert result["errors"] == {"base": "no_request"}


async def test_reauth_let_in_again(
    hass: HomeAssistant,
    aioclient_mock: AiohttpClientMocker,
    config_entry: MockConfigEntry,
    stream: FakeStream,
) -> None:
    """Pairing again without a code: let in again, new key, nothing else changes."""
    config_entry.add_to_hass(hass)
    _let_in(aioclient_mock, URL)
    aioclient_mock.get(f"{URL}/api/export", params={"home": HOME}, json=export())
    result = await config_entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {CONF_CODE: ""})
    result = await _until_done(hass, result)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "reauth_successful"
    assert config_entry.data[CONF_KEY] == KEY
    await hass.async_block_till_done()


async def test_code_answered_with_created(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker, stream: FakeStream
) -> None:
    """DomusVox answers a code with 201 Created; that pairs."""
    aioclient_mock.post(f"{URL}/api/pair/hub", status=201, json={"key": KEY})
    aioclient_mock.get(f"{URL}/api/export", json=export())
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {CONF_URL: URL, CONF_CODE: "ABCD-EFGH"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
