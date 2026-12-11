from asyncio import Event
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

RESTORE_PATH = "/api/backups/restore"


class RestoreGate:
    def __init__(self) -> None:
        self.active = 0
        self.restoring = False
        self.idle = Event()
        self.idle.set()

    @asynccontextmanager
    async def enter(
        self, *, exclusive: bool = False, during_drain: bool = False
    ) -> AsyncIterator[bool]:
        # Once the last admitted request leaves, restore owns the gate.
        if self.restoring and (exclusive or not during_drain or self.active == 0):
            yield False
            return
        if exclusive:
            self.restoring = True
            try:
                await self.idle.wait()
                yield True
            finally:
                self.restoring = False
            return
        self.active += 1
        self.idle.clear()
        try:
            yield True
        finally:
            self.active -= 1
            if self.active == 0:
                self.idle.set()


class RestoreMiddleware:
    def __init__(self, app: ASGIApp, gate: RestoreGate) -> None:
        self.app = app
        self.gate = gate

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        # The exact route is also used to register the endpoint. Disable redirects for API
        # requests by treating a trailing slash as exclusive before FastAPI handles it.
        exclusive = scope["path"].rstrip("/") == RESTORE_PATH and scope["method"] == "POST"
        # Cancellation only touches engine tasks and must finish before restore.
        cancel_engine = scope["method"] == "DELETE" and scope["path"] in {
            "/api/engines/analysis",
            "/api/engines/benchmarks/active",
        }
        async with self.gate.enter(exclusive=exclusive, during_drain=cancel_engine) as granted:
            if granted:
                await self.app(scope, receive, send)
            else:
                response = JSONResponse(
                    {"detail": "ChessForge is restoring a backup. Retry when it finishes."},
                    status_code=503,
                    headers={"Cache-Control": "no-store"},
                )
                await response(scope, receive, send)
