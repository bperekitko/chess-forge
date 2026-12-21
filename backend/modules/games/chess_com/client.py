import asyncio
import json
import re
from dataclasses import dataclass
from datetime import UTC
from email.utils import parsedate_to_datetime
from time import time
from urllib.parse import urlsplit

import httpx
from pydantic import JsonValue, TypeAdapter

from backend.modules.games.online_runtime import ProviderError as ProviderError

BASE = "https://api.chess.com/pub/player/"
USERNAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}")
MONTH = re.compile(r"(?:19|20)[0-9]{2}/(?:0[1-9]|1[0-2])")
GAME_PATH = re.compile(r"/game/(live|daily)/([1-9][0-9]{0,19})")
GAME_UUID_PATH = re.compile(
    r"/game/(live|daily)/([0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12})",
)
MAX_ARCHIVE_BYTES = 16 * 1024**2
MAX_SMALL_BYTES = 256 * 1024
JSON_OBJECT = TypeAdapter(dict[str, JsonValue])


def _nonfinite(value: str) -> None:
    raise ValueError(f"Nonfinite JSON value: {value}.")


def username(value: str) -> str:
    if not USERNAME.fullmatch(value):
        raise ValueError("Invalid Chess.com username.")
    return value.lower()


def _official_game_path(value: str) -> str:
    try:
        url = urlsplit(value)
    except ValueError:
        raise ValueError("Invalid Chess.com game URL.") from None
    if (
        url.scheme != "https"
        or url.netloc not in {"www.chess.com", "chess.com"}
        or url.query
        or url.fragment
        or value != f"https://{url.netloc}{url.path}"
    ):
        raise ValueError("Invalid Chess.com game URL.")
    return url.path


def game_identifier(value: str) -> str:
    match = GAME_PATH.fullmatch(_official_game_path(value))
    if not match:
        raise ValueError("Invalid Chess.com game URL.")
    return f"{match[1]}:{match[2]}"


def pgn_link_matches(link: str, identity: str, game_uuid: JsonValue) -> bool:
    path = _official_game_path(link)
    if numeric := GAME_PATH.fullmatch(path):
        return f"{numeric[1]}:{numeric[2]}" == identity
    alternate = GAME_UUID_PATH.fullmatch(path)
    return (
        alternate is not None
        and alternate[1] == identity.partition(":")[0]
        and isinstance(game_uuid, str)
        and alternate[2].lower() == game_uuid.lower()
    )


def game_urls(external_id: str) -> tuple[str, str]:
    kind, number = external_id.split(":")
    path = f"/game/{kind}/{number}"
    return f"https://www.chess.com{path}", f"https://chess.com{path}"


@dataclass(frozen=True)
class Cache:
    etag: str | None = None
    modified: str | None = None
    fresh_until: int = 0


@dataclass(frozen=True)
class Response:
    body: dict[str, JsonValue] | None
    cache: Cache
    forget_cache: bool = False


@dataclass(frozen=True)
class Player:
    username: str
    id: int


def _seconds(value: str | None) -> int | None:
    if value is not None and re.fullmatch(r"[0-9]{1,10}", value):
        return int(value)
    return None


def _http_timestamp(value: str | None) -> int | None:
    if not value:
        return None
    try:
        stamp = parsedate_to_datetime(value)
        return int(
            stamp.replace(tzinfo=UTC).timestamp() if stamp.tzinfo is None else stamp.timestamp()
        )
    except (ValueError, TypeError, OverflowError):
        return None


def _cache(headers: httpx.Headers, now: int, previous: Cache, *, unchanged: bool) -> Response:
    directives = {
        directive.partition("=")[0].strip().lower(): directive.partition("=")[2].strip().strip('"')
        for directive in headers.get("cache-control", "").split(",")
    }
    if "no-store" in directives:
        return Response(None, Cache(), True)
    lifetime = _seconds(directives.get("max-age"))
    if lifetime is None:
        expiry = _http_timestamp(headers.get("expires"))
        reference = _http_timestamp(headers.get("date"))
        lifetime = expiry - (reference if reference is not None else now) if expiry else 0
    age = _seconds(headers.get("age")) or 0
    if "no-cache" in directives:
        lifetime = 0
    return Response(
        None,
        Cache(
            headers.get("etag", previous.etag if unchanged else None),
            headers.get("last-modified", previous.modified if unchanged else None),
            now + max(0, lifetime - age),
        ),
    )


