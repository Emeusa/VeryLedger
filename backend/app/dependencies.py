import redis.asyncio as aioredis
from typing import AsyncGenerator, Optional

import structlog
from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import settings

logger = structlog.get_logger()


def _normalize_identifier(value: str | None) -> str:
    return (value or "").strip().lower()


def is_permanent_practice_test_account(
    email: str | None = None,
    user_id: str | None = None,
) -> bool:
    """Returns True for local/deployment test accounts that always get Practice."""
    normalized_email = _normalize_identifier(email)
    normalized_user_id = _normalize_identifier(user_id)

    practice_emails = {
        _normalize_identifier(test_email)
        for test_email in settings.practice_test_account_emails
    }
    practice_user_ids = {
        _normalize_identifier(test_user_id)
        for test_user_id in settings.practice_test_account_user_ids
    }

    return (
        (normalized_email and normalized_email in practice_emails)
        or (normalized_user_id and normalized_user_id in practice_user_ids)
    )

# --- Database ---------------------------------------------------------------

engine = create_async_engine(
    settings.database_url,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    pool_pre_ping=True,  # verify connections before using
    pool_recycle=3600,  # recycle connections every hour
    echo=settings.debug,  # log SQL only in debug mode
)

AsyncSessionLocal = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Database session dependency - auto-commits and rolls back on error."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


# --- Redis ------------------------------------------------------------------

redis_pool = aioredis.ConnectionPool.from_url(
    settings.redis_url,
    max_connections=20,
    decode_responses=False,
    socket_connect_timeout=1,
    socket_timeout=1,
    health_check_interval=30,
)


async def get_redis() -> AsyncGenerator[aioredis.Redis, None]:
    """Redis connection dependency."""
    client = aioredis.Redis(connection_pool=redis_pool)
    try:
        yield client
    finally:
        await client.aclose()


# --- Authentication ---------------------------------------------------------

async def get_current_user(
    authorization: Optional[str] = Header(None),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Validates the Supabase JWT token from Authorization header.
    Returns the decoded user payload.
    Raises 401 if token is missing, invalid, or expired.
    """
    if not authorization:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "MISSING_TOKEN",
                "message": "Authorization header required",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_TOKEN_FORMAT",
                "message": "Token must be Bearer type",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = authorization.split(" ", 1)[1]

    try:
        from app.services.auth_service import (
            AuthServiceUnavailableError,
            InvalidTokenError,
            verify_supabase_token,
        )

        user = await verify_supabase_token(token)
        return user
    except InvalidTokenError:
        logger.warning("token_verification_failed", error_type="InvalidTokenError")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_TOKEN",
                "message": "Token is invalid or expired",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )
    except AuthServiceUnavailableError:
        logger.warning(
            "token_verification_failed",
            error_type="AuthServiceUnavailableError",
        )
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={
                "code": "AUTH_SERVICE_UNAVAILABLE",
                "message": "Authentication service is temporarily unavailable. Please try again.",
            },
        )
    except Exception as e:
        logger.warning("token_verification_failed", error_type=type(e).__name__)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={
                "code": "INVALID_TOKEN",
                "message": "Token is invalid or expired",
            },
            headers={"WWW-Authenticate": "Bearer"},
        )


async def get_current_user_with_plan(
    current_user: dict = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """
    Extends get_current_user with profile loading.

    Plan-limit enforcement is intentionally disabled during development.
    Successful uploads still increment usage counters so billing/onboarding
    limits can be re-enabled later without changing the schema.
    """
    from sqlalchemy import select

    from app.models.statement import UserProfile

    result = await db.execute(
        select(UserProfile).where(UserProfile.user_id == current_user["sub"])
    )
    profile = result.scalar_one_or_none()

    if not profile:
        # Auto-create profile for new users
        profile = UserProfile(user_id=current_user["sub"])
        db.add(profile)
        await db.flush()

    if is_permanent_practice_test_account(
        email=current_user.get("email"),
        user_id=current_user.get("sub"),
    ):
        if profile.plan != "practice":
            profile.plan = "practice"
            await db.flush()

    current_user["profile"] = profile
    return current_user
