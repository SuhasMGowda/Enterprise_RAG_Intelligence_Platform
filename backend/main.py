from collections import defaultdict, deque
from contextlib import asynccontextmanager
import logging
from time import monotonic
from typing import AsyncIterator

from fastapi import FastAPI, HTTPException, Request, status
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import router
from backend.config import Settings, get_settings
from backend.db import close_database, configure_database, init_db
from backend.logging_config import configure_logging
from backend.models.schemas import ErrorResponse
from backend.observability.metrics import metrics_middleware

logger = logging.getLogger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings)
    configure_database(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        await init_db()
        logger.info("backend startup complete", extra={"environment": settings.environment})
        yield
        await close_database()

    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        lifespan=lifespan,
        responses={
            401: {"model": ErrorResponse},
            403: {"model": ErrorResponse},
            429: {"model": ErrorResponse},
        },
    )
    app.state.settings = settings
    app.state.rate_limit_buckets = defaultdict(deque)
    app.dependency_overrides[get_settings] = lambda: settings

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.middleware("http")(metrics_middleware)
    app.middleware("http")(_rate_limit_middleware(settings))
    app.include_router(router)
    return app


def _rate_limit_middleware(settings: Settings):
    async def middleware(request: Request, call_next):
        client = request.client.host if request.client else "unknown"
        now = monotonic()
        bucket = request.app.state.rate_limit_buckets[client]
        while bucket and now - bucket[0] > 60:
            bucket.popleft()
        if len(bucket) >= settings.rate_limit_per_minute:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded",
            )
        bucket.append(now)
        return await call_next(request)

    return middleware


app = create_app()
