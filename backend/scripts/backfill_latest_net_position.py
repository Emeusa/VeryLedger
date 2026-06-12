import argparse
import json
import sys
import uuid
from pathlib import Path

import boto3
from botocore.config import Config
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import settings
from app.models.statement import JobStatus, StatementJob
from app.services.report_metrics_service import extract_latest_net_position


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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Backfill statement_jobs.latest_net_position from stored JSON reports."
    )
    parser.add_argument("--user-id", default=None)
    parser.add_argument("--job-id", default=None)
    parser.add_argument("--limit", type=int, default=500)
    args = parser.parse_args()

    sync_db_url = settings.database_url.replace("postgresql+asyncpg://", "postgresql://")
    engine = create_engine(sync_db_url, pool_pre_ping=True)
    session = sessionmaker(bind=engine)()
    s3 = _storage_client()

    try:
        query = session.query(StatementJob).filter(
            StatementJob.status == JobStatus.COMPLETED,
            StatementJob.json_report_key.isnot(None),
        )
        if args.user_id:
            query = query.filter(StatementJob.user_id == args.user_id)
        if args.job_id:
            query = query.filter(StatementJob.id == uuid.UUID(args.job_id))

        jobs = query.order_by(StatementJob.completed_at.desc()).limit(args.limit).all()
        updated = 0
        skipped = 0

        for job in jobs:
            try:
                response = s3.get_object(
                    Bucket=settings.storage_bucket_name,
                    Key=job.json_report_key,
                )
                report = json.loads(response["Body"].read().decode("utf-8"))
                job.latest_net_position = extract_latest_net_position(report)
                updated += 1
            except Exception as exc:
                skipped += 1
                print(f"Skipped {job.id}: {type(exc).__name__}")

        session.commit()
        print(f"Backfill complete. Updated={updated} Skipped={skipped}")
        return 0
    finally:
        session.close()
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
