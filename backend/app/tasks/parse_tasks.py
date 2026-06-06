import json
import os
import sys
import tempfile
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError, EndpointConnectionError
from celery import Celery
from celery.utils.log import get_task_logger

# Add statement-parser to path
STATEMENT_PARSER_PATH = Path(__file__).resolve().parents[3] / "statement-parser"
if str(STATEMENT_PARSER_PATH) not in sys.path:
    sys.path.insert(0, str(STATEMENT_PARSER_PATH))

from app.config import settings

logger = get_task_logger(__name__)

celery_app = Celery(
    "bstat_tasks",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="Africa/Lagos",
    enable_utc=True,
    task_track_started=True,
    task_acks_late=True,  # only ack after task completes
    worker_prefetch_multiplier=1,  # process one task at a time per worker
    task_soft_time_limit=300,  # 5 minute soft limit
    task_time_limit=360,  # 6 minute hard limit
    task_max_retries=3,
    task_default_retry_delay=60,  # retry after 60 seconds
)


@celery_app.task(
    bind=True,
    name="parse_statement",
    max_retries=3,
    soft_time_limit=300,
    time_limit=360,
)
def parse_statement_task(
    self,
    job_id: str,
    user_id: str,
    storage_key: str,
    original_filename: str,
):
    """
    Main parsing task. Runs entirely in background.

    Steps:
    1. Update job status to PROCESSING
    2. Download file from storage
    3. Write to temp file
    4. Run full parser pipeline
    5. Upload results to storage
    6. Delete original file from storage
    7. Update job status to COMPLETED
    8. Send notification to user
    9. Clean up temp files
    """
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker

    # Use sync engine for Celery (Celery is not async)
    sync_db_url = settings.database_url.replace(
        "postgresql+asyncpg://",
        "postgresql://",
    )
    engine = create_engine(sync_db_url, pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()

    tmp_path = None
    pdf_path = None

    try:
        # Step 1 - Mark as processing
        from app.models.statement import JobStatus, StatementJob

        job_uuid = uuid.UUID(job_id)
        job = db.query(StatementJob).filter(StatementJob.id == job_uuid).first()
        if not job:
            logger.error(f"Job not found: {job_id}")
            return None

        job.status = JobStatus.PROCESSING
        job.started_at = datetime.now(timezone.utc)
        db.commit()

        logger.info(f"Starting parse for job {job_id}")

        # Step 2 - Download file from storage
        s3 = boto3.client(
            "s3",
            endpoint_url=settings.storage_endpoint_url,
            aws_access_key_id=settings.storage_access_key,
            aws_secret_access_key=settings.storage_secret_key,
            region_name=settings.storage_region,
            config=Config(
                retries={"max_attempts": 3, "mode": "adaptive"},
                connect_timeout=5,
                read_timeout=30,
            ),
        )

        response = s3.get_object(
            Bucket=settings.storage_bucket_name,
            Key=storage_key,
        )
        file_bytes = response["Body"].read()
        logger.info(f"Downloaded {len(file_bytes)} bytes for job {job_id}")

        # Step 3 - Write to temp file
        suffix = ".pdf" if file_bytes[:4] == b"%PDF" else ".xlsx"
        with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
            tmp.write(file_bytes)
            tmp_path = tmp.name

        # Step 4 - Run parser pipeline
        from parser import parse_statement

        result = parse_statement(tmp_path, save_output=False, generate_pdf=False)

        logger.info(
            f"Parse complete for job {job_id}: "
            f"{result['summary']['total_transactions']} transactions"
        )

        # Step 5 - Upload results to storage
        logger.info(f"Preparing reports for job {job_id}")

        # Upload JSON report
        json_key = f"reports/{user_id}/{job_id}/report.json"
        json_bytes = json.dumps(result, ensure_ascii=False, default=str).encode("utf-8")
        s3.put_object(
            Bucket=settings.storage_bucket_name,
            Key=json_key,
            Body=json_bytes,
            ContentType="application/json",
            ServerSideEncryption="AES256",
        )

        # Generate and upload PDF
        output_dir = Path(__file__).resolve().parents[2] / "output" / "reports"
        output_dir.mkdir(parents=True, exist_ok=True)
        pdf_path = str(output_dir / f"{job_id}.pdf")

        from app.routers import statements as statement_router

        pdf_bytes = statement_router._render_full_report_pdf_bytes(result)
        with open(pdf_path, "wb") as f:
            f.write(pdf_bytes)

        with open(pdf_path, "rb") as f:
            pdf_bytes = f.read()

        pdf_key = f"reports/{user_id}/{job_id}/report.pdf"
        s3.put_object(
            Bucket=settings.storage_bucket_name,
            Key=pdf_key,
            Body=pdf_bytes,
            ContentType="application/pdf",
            ServerSideEncryption="AES256",
        )

        # Step 6 - Delete original statement file (NDPR compliance)
        s3.delete_object(
            Bucket=settings.storage_bucket_name,
            Key=storage_key,
        )
        logger.info(f"Original file deleted for job {job_id}")

        # Step 7 - Update job as completed
        job.status = JobStatus.COMPLETED
        job.completed_at = datetime.now(timezone.utc)
        job.expires_at = datetime.now(timezone.utc) + timedelta(
            hours=settings.statement_file_ttl_hours
        )
        job.transaction_count = result["summary"]["total_transactions"]
        job.classification_rate = result["summary"]["classification_rate"]
        job.reconciliation_status = result["reconciliation"]["overall_status"]
        job.requires_review_count = result["summary"].get("requires_review", 0)
        job.storage_key = None  # Original file is gone
        job.json_report_key = json_key
        job.pdf_report_key = pdf_key
        db.commit()

        # Step 7b - Populate review queue
        from app.models.statement import ClientAccount, UnresolvedTransaction

        client_account_id = job.client_account_id
        client_name = None
        client_colour = "#64748b"

        if client_account_id:
            client_account = (
                db.query(ClientAccount)
                .filter(ClientAccount.id == client_account_id)
                .first()
            )
            if client_account:
                client_name = client_account.name
                client_colour = client_account.colour

        db.query(UnresolvedTransaction).filter(
            UnresolvedTransaction.job_id == job_id
        ).delete()

        unresolved_txns = [
            txn
            for txn in result.get("transactions", [])
            if txn.get("requires_user_review")
        ]

        large_amount_threshold = 50_000.0
        queue_records = []
        for txn in unresolved_txns:
            debit = float(txn.get("debit", 0) or 0)
            credit = float(txn.get("credit", 0) or 0)
            amount = max(debit, credit)

            queue_records.append(
                UnresolvedTransaction(
                    user_id=user_id,
                    job_id=job_id,
                    client_account_id=client_account_id,
                    client_account_name=client_name,
                    client_account_colour=client_colour,
                    transaction_id=txn.get("transaction_id", ""),
                    trans_date=(txn.get("trans_date") or "")[:10],
                    description_raw=(txn.get("description_raw") or "")[:500],
                    counterparty_name=txn.get("counterparty_name"),
                    counterparty_bank=txn.get("counterparty_bank"),
                    direction=txn.get("direction", "unknown"),
                    debit=debit,
                    credit=credit,
                    amount=amount,
                    transaction_type=txn.get("transaction_type"),
                    current_category=txn.get("accounting_category"),
                    classification_note=txn.get("classification_note"),
                    confidence=txn.get("confidence", "medium"),
                    is_large_amount=amount >= large_amount_threshold,
                    is_resolved=False,
                )
            )

        if queue_records:
            db.add_all(queue_records)
        db.commit()

        logger.info(
            f"Review queue populated for job {job_id}: "
            f"{len(queue_records)} unresolved transactions"
        )

        # Step 8 - Notify user
        _send_completion_notification(user_id, job_id, result["summary"])

        logger.info(f"Job {job_id} completed successfully")
        return {"job_id": job_id, "status": "completed"}

    except Exception as exc:
        if settings.is_development:
            logger.error(
                f"Job {job_id} failed with {type(exc).__name__}",
                exc_info=True,
            )
        else:
            logger.error(f"Job {job_id} failed with {type(exc).__name__}")

        # Update job with error - never expose raw exception to DB
        try:
            from app.models.statement import JobStatus, StatementJob

            db.rollback()
            job_uuid = uuid.UUID(job_id)
            job = db.query(StatementJob).filter(StatementJob.id == job_uuid).first()
            if job:
                job.status = JobStatus.FAILED
                job.error_code = type(exc).__name__
                job.error_message = (
                    "Processing failed. Please try again or contact support."
                )
                job.retry_count = self.request.retries
                db.commit()
        except Exception as db_exc:
            logger.error(
                f"Failed to update job error status: {type(db_exc).__name__}"
            )

        # Retry on transient errors, not on validation errors
        if isinstance(
            exc,
            (
                BotoCoreError,
                ClientError,
                ConnectionError,
                EndpointConnectionError,
                TimeoutError,
            ),
        ):
            raise self.retry(exc=exc, countdown=60 * (self.request.retries + 1))

        raise

    finally:
        # Step 9 - Always clean up temp files
        if tmp_path and os.path.exists(tmp_path):
            os.unlink(tmp_path)
            logger.info(f"Temp file cleaned up: {tmp_path}")
        if pdf_path and os.path.exists(pdf_path):
            os.unlink(pdf_path)
        db.close()


def _process_classification_update(
    job_id: str,
    user_id: str,
    transaction_id: str,
    accounting_category: str,
    scope: str,
    custom_category_label: str | None = None,
    db_session=None,
    storage_client=None,
):
    from app.models.statement import JobStatus, StatementJob
    from app.routers import statements as statement_router

    owns_db_session = db_session is None
    if db_session is None:
        from sqlalchemy import create_engine
        from sqlalchemy.orm import sessionmaker

        sync_db_url = settings.database_url.replace(
            "postgresql+asyncpg://",
            "postgresql://",
        )
        engine = create_engine(sync_db_url, pool_pre_ping=True)
        SessionLocal = sessionmaker(bind=engine)
        db_session = SessionLocal()

    if storage_client is None:
        storage_client = boto3.client(
            "s3",
            endpoint_url=settings.storage_endpoint_url,
            aws_access_key_id=settings.storage_access_key,
            aws_secret_access_key=settings.storage_secret_key,
            region_name=settings.storage_region,
            config=Config(
                retries={"max_attempts": 3, "mode": "adaptive"},
                connect_timeout=5,
                read_timeout=30,
            ),
        )

    try:
        job_uuid = uuid.UUID(job_id)
        job = (
            db_session.query(StatementJob)
            .filter(StatementJob.id == job_uuid, StatementJob.user_id == user_id)
            .first()
        )
        if not job:
            raise ValueError(f"Job not found: {job_id}")
        if job.status != JobStatus.COMPLETED:
            raise ValueError(f"Job is not complete: {job_id}")
        if not job.json_report_key:
            raise ValueError(f"JSON report missing: {job_id}")

        response = storage_client.get_object(
            Bucket=settings.storage_bucket_name,
            Key=job.json_report_key,
        )
        report = json.loads(response["Body"].read().decode("utf-8"))

        result = statement_router._classify_report_transactions(
            report,
            transaction_id,
            accounting_category,
            scope,
            custom_category_label=custom_category_label,
        )

        json_bytes = json.dumps(report, ensure_ascii=False, default=str).encode("utf-8")
        storage_client.put_object(
            Bucket=settings.storage_bucket_name,
            Key=job.json_report_key,
            Body=json_bytes,
            ContentType="application/json",
            ServerSideEncryption="AES256",
        )

        if not job.pdf_report_key:
            job.pdf_report_key = f"reports/{user_id}/{job_id}/report.pdf"

        pdf_bytes = statement_router._render_full_report_pdf_bytes(report)
        storage_client.put_object(
            Bucket=settings.storage_bucket_name,
            Key=job.pdf_report_key,
            Body=pdf_bytes,
            ContentType="application/pdf",
            ServerSideEncryption="AES256",
        )

        job.requires_review_count = int(result["unresolved_count"] or 0)
        from app.services.queue_sync_service import mark_resolved_sync

        resolution_method = "manual" if scope == "single" else "bulk"
        mark_resolved_sync(
            result.get("affected_transaction_ids", []),
            resolution_method,
            db_session,
        )
        db_session.commit()
        logger.info(
            "classification_update_completed",
            extra={"job_id": job_id, "affected_count": result["affected_count"]},
        )
        return {
            "job_id": job_id,
            "status": "completed",
            **result,
        }

    except Exception:
        db_session.rollback()
        logger.error(
            "classification_update_failed",
            extra={"job_id": job_id},
            exc_info=True,
        )
        raise
    finally:
        if owns_db_session:
            db_session.close()


@celery_app.task(
    bind=True,
    name="classify_report_transactions",
    max_retries=3,
    soft_time_limit=300,
    time_limit=360,
)
def classify_report_transactions_task(
    self,
    job_id: str,
    user_id: str,
    transaction_id: str,
    accounting_category: str,
    scope: str,
    custom_category_label: str | None = None,
):
    try:
        return _process_classification_update(
            job_id,
            user_id,
            transaction_id,
            accounting_category,
            scope,
            custom_category_label,
        )
    except (BotoCoreError, ClientError, ConnectionError, EndpointConnectionError, TimeoutError) as exc:
        raise self.retry(exc=exc, countdown=60 * (self.request.retries + 1))


def _send_completion_notification(user_id: str, job_id: str, summary: dict):
    """Send email or WhatsApp notification when processing completes."""
    try:
        # Placeholder - implement with Resend API or Twilio
        logger.info(f"Notification sent for job {job_id}")
    except Exception as e:
        # Never let notification failure break the main task
        logger.warning(f"Notification failed for job {job_id}: {type(e).__name__}")
