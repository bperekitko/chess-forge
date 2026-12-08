import asyncio
import json
import math
import re
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from time import time

import httpx
from pydantic import JsonValue, TypeAdapter

from backend.modules.games.lichess.models import SOURCE_ID, USERNAME, Filters
from backend.modules.games.online_runtime import ProviderError

BASE = "https://lichess.org"
NDJSON = "application/x-ndjson"
MAX_PROFILE_BYTES = 128 * 1024
MAX_LINE_BYTES = 2 * 1024**2
MAX_STREAM_BYTES = 128 * 1024**2
MIN_EXPORT_MS = 1356998400070
MAX_TIMESTAMP = 253402300799999
OBJECT = TypeAdapter(dict[str, JsonValue])
EXPORT = {
    "pgnInJson": "true",
    "moves": "true",
    "tags": "true",
    "clocks": "true",
    "opening": "true",
    "lastFen": "true",
    "evals": "false",
}


@dataclass(frozen=True)
class Player:
    username: str
    id: str
    created_at_ms: int


@dataclass(frozen=True)
class Line:
    ordinal: int
    data: dict[str, JsonValue] | None = None
    error: str | None = None


def timestamp(value: JsonValue) -> int | None:
    return value if type(value) is int and 0 <= value <= MAX_TIMESTAMP else None


def game_urls(identity: str) -> tuple[str, ...]:
    return tuple(
        f"{BASE}{prefix}/{identity}{suffix}"
        for prefix in ("", "/game")
        for suffix in ("", "/white", "/black")
    )


def username(value: str) -> str:
    if re.fullmatch(USERNAME, value) is None:
        raise ValueError("Invalid Lichess username.")
    return value.lower()


def _reject_constant(value: str) -> None:
    raise ValueError(f"Nonfinite JSON value: {value}.")


def _finite_float(value: str) -> float:
    parsed = float(value)
    if not math.isfinite(parsed):
        _reject_constant(value)
    return parsed


def _decode(data: bytes | bytearray) -> dict[str, JsonValue]:
    return OBJECT.validate_python(
        json.loads(data.decode("utf-8"), parse_constant=_reject_constant, parse_float=_finite_float)
    )


def _retry_deadline(value: str | None, now: int) -> int:
    if value:
        if re.fullmatch(r"[0-9]{1,10}", value):
            return now + int(value)
        try:
            return int(parsedate_to_datetime(value).timestamp())
        except (ValueError, TypeError, OverflowError):
            pass
    return now


