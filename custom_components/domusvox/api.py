"""Talks to a DomusVox server: pair once, then read, subscribe and send actions."""

from __future__ import annotations

import codecs
from collections.abc import AsyncIterator
from dataclasses import dataclass
import json
from typing import Any
from urllib.parse import quote

import aiohttp

from .const import REQUEST_TIMEOUT, STALE_SECONDS
from .model import Entries, SseParser, entries_by_key, normalize_code


class DomusVoxError(Exception):
    """Something went wrong talking to DomusVox."""


class CannotConnect(DomusVoxError):
    """DomusVox could not be reached or answered something unexpected."""


class InvalidCode(DomusVoxError):
    """The pairing code is wrong, used or expired."""


class AuthFailed(DomusVoxError):
    """DomusVox no longer knows this hub (401/403 on reading)."""


class ActionRefused(DomusVoxError):
    """DomusVox refused an action; ``status`` says why (403, 404, 409, 400)."""

    def __init__(self, status: int) -> None:
        """Keep the HTTP status."""
        super().__init__(f"HTTP {status}")
        self.status = status


PAIR_REFUSED = {400, 403, 404, 409, 410}


async def pair(session: aiohttp.ClientSession, url: str, code: str, home: str | None = None) -> str:
    """Send the code from the Workbench once; returns the hub's key."""
    body: dict[str, str] = {"code": normalize_code(code)}
    if home:
        body["home"] = home
    try:
        async with session.post(
            f"{url}/api/pair/hub",
            json=body,
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as res:
            if res.status in PAIR_REFUSED:
                raise InvalidCode
            # DomusVox answers 201 Created; 200 is taken as well.
            if res.status not in (200, 201):
                raise CannotConnect(f"HTTP {res.status}")
            data = await res.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnect(str(err)) from err
    key = data.get("key") if isinstance(data, dict) else None
    if not isinstance(key, str) or not key:
        raise CannotConnect("No key in the answer")
    return key


class NoRequest(DomusVoxError):
    """DomusVox cannot let a hub in without a code yet (before #749)."""


class Busy(DomusVoxError):
    """Too many hubs wait in DomusVox's Workbench already."""


@dataclass(frozen=True)
class PairingRequest:
    """A request to be let in, waiting in DomusVox's Workbench."""

    id: str
    token: str


@dataclass(frozen=True)
class PairingAnswer:
    """What became of a request: pending, approved (with key and home), denied or expired."""

    state: str
    key: str | None = None
    home: str | None = None


async def request_pairing(session: aiohttp.ClientSession, url: str, name: str) -> PairingRequest:
    """Ask DomusVox to let this hub in, without a code; someone answers in the Workbench."""
    try:
        async with session.post(
            f"{url}/api/pair/hub/request",
            json={"name": name},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as res:
            if res.status in (404, 405):
                raise NoRequest
            if res.status == 429:
                raise Busy
            if res.status not in (200, 201, 202):
                raise CannotConnect(f"HTTP {res.status}")
            data = await res.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnect(str(err)) from err
    if not isinstance(data, dict):
        raise CannotConnect("No request in the answer")
    request_id, token = data.get("id"), data.get("token")
    if not isinstance(request_id, str) or not isinstance(token, str):
        raise CannotConnect("No request in the answer")
    return PairingRequest(request_id, token)


async def pairing_state(
    session: aiohttp.ClientSession, url: str, request: PairingRequest
) -> PairingAnswer:
    """Ask once what became of a request; the key comes once."""
    try:
        async with session.post(
            f"{url}/api/pair/hub/request/{quote(request.id, safe='')}",
            json={"token": request.token},
            timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
        ) as res:
            if res.status == 202:
                return PairingAnswer("pending")
            if res.status == 403:
                return PairingAnswer("denied")
            if res.status in (404, 410):
                return PairingAnswer("expired")
            if res.status not in (200, 201):
                raise CannotConnect(f"HTTP {res.status}")
            data = await res.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise CannotConnect(str(err)) from err
    key = data.get("key") if isinstance(data, dict) else None
    if not isinstance(key, str) or not key:
        raise CannotConnect("No key in the answer")
    tablet = data.get("tablet")
    home = tablet.get("home") if isinstance(tablet, dict) else None
    return PairingAnswer("approved", key, home if isinstance(home, str) else None)


class DomusVoxApi:
    """One paired hub on one DomusVox server."""

    def __init__(
        self, session: aiohttp.ClientSession, url: str, key: str, home: str | None
    ) -> None:
        """Remember where DomusVox is and the hub's key."""
        self._session = session
        self.url = url
        self._key = key
        self.home = home or None

    @property
    def _params(self) -> dict[str, str]:
        return {"home": self.home} if self.home else {}

    @property
    def _auth(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._key}"}

    @staticmethod
    def _check(status: int) -> None:
        if status in (401, 403):
            raise AuthFailed
        if status != 200:
            raise CannotConnect(f"HTTP {status}")

    async def export(self) -> tuple[str, Entries]:
        """Everything DomusVox shares right now: (home, entries by key)."""
        try:
            async with self._session.get(
                f"{self.url}/api/export",
                params=self._params,
                headers=self._auth,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as res:
                self._check(res.status)
                data = await res.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CannotConnect(str(err)) from err
        if not isinstance(data, dict):
            raise CannotConnect("Not an export")
        return str(data.get("home") or self.home or ""), entries_by_key(data.get("entries"))

    async def events(self) -> AsyncIterator[tuple[str, Any]]:
        """Read the stream until it ends: yields (event, parsed data).

        Nothing for STALE_SECONDS (not even a keep-alive) ends it with CannotConnect.
        """
        timeout = aiohttp.ClientTimeout(
            total=None, connect=REQUEST_TIMEOUT, sock_read=STALE_SECONDS
        )
        try:
            async with self._session.get(
                f"{self.url}/api/export/events",
                params=self._params,
                headers={**self._auth, "Accept": "text/event-stream"},
                timeout=timeout,
            ) as res:
                self._check(res.status)
                parser = SseParser()
                decoder = codecs.getincrementaldecoder("utf-8")("replace")
                rest = ""
                # Chunks, not readline: an "entries" event of a big house is one long line.
                async for chunk in res.content.iter_any():
                    rest += decoder.decode(chunk)
                    *lines, rest = rest.split("\n")
                    for line in lines:
                        done = parser.feed(line.removesuffix("\r"))
                        if done is None:
                            continue
                        event, text = done
                        try:
                            data = json.loads(text)
                        except ValueError:
                            continue
                        yield event, data
        except (aiohttp.ClientError, TimeoutError) as err:
            raise CannotConnect(str(err) or type(err).__name__) from err

    async def action(self, body: dict[str, Any]) -> Any:
        """Send one of the three actions; raises ActionRefused with the status."""
        try:
            async with self._session.post(
                f"{self.url}/api/export/actions",
                params=self._params,
                headers=self._auth,
                json=body,
                timeout=aiohttp.ClientTimeout(total=REQUEST_TIMEOUT),
            ) as res:
                if res.status in (400, 403, 404, 409):
                    raise ActionRefused(res.status)
                if res.status == 401:
                    raise AuthFailed
                if res.status not in (200, 202):
                    raise CannotConnect(f"HTTP {res.status}")
                return await res.json(content_type=None)
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise CannotConnect(str(err)) from err
