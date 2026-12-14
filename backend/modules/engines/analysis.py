import asyncio
import re
from collections.abc import Callable
from contextlib import suppress
from math import ceil
from pathlib import Path
from time import monotonic
from typing import Annotated, Literal, Self

import chess
import chess.engine
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from backend.modules.analysis.models import EngineConfiguration
from backend.modules.engines.binary import UCI_TIMEOUT, Probe, kill_group
from backend.modules.engines.hardware import Hardware
from backend.modules.engines.io import disk
from backend.modules.engines.releases import EngineError
from backend.modules.engines.resources import (
    ResolvedResources,
    Settings,
    require_resource_headroom,
    resolve_resources,
)
from backend.modules.engines.store import Installation

SEARCH_TIMEOUT = 65
Fen = Annotated[str, StringConstraints(max_length=128)]
Move = Annotated[str, StringConstraints(pattern=r"^[a-h][1-8][a-h][1-8][qrbn]?$")]


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    depth: int | None = Field(default=None, ge=1, le=40)
    nodes: int | None = Field(default=None, ge=1, le=10_000_000)
    time_ms: int | None = Field(default=None, ge=1, le=60_000)

    @model_validator(mode="after")
    def bounded(self) -> Self:
        if self.depth is self.nodes is self.time_ms is None:
            raise ValueError("Provide at least one search limit.")
        return self


def board_from_fen(fen: str) -> chess.Board:
    fields = fen.split()
    if len(fields) != 6 or not all(re.fullmatch(r"[0-9]{1,6}", n) for n in fields[-2:]):
        raise ValueError("Expected a complete standard chess FEN.")
    if int(fields[-1]) == 0 or not re.fullmatch(r"K?Q?k?q?|-", fields[2]):
        raise ValueError("Invalid FEN counters or castling rights.")
    board = chess.Board(fen)
    if not board.is_valid():
        raise ValueError("Invalid standard chess position.")
    return board