class LichessClient:
    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(20, connect=5),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
            headers={
                "User-Agent": "ChessForge/0.2 (https://github.com/bperekitko/chess-forge)",
                "Accept-Encoding": "identity",
            },
        )
        self.lock = asyncio.Lock()
        self.blocked_until = 0

    async def close(self) -> None:
        await self.http.aclose()

    @asynccontextmanager
    async def _request(
        self, path: str, accept: str, params: dict[str, str], *, deadline: int
    ) -> AsyncIterator[httpx.Response]:
        async with self.lock:
            now = int(time())
            if now < self.blocked_until:
                raise ProviderError(
                    "Lichess asked the client to retry later.",
                    kind="rate_limit",
                    retry_after=self.blocked_until,
                )
            try:
                async with (
                    asyncio.timeout(deadline),
                    self.http.stream(
                        "GET", BASE + path, params=params, headers={"Accept": accept}
                    ) as response,
                ):
                    if response.status_code == 429:
                        self.blocked_until = max(
                            now + 60, _retry_deadline(response.headers.get("retry-after"), now)
                        )
                        raise ProviderError(
                            "Lichess returned HTTP 429.",
                            kind="rate_limit",
                            retry_after=self.blocked_until,
                        )
                    if response.status_code in {404, 410}:
                        raise ProviderError("Lichess resource is unavailable.", kind="unavailable")
                    if response.status_code >= 500:
                        retry = _retry_deadline(response.headers.get("retry-after"), now)
                        raise ProviderError(
                            f"Lichess returned HTTP {response.status_code}.",
                            kind="network",
                            retry_after=retry,
                        )
                    if response.status_code != 200:
                        raise ProviderError(
                            f"Unexpected Lichess HTTP status {response.status_code}."
                        )
                    if (
                        response.headers.get("content-type", "").split(";")[0].strip().lower()
                        != accept
                    ):
                        raise ProviderError("Unexpected Lichess response content type.")
                    if response.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderError("Unexpected Lichess response encoding.")
                    yield response
            except (TimeoutError, httpx.TimeoutException):
                raise ProviderError("Lichess request timed out.", kind="network") from None
            except httpx.RequestError:
                raise ProviderError(
                    "Lichess connection or stream was interrupted.", kind="network"
                ) from None

    async def _object(self, path: str, params: dict[str, str], limit: int) -> dict[str, JsonValue]:
        async with self._request(path, "application/json", params, deadline=25) as response:
            data = bytearray()
            async for chunk in response.aiter_bytes():
                if len(data) + len(chunk) > limit:
                    raise ProviderError("Lichess response exceeds the supported size.")
                data.extend(chunk)
        try:
            return _decode(data)
        except (ValueError, RecursionError):
            raise ProviderError("Lichess returned malformed JSON.") from None

    async def player(self, name: str) -> Player:
        name = username(name)
        data = await self._object(f"/api/user/{name}", {"profile": "false"}, MAX_PROFILE_BYTES)
        if data.get("disabled") is True:
            raise ProviderError("The Lichess account is closed.", kind="unavailable")
        display, identity = data.get("username"), data.get("id")
        created = timestamp(data.get("createdAt"))
        if (
            not isinstance(display, str)
            or display.lower() != name
            or not isinstance(identity, str)
            or re.fullmatch(USERNAME, identity) is None
            or created is None
        ):
            raise ProviderError("Invalid Lichess account identity.")
        return Player(name, identity.lower(), created)

    async def game(self, identity: str) -> dict[str, JsonValue]:
        if re.fullmatch(SOURCE_ID, identity) is None:
            raise ValueError("Invalid Lichess game ID.")
        return await self._object(f"/game/export/{identity}", EXPORT, MAX_LINE_BYTES)

    @asynccontextmanager
    async def games(
        self, name: str, filters: Filters, *, lower: int | None, upper: int, ascending: bool
    ) -> AsyncIterator[AsyncIterator[Line]]:
        params = {
            **EXPORT,
            "ongoing": "false",
            "finished": "true",
            "sort": "dateAsc" if ascending else "dateDesc",
            # The public API's bounds are exclusive. Include the local endpoints.
            "until": str(upper + 1),
        }
        if lower is not None and lower > MIN_EXPORT_MS:
            params["since"] = str(lower - 1)
        if filters.rating != "any":
            params["rated"] = "true" if filters.rating == "rated" else "false"
        async with self._request(
            f"/api/games/user/{username(name)}", NDJSON, params, deadline=600
        ) as response:
            yield self._lines(response)

    async def _lines(self, response: httpx.Response) -> AsyncIterator[Line]:
        pending = bytearray()
        oversized = False
        ordinal = total = 0
        async for chunk in response.aiter_bytes():
            total += len(chunk)
            if total > MAX_STREAM_BYTES:
                raise ProviderError("Lichess stream exceeded its transfer limit.", kind="network")
            for index, part in enumerate(chunk.split(b"\n")):
                if index:
                    if oversized:
                        ordinal += 1
                        yield Line(ordinal, error="NDJSON record exceeds the supported size.")
                    elif pending.strip():
                        ordinal += 1
                        try:
                            value = _decode(pending)
                        except (ValueError, RecursionError):
                            yield Line(ordinal, error="Malformed NDJSON record.")
                        else:
                            yield Line(ordinal, data=value)
                    pending.clear()
                    oversized = False
                if len(pending) + len(part) > MAX_LINE_BYTES:
                    pending.clear()
                    oversized = True
                elif not oversized:
                    pending.extend(part)
        if oversized or pending.strip():
            raise ProviderError("Lichess stream ended in a partial record.", kind="network")
