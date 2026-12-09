"""Fixtures of the DomusVox tests."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Generator
from typing import Any
from unittest.mock import patch

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMocker

from custom_components.domusvox.const import CONF_HOME, CONF_KEY, DOMAIN
from homeassistant.const import CONF_URL
from homeassistant.core import HomeAssistant

from .fixtures import HOME, KEY, URL, export


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations: None) -> None:
    """Load custom_components/ in every test."""


class FakeStream:
    """Stands in for GET /api/export/events: the test puts events in."""

    def __init__(self) -> None:
        """An empty stream."""
        self.queue: asyncio.Queue[Any] = asyncio.Queue()
        self.opened = 0

    def send(self, event: str, data: dict[str, Any]) -> None:
        """Send one event."""
        self.queue.put_nowait((event, data))

    def fail(self, err: Exception) -> None:
        """Break the stream with this error."""
        self.queue.put_nowait(err)

    async def events(self, _api: Any = None) -> AsyncIterator[tuple[str, Any]]:
        """Yield what the test sends."""
        self.opened += 1
        while True:
            item = await self.queue.get()
            if isinstance(item, Exception):
                raise item
            yield item


@pytest.fixture
def stream() -> Generator[FakeStream]:
    """The stream, without waiting between retries."""
    fake = FakeStream()
    with (
        # A bound method on the class is not bound again: events() gets no api.
        patch("custom_components.domusvox.api.DomusVoxApi.events", fake.events),
        patch("custom_components.domusvox.coordinator.RETRY_FIRST_SECONDS", 0),
    ):
        yield fake


@pytest.fixture
def config_entry() -> MockConfigEntry:
    """A paired DomusVox."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=f"DomusVox {HOME}",
        unique_id=f"{URL}|{HOME}",
        data={CONF_URL: URL, CONF_KEY: KEY, CONF_HOME: HOME},
    )


@pytest.fixture
async def setup_integration(
    hass: HomeAssistant,
    config_entry: MockConfigEntry,
    aioclient_mock: AiohttpClientMocker,
    stream: FakeStream,
) -> MockConfigEntry:
    """Set up DomusVox with the fixture export and an open stream."""
    aioclient_mock.get(f"{URL}/api/export", params={"home": HOME}, json=export())
    config_entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(config_entry.entry_id)
    await hass.async_block_till_done()
    return config_entry