class Position(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    fen: Fen
    root_fen: Fen | None = None
    moves: list[Move] = Field(default_factory=list, max_length=1024)
    limits: Limits
    multipv: int = Field(default=1, ge=1, le=8)

    def board(self) -> chess.Board:
        target = board_from_fen(self.fen)
        if self.root_fen is None:
            if self.moves:
                raise ValueError("Move history requires root_fen.")
            return target
        board = board_from_fen(self.root_fen)
        for move in self.moves:
            board.push_uci(move)
        if board.fen(en_passant="fen") != target.fen(en_passant="fen"):
            raise ValueError("Move history does not reach the requested FEN.")
        return board

    @model_validator(mode="after")
    def legal(self) -> Self:
        board = self.board()
        if self.multipv > max(1, board.legal_moves.count()):
            raise ValueError("MultiPV exceeds the number of legal moves.")
        return self


class Line(BaseModel):
    multipv: int
    centipawns: int | None
    mate: int | None
    mate_winner: Literal["white", "black"] | None
    score_bound: Literal["lower", "upper"] | None
    pv: list[str] | None
    depth: int | None
    seldepth: int | None
    nodes: int | None
    nps: int | None
    engine_time_seconds: float | None
    native_wdl: tuple[int, int, int] | None = Field(
        default=None, exclude_if=lambda value: value is None
    )


def line_from_info(index: int, info: chess.engine.InfoDict) -> Line:
    score = info.get("score")
    bound: Literal["lower", "upper"] | None = None
    if info.get("lowerbound"):
        bound = "lower" if score is None or score.turn == chess.WHITE else "upper"
    elif info.get("upperbound"):
        bound = "upper" if score is None or score.turn == chess.WHITE else "lower"
    white = score.white() if score is not None else None
    pv = info.get("pv")
    mate = white.mate() if white is not None else None
    wdl = info.get("wdl")
    white_wdl = wdl.white() if wdl is not None else None
    return Line(
        multipv=info.get("multipv", index),
        centipawns=white.score() if white is not None else None,
        mate=mate,
        mate_winner=(
            ("white" if white > chess.engine.Cp(0) else "black")
            if white is not None and mate is not None
            else None
        ),
        score_bound=bound,
        pv=[move.uci() for move in pv] if pv is not None else None,
        depth=info.get("depth"),
        seldepth=info.get("seldepth"),
        nodes=info.get("nodes"),
        nps=info.get("nps"),
        engine_time_seconds=info.get("time"),
        native_wdl=(
            (white_wdl.wins, white_wdl.draws, white_wdl.losses) if white_wdl is not None else None
        ),
    )


class Result(BaseModel):
    engine: Installation
    configuration: dict[str, int | bool | str | None]
    resources: ResolvedResources
    limits: Limits
    multipv: int
    duration_seconds: float
    lines: list[Line]


class Fault(BaseModel):
    code: str
    message: str


class Diagnostics(BaseModel):
    state: Literal["idle", "starting", "ready", "analyzing", "stopping", "failed"]
    engine: Installation | None
    options: list[chess.engine.Option]
    error: Fault | None


class SearchProtocol(Probe):
    output_limit = 16 * 1024**2


async def scored_messages(
    protocol: SearchProtocol,
    board: chess.Board,
    limits: chess.engine.Limit,
    multipv: int | None,
    root_moves: list[chess.Move] | None = None,
) -> list[chess.engine.InfoDict]:
    """Keep the last scored UCI message per rank without merging partial updates."""
    scored: dict[int, chess.engine.InfoDict] = {}
    with await protocol.analysis(
        board, limits, multipv=multipv, game=object(), root_moves=root_moves
    ) as stream:
        try:
            async with asyncio.timeout(limits.time):
                async for message in stream:
                    if "score" in message:
                        scored[message.get("multipv", 1)] = message
        except TimeoutError:
            stream.stop()
            async for message in stream:
                if "score" in message:
                    scored[message.get("multipv", 1)] = message
    return [scored[rank] for rank in sorted(scored)]


async def configure_search(
    protocol: SearchProtocol, resolved: ResolvedResources, path: Path, *, native_wdl: bool
) -> EngineConfiguration:
    values: dict[str, int | bool | str] = {
        "Threads": resolved.effective.threads,
        "Hash": resolved.effective.hash_mib,
    }
    if native_wdl:
        if "UCI_ShowWDL" in protocol.options:
            values["UCI_ShowWDL"] = True
        if "SyzygyPath" in protocol.options:
            values["SyzygyPath"] = "<empty>"
        for name in ("EvalFile", "EvalFileSmall"):
            if name in protocol.options:
                default = protocol.options[name].default
                if isinstance(default, str):
                    if await disk((path.parent / default).is_file):
                        raise EngineError(
                            "external_network",
                            "Standard analysis requires the executable's embedded NNUE networks.",
                        )
                    values[name] = default
    await protocol.configure(values)
    await protocol.ping()
    if any(protocol.config.get(name) != value for name, value in values.items()):
        raise EngineError("resource_options", "Could not verify Stockfish resource options.")
    options = {
        name: protocol.config.get(name, spec.default)
        for name, spec in protocol.options.items()
        if spec.type != "button"
    }
    if native_wdl:
        for name, value in (("MultiPV", 1), ("Ponder", False), ("UCI_AnalyseMode", True)):
            if name in protocol.options:
                options[name] = value
    return EngineConfiguration(
        threads=resolved.effective.threads, hash_mib=resolved.effective.hash_mib, options=options
    )


class Analysis:
    def __init__(self) -> None:
        self.reservation: object | None = None
        self.task: asyncio.Task[Result] | None = None
        self.transport: asyncio.SubprocessTransport | None = None
        self.protocol: SearchProtocol | None = None
        self.engine: Installation | None = None
        self.state: Literal["idle", "starting", "ready", "analyzing", "stopping", "failed"] = "idle"
        self.error: Fault | None = None

    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def diagnostics(self) -> Diagnostics:
        return Diagnostics(
            state=self.state,
            engine=self.engine,
            options=list(self.protocol.options.values()) if self.protocol else [],
            error=self.error,
        )

    def _exited(self, protocol: SearchProtocol) -> None:
        if self.protocol is protocol and self.state == "ready":
            assert self.transport is not None
            kill_group(self.transport.get_pid())
            self.transport.close()
            self.transport = self.protocol = None
            self.state = "failed"
            self.error = Fault(code="engine_terminated", message="Stockfish exited unexpectedly.")

    def _check_owner(self, owner: object | None) -> None:
        if owner is not self.reservation:
            raise EngineError("busy", "Another Stockfish operation is in progress.")

    async def stop(self, *, owner: object | None = None) -> None:
        self._check_owner(owner)
        await self._stop()

    async def _stop(self, *, graceful: bool = True) -> None:
        transport, protocol = self.transport, self.protocol
        self.transport = self.protocol = self.engine = None
        self.state = "stopping"
        if transport is not None and protocol is not None:
            try:
                if graceful and not protocol.returncode.done():
                    with suppress(TimeoutError, chess.engine.EngineError, OSError):
                        async with asyncio.timeout(1):
                            await protocol.quit()
            finally:
                kill_group(transport.get_pid())
                transport.close()
                with suppress(TimeoutError):
                    await asyncio.wait_for(asyncio.shield(protocol.returncode), 2)
        self.state = "idle"
        self.error = None

    async def cancel(self, *, owner: object | None = None) -> bool:
        self._check_owner(owner)
        task = self.task
        if task is None or task.done():
            return False
        if not task.cancelling() and self.state != "stopping":
            task.cancel()
        await asyncio.gather(task, return_exceptions=True)
        return True

    async def close(self) -> None:
        await self.cancel()
        await self.stop()

    async def run(
        self,
        position: Position,
        selected: Callable[[], tuple[Installation, Path]],
        resources: Callable[[], tuple[Settings, Hardware]],
        *,
        owner: object | None = None,
        expected: EngineConfiguration | None = None,
        root_move: str | None = None,
        hard_deadline: bool = False,
        record_active_ms: Callable[[int], None] | None = None,
        record_wall_ms: Callable[[float], None] | None = None,
    ) -> Result:
        self._check_owner(owner)
        if self.busy:
            raise EngineError("busy", "Another Stockfish analysis is in progress.")
        if (root_move is not None or hard_deadline) and expected is None:
            raise EngineError("unsupported", "Critical searches require a frozen configuration.")
        task = asyncio.create_task(
            self._search(
                position,
                selected,
                resources,
                expected,
                root_move,
                hard_deadline,
                record_active_ms,
                record_wall_ms,
            )
            if expected is not None
            else self._search(position, selected, resources)
        )
        self.task = task
        try:
            return await asyncio.shield(task)
        except asyncio.CancelledError:
            if not task.cancelled():
                await self.cancel(owner=owner)
                raise
            raise EngineError("cancelled", "Stockfish analysis was cancelled.") from None

    async def _prepare(self, item: Installation, path: Path) -> SearchProtocol:
        if self.protocol is None or self.protocol.returncode.done() or self.engine != item:
            await self._stop()
            self.state = "starting"
            self.transport, self.protocol = await SearchProtocol.popen(
                str(path), setpgrp=True, cwd=path.parent
            )
            protocol = self.protocol
            protocol.returncode.add_done_callback(lambda _: self._exited(protocol))
            await protocol.initialize()
            if protocol.id.get("name") != item.name:
                raise EngineError("identity", "The selected Stockfish identity changed.")
            self.engine = item
        protocol = self.protocol
        protocol.output_bytes = 0
        await protocol.ping()
        self.state = "ready"
        return protocol

    async def inspect(
        self, item: Installation, path: Path, *, owner: object | None = None
    ) -> SearchProtocol:
        self._check_owner(owner)
        if self.busy:
            raise EngineError("busy", "Another Stockfish analysis is in progress.")
        try:
            async with asyncio.timeout(UCI_TIMEOUT):
                return await self._prepare(item, path)
        except BaseException as error:
            await self._stop(graceful=False)
            if isinstance(error, (TimeoutError, chess.engine.EngineError, OSError)):
                raise EngineError("uci", "Could not inspect Stockfish resource options.") from None
            raise

    async def standard_configuration(
        self,
        item: Installation,
        path: Path,
        resources: Callable[[], tuple[Settings, Hardware]],
        *,
        owner: object,
    ) -> EngineConfiguration:
        settings, hardware = await disk(resources)
        require_resource_headroom(hardware)
        protocol = await self.inspect(item, path, owner=owner)
        try:
            async with asyncio.timeout(UCI_TIMEOUT):
                resolved = resolve_resources(settings, hardware, protocol.options)
                return await configure_search(protocol, resolved, path, native_wdl=True)
        except BaseException as error:
            await self.stop(owner=owner)
            if isinstance(error, (TimeoutError, chess.engine.EngineError, OSError)):
                raise EngineError("uci", "Could not configure Stockfish for analysis.") from None
            raise

    async def _search(
        self,
        position: Position,
        selected: Callable[[], tuple[Installation, Path]],
        resources: Callable[[], tuple[Settings, Hardware]],
        expected: EngineConfiguration | None = None,
        root_move: str | None = None,
        hard_deadline: bool = False,
        record_active_ms: Callable[[int], None] | None = None,
        record_wall_ms: Callable[[float], None] | None = None,
    ) -> Result:
        self.error = None
        search: asyncio.Task[list[chess.engine.InfoDict] | chess.engine.InfoDict] | None = None
        start: float | None = None
        ended: float | None = None
        try:
            async with asyncio.timeout(UCI_TIMEOUT):
                item, path = await disk(selected)
                settings, hardware = await disk(resources)
                require_resource_headroom(hardware)
                protocol = await self._prepare(item, path)
                resolved = resolve_resources(settings, hardware, protocol.options)
                configuration = await configure_search(
                    protocol, resolved, path, native_wdl=expected is not None
                )
                if expected is not None and configuration != expected:
                    raise EngineError("configuration_changed", "Effective engine settings changed.")
            option = protocol.options.get("MultiPV")
            if position.multipv > 1 and (
                option is None or option.max is None or position.multipv > option.max
            ):
                self.state = "ready"
                raise EngineError(
                    "unsupported", "The selected engine does not support this MultiPV."
                )
            limits = position.limits
            board = position.board()
            root_moves = [board.parse_uci(root_move)] if root_move is not None else None
            if root_moves and (not root_moves[0] or position.multipv != 1):
                raise EngineError("unsupported", "Invalid forced root search.")
            limit = chess.engine.Limit(
                depth=limits.depth,
                nodes=limits.nodes,
                time=limits.time_ms / 1000 if limits.time_ms is not None else None,
            )
            multipv = position.multipv if option is not None else None
            self.state = "analyzing"
            start = monotonic()
            async with asyncio.timeout(
                min(
                    SEARCH_TIMEOUT,
                    limits.time_ms / 1000 + (0 if hard_deadline else 2 if expected else 5),
                )
                if limits.time_ms is not None
                else SEARCH_TIMEOUT
            ):
                search = asyncio.create_task(
                    scored_messages(protocol, board, limit, multipv, root_moves)
                    if expected is not None
                    else protocol.analyse(board, limit, multipv=multipv, game=object())
                )
                # Keep python-chess's result future alive until the process exits.
                infos = await asyncio.shield(search)
            ended = monotonic()
            if protocol.returncode.done():
                raise chess.engine.EngineTerminatedError("Engine exited after search.")
            lines = [
                line_from_info(index, info)
                for index, info in enumerate(infos if isinstance(infos, list) else [infos], 1)
                if info.get("score") is not None
            ]
            if not lines and expected is None:
                raise EngineError("no_evaluation", "Stockfish returned no position evaluation.")
            self.state = "ready"
            options = {
                name: protocol.config.get(name, spec.default)
                for name, spec in protocol.options.items()
                if spec.type != "button"
            }
            return Result(
                engine=item,
                configuration=options,
                resources=resolved,
                limits=limits,
                multipv=position.multipv,
                duration_seconds=ended - start,
                lines=lines,
            )
        except asyncio.CancelledError:
            ended = ended or monotonic()
            await self._stop(graceful=False)
            self.error = Fault(code="cancelled", message="Stockfish analysis was cancelled.")
            raise
        except (
            EngineError,
            TimeoutError,
            chess.engine.EngineError,
            OSError,
            RuntimeError,
        ) as error:
            ended = ended or monotonic()
            if isinstance(error, EngineError):
                fault = error
            elif isinstance(error, TimeoutError):
                fault = EngineError(
                    "search_timeout"
                    if expected is not None and search is not None
                    else "uci_timeout",
                    "Stockfish exceeded its analysis or readiness deadline.",
                )
            elif isinstance(error, chess.engine.EngineTerminatedError):
                fault = EngineError("engine_terminated", "Stockfish exited unexpectedly.")
            else:
                fault = EngineError("uci", "Stockfish could not complete the UCI operation.")
            if fault.code != "unsupported":
                await self._stop(graceful=False)
                self.state = "failed"
            self.error = Fault(code=fault.code, message=str(fault))
            raise fault from None
        finally:
            if search is not None and start is not None:
                elapsed = ((ended or monotonic()) - start) * 1000
                if record_wall_ms is not None:
                    record_wall_ms(elapsed)
                if record_active_ms is not None:
                    rounded = ceil(elapsed)
                    record_active_ms(min(rounded, position.limits.time_ms or rounded))
            if search is not None:
                await asyncio.gather(search, return_exceptions=True)
