import asyncio
import gzip
import hashlib
import os
import re
import signal
import stat
import tarfile
from contextlib import suppress
from pathlib import Path, PurePosixPath
from typing import BinaryIO, Protocol, cast

import chess.engine

from backend.modules.engines.releases import MAX_ASSET, Asset, EngineError

MAX_EXPANDED = 160 * 1024**2
MAX_ENTRIES = 1024
MAX_OUTPUT = 128 * 1024
UCI_TIMEOUT = 8
NOTICES = {"Copying.txt", "AUTHORS", "README.md"}
ROOT_DOCUMENTS = NOTICES | {"CITATION.cff", "CONTRIBUTING.md", "Top CPU Contributors.txt"}
SOURCE_FOLDERS = {"src", "scripts", "wiki"}
EXECUTABLE_MAGIC = (
    b"\x7fELF",
    b"MZ",
    b"\xfe\xed\xfa\xce",
    b"\xce\xfa\xed\xfe",
    b"\xfe\xed\xfa\xcf",
    b"\xcf\xfa\xed\xfe",
    b"\xca\xfe\xba\xbe",
    b"\xbe\xba\xfe\xca",
)


def fingerprint(path: Path) -> str:
    try:
        # Nonblocking open prevents a replaced device or named pipe from stalling an inspection.
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW)
        with os.fdopen(fd, "rb") as file:
            st = os.fstat(file.fileno())
            if (
                not stat.S_ISREG(st.st_mode)
                or st.st_mode & 0o6000
                or not 0 < st.st_size <= MAX_ASSET
            ):
                raise EngineError("invalid", "Expected a bounded regular Stockfish executable.")
            if not os.access(path, os.X_OK):
                raise EngineError("invalid", "This Stockfish file is not executable.")
            header = file.read(20)
            if header[:4] != b"\x7fELF":
                raise EngineError("invalid", "Expected a native Linux Stockfish executable.")
            if (
                header[:7] != b"\x7fELF\x02\x01\x01"
                or header[16:18] not in {b"\x02\x00", b"\x03\x00"}
                or header[18:20] != b"\x3e\x00"
            ):
                raise EngineError("incompatible", "The executable is not a Linux x86-64 ELF build.")
            digest = hashlib.sha256(header)
            remaining = st.st_size - len(header)
            while remaining > 0 and (chunk := file.read(min(remaining, 256 * 1024))):
                digest.update(chunk)
                remaining -= len(chunk)
            if remaining or file.read(1) or os.fstat(file.fileno()).st_mtime_ns != st.st_mtime_ns:
                raise EngineError("changed", "The executable changed while it was being read.")
            return digest.hexdigest()
    except FileNotFoundError:
        raise EngineError("missing", "The Stockfish executable is missing.") from None
    except OSError:
        raise EngineError("unavailable", "Could not read the Stockfish executable.") from None


class ReadBytes(Protocol):
    def read(self, size: int, /) -> bytes: ...


class BoundedArchive:
    def __init__(self, source: ReadBytes) -> None:
        self.source = source
        self.remaining = MAX_EXPANDED

    def read(self, size: int) -> bytes:
        data = self.source.read(min(size, self.remaining + 1))
        self.remaining -= len(data)
        if self.remaining < 0:
            raise EngineError("archive", "Expanded Stockfish archive exceeded its size limit.")
        return data


