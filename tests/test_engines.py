import asyncio
import gzip
import hashlib
import io
import json
import os
import shutil
import sys
import tarfile
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import httpx
import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import Connection
from test_configuration import HEADERS, ORIGIN, payload

from backend.app import create_app
from backend.modules.engines.binary import extract, fingerprint, validate_uci
from backend.modules.engines.platform import Host
from backend.modules.engines.releases import (
    API,
    GITHUB,
    EngineError,
    Releases,
    select_release,
)
from backend.modules.engines.store import Installation

ROOT = "/api/engines"
UNIVERSAL = "stockfish-linux-x86-64-universal.tar.gz"
ELF = b"\x7fELF\x02\x01\x01" + bytes(9) + b"\x03\x00\x3e\x00"
HOST = Host(
    system="Linux",
    distribution="ubuntu",
    architecture="x86_64",
    supported=True,
    cpu_features=["sse2", "ssse3", "sse4_1", "popcnt", "avx", "avx2", "bmi1"],
)


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def archive(version: str, extra: tuple[tarfile.TarInfo, bytes] | None = None) -> bytes:
    output = io.BytesIO()
    with tarfile.open(fileobj=output, mode="w:") as package:
        for name, content, mode in [
            (UNIVERSAL.removesuffix(".tar.gz"), ELF + version.encode(), 0o755),
            ("Copying.txt", b"GPL-3.0-or-later", 0o644),
            ("AUTHORS", b"Stockfish developers", 0o644),
        ]:
            item = tarfile.TarInfo(f"stockfish/{name}")
            item.size, item.mode = len(content), mode
            package.addfile(item, io.BytesIO(content))
        if extra is not None:
            member, data = extra
            member.size = len(data)
            package.addfile(member, io.BytesIO(data))
    return gzip.compress(output.getvalue(), mtime=0)


def metadata(tag: str, raw: bytes, *names: str) -> dict[str, Any]:
    return {
        "tag_name": tag,
        "prerelease": False,
        "draft": False,
        "assets": [
            {
                "name": name,
                "size": len(raw),
                "digest": "sha256:" + hashlib.sha256(raw).hexdigest(),
                "browser_download_url": f"{GITHUB}/releases/download/{tag}/{name}",
            }
            for name in names or (UNIVERSAL,)
        ],
    }


class Body(httpx.AsyncByteStream):
    def __init__(self, value: bytes, failure: Exception | None = None) -> None:
        self.value = value
        self.failure = failure

    async def __aiter__(self) -> AsyncIterator[bytes]:
        if self.failure:
            yield self.value[:10]
            raise self.failure
        yield self.value


class GitHub:
    def __init__(self) -> None:
        self.version = "19"
        self.wait = False
        self.offline = False
        self.entered, self.release = asyncio.Event(), asyncio.Event()
        self.redirect: str | None = None
        self.download_error: Exception | None = None
        self.bad_digest = False
        self.missing_digest = False
        self.uris: list[str] = []

    async def request(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        self.uris.append(url)
        assert not request.headers.get("authorization")
        if self.offline:
            raise httpx.ConnectError("offline")
        if url.startswith(API):
            tag = f"sf_{self.version}" if url.endswith("/latest") else url.rsplit("/", 1)[-1]
            data = metadata(tag, archive(tag.removeprefix("sf_")))
            if self.missing_digest:
                del data["assets"][0]["digest"]
            if self.bad_digest:
                data["assets"][0]["digest"] = "sha256:" + "0" * 64
            return httpx.Response(200, stream=Body(json.dumps(data).encode()))
        if request.url.host == "release-assets.githubusercontent.com":
            return httpx.Response(200, stream=Body(archive(self.version)))
        assert url.startswith(f"{GITHUB}/releases/download/")
        if self.redirect:
            return httpx.Response(302, headers={"Location": self.redirect})
        if self.wait:
            self.entered.set()
            await self.release.wait()
        tag = request.url.path.split("/")[-2]
        return httpx.Response(
            200, stream=Body(archive(tag.removeprefix("sf_")), self.download_error)
        )


@pytest.fixture
async def app_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[tuple[FastAPI, AsyncClient, GitHub]]:
    github = GitHub()

    async def mock_uci(path: Path) -> dict[str, str]:
        return {"name": f"Stockfish {path.read_bytes()[len(ELF) :].decode()}"}

    monkeypatch.setattr(
        "backend.app.Releases", lambda: Releases(httpx.MockTransport(github.request))
    )
    monkeypatch.setattr("backend.modules.engines.service.detect_host", lambda: HOST)
    monkeypatch.setattr("backend.modules.engines.service.validate_uci", mock_uci)
    app = create_app(tmp_path / "engine.sqlite3")
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN, headers=HEADERS) as client,
    ):
        (await client.post("/api/configuration", json=payload())).raise_for_status()
        yield app, client, github


