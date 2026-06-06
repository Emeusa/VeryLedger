import asyncio
import hashlib
import uuid
from datetime import datetime, timezone
from typing import Optional

import boto3
import structlog
from botocore.config import Config
from botocore.exceptions import ClientError

from app.config import settings

logger = structlog.get_logger()


def get_storage_client():
    """Returns a configured boto3 S3 client for R2 or S3."""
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


def generate_storage_key(
    user_id: str,
    filename: str,
    prefix: str = "statements",
) -> str:
    """
    Generates a secure, unique storage key.
    Format: statements/user_namespace/YYYY/MM/uuid_filename
    Never expose user_id directly in URLs.
    """
    now = datetime.now(timezone.utc)
    unique_id = str(uuid.uuid4())
    user_namespace = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:24]
    # Sanitize filename - remove spaces and special characters
    safe_name = "".join(c if c.isalnum() or c in "._-" else "_" for c in filename)
    safe_name = safe_name[:120] or "statement"
    return f"{prefix}/{user_namespace}/{now.year}/{now.month:02d}/{unique_id}_{safe_name}"


async def upload_file(
    file_bytes: bytes,
    storage_key: str,
    content_type: str,
    metadata: Optional[dict] = None,
) -> bool:
    """
    Upload file bytes to storage.
    Files are stored with server-side encryption.
    Returns True on success, raises exception on failure.
    """
    client = get_storage_client()
    extra_args = {
        "ContentType": content_type,
        "ServerSideEncryption": "AES256",
    }

    if metadata:
        # Metadata values must be strings
        extra_args["Metadata"] = {k: str(v) for k, v in metadata.items()}

    try:
        await asyncio.to_thread(
            client.put_object,
            Bucket=settings.storage_bucket_name,
            Key=storage_key,
            Body=file_bytes,
            **extra_args,
        )
        logger.info("file_uploaded", size=len(file_bytes))
        return True
    except ClientError as e:
        logger.error("upload_failed", error_type=type(e).__name__)
        raise


async def download_file(storage_key: str) -> Optional[bytes]:
    """Download file from storage as bytes."""
    client = get_storage_client()
    try:
        response = await asyncio.to_thread(
            client.get_object,
            Bucket=settings.storage_bucket_name,
            Key=storage_key,
        )
        return await asyncio.to_thread(response["Body"].read)
    except ClientError as e:
        if e.response["Error"]["Code"] == "NoSuchKey":
            logger.warning("file_not_found")
            return None
        logger.error("download_failed", error_type=type(e).__name__)
        raise


async def delete_file(storage_key: str) -> bool:
    """
    Permanently delete a file from storage.
    Called after processing is complete to remove raw statement files.
    This is a GDPR/NDPR compliance requirement.
    """
    client = get_storage_client()
    try:
        await asyncio.to_thread(
            client.delete_object,
            Bucket=settings.storage_bucket_name,
            Key=storage_key,
        )
        logger.info("file_deleted")
        return True
    except ClientError as e:
        logger.error("delete_failed", error_type=type(e).__name__)
        return False


async def generate_presigned_url(
    storage_key: str,
    expiry_seconds: int = 300,
) -> str:
    """
    Generate a temporary pre-signed URL for secure file download.
    Default expiry: 5 minutes. Never expose the raw storage key to clients.
    """
    client = get_storage_client()
    try:
        url = await asyncio.to_thread(
            client.generate_presigned_url,
            "get_object",
            Params={
                "Bucket": settings.storage_bucket_name,
                "Key": storage_key,
            },
            ExpiresIn=expiry_seconds,
        )
        return url
    except ClientError as e:
        logger.error("presigned_url_failed", error_type=type(e).__name__)
        raise


async def delete_user_files(user_id: str, prefix: str = "statements") -> int:
    """
    Delete all files for a user - called on account deletion.
    Returns count of deleted files.
    GDPR/NDPR right to erasure compliance.
    """
    client = get_storage_client()
    deleted_count = 0

    user_namespace = hashlib.sha256(user_id.encode("utf-8")).hexdigest()[:24]
    paginator = client.get_paginator("list_objects_v2")
    pages = paginator.paginate(
        Bucket=settings.storage_bucket_name,
        Prefix=f"{prefix}/{user_namespace}/",
    )

    for page in pages:
        objects = page.get("Contents", [])
        if objects:
            await asyncio.to_thread(
                client.delete_objects,
                Bucket=settings.storage_bucket_name,
                Delete={"Objects": [{"Key": obj["Key"]} for obj in objects]},
            )
            deleted_count += len(objects)

    logger.info("user_files_deleted", count=deleted_count)
    return deleted_count
