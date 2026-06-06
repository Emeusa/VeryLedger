import uuid
from datetime import datetime
from typing import Optional

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, field_validator
from sqlalchemy import and_, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_current_user_with_plan, get_db
from app.models.statement import (
    CLIENT_ACCOUNT_COLOURS,
    CLIENT_BUSINESS_TYPES,
    ClientAccount,
    StatementJob,
)
from app.services.feature_flag_service import Features, require_feature
from app.services.queue_sync_service import update_client_account_cache

router = APIRouter(prefix="/client-accounts", tags=["Client Accounts"])
logger = structlog.get_logger()


class CreateClientAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str
    description: Optional[str] = None
    colour: str = "#3b82f6"
    business_type: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    cac_number: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, value: str) -> str:
        if not value or not value.strip():
            raise ValueError("Client account name cannot be empty")
        cleaned = value.strip()
        if len(cleaned) > 255:
            raise ValueError("Name too long - maximum 255 characters")
        return cleaned

    @field_validator("colour")
    @classmethod
    def colour_must_be_valid(cls, value: str) -> str:
        if value not in CLIENT_ACCOUNT_COLOURS:
            raise ValueError(f"Colour must be one of the preset options. Got: {value}")
        return value

    @field_validator("business_type")
    @classmethod
    def business_type_must_be_valid(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in CLIENT_BUSINESS_TYPES:
            raise ValueError(f"Invalid business type: {value}")
        return value


class UpdateClientAccountRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = None
    description: Optional[str] = None
    colour: Optional[str] = None
    business_type: Optional[str] = None
    contact_name: Optional[str] = None
    contact_phone: Optional[str] = None
    cac_number: Optional[str] = None
    notes: Optional[str] = None

    @field_validator("name")
    @classmethod
    def name_not_empty(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and not value.strip():
            raise ValueError("Name cannot be empty")
        return value.strip() if value else value

    @field_validator("colour")
    @classmethod
    def colour_must_be_valid(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in CLIENT_ACCOUNT_COLOURS:
            raise ValueError("Invalid colour")
        return value

    @field_validator("business_type")
    @classmethod
    def business_type_must_be_valid(cls, value: Optional[str]) -> Optional[str]:
        if value is not None and value not in CLIENT_BUSINESS_TYPES:
            raise ValueError(f"Invalid business type: {value}")
        return value


class AssignJobRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    client_account_id: Optional[str] = None


@router.get("")
async def list_client_accounts(
    include_archived: bool = Query(False),
    search: Optional[str] = Query(None),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Returns all client accounts for the authenticated user."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    query = select(ClientAccount).where(ClientAccount.user_id == user_id)
    if not include_archived:
        query = query.where(ClientAccount.is_archived == False)
    if search and search.strip():
        query = query.where(ClientAccount.name.ilike(f"%{search.strip()}%"))

    query = query.order_by(
        ClientAccount.last_report_at.desc().nullslast(),
        ClientAccount.created_at.desc(),
    )

    result = await db.execute(query)
    accounts = result.scalars().all()

    return {
        "client_accounts": [_format_account(account) for account in accounts],
        "total": len(accounts),
        "colours": CLIENT_ACCOUNT_COLOURS,
        "business_types": CLIENT_BUSINESS_TYPES,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_client_account(
    body: CreateClientAccountRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Creates a new client account folder for the authenticated user."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    existing = await db.execute(
        select(ClientAccount).where(
            and_(
                ClientAccount.user_id == user_id,
                ClientAccount.name == body.name,
                ClientAccount.is_archived == False,
            )
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "DUPLICATE_NAME",
                "message": f'A client account named "{body.name}" already exists',
            },
        )

    account = ClientAccount(
        user_id=user_id,
        name=body.name,
        description=body.description,
        colour=body.colour,
        business_type=body.business_type,
        contact_name=body.contact_name,
        contact_phone=body.contact_phone,
        cac_number=body.cac_number,
        notes=body.notes,
    )
    db.add(account)
    await db.commit()
    await db.refresh(account)

    logger.info("client_account_created", user_id=user_id, account_id=str(account.id))
    return _format_account(account)


@router.get("/meta/options")
async def get_options(
    current_user: dict = Depends(get_current_user_with_plan),
    db: AsyncSession = Depends(get_db),
):
    """Returns UI options and feature availability for client accounts."""
    from app.services.feature_flag_service import is_feature_enabled

    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan
    enabled = await is_feature_enabled(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    return {
        "feature_enabled": enabled,
        "colours": CLIENT_ACCOUNT_COLOURS,
        "business_types": CLIENT_BUSINESS_TYPES,
    }


@router.get("/unassigned/jobs")
async def list_unassigned_jobs(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Returns statement jobs that are not assigned to any client account."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    result = await db.execute(
        select(StatementJob)
        .where(
            StatementJob.user_id == user_id,
            StatementJob.client_account_id == None,
        )
        .order_by(desc(StatementJob.created_at))
        .limit(limit)
        .offset(offset)
    )
    jobs = result.scalars().all()

    return {
        "jobs": [_format_job(job) for job in jobs],
        "total": len(jobs),
        "client_account_id": None,
        "label": "Unassigned",
    }


@router.patch("/jobs/{job_id}/assign")
async def assign_job_to_account(
    job_id: str,
    body: AssignJobRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Assigns a statement job to a client account or moves it to Unassigned."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    job_uuid = _parse_uuid(job_id, "JOB")
    job_result = await db.execute(
        select(StatementJob).where(
            StatementJob.id == job_uuid,
            StatementJob.user_id == user_id,
        )
    )
    job = job_result.scalar_one_or_none()
    if not job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "JOB_NOT_FOUND"},
        )

    old_account_id = job.client_account_id
    new_account_id = None
    if body.client_account_id:
        new_account_id = _parse_uuid(body.client_account_id, "CLIENT_ACCOUNT")
        await _get_owned_account(new_account_id, user_id, db)

    if old_account_id == new_account_id:
        return {
            "success": True,
            "job_id": str(job.id),
            "client_account_id": str(new_account_id) if new_account_id else None,
            "message": "Report assignment unchanged",
        }

    job.client_account_id = new_account_id

    affected_account_ids = {account_id for account_id in (old_account_id, new_account_id) if account_id}
    for account_id in affected_account_ids:
        await _refresh_account_report_cache(account_id, db)

    await db.commit()

    logger.info(
        "job_assigned",
        job_id=str(job.id),
        from_account=str(old_account_id) if old_account_id else "unassigned",
        to_account=str(new_account_id) if new_account_id else "unassigned",
    )

    return {
        "success": True,
        "job_id": str(job.id),
        "client_account_id": str(new_account_id) if new_account_id else None,
        "message": "Moved to Unassigned" if not new_account_id else "Report assigned to client account",
    }


@router.get("/{account_id}")
async def get_client_account(
    account_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Returns a single client account."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    account = await _get_owned_account(_parse_uuid(account_id, "CLIENT_ACCOUNT"), user_id, db)
    return _format_account(account)


@router.patch("/{account_id}")
async def update_client_account(
    account_id: str,
    body: UpdateClientAccountRequest,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Updates client account metadata. Only provided fields are changed."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    account_uuid = _parse_uuid(account_id, "CLIENT_ACCOUNT")
    account = await _get_owned_account(account_uuid, user_id, db)

    if body.name and body.name != account.name:
        existing = await db.execute(
            select(ClientAccount).where(
                and_(
                    ClientAccount.user_id == user_id,
                    ClientAccount.name == body.name,
                    ClientAccount.id != account_uuid,
                    ClientAccount.is_archived == False,
                )
            )
        )
        if existing.scalar_one_or_none():
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "code": "DUPLICATE_NAME",
                    "message": f'A client account named "{body.name}" already exists',
                },
            )

    update_data = body.model_dump(exclude_none=True)
    for field, value in update_data.items():
        setattr(account, field, value)

    await db.commit()
    await db.refresh(account)

    if update_data.get("name") or update_data.get("colour"):
        await update_client_account_cache(
            account_uuid,
            account.name,
            account.colour,
            db,
        )
        await db.commit()

    logger.info("client_account_updated", account_id=str(account.id))
    return _format_account(account)


@router.post("/{account_id}/archive")
async def archive_client_account(
    account_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Archives a client account without deleting its reports."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    account = await _get_owned_account(_parse_uuid(account_id, "CLIENT_ACCOUNT"), user_id, db)
    account.is_archived = True
    await db.commit()

    logger.info("client_account_archived", account_id=str(account.id))
    return {"success": True, "message": f'"{account.name}" has been archived'}


@router.post("/{account_id}/unarchive")
async def unarchive_client_account(
    account_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Restores an archived client account to the active list."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    account = await _get_owned_account(_parse_uuid(account_id, "CLIENT_ACCOUNT"), user_id, db)
    account.is_archived = False
    await db.commit()

    return {"success": True, "message": f'"{account.name}" has been restored'}


@router.delete("/{account_id}")
async def delete_client_account(
    account_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Deletes a client account only when it contains zero reports."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    account_uuid = _parse_uuid(account_id, "CLIENT_ACCOUNT")
    account = await _get_owned_account(account_uuid, user_id, db)

    report_count_result = await db.execute(
        select(func.count(StatementJob.id)).where(StatementJob.client_account_id == account_uuid)
    )
    report_count = report_count_result.scalar() or 0

    if report_count > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "ACCOUNT_HAS_REPORTS",
                "message": (
                    f'Cannot delete "{account.name}" - it contains '
                    f'{report_count} report{"s" if report_count > 1 else ""}. '
                    "Archive it instead, or move the reports first."
                ),
                "report_count": report_count,
            },
        )

    await db.delete(account)
    await db.commit()

    logger.info("client_account_deleted", account_id=str(account.id))
    return {"success": True}


@router.get("/{account_id}/jobs")
async def list_jobs_in_account(
    account_id: str,
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db),
    current_user: dict = Depends(get_current_user_with_plan),
):
    """Returns all statement jobs inside a specific client account."""
    user_id = current_user["sub"]
    user_plan = current_user["profile"].plan

    await require_feature(Features.CLIENT_ACCOUNTS, user_id, user_plan, db)

    account_uuid = _parse_uuid(account_id, "CLIENT_ACCOUNT")
    await _get_owned_account(account_uuid, user_id, db)

    result = await db.execute(
        select(StatementJob)
        .where(
            StatementJob.client_account_id == account_uuid,
            StatementJob.user_id == user_id,
        )
        .order_by(desc(StatementJob.created_at))
        .limit(limit)
        .offset(offset)
    )
    jobs = result.scalars().all()

    return {
        "jobs": [_format_job(job) for job in jobs],
        "total": len(jobs),
        "client_account_id": str(account_uuid),
    }


def _parse_uuid(value: str, code_prefix: str) -> uuid.UUID:
    try:
        return uuid.UUID(value)
    except (TypeError, ValueError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": f"INVALID_{code_prefix}_ID",
                "message": "ID must be a valid UUID",
            },
        )


async def _get_owned_account(
    account_id: uuid.UUID,
    user_id: str,
    db: AsyncSession,
) -> ClientAccount:
    result = await db.execute(
        select(ClientAccount).where(
            ClientAccount.id == account_id,
            ClientAccount.user_id == user_id,
        )
    )
    account = result.scalar_one_or_none()
    if not account:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "CLIENT_ACCOUNT_NOT_FOUND"},
        )
    return account


async def _refresh_account_report_cache(account_id: uuid.UUID, db: AsyncSession) -> None:
    result = await db.execute(
        select(
            func.count(StatementJob.id),
            func.max(StatementJob.created_at),
        ).where(StatementJob.client_account_id == account_id)
    )
    report_count, last_report_at = result.one()

    account_result = await db.execute(select(ClientAccount).where(ClientAccount.id == account_id))
    account = account_result.scalar_one_or_none()
    if account:
        account.report_count = int(report_count or 0)
        account.last_report_at = last_report_at


def _format_account(account: ClientAccount) -> dict:
    return {
        "id": str(account.id),
        "name": account.name,
        "description": account.description,
        "colour": account.colour,
        "business_type": account.business_type,
        "contact_name": account.contact_name,
        "contact_phone": account.contact_phone,
        "cac_number": account.cac_number,
        "notes": account.notes,
        "is_archived": account.is_archived,
        "report_count": account.report_count or 0,
        "last_report_at": account.last_report_at.isoformat() if account.last_report_at else None,
        "created_at": account.created_at.isoformat() if account.created_at else None,
        "updated_at": account.updated_at.isoformat() if account.updated_at else None,
    }


def _format_job(job: StatementJob) -> dict:
    return {
        "job_id": str(job.id),
        "status": job.status.value,
        "report_name": job.report_name,
        "filename": job.original_filename,
        "platform": job.detected_platform,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
        "transaction_count": job.transaction_count,
        "reconciliation_status": job.reconciliation_status,
        "client_account_id": str(job.client_account_id) if job.client_account_id else None,
    }
