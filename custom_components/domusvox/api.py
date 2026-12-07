"""Talks to a DomusVox server: pair once, then read and subscribe."""

from __future__ import annotations

import json
from collections.abc import Awaitable, Callable
from typing import Any

import aiohttp

from .model import SseParser, normalize_code

TIMEOUT = aiohttp.ClientTimeout(total=15)
#: The stream sends a keep-alive every 25 s; no line for this long means it is gone.
STREAM_TIMEOUT = aiohttp.ClientTimeout(total=None, sock_connect=15, sock_read=90)


class DomusVoxError(Exception):
    """Something went wrong talking to DomusVox."""


class CannotConnect(DomusVoxError):
    """The server did not answer."""


class InvalidCode(DomusVoxError):
    """The pairing code is wrong or used up."""


class AuthFailed(DomusVoxError):
    """The key no longer works, e.g. the hub was removed in the Workbench."""


class NoSuchHome(DomusVoxError):
    """The home is not on this server, or the server has several and none was named."""


class DomusVoxApi:
    def __init__(
        self,
        session: aiohttp.ClientSession,
        url: str,
        key: str | None = None,
        home: str | None = None,
    ) -> None:
        self._session = session
        self.url = url
        self.key = key
        self.home = home

    def _headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.key}"} if self.key else {}

    def _params(self) -> dict[str, str]:
        return {"home": self.home} if self.home else {}

    async def pair(self, code: str) -> str:
        """Sends the code from the Workbench once; returns the hub's key and keeps it."""
        body: dict[str, Any] = {"code": normalize_code(code)}
        if self.home:
            body["home"] = self.home
        try:
            async with self._session.post(f"{self.url}/api/pair/hub", json=body, timeout=TIMEOUT) as res:
                if res.status in (400, 403, 404, 409, 410):
                    raise InvalidCode
                if res.status not in (200, 201):
                    raise CannotConnect(f"HTTP {res.status}")
                data = await res.json()
        except (TimeoutError, aiohttp.ClientError, json.JSONDecodeError) as err:
            raise CannotConnect(str(err)) from err
        key = data.get("key")
        if not isinstance(key, str) or not key:
            raise CannotConnect("No key in the answer")
        self.key = key
        return key

    def _check(self, status: int) -> None:
        if status in (401, 403):
            raise AuthFailed
        if status in (400, 404):
            raise NoSuchHome
        if status != 200:
            raise CannotConnect(f"HTTP {status}")

    async def export(self) -> tuple[str, list[dict[str, Any]]]:
        """Everything DomusVox shares right now: (home id, entries)."""
        try:
            async with self._session.get(
                f"{self.url}/api/export", headers=self._headers(), params=self._params(), timeout=TIMEOUT
            ) as res:
                self._check(res.status)
                data = await res.json()
        except (TimeoutError, aiohttp.ClientError, json.JSONDecodeError) as err:
            raise CannotConnect(str(err)) from err
        return str(data.get("home", self.home or "")), list(data.get("entries") or [])

    async def stream(self, on_event: Callable[[str, dict[str, Any]], Awaitable[None] | None]) -> None:
        """Keeps ``/api/export/events`` open and hands on each event until the stream ends."""
        headers = {**self._headers(), "Accept": "text/event-stream"}
        parser = SseParser()
        try:
            async with self._session.get(
                f"{self.url}/api/export/events", headers=headers, params=self._params(), timeout=STREAM_TIMEOUT
            ) as res:
                self._check(res.status)
                async for raw in res.content:
                    done = parser.feed(raw.decode("utf-8").rstrip("\r\n"))
                    if done is None:
                        continue
                    event, data = done
                    try:
                        parsed = json.loads(data)
                    except json.JSONDecodeError:
                        continue
                    if isinstance(parsed, dict):
                        result = on_event(event, parsed)
                        if result is not None:
                            await result
        except (TimeoutError, aiohttp.ClientError) as err:
            raise CannotConnect(str(err)) from err
