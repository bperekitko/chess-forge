from collections.abc import Awaitable, Callable

from fastapi import Request
from starlette.responses import JSONResponse, Response

from backend.core.config import LOOPBACK


def local_requests_only(
    port: int,
) -> Callable[[Request, Callable[[Request], Awaitable[Response]]], Awaitable[Response]]:
    allowed_hosts = {f"{LOOPBACK}:{port}", f"localhost:{port}"}

    async def protect(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        hosts = request.headers.getlist("host")
        if len(hosts) != 1 or hosts[0] not in allowed_hosts:
            return JSONResponse({"detail": "Invalid local host."}, status_code=400)

        origin = f"http://{hosts[0]}"
        origins = request.headers.getlist("origin")
        fetch_sites = request.headers.getlist("sec-fetch-site")
        read_only = request.method in {"GET", "HEAD"}
        if (
            (origins and origins != [origin])
            or (fetch_sites and fetch_sites not in (["same-origin"], ["none"]))
            or (not read_only and origins != [origin])
        ):
            return JSONResponse({"detail": "Cross-origin request rejected."}, status_code=403)

        response = await call_next(request)
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
        return response

    return protect