class ChessComClient:
    def __init__(self, *, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = httpx.AsyncClient(
            timeout=httpx.Timeout(6, connect=4),
            follow_redirects=False,
            trust_env=False,
            transport=transport,
            headers={
                "User-Agent": "ChessForge/0.2 (https://github.com/bperekitko/chess-forge)",
                "Accept": "application/json",
                "Accept-Encoding": "identity",
            },
        )
        self.lock = asyncio.Lock()
        self.blocked_until = 0

    async def close(self) -> None:
        await self.http.aclose()

    async def _get(self, path: str, limit: int, cache: Cache = Cache()) -> Response:
        async with self.lock:
            now = int(time())
            if now < self.blocked_until:
                raise ProviderError(
                    "Chess.com asked the client to retry later.",
                    kind="rate_limit",
                    retry_after=self.blocked_until,
                )
            if cache.fresh_until > now:
                return Response(None, cache)
            conditional = {}
            if cache.etag:
                conditional["If-None-Match"] = cache.etag
            if cache.modified:
                conditional["If-Modified-Since"] = cache.modified
            try:
                async with (
                    asyncio.timeout(18),
                    self.http.stream("GET", BASE + path, headers=conditional) as reply,
                ):
                    status = reply.status_code
                    if status == 304 and conditional:
                        return _cache(reply.headers, now, cache, unchanged=True)
                    if status in {404, 410}:
                        raise ProviderError(
                            "Chess.com resource is unavailable.", kind="unavailable"
                        )
                    if status == 429 or status >= 500:
                        retry = reply.headers.get("retry-after")
                        duration = _seconds(retry)
                        retry_at = (
                            now + duration if duration is not None else _http_timestamp(retry)
                        )
                        if status == 429 or retry_at is not None:
                            self.blocked_until = max(now, retry_at or (now + 60))
                            retry_at = self.blocked_until
                        raise ProviderError(
                            f"Chess.com returned HTTP {status}.",
                            kind="rate_limit" if status == 429 else "network",
                            retry_after=retry_at,
                        )
                    if status != 200:
                        raise ProviderError(f"Unexpected Chess.com HTTP status {status}.")
                    if reply.headers.get("content-encoding", "identity").lower() != "identity":
                        raise ProviderError("Unexpected Chess.com response encoding.")
                    payload = bytearray()
                    async for chunk in reply.aiter_bytes(chunk_size=65536):
                        payload.extend(chunk)
                        if len(payload) > limit:
                            raise ProviderError("Chess.com response exceeds the supported size.")
                    body = JSON_OBJECT.validate_python(
                        json.loads(payload, parse_constant=_nonfinite)
                    )
                    control = _cache(reply.headers, now, cache, unchanged=False)
                    return Response(body, control.cache, control.forget_cache)
            except (TimeoutError, httpx.TimeoutException):
                raise ProviderError("Chess.com request timed out.", kind="network") from None
            except httpx.RequestError:
                raise ProviderError("Unable to reach Chess.com.", kind="network") from None
            except (ValueError, RecursionError) as error:
                if isinstance(error, ProviderError):
                    raise
                raise ProviderError("Chess.com returned malformed JSON.") from None

    async def player(self, name: str) -> Player:
        name = username(name)
        body = (await self._get(name, MAX_SMALL_BYTES)).body
        assert body is not None
        user, identity, status = (body.get(key) for key in ("username", "player_id", "status"))
        if (
            not isinstance(user, str)
            or user.lower() != name
            or type(identity) is not int
            or not 1 <= identity < 2**63
        ):
            raise ProviderError("Chess.com player data does not match the confirmed account.")
        if isinstance(status, str) and status.lower().startswith("closed"):
            raise ProviderError("The Chess.com account is closed.", kind="unavailable")
        return Player(name, identity)

    async def rapid_rating(self, name: str) -> int | None:
        body = (await self._get(f"{username(name)}/stats", MAX_SMALL_BYTES)).body
        assert body is not None
        rapid = body.get("chess_rapid")
        last = rapid.get("last") if isinstance(rapid, dict) else None
        rating = last.get("rating") if isinstance(last, dict) else None
        return rating if type(rating) is int and 1 <= rating <= 9999 else None

    async def archive_index(self, name: str, cache: Cache) -> tuple[list[str] | None, Response]:
        name = username(name)
        response = await self._get(f"{name}/games/archives", MAX_SMALL_BYTES, cache)
        if response.body is None:
            return None, response
        values = response.body.get("archives")
        prefix = f"{BASE}{name}/games/"
        if (
            not isinstance(values, list)
            or len(values) > 1200
            or any(
                not isinstance(value, str)
                or not value.startswith(prefix)
                or not MONTH.fullmatch(value[len(prefix) :])
                for value in values
            )
        ):
            raise ProviderError("Invalid Chess.com archive index.")
        return sorted(
            {value[len(prefix) :] for value in values if isinstance(value, str)}
        ), response

    async def archive(
        self, name: str, month: str, cache: Cache
    ) -> tuple[list[JsonValue] | None, Response]:
        if not MONTH.fullmatch(month):
            raise ValueError("Invalid Chess.com archive month.")
        response = await self._get(f"{username(name)}/games/{month}", MAX_ARCHIVE_BYTES, cache)
        if response.body is None:
            return None, response
        games = response.body.get("games")
        if not isinstance(games, list) or len(games) > 50_000:
            raise ProviderError("Invalid Chess.com monthly archive.")
        return games, response