def extract(archive: Path, destination: Path, asset: Asset) -> Path:
    """Extract only the expected ELF binary and license/provenance documents."""
    expected = asset.name.removesuffix(".gz").removesuffix(".tar")
    binary = destination / "stockfish"
    seen: set[PurePosixPath] = set()
    try:
        with gzip.open(archive, "rb") if asset.name.endswith(".gz") else archive.open("rb") as raw:
            bounded = BoundedArchive(raw)
            # TarFile uses only read() on its file object in streaming read mode.
            with tarfile.open(fileobj=cast(BinaryIO, bounded), mode="r|") as package:
                for index, member in enumerate(package, 1):
                    parts = member.name.rstrip("/").split("/")
                    name = PurePosixPath(*parts)
                    if (
                        index > MAX_ENTRIES
                        or len(member.name) > 512
                        or name in seen
                        or parts[0] != "stockfish"
                        or any(
                            part in {"", ".", ".."} or "\\" in part or "\x00" in part
                            for part in parts
                        )
                        or not (member.isdir() or member.isreg())
                        or member.sparse is not None
                        or member.mode & 0o7000
                    ):
                        raise EngineError("archive", "Stockfish archive contains an unsafe entry.")
                    seen.add(name)
                    if member.isdir():
                        if len(parts) != 1 and parts[1] not in SOURCE_FOLDERS:
                            raise EngineError("archive", "Unsupported Stockfish archive directory.")
                        if member.size:
                            raise EngineError(
                                "archive", "Invalid Stockfish archive directory size."
                            )
                        continue
                    target = (
                        binary
                        if parts == ["stockfish", expected]
                        else destination / parts[1]
                        if len(parts) == 2 and parts[1] in NOTICES
                        else None
                    )
                    is_docs = (len(parts) == 2 and parts[1] in ROOT_DOCUMENTS) or (
                        len(parts) > 2 and parts[1] in SOURCE_FOLDERS
                    )
                    if target != binary and (
                        not is_docs or member.mode & 0o111 or member.size > 2 * 1024**2
                    ):
                        raise EngineError(
                            "archive",
                            "Stockfish archive contains an unexpected file or executable.",
                        )
                    if target == binary and not (
                        0 < member.size <= MAX_ASSET and member.mode & 0o111
                    ):
                        raise EngineError("archive", "Invalid Stockfish binary entry.")
                    source = package.extractfile(member)
                    if source is None:
                        raise EngineError("archive", "Could not read a Stockfish archive entry.")
                    with source:
                        prefix = source.read(4)
                        if target != binary and prefix.startswith(EXECUTABLE_MAGIC):
                            raise EngineError(
                                "archive", "Stockfish archive contains an unexpected binary."
                            )
                        if target is not None:
                            with target.open("xb") as file:
                                file.write(prefix)
                                while chunk := source.read(256 * 1024):
                                    file.write(chunk)
                                file.flush()
                                os.fsync(file.fileno())
            # Finish the gzip member and enforce the expanded bound including trailing data.
            while bounded.read(64 * 1024):
                pass
        if not binary.is_file() or not (destination / "Copying.txt").is_file():
            raise EngineError("archive", "Stockfish archive is missing its executable or license.")
        binary.chmod(0o700)
        return binary
    except (OSError, EOFError, tarfile.TarError):
        raise EngineError("archive", "Could not extract the official Stockfish archive.") from None


def kill_group(pid: int) -> None:
    with suppress(ProcessLookupError):
        os.killpg(pid, signal.SIGKILL)


class Probe(chess.engine.UciProtocol):
    output_limit = MAX_OUTPUT

    def __init__(self) -> None:
        super().__init__()
        self.output_bytes = 0

    def pipe_data_received(self, fd: int, data: bytes | str) -> None:
        self.output_bytes += len(data)
        if self.output_bytes > self.output_limit:
            if self.transport is not None:
                kill_group(self.transport.get_pid())
            return
        super().pipe_data_received(fd, data)


async def validate_uci(path: Path) -> dict[str, str]:
    transport = None
    protocol = None
    try:
        async with asyncio.timeout(UCI_TIMEOUT):
            transport, protocol = await Probe.popen(str(path), setpgrp=True, cwd=path.parent)
            await protocol.initialize()
            name = protocol.id.get("name", "")
            if re.fullmatch(r"Stockfish(?: .{1,240})?", name, re.IGNORECASE) is None:
                raise EngineError(
                    "identity", "The executable did not identify itself as Stockfish."
                )
            await protocol.ping()
            await protocol.quit()
            if protocol.returncode.result() != 0:
                raise EngineError("uci", "Stockfish did not terminate cleanly.")
            return {
                key: value[:240] for key, value in protocol.id.items() if key in {"name", "author"}
            }
    except TimeoutError:
        raise EngineError(
            "uci_timeout", "Stockfish did not finish its UCI checks in time."
        ) from None
    except chess.engine.EngineTerminatedError:
        code = transport.get_returncode() if transport is not None else None
        if code == -signal.SIGILL:
            raise EngineError(
                "incompatible", "Stockfish used an instruction unavailable on this CPU."
            ) from None
        raise EngineError("uci", "Stockfish exited during its UCI checks.") from None
    except (chess.engine.EngineError, OSError):
        raise EngineError("uci", "Could not start or validate Stockfish over UCI.") from None
    finally:
        if transport is not None and protocol is not None:
            kill_group(transport.get_pid())
            transport.close()
            with suppress(TimeoutError):
                await asyncio.wait_for(asyncio.shield(protocol.returncode), 2)
