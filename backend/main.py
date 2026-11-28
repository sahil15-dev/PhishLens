"""FastAPI application factory with isolated startup and shutdown."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from backend.config import Settings
from backend.errors import register_error_handlers
from backend.middleware import (
    APICORSMiddleware,
    LocalOnlyMiddleware,
    RateLimiter,
    RequestPolicyMiddleware,
)
from backend.routes import VERSION, router
from backend.service import Services


def create_app(settings: Settings | None = None) -> FastAPI:
    options = settings if settings is not None else Settings()

    @asynccontextmanager
    async def lifespan(api: FastAPI) -> AsyncIterator[None]:
        services = await run_in_threadpool(Services.start, options)
        api.state.services = services
        try:
            yield
        finally:
            await run_in_threadpool(services.close)

    api = FastAPI(
        title="PhishLens",
        version=VERSION,
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        redirect_slashes=False,
    )
    api.include_router(router)
    register_error_handlers(api)
    api.add_middleware(
        RequestPolicyMiddleware,
        max_bytes=options.max_body_bytes,
        body_timeout=options.body_timeout_seconds,
        limiter=RateLimiter(options.rate_limit_requests, options.rate_limit_seconds),
    )
    cors_origins = options.cors_origins
    if options.extension_origin:
        cors_origins += (options.extension_origin,)
    api.add_middleware(
        APICORSMiddleware,
        allow_origins=cors_origins,
        allow_methods=("GET", "POST", "DELETE"),
        allow_headers=("Content-Type",),
        expose_headers=("Retry-After",),
    )
    api.add_middleware(
        LocalOnlyMiddleware,
        allowed_origins=options.cors_origins,
        extension_origin=options.extension_origin,
    )
    return api


app = create_app()