async def operation(
    app: FastAPI, client: AsyncClient, endpoint: str, data: dict[str, Any]
) -> dict[str, Any]:
    response = await client.post(f"{ROOT}/{endpoint}", json=data | {"confirmed": True})
    assert response.status_code == 202, response.text
    await asyncio.wait_for(app.state.engines.task, 5)
    result: dict[str, Any] = (
        (await client.get(f"{ROOT}/operations/{response.json()['id']}")).raise_for_status().json()
    )
    return result


@pytest.mark.parametrize(
    ("features", "variant"),
    [
        ([], "x86-64"),
        (["sse2", "ssse3", "sse4_1", "popcnt"], "x86-64-sse41-popcnt"),
        (HOST.cpu_features, "x86-64-avx2"),
        ([flag for flag in HOST.cpu_features if flag != "bmi1"], "x86-64-sse41-popcnt"),
    ],
)
def test_legacy_cpu_asset_matching(features: list[str], variant: str) -> None:
    raw = metadata(
        "sf_18",
        b"archive",
        "stockfish-ubuntu-x86-64-bmi2.tar",
        "stockfish-ubuntu-x86-64-avx2.tar",
        "stockfish-ubuntu-x86-64-sse41-popcnt.tar",
        "stockfish-ubuntu-x86-64.tar",
    )
    host = HOST.model_copy(update={"cpu_features": features})
    release = select_release(raw, host, "sf_18")
    assert release.asset and release.asset.variant == variant
    assert select_release(raw, host.model_copy(update={"supported": False}), "sf_18").asset is None


def test_stable_release_and_universal_dispatch() -> None:
    raw = metadata("sf_19", b"archive")
    release = select_release(raw, HOST.model_copy(update={"cpu_features": []}), None)
    assert release.asset and release.asset.variant == "x86-64-universal"
    for changes in ({"prerelease": True}, {"draft": True}, {"tag_name": "dev-nightly"}):
        with pytest.raises(EngineError, match="stable"):
            select_release(raw | changes, HOST, None)


@pytest.mark.anyio
async def test_archive_digest_unavailable_is_explicit(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
) -> None:
    _, client, github = app_client
    github.missing_digest = True
    release = (await client.get(ROOT + "/releases/latest")).raise_for_status().json()
    assert release["asset"]["sha256"] is None
    assert release["asset"]["archive_verification"] == "unavailable"


