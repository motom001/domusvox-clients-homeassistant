"""Small helpers of the DomusVox tests."""

from __future__ import annotations

from custom_components.domusvox.const import DOMAIN
from homeassistant.core import HomeAssistant, State
from homeassistant.helpers import entity_registry as er

from .fixtures import HOME


def unique_id(key: str, suffix: str | None = None) -> str:
    """The unique id the integration gives an entry."""
    base = f"domusvox-{HOME}-{key}"
    return f"{base}/{suffix}" if suffix else base


def entity_id(
    hass: HomeAssistant, platform: str, key: str, suffix: str | None = None
) -> str | None:
    """The entity id of an entry, or None."""
    return er.async_get(hass).async_get_entity_id(platform, DOMAIN, unique_id(key, suffix))


def state(hass: HomeAssistant, platform: str, key: str, suffix: str | None = None) -> State:
    """The state of an entry's entity."""
    eid = entity_id(hass, platform, key, suffix)
    assert eid, f"no {platform} for {key}"
    found = hass.states.get(eid)
    assert found, eid
    return found
