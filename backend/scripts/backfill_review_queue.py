import argparse
import json
import sys
import uuid
from pathlib import Path

import boto3
from botocore.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.config import settings
from app.models.statement import JobStatus, StatementJob
from app.services.queue_sync_service import populate_from_report_sync


def _storage_client():
    return boto3.client(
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


def _sync_db_url() -> str:
    return settings.database_url.replace("postgresql+asyncpg://", "postgresql://")


def _load_report(s3, storage_key: str) -> dict:
    response = s3.get_object(
        Bucket=settings.storage_bucket_name,
        Key=storage_key,
    )
    return json.loads(response["Body"].read().decode("utf-8"))


def run_backfill(user_id: str | None, job_id: str | None, dry_run: bool) -> int:
    engine = create_engine(_sync_db_url(), pool_pre_ping=True)
    SessionLocal = sessionmaker(bind=engine)
    db = SessionLocal()
    s3 = _storage_client()

    try:
        query = db.query(StatementJob).filter(
            StatementJob.status == JobStatus.COMPLETED,
            StatementJob.json_report_key.isnot(None),
        )
        if user_id:
            query = query.filter(StatementJob.user_id == user_id)
        if job_id:
            query = query.filter(StatementJob.id == uuid.UUID(job_id))

        jobs = query.order_by(StatementJob.created_at.desc()).all()
        print(f"Found {len(jobs)} completed report(s) to inspect")

        total_inserted = 0
        for job in jobs:
            try:
                report = _load_report(s3, job.json_report_key)
                count = populate_from_report_sync(
                    user_id=job.user_id,
                    job_id=str(job.id),
                    transactions=report.get("transactions", []),
                    client_account_id=job.client_account_id,
                    db_session=db,
                )
                total_inserted += count
                if dry_run:
                    db.rollback()
                else:
                    db.commit()
                print(f"{job.id}: queued {count} unresolved transaction(s)")
            except Exception as exc:
                db.rollback()
                print(f"{job.id}: failed with {type(exc).__name__}: {exc}")
                if job_id:
                    raise

        print(f"Total queued: {total_inserted}")
        return total_inserted
    finally:
        db.close()
        engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Backfill unresolved_transactions from completed JSON reports."
    )
    parser.add_argument("--user-id", help="Only backfill reports for this user")
    parser.add_argument("--job-id", help="Only backfill one completed statement job")
    parser.add_argument("--dry-run", action="store_true", help="Read reports and roll back queue changes")
    args = parser.parse_args()

    run_backfill(args.user_id, args.job_id, args.dry_run)


if __name__ == "__main__":
    main()