@pytest.mark.anyio
@pytest.mark.parametrize("damage", ["missing", "corrupt"])
async def test_corrupt_managed_release_can_be_reinstalled_atomically(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    damage: str,
) -> None:
    app, client, github = app_client
    engines = app.state.engines
    root = engines.root
    sf19 = root / "sf_19/x86-64-universal/stockfish"
    sf20 = root / "sf_20/x86-64-universal/stockfish"
    sf19.parent.mkdir(parents=True)
    sf19.write_bytes(ELF + b"19")
    old = Installation(
        id=UUID("19000000-0000-0000-0000-000000000001"),
        origin="managed",
        path="sf_19/x86-64-universal/stockfish",
        name="Stockfish 19",
        release_tag="sf_19",
        release_version="19",
        variant="x86-64-universal",
        source_url="https://github.com/official-stockfish/Stockfish/tree/sf_19",
        sha256=hashlib.sha256(sf19.read_bytes()).hexdigest(),
        validated_at=1,
        installed_at=1,
    )
    with engines.store.engine.begin() as connection:
        old_id = engines.store.activate(connection, old)

    sf20.parent.mkdir(parents=True)
    if damage == "missing":
        original: bytes | None = None
    else:
        sf20.write_bytes(b"corrupt executable")
        original = b"corrupt executable"

    def create_payload() -> Path:
        directory = tmp_path / f"validated-{uuid4().hex}"
        directory.mkdir()
        executable = directory / "stockfish"
        executable.write_bytes(ELF + b"20")
        executable.chmod(0o700)
        (directory / "Source.txt").write_text(
            "https://github.com/official-stockfish/Stockfish/tree/sf_20\n"
        )
        return directory

    payload_dir = create_payload()
    executable = payload_dir / "stockfish"
    repaired_item = Installation(
        id=UUID("20000000-0000-0000-0000-000000000001"),
        origin="managed",
        path="sf_20/x86-64-universal/stockfish",
        name="Stockfish 20",
        release_tag="sf_20",
        release_version="20",
        variant="x86-64-universal",
        source_url="https://github.com/official-stockfish/Stockfish/tree/sf_20",
        sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
        validated_at=2,
        installed_at=2,
    )

    def fail_commit(_connection: Connection, _item: Installation) -> str:
        raise OSError("simulated database failure")

    with monkeypatch.context() as patch:
        patch.setattr(engines.store, "activate", fail_commit)
        with pytest.raises(OSError, match="simulated database failure"):
            engines._commit(repaired_item, payload_dir)
    if original is None:
        assert not sf20.exists()
    else:
        assert sf20.read_bytes() == original
    assert not list(sf20.parent.parent.glob(".recovery-*"))
    with engines.store.engine.begin() as connection:
        assert engines.store.selected(connection).id == old_id

    engines._commit(repaired_item, create_payload())
    assert sf20.is_file() and sf19.is_file()
    assert not list(root.glob("sf_20/.recovery-*"))
    status = (await client.get(ROOT)).raise_for_status().json()["selected"]
    assert status["installation"]["release_tag"] == "sf_20"
    assert status["installation"]["archive_verification"] == "unavailable"
    assert status["installation"]["asset_sha256"] is None
    assert status["installation"]["sha256"] == repaired_item.sha256
    engines._commit(old, None)
    assert (await client.get(ROOT)).json()["selected"]["installation"]["release_tag"] == "sf_19"


@pytest.mark.anyio
async def test_startup_recovers_interrupted_managed_installation_before_database_commit(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
) -> None:
    app, client, github = app_client
    installed = await operation(app, client, "installations", {"tag": "sf_19"})
    assert installed["status"] == "completed"
    with app.state.engines.store.engine.connect() as connection:
        selected = app.state.engines.store.by_id(connection, UUID(installed["installation_id"]))
    assert selected is not None
    target = app.state.engines.root / selected.path
    original = target.read_bytes()
    recovery = target.parent.with_name(f".recovery-{uuid4().hex}")
    target.parent.rename(recovery)
    target.parent.mkdir()
    target.write_bytes(ELF + b"new files published before the interrupted transaction")
    target.chmod(0o700)

    engines = app.state.engines
    restarted = type(engines)(
        engines.store,
        engines.root.parent,
        engines.gate,
        Releases(httpx.MockTransport(github.request)),
    )

    assert target.read_bytes() == original
    assert not recovery.exists()
    status = (await client.get(ROOT)).raise_for_status().json()["selected"]
    assert status["status"] == "available"
    await restarted.close()


