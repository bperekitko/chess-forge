import asyncio
import hashlib
import json
import re
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal

import httpx
from anyio import open_file
from pydantic import BaseModel

from backend.modules.engines.platform import VARIANTS, Host

REPO = "official-stockfish/Stockfish"
API = f"https://api.github.com/repos/{REPO}/releases"
GITHUB = f"https://github.com/{REPO}"
TAG = r"sf_[1-9][0-9]{0,2}(?:\.[0-9]{1,3}){0,2}"
SHA256 = r"[0-9a-f]{64}"
MAX_METADATA = 1024**2
MAX_ASSET = 128 * 1024**2
REDIRECT_HOSTS = {"release-assets.githubusercontent.com", "objects.githubusercontent.com"}


class EngineError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


class Asset(BaseModel):
    name: str
    url: str
    size: int
    variant: str
    sha256: str | None
    archive_verification: Literal["publisher_sha256", "unavailable"]


class Release(BaseModel):
    tag: str
    version: str
    url: str
    source_url: str
    asset: Asset | None


def version_key(version: str) -> tuple[int, ...]:
    parts = tuple(map(int, version.split(".")))
    return parts + (0,) * (3 - len(parts))


def _asset_name(variant: str) -> tuple[str, ...]:
    return (
        f"stockfish-linux-{variant}.tar.gz",
        f"stockfish-ubuntu-{variant}.tar",
        f"stockfish-ubuntu-{variant}.tar.gz",
    )


def select_release(data: Any, host: Host, requested: str | None) -> Release:
    if not isinstance(data, dict):
        raise EngineError("release", "Invalid Stockfish release metadata.")
    tag = data.get("tag_name")
    if (
        data.get("prerelease") is not False
        or data.get("draft") is not False
        or not isinstance(tag, str)
        or re.fullmatch(TAG, tag) is None
        or (requested is not None and tag != requested)
    ):
        raise EngineError(
            "release", "The requested release is not an official stable Stockfish release."
        )
    assets = data.get("assets")
    if not isinstance(assets, list):
        raise EngineError("release", "Stockfish release has no valid asset list.")
    candidates: list[Asset] = []
    for variant in VARIANTS:
        if not host.supports(variant):
            continue
        for item in assets:
            if not isinstance(item, dict) or item.get("name") not in _asset_name(variant):
                continue
            name, size = item["name"], item.get("size")
            url = f"{GITHUB}/releases/download/{tag}/{name}"
            digest = item.get("digest")
            if (
                item.get("browser_download_url") != url
                or type(size) is not int
                or not 0 < size <= MAX_ASSET
                or (
                    digest is not None
                    and (
                        not isinstance(digest, str)
                        or re.fullmatch(f"sha256:{SHA256}", digest) is None
                    )
                )
            ):
                raise EngineError(
                    "release", "Invalid size, URL or digest for the official Stockfish asset."
                )
            candidates.append(
                Asset(
                    name=name,
                    url=url,
                    variant=variant,
                    size=size,
                    sha256=digest.removeprefix("sha256:") if digest else None,
                    archive_verification=("publisher_sha256" if digest else "unavailable"),
                )
            )
    return Release(
        tag=tag,
        version=tag.removeprefix("sf_"),
        url=f"{GITHUB}/releases/tag/{tag}",
        source_url=f"{GITHUB}/tree/{tag}",
        asset=candidates[0] if candidates else None,
    )


class Releases:
    def __init__(self, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.http = httpx.AsyncClient(
            transport=transport,
            trust_env=False,
            follow_redirects=False,
            timeout=httpx.Timeout(15, connect=8),
            headers={
                "User-Agent": "ChessForge/0.2 (Stockfish installer)",
                "Accept-Encoding": "identity",
            },
        )

    @asynccontextmanager
    async def stream(self, url: str, *, asset: bool) -> AsyncIterator[httpx.Response]:
        for _ in range(4):
            async with self.http.stream("GET", url) as response:
                if asset and response.is_redirect:
                    target = response.headers.get("location")
                    try:
                        redirect = httpx.URL(target or "")
                    except httpx.InvalidURL:
                        raise EngineError(
                            "network", "Invalid Stockfish download redirect."
                        ) from None
                    if (
                        redirect.scheme != "https"
                        or redirect.host not in REDIRECT_HOSTS
                        or redirect.port is not None
                        or redirect.userinfo
                        or redirect.fragment
                    ):
                        raise EngineError(
                            "network",
                            "Stockfish download redirected outside GitHub release storage.",
                        )
                    url = str(redirect)
                    continue
                if response.status_code != 200:
                    raise EngineError("network", f"GitHub returned HTTP {response.status_code}.")
                if response.headers.get("Content-Encoding", "identity").lower() != "identity":
                    raise EngineError("network", "Unexpected GitHub transfer encoding.")
                yield response
                return
        raise EngineError("network", "Too many Stockfish download redirects.")

    async def release(self, host: Host, tag: str | None = None) -> Release:
        if tag is not None and re.fullmatch(TAG, tag) is None:
            raise EngineError("release", "Invalid Stockfish release tag.")
        try:
            async with (
                asyncio.timeout(25),
                self.stream(
                    f"{API}/tags/{tag}" if tag else f"{API}/latest", asset=False
                ) as response,
            ):
                body = bytearray()
                async for chunk in response.aiter_raw(64 * 1024):
                    body.extend(chunk)
                    if len(body) > MAX_METADATA:
                        raise EngineError(
                            "release", "Stockfish release metadata exceeded its size limit."
                        )
            data = json.loads(body)
        except (httpx.HTTPError, TimeoutError):
            raise EngineError("network", "Could not read the official Stockfish release.") from None
        except (ValueError, RecursionError) as error:
            if isinstance(error, EngineError):
                raise
            raise EngineError("release", "Invalid Stockfish release metadata.") from None
        return select_release(data, host, tag)

    async def download(self, asset: Asset, target: Path, progress: Callable[[int], None]) -> None:
        digest = hashlib.sha256()
        size = 0
        try:
            async with (
                asyncio.timeout(120),
                self.stream(asset.url, asset=True) as response,
                await open_file(target, "xb") as file,
            ):
                async for chunk in response.aiter_raw(256 * 1024):
                    size += len(chunk)
                    if size > min(asset.size, MAX_ASSET):
                        raise EngineError(
                            "download", "Stockfish download exceeded the advertised size."
                        )
                    digest.update(chunk)
                    await file.write(chunk)
                    progress(size)
        except (httpx.HTTPError, TimeoutError):
            raise EngineError(
                "download", "Stockfish download was interrupted or timed out."
            ) from None
        if size != asset.size:
            raise EngineError("download", "Stockfish download was incomplete.")
        if asset.sha256 is not None and digest.hexdigest() != asset.sha256:
            raise EngineError("digest", "Stockfish archive does not match GitHub's SHA-256 digest.")
