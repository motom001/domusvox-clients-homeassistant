"""Tests of the plain model: names, URLs, codes, the SSE parser."""

from __future__ import annotations

from custom_components.domusvox.model import (
    SseParser,
    apply_changed,
    entries_by_key,
    language_of,
    name_in,
    normalize_code,
    normalize_url,
)


def test_normalize_url() -> None:
    """A bare host gets http://, trailing slashes go."""
    assert normalize_url(" domusvox.local:4173/ ") == "http://domusvox.local:4173"
    assert normalize_url("https://dvx.test//") == "https://dvx.test"


def test_normalize_code() -> None:
    """Upper case, without spaces and dashes."""
    assert normalize_code("abcd-efgh") == "ABCDEFGH"
    assert normalize_code(" ab cd ") == "ABCD"


def test_names() -> None:
    """The wanted language, else English, else any."""
    name = {"en": "Kitchen", "de": "Küche"}
    assert name_in(name, "de") == "Küche"
    assert name_in(name, "fr") == "Kitchen"
    assert name_in({"de": "Flur"}, "en") == "Flur"
    assert name_in("Hall", "de") == "Hall"
    assert name_in(None, "en") == ""
    assert language_of("de-CH") == "de"
    assert language_of("en-GB") == "en"
    assert language_of(None) == "en"


def test_apply_changed() -> None:
    """Changed entries replace, removed keys go."""
    before = entries_by_key([{"key": "a", "value": 1}, {"key": "b", "value": 2}, "junk"])
    after = apply_changed(before, {"entries": [{"key": "a", "value": 3}], "removed": ["b"]})
    assert after == {"a": {"key": "a", "value": 3}}
    assert before["a"]["value"] == 1


def test_sse_parser() -> None:
    """Events end with a blank line; comments and unknown fields are skipped."""
    parser = SseParser()
    lines = [": keep-alive", "", "event: entries", 'data: {"a":', "data: 1}", "id: 7", ""]
    done = [parser.feed(line) for line in lines]
    assert done[:-1] == [None] * 6
    assert done[-1] == ("entries", '{"a":\n1}')
    assert parser.feed("data:x") is None
    assert parser.feed("") == ("message", "x")
