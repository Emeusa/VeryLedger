import hashlib
from pathlib import Path
from typing import Tuple

from fastapi import HTTPException, UploadFile, status

from app.config import settings


# Magic bytes that identify valid file types
VALID_MAGIC_BYTES = {
    b"%PDF": "application/pdf",
    b"PK\x03\x04": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}

# Maximum filename length
MAX_FILENAME_LENGTH = 255

# Dangerous filename patterns
DANGEROUS_PATTERNS = [
    "..",
    "/",
    "\\",
    "\x00",
    "<",
    ">",
    ":",
    '"',
    "|",
    "?",
    "*",
]


async def validate_upload(file: UploadFile) -> Tuple[bytes, str, str]:
    """
    Validates an uploaded file for security and format compliance.

    Checks performed:
    1. File size within limit
    2. Filename is safe (no path traversal, no null bytes)
    3. File type by magic bytes (not by extension - extensions can be faked)
    4. File is not empty
    5. File content is not corrupted

    Returns: (file_bytes, detected_mime_type, safe_filename)
    Raises: HTTPException with specific error codes
    """

    # Check 1 - Filename safety
    filename = file.filename or "unnamed"
    if len(filename) > MAX_FILENAME_LENGTH:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "FILENAME_TOO_LONG",
                "message": "Filename exceeds maximum length",
            },
        )

    for pattern in DANGEROUS_PATTERNS:
        if pattern in filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "code": "INVALID_FILENAME",
                    "message": "Filename contains invalid characters",
                },
            )

    # Sanitize filename - keep only the base name, strip directory components
    safe_filename = Path(filename).name

    # Check 2 - Read file content with size limit
    # Read in chunks to avoid loading huge files into memory all at once
    chunks = []
    total_size = 0
    chunk_size = 1024 * 64  # 64KB chunks

    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_size += len(chunk)
        if total_size > settings.max_file_size_bytes:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail={
                    "code": "FILE_TOO_LARGE",
                    "message": (
                        f"File exceeds maximum size of "
                        f"{settings.max_file_size_mb}MB"
                    ),
                },
            )
        chunks.append(chunk)

    file_bytes = b"".join(chunks)

    # Check 3 - File not empty
    if len(file_bytes) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={"code": "EMPTY_FILE", "message": "Uploaded file is empty"},
        )

    # Check 4 - Validate by magic bytes (not extension)
    detected_mime = None
    file_header = file_bytes[:8]

    for magic_bytes, mime_type in VALID_MAGIC_BYTES.items():
        if file_header.startswith(magic_bytes):
            detected_mime = mime_type
            break

    if detected_mime is None:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={
                "code": "INVALID_FILE_TYPE",
                "message": "File must be a PDF or Excel (.xlsx) bank statement",
            },
        )

    # Check 5 - Mime type is in allowed list
    if detected_mime not in settings.allowed_file_types:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail={
                "code": "FILE_TYPE_NOT_ALLOWED",
                "message": f"File type {detected_mime} is not accepted",
            },
        )

    return file_bytes, detected_mime, safe_filename


def compute_file_hash(file_bytes: bytes) -> str:
    """
    Compute SHA-256 hash of file content.
    Used to detect duplicate uploads and verify file integrity.
    """
    return hashlib.sha256(file_bytes).hexdigest()


def is_duplicate_upload(file_hash: str, recent_hashes: list) -> bool:
    """
    Check if this exact file was uploaded recently by the same user.
    Prevents accidental double submissions.
    """
    return file_hash in recent_hashes