@pytest.mark.anyio
async def test_startup_preserves_unregistered_recovery_after_database_commit(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    app, client, github = app_client
    installed = await operation(app, client, "installations", {"tag": "sf_19"})
    assert installed["status"] == "completed"
    engines = app.state.engines
    with engines.store.engine.connect() as connection:
        old = engines.store.by_id(connection, UUID(installed["installation_id"]))
    assert old is not None
    target = engines.root / old.path
    payload = tmp_path / "reinstalled-stockfish"
    payload.mkdir()
    executable = payload / "stockfish"
    executable.write_bytes(ELF + b"updated-at-the-same-release-tag")
    executable.chmod(0o700)
    replacement_bytes = executable.read_bytes()
    (payload / "Copying.txt").write_bytes(b"GPL-3.0-or-later")
    (payload / "AUTHORS").write_bytes(b"Stockfish developers")
    replacement = old.model_copy(
        update={"sha256": hashlib.sha256(executable.read_bytes()).hexdigest()}
    )
    real_shutil_rmtree = shutil.rmtree

    def preserve_recovery(path: str | os.PathLike[str], *args: Any, **kwargs: Any) -> None:
        if Path(path).name.startswith(".recovery-"):
            return
        real_shutil_rmtree(path, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr("backend.modules.engines.service.shutil.rmtree", preserve_recovery)
        engines._commit(replacement, payload)

    recovery = next(engines.root.glob("sf_19/.recovery-*"))
    assert target.read_bytes() == replacement_bytes
    assert recovery.is_dir()
    restarted = type(engines)(
        engines.store,
        engines.root.parent,
        engines.gate,
        Releases(httpx.MockTransport(github.request)),
    )
    assert recovery.name.startswith(f".recovery-{target.parent.name}--")
    assert recovery.is_dir()
    assert target.read_bytes() == replacement_bytes
    status = (await client.get(ROOT)).raise_for_status().json()["selected"]
    assert status["installation"]["sha256"] == replacement.sha256
    await restarted.close()


@pytest.mark.anyio
async def test_startup_preserves_unrecognized_files_beside_recovery_directory(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
) -> None:
    app, client, github = app_client
    installed = await operation(app, client, "installations", {"tag": "sf_19"})
    assert installed["status"] == "completed"
    engines = app.state.engines
    with engines.store.engine.connect() as connection:
        installation = engines.store.by_id(connection, UUID(installed["installation_id"]))
    assert installation is not None
    target = engines.root / installation.path
    recovery = target.parent.with_name(f".recovery-{uuid4().hex}")
    target.parent.rename(recovery)
    target.parent.mkdir()
    (target.parent / "stockfish").write_bytes(b"uncommitted replacement")
    note = target.parent / "user-note.txt"
    note.write_text("Preserve unrecognized files during recovery.")

    restarted = type(engines)(
        engines.store,
        engines.root.parent,
        engines.gate,
        Releases(httpx.MockTransport(github.request)),
    )

    assert note.read_text() == "Preserve unrecognized files during recovery."
    assert recovery.is_dir()
    assert (await client.get(ROOT)).json()["selected"]["status"] == "invalid"
    await restarted.close()


@pytest.mark.parametrize(
    "kind", ["traversal", "absolute", "symlink", "hardlink", "fifo", "exe", "elf"]
)
def test_unsafe_archive_rejected(tmp_path: Path, kind: str) -> None:
    entry = tarfile.TarInfo(
        {
            "traversal": "stockfish/../outside",
            "absolute": "/tmp/outside",
            "symlink": "stockfish/src/link",
            "hardlink": "stockfish/src/link",
            "fifo": "stockfish/src/pipe",
            "exe": "stockfish/src/program",
            "elf": "stockfish/src/pretends-to-be-text.txt",
        }[kind]
    )
    entry.type = {
        "symlink": tarfile.SYMTYPE,
        "hardlink": tarfile.LNKTYPE,
        "fifo": tarfile.FIFOTYPE,
    }.get(kind, tarfile.REGTYPE)
    entry.linkname = "/outside" if kind in {"symlink", "hardlink"} else ""
    if kind == "exe":
        entry.mode = 0o755
    raw = archive("19", (entry, ELF if kind == "elf" else b""))
    package = tmp_path / "package"
    package.write_bytes(raw)
    output = tmp_path / "output"
    output.mkdir()
    asset = select_release(metadata("sf_19", raw), HOST, None).asset
    assert asset is not None
    with pytest.raises(EngineError, match="unsafe|unexpected"):
        extract(package, output, asset)
    assert not (tmp_path / "outside").exists()


@pytest.mark.anyio
async def test_real_uci_probe_and_timeout_reaps_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake = tmp_path / "uci"
    pidfile = tmp_path / "pid"
    fake.write_text(
        f"#!{sys.executable}\n"
        "import os, sys\n"
        f"open({str(pidfile)!r}, 'w').write(str(os.getpid()))\n"
        "for line in sys.stdin:\n"
        "    if line.strip() == 'uci': print('id name Stockfish 19\\nuciok', flush=True)\n"
        "    if line.strip() == 'isready' and not os.getenv('STOCKFISH_TEST_STALL'): "
        "print('readyok', flush=True)\n"
        "    if line.strip() == 'quit': break\n"
    )
    fake.chmod(0o700)
    assert (await validate_uci(fake))["name"] == "Stockfish 19"
    monkeypatch.setenv("STOCKFISH_TEST_STALL", "1")
    monkeypatch.setattr("backend.modules.engines.binary.UCI_TIMEOUT", 0.6)
    with pytest.raises(EngineError, match="UCI checks in time"):
        await validate_uci(fake)
    pid = int(pidfile.read_text())
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)
    monkeypatch.delenv("STOCKFISH_TEST_STALL")
    fake.write_text(fake.read_text().replace("Stockfish 19", "An unrelated engine"))
    with pytest.raises(EngineError, match="identify"):
        await validate_uci(fake)


@pytest.mark.anyio
async def test_explicit_selection_discovery_and_fingerprint(
    app_client: tuple[FastAPI, AsyncClient, GitHub], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    app, client, github = app_client
    extra = tmp_path / "bin"
    extra.mkdir()
    local = extra / "stockfish"
    local.write_bytes(ELF + b"18")
    local.chmod(0o700)
    monkeypatch.setenv("PATH", str(extra))
    assert (await client.get(ROOT)).json()["selected"] is None
    assert (await client.get(ROOT + "/discovery")).json()[0]["origin"] == "path"
    for value in (False, 1, "true"):
        assert (
            await client.post(ROOT + "/selection", json={"path": str(local), "confirmed": value})
        ).status_code == 422
    assert (await operation(app, client, "selection", {"path": str(local)}))[
        "status"
    ] == "completed"
    selected = (await client.get(ROOT)).json()["selected"]
    assert selected["status"] == "available" and selected["origin"] == "selected"
    assert selected["installation"]["sha256"] == fingerprint(local)
    assert selected["installation"]["installed_at"] is None
    assert (await operation(app, client, "installations", {"tag": "sf_19"}))[
        "status"
    ] == "completed"
    assert (await operation(app, client, "selection", {"path": str(local)}))[
        "status"
    ] == "completed"
    candidates = (await client.get(ROOT + "/discovery")).json()
    assert [item["origin"] for item in candidates[:2]] == ["selected", "managed"]
    local.write_bytes(ELF + b"20")
    assert (await client.get(ROOT)).json()["selected"]["status"] == "changed"
    local.unlink()
    assert (await client.get(ROOT)).json()["selected"]["status"] == "missing"
    bad = extra / "foreign"
    bad.write_bytes(ELF[:-2] + b"\xb7\x00")
    bad.chmod(0o700)
    result = await operation(app, client, "selection", {"path": str(bad)})
    assert result["code"] == "incompatible"
    assert (await client.get(ROOT)).json()["selected"]["installation"]["id"] == selected[
        "installation"
    ]["id"]


@pytest.mark.anyio
async def test_updates_fail_atomically_and_can_roll_back(
    app_client: tuple[FastAPI, AsyncClient, GitHub], monkeypatch: pytest.MonkeyPatch
) -> None:
    app, client, github = app_client
    old = await operation(app, client, "installations", {"tag": "sf_19"})
    assert old["status"] == "completed"
    assert old["downloaded_bytes"] == old["total_bytes"]
    before = (await client.get(ROOT)).json()["selected"]
    github.version = "20"
    assert (await client.get(ROOT + "/updates")).json()["update_available"] is True
    for failure in (httpx.ReadTimeout("timeout"), httpx.RemoteProtocolError("interrupted")):
        github.download_error = failure
        assert (await operation(app, client, "installations", {"tag": "sf_20"}))[
            "code"
        ] == "download"
    github.download_error = None
    github.bad_digest = True
    assert (await operation(app, client, "installations", {"tag": "sf_20"}))["code"] == "digest"
    github.bad_digest = False
    github.redirect = "https://example.test/stockfish"
    assert (await operation(app, client, "installations", {"tag": "sf_20"}))["code"] == "network"
    assert all("example.test" not in uri for uri in github.uris)
    github.redirect = "https://release-assets.githubusercontent.com/official-signed-url"

    async def fail_uci(_path: Path) -> dict[str, str]:
        raise EngineError("uci", "Bad UCI engine.")

    with monkeypatch.context() as patch:
        patch.setattr("backend.modules.engines.service.validate_uci", fail_uci)
        assert (await operation(app, client, "installations", {"tag": "sf_20"}))["code"] == "uci"
    root = app.state.engines.root
    assert (await client.get(ROOT)).json()["selected"] == before
    assert not (root / "sf_20").exists() and not list(root.glob(".staging-*"))

    def fail_commit(_connection: Connection, _item: Installation) -> str:
        raise OSError("test database write failure")

    with monkeypatch.context() as patch:
        patch.setattr(app.state.engines.store, "activate", fail_commit)
        assert (await operation(app, client, "installations", {"tag": "sf_20"}))[
            "code"
        ] == "storage"
    assert not (root / "sf_20/x86-64-universal").exists()
    assert (await client.get(ROOT)).json()["selected"] == before
    updated = await operation(app, client, "installations", {"tag": "sf_20"})
    assert updated["status"] == "completed" and updated["installation_id"] != old["installation_id"]
    assert Path(before["path"]).is_file()
    rolled = await operation(app, client, "rollback", {"installation_id": old["installation_id"]})
    assert rolled["installation_id"] == old["installation_id"]
    assert (await client.get(ROOT)).json()["selected"]["installation"]["release_version"] == "19"


@pytest.mark.anyio
async def test_backup_restore_concurrency_and_offline_training(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
) -> None:
    app, client, github = app_client
    installed = await operation(app, client, "installations", {"tag": "sf_19"})
    saved = (await client.get(ROOT)).json()["selected"]
    data = (await client.get("/api/backups/export")).raise_for_status().json()["tables"]
    assert data["engine_installation"][0]["sha256"] == saved["installation"]["sha256"]
    assert data["engine_selection"][0]["installation_id"] == installed["installation_id"].replace(
        "-", ""
    )
    snapshot = (await client.post("/api/backups")).raise_for_status().json()
    with ZipFile(app.state.backups.listed(UUID(snapshot["id"]))) as backup:
        assert set(backup.namelist()) == {"manifest.json", "chessforge.sqlite3"}
    token = (
        (await client.post(f"/api/backups/{snapshot['id']}/preview"))
        .raise_for_status()
        .json()["token"]
    )
    github.wait = True
    started = await client.post(ROOT + "/installations", json={"tag": "sf_20", "confirmed": True})
    assert started.status_code == 202
    await asyncio.wait_for(github.entered.wait(), 3)
    try:
        assert (await client.get("/api/planner/calendar/dashboard")).is_success
        assert (
            await client.post(
                ROOT + "/rollback",
                json={"installation_id": installed["installation_id"], "confirmed": True},
            )
        ).status_code == 409
        assert (await client.post("/api/backups/restore", json={"token": token})).status_code == 204
        assert (await client.get(ROOT)).json()["selected"]["status"] == "unvalidated"
    finally:
        github.release.set()
    await asyncio.wait_for(app.state.engines.task, 4)
    assert (await client.get(ROOT)).json()["job"]["code"] == "restore"
    assert not (app.state.engines.root / "sf_20").exists()
    github.offline = True
    assert (await client.get(ROOT + "/releases/latest")).status_code == 503
    assert (
        await operation(app, client, "rollback", {"installation_id": installed["installation_id"]})
    )["status"] == "completed"
    Path(saved["path"]).unlink()
    assert (await client.get(ROOT)).json()["selected"]["status"] == "missing"
    assert (await client.get("/api/planner/calendar/dashboard")).is_success


@pytest.mark.anyio
async def test_offline_restart_with_missing_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    github = GitHub()
    github.offline = True
    monkeypatch.setattr(
        "backend.app.Releases", lambda: Releases(httpx.MockTransport(github.request))
    )
    monkeypatch.setattr("backend.modules.engines.service.detect_host", lambda: HOST)

    async def probe(_path: Path) -> dict[str, str]:
        return {"name": "Stockfish"}

    monkeypatch.setattr("backend.modules.engines.service.validate_uci", probe)
    database = tmp_path / "engine.sqlite3"
    local = tmp_path / "my-stockfish"
    local.write_bytes(ELF)
    local.chmod(0o700)
    app = create_app(database)
    async with (
        app.router.lifespan_context(app),
        AsyncClient(transport=ASGITransport(app=app), base_url=ORIGIN, headers=HEADERS) as client,
    ):
        (await client.post("/api/configuration", json=payload())).raise_for_status()
        assert (
            await client.post(
                ROOT + "/selection",
                headers={"Origin": "https://example.test"},
                json={"confirmed": True, "path": str(local)},
            )
        ).status_code == 403
        job = await operation(app, client, "selection", {"path": str(local)})
        assert job["status"] == "completed"
    local.unlink()
    restarted = create_app(database)
    async with (
        restarted.router.lifespan_context(restarted),
        AsyncClient(
            transport=ASGITransport(app=restarted), base_url=ORIGIN, headers=HEADERS
        ) as client,
    ):
        status = (await client.get(ROOT)).raise_for_status().json()
        assert status["selected"]["status"] == "missing" and status["job"] is None
        assert status["selected"]["installation"]["id"] == job["installation_id"]
        assert (await client.get("/api/planner/calendar/dashboard")).is_success
        assert not github.uris


@pytest.mark.anyio
@pytest.mark.parametrize("case", ["other_variant", "ambiguous", "unknown_file", "symlink", "clean"])
async def test_startup_validates_exact_recovery_before_cleanup(
    app_client: tuple[FastAPI, AsyncClient, GitHub],
    caplog: pytest.LogCaptureFixture,
    case: str,
) -> None:
    app, client, _ = app_client
    installed = await operation(app, client, "installations", {"tag": "sf_19"})
    engines = app.state.engines
    with engines.store.engine.connect() as connection:
        item = engines.store.by_id(connection, UUID(installed["installation_id"]))
    assert item is not None
    target = engines.root / item.path
    recovered_variant = target.parent.name
    if case in {"other_variant", "ambiguous"}:
        variant = "x86-64" if recovered_variant != "x86-64" else "x86-64-universal"
        other = target.parent.parent / variant
        shutil.copytree(target.parent, other)
        engines._commit(
            item.model_copy(update={"variant": variant, "path": f"sf_19/{variant}/stockfish"}),
            None,
        )
        if case == "other_variant":
            shutil.rmtree(target.parent)
    suffix = uuid4().hex if case == "ambiguous" else f"{recovered_variant}--{uuid4().hex}"
    recovery = target.parent.parent / f".recovery-{suffix}"
    shutil.copytree(other if case == "other_variant" else target.parent, recovery)
    if case == "unknown_file":
        (recovery / "user-note.txt").write_text("keep")
    elif case == "symlink":
        (recovery / "README.md").unlink(missing_ok=True)
        (recovery / "README.md").symlink_to(target)

    engines._recover_reinstall_orphans()

    if case == "other_variant":
        assert target.is_file()
        assert (other / "stockfish").is_file()
    if case in {"clean", "other_variant"}:
        assert not recovery.exists()
    else:
        assert recovery.is_dir()
        assert str(recovery) in caplog.text
