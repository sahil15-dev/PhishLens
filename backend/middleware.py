"""Loopback authorization, origin checks, bounded request bodies, and rate limiting."""

import asyncio
import ipaddress
import logging
import math
from collections import deque
from collections.abc import Callable
from threading import Lock
from time import monotonic

from starlette.datastructures import Headers, MutableHeaders
from starlette.middleware.cors import CORSMiddleware
from starlette.responses import Response
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from backend.config import is_loopback_authority
from backend.errors import APIError, error_response

logger = logging.getLogger(__name__)


class LocalOnlyMiddleware:
    def __init__(
        self, app: ASGIApp, allowed_origins: tuple[str, ...], extension_origin: str | None = None
    ) -> None:
        self.app = app
        self.allowed_origins = frozenset(allowed_origins)
        self.extension_origin = extension_origin

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        try:
            loopback = client is not None and ipaddress.ip_address(client[0]).is_loopback
        except ValueError:
            loopback = False
        headers = Headers(scope=scope)
        hosts, origins = headers.getlist("host"), headers.getlist("origin")
        if not loopback or len(hosts) != 1 or not is_loopback_authority(hosts[0]):
            response = error_response(403, "local_only", "The API accepts loopback requests only.")
            await response(scope, receive, send)
            return

        same_origin = f"{scope['scheme']}://{hosts[0].lower()}"
        allowed = self.allowed_origins | {same_origin}
        url_analysis = scope["path"] == "/analyze/url" and (
            scope["method"] == "POST"
            or (
                scope["method"] == "OPTIONS"
                and headers.get("access-control-request-method") == "POST"
            )
        )
        if self.extension_origin and url_analysis:
            allowed = allowed | {self.extension_origin}
        if len(origins) > 1 or any(origin not in allowed for origin in origins):
            response = error_response(
                403, "origin_not_allowed", "The request origin is not allowed."
            )
            await response(scope, receive, send)
            return
        await self.app(scope, receive, send)


class APICORSMiddleware(CORSMiddleware):
    def preflight_response(self, request_headers: Headers) -> Response:
        response = super().preflight_response(request_headers)
        if response.status_code < 400:
            return response
        headers = {
            name: value
            for name, value in response.headers.items()
            if name.startswith("access-control-") or name == "vary"
        }
        return error_response(
            400, "cors_preflight_rejected", "The CORS preflight was rejected.", headers
        )


class RateLimiter:
    def __init__(
        self,
        requests: int,
        seconds: int,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self.requests = requests
        self.seconds = seconds
        self.clock = clock
        self._recent: deque[float] = deque()
        self._lock = Lock()

    def retry_after(self) -> int | None:
        with self._lock:
            now = self.clock()
            while self._recent and now - self._recent[0] >= self.seconds:
                self._recent.popleft()
            if len(self._recent) >= self.requests:
                return max(1, math.ceil(self.seconds - (now - self._recent[0])))
            self._recent.append(now)
            return None


class RequestPolicyMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        max_bytes: int,
        body_timeout: float,
        limiter: RateLimiter,
    ) -> None:
        self.app = app
        self.max_bytes = max_bytes
        self.body_timeout = body_timeout
        self.limiter = limiter

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        started = False

        async def send_response(message: Message) -> None:
            nonlocal started
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["Cache-Control"] = "no-store"
                headers["X-Content-Type-Options"] = "nosniff"
                started = True
            await send(message)

        try:
            if scope["path"] != "/health" and scope["method"] != "OPTIONS":
                retry = self.limiter.retry_after()
                if retry is not None:
                    response = error_response(
                        429,
                        "rate_limited",
                        "The local API rate limit was exceeded.",
                        {"Retry-After": str(retry)},
                    )
                    await response(scope, receive, send_response)
                    return
            headers = Headers(scope=scope)
            self._check_length(headers)
            if scope["method"] == "POST" and scope["path"] in {"/analyze/url", "/analyze/email"}:
                self._check_content_type(headers)
                try:
                    async with asyncio.timeout(self.body_timeout):
                        body = await self._read_body(receive)
                except TimeoutError:
                    raise APIError(408, "body_timeout", "The request body timed out.") from None
                if body is None:
                    return
                delivered = False

                async def replay_body() -> Message:
                    nonlocal delivered
                    if delivered:
                        return await receive()
                    delivered = True
                    return {"type": "http.request", "body": body, "more_body": False}

                await self.app(scope, replay_body, send_response)
            else:
                await self.app(scope, receive, send_response)
        except APIError as exc:
            if not started:
                await error_response(exc.status, exc.code, exc.message)(
                    scope, receive, send_response
                )
        except Exception:
            logger.error("An internal HTTP request failed.")
            if not started:
                response = error_response(
                    500, "internal_error", "The API could not complete the request."
                )
                await response(scope, receive, send_response)

    def _check_length(self, headers: Headers) -> None:
        lengths = headers.getlist("content-length")
        if not lengths:
            return
        value = lengths[0]
        if len(lengths) != 1 or len(value) > 20 or not value.isascii() or not value.isdecimal():
            raise APIError(400, "invalid_content_length", "The Content-Length header is invalid.")
        if int(value) > self.max_bytes:
            raise APIError(413, "body_too_large", "The request body exceeds the byte limit.")

    @staticmethod
    def _check_content_type(headers: Headers) -> None:
        media_type = headers.get("content-type", "").split(";", 1)[0].strip().lower()
        encoding = headers.get("content-encoding", "identity").lower()
        if media_type != "application/json" or encoding != "identity":
            raise APIError(415, "unsupported_media_type", "Submit an uncompressed JSON request.")

    async def _read_body(self, receive: Receive) -> bytes | None:
        content = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return None
            chunk: bytes = message.get("body", b"")
            if len(content) + len(chunk) > self.max_bytes:
                raise APIError(413, "body_too_large", "The request body exceeds the byte limit.")
            content.extend(chunk)
            if not message.get("more_body", False):
                return bytes(content)
