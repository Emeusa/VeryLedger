from contextlib import asynccontextmanager

import sentry_sdk
import structlog
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.config import settings
from app.dependencies import engine
from app.middleware.rate_limiter import limiter
from app.models.statement import Base
from app.routers import (
    client_accounts,
    dashboard,
    exports,
    health,
    reference_transfer,
    review_queue,
    statements,
    subscriptions,
)
from app.services.security_log_service import log_security_event

# --- Logging ----------------------------------------------------------------

structlog.configure(
    processors=[
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.stdlib.add_log_level,
        structlog.processors.JSONRenderer(),
    ]
)

logger = structlog.get_logger()

# --- Error Monitoring -------------------------------------------------------

if settings.sentry_dsn and "your-sentry-dsn" not in settings.sentry_dsn:
    sentry_sdk.init(
        dsn=settings.sentry_dsn,
        environment=settings.app_env,
        traces_sample_rate=0.1,
        # Never send PII to Sentry
        send_default_pii=False,
    )

# --- Lifespan ---------------------------------------------------------------


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Startup
    logger.info("application_starting", env=settings.app_env)

    if settings.is_production:
        async with engine.begin() as conn:
            await conn.execute(text("SELECT 1"))
        logger.info("database_ready_migrations_required")
    else:
        # Local development convenience only. Production must use Alembic.
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.create_all)

    logger.info("database_ready")
    yield

    # Shutdown
    await engine.dispose()
    logger.info("application_shutdown")


# --- App --------------------------------------------------------------------

app = FastAPI(
    title="VeryLedger API",
    description="Nigerian bank statement analysis API",
    version="1.0.0",
    docs_url="/docs" if not settings.is_production else None,
    redoc_url="/redoc" if not settings.is_production else None,
    openapi_url="/openapi.json" if not settings.is_production else None,
    lifespan=lifespan,
)

# --- Middleware -------------------------------------------------------------

# Rate limiting
app.state.limiter = limiter
app.add_middleware(SlowAPIMiddleware)

# CORS - only allow configured origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    expose_headers=["X-Request-ID", "Content-Disposition"],
)

# Compress responses above 1KB
app.add_middleware(GZipMiddleware, minimum_size=1000)


@app.exception_handler(RateLimitExceeded)
async def rate_limit_exception_handler(request: Request, exc: RateLimitExceeded):
    retry_after = getattr(exc, "retry_after", None) or 60
    log_security_event(
        request,
        action="rate_limit",
        result="blocked",
        metadata={"limit": str(exc.detail)},
    )
    return JSONResponse(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        content={"error": "Too many requests", "retryAfter": retry_after},
        headers={
            "Retry-After": str(retry_after),
        },
    )


# --- Request ID Middleware --------------------------------------------------

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    import uuid

    request_id = str(uuid.uuid4())
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


# --- Origin Guard Middleware ------------------------------------------------

def _is_allowed_dev_origin(origin: str) -> bool:
    if settings.is_production:
        return False
    return origin.startswith("http://localhost:") or origin.startswith("http://127.0.0.1:")


@app.middleware("http")
async def reject_unknown_unsafe_origins(request: Request, call_next):
    if request.method in {"POST", "PUT", "PATCH", "DELETE"}:
        origin = request.headers.get("origin")
        if origin and origin not in settings.allowed_origins and not _is_allowed_dev_origin(origin):
            log_security_event(
                request,
                action="origin_check",
                result="blocked",
                metadata={"origin": origin, "method": request.method},
            )
            return JSONResponse(
                status_code=status.HTTP_403_FORBIDDEN,
                content={
                    "code": "ORIGIN_NOT_ALLOWED",
                    "message": "Request origin is not allowed.",
                },
            )

    return await call_next(request)


# --- Security Headers Middleware -------------------------------------------

@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    return response


# --- Global Error Handlers --------------------------------------------------

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    details = [
        {
            "loc": error.get("loc"),
            "msg": error.get("msg"),
            "type": error.get("type"),
        }
        for error in exc.errors()
    ]
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        content={
            "code": "VALIDATION_ERROR",
            "message": "Request data is invalid",
            "details": details,
        },
    )


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    request_id = getattr(request.state, "request_id", "unknown")
    logger.error(
        "unhandled_exception",
        request_id=request_id,
        path=request.url.path,
        error_type=type(exc).__name__,
        error_message=str(exc)[:300] if not settings.is_production else None,
    )
    # Never expose internal errors to the client
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={
            "code": "INTERNAL_ERROR",
            "message": "Something went wrong. Please try again.",
            "request_id": request_id,
        },
    )


# --- Routers ----------------------------------------------------------------

app.include_router(health.router)
app.include_router(health.router, prefix=settings.api_v1_prefix)
app.include_router(
    statements.router,
    prefix=settings.api_v1_prefix,
    dependencies=[],
)
app.include_router(
    exports.router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    reference_transfer.router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    client_accounts.router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    dashboard.router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    subscriptions.router,
    prefix=settings.api_v1_prefix,
)
app.include_router(
    review_queue.router,
    prefix=settings.api_v1_prefix,
)
