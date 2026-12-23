"""Media storage helpers for local development and S3-compatible production storage."""

from __future__ import annotations

import logging
import re
import uuid
from pathlib import Path
from typing import BinaryIO

import boto3
from boto3.s3.transfer import TransferConfig
from botocore.config import Config as BotoConfig
from fastapi import HTTPException, UploadFile, status
from starlette.concurrency import run_in_threadpool

from app.config import settings


logger = logging.getLogger("massmedia.storage")


_ALLOWED_UPLOADS = {
    "video": {
        ".mp4": "video/mp4",
        ".mov": "video/quicktime",
    },
    "cover": {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    },
}

_WORKSPACE_ID_RE = re.compile(
    r"^[A-Za-z0-9_-]{1,80}$"
)


# Multipart transfer configuration.
_S3_TRANSFER_CONFIG = TransferConfig(
    multipart_threshold=16 * 1024 * 1024,
    multipart_chunksize=16 * 1024 * 1024,
    max_concurrency=3,
    max_io_queue=20,
    io_chunksize=1024 * 1024,
    use_threads=True,
)


def _client(*, external: bool = False):

    endpoint = (
        settings.s3_public_endpoint_url
        if external
        else settings.s3_endpoint_url
    )

    return boto3.client(
        "s3",

        endpoint_url=endpoint or None,

        region_name=settings.aws_region,

        aws_access_key_id=(
            settings.aws_access_key_id or None
        ),

        aws_secret_access_key=(
            settings.aws_secret_access_key or None
        ),

        config=BotoConfig(
            signature_version="s3v4",

            s3={
                "addressing_style": (
                    "virtual" if not endpoint else "path"
                )
            },

            retries={
                "max_attempts": 5,
                "mode": "standard",
            },

            connect_timeout=10,
            read_timeout=120,
            max_pool_connections=20,
        ),
    )


def ensure_storage() -> None:

    if not settings.storage_configured:

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Cloud media storage is not configured. "
                "Configure an S3-compatible bucket before live publishing."
            ),
        )


def _safe_local_path(key: str) -> Path:

    if not key.startswith("local:"):
        raise ValueError("Not a local media key.")

    root = Path(
        settings.local_media_dir
    ).resolve()

    relative_key = key.removeprefix("local:")

    destination = (
        root / relative_key
    ).resolve()

    if root not in destination.parents:

        raise ValueError(
            "Media key resolves outside the configured media directory."
        )

    return destination


def _write_local_file(
    source: BinaryIO,
    destination: Path
) -> None:

    destination.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    source.seek(0)

    with destination.open("wb") as output:

        while chunk := source.read(1024 * 1024):

            output.write(chunk)


def _upload_s3_file(
    source: BinaryIO,
    key: str,
    content_type: str
) -> None:

    source.seek(0)

    _client().upload_fileobj(
        source,
        settings.s3_bucket,
        key,

        ExtraArgs={
            "ContentType": content_type
        },

        Config=_S3_TRANSFER_CONFIG,
    )


async def save_upload(
    file: UploadFile,
    workspace_id: str,
    kind: str
) -> dict:
    """
    Validate and store a video/cover.
    Return metadata for the MediaAsset database record.
    """

    if not _WORKSPACE_ID_RE.fullmatch(workspace_id or ""):

        raise HTTPException(
            status_code=400,
            detail="Invalid workspace identifier."
        )

    if kind not in _ALLOWED_UPLOADS:

        raise HTTPException(
            status_code=415,
            detail=f"Unsupported media kind: {kind}."
        )

    # Normalize Windows and POSIX path separators.
    original_name = (
        file.filename or "upload"
    ).replace("\\", "/")

    filename = (
        Path(original_name).name[:255]
        or "upload"
    )

    extension = Path(filename).suffix.lower()

    if extension not in _ALLOWED_UPLOADS[kind]:

        raise HTTPException(
            status_code=415,
            detail=f"Unsupported {kind} format."
        )

    content_type = _ALLOWED_UPLOADS[kind][extension]

    if file.content_type not in {
        content_type,
        "application/octet-stream"
    }:

        raise HTTPException(
            status_code=415,
            detail=(
                "The file content type does not match its extension."
            )
        )

    try:

        file.file.seek(0, 2)

        size_bytes = file.file.tell()

        file.file.seek(0)

    except OSError as exc:

        raise HTTPException(
            status_code=400,
            detail="The uploaded file could not be read."
        ) from exc

    max_mb = (
        settings.max_upload_mb
        if kind == "video"
        else settings.max_cover_mb
    )

    if size_bytes <= 0 or size_bytes > max_mb * 1024 * 1024:

        raise HTTPException(
            status_code=413,
            detail=(
                f"{kind.title()} upload must be no larger "
                f"than {max_mb} MB."
            )
        )

    key = (
        f"{workspace_id}/{kind}/"
        f"{uuid.uuid4().hex}{extension}"
    )

    # LOCAL DEVELOPMENT STORAGE
    if not settings.storage_configured:

        if not settings.local_uploads_configured:
            ensure_storage()

        key = (
            f"local:{workspace_id}/{kind}/"
            f"{uuid.uuid4().hex}{extension}"
        )

        try:

            destination = _safe_local_path(key)

            await run_in_threadpool(
                _write_local_file,
                file.file,
                destination
            )

        except (OSError, ValueError) as exc:

            logger.exception(
                "Local media write failed for workspace %s",
                workspace_id
            )

            raise HTTPException(
                status_code=503,
                detail=(
                    "The media could not be stored "
                    "in local development storage."
                )
            ) from exc

    # CLOUD STORAGE
    else:

        try:

            await run_in_threadpool(
                _upload_s3_file,
                file.file,
                key,
                content_type
            )

        except Exception as exc:

            logger.exception(
                "Object storage upload failed for workspace %s",
                workspace_id
            )

            raise HTTPException(
                status_code=503,
                detail=(
                    "The media could not be stored. "
                    "Check the object storage connection."
                )
            ) from exc

    return {
        "key": key,
        "filename": filename,
        "content_type": content_type,
        "size_bytes": size_bytes,
    }


def delete_media_object(key: str) -> bool:
    """
    Best-effort deletion used when the database
    record cannot be saved after uploading media.
    """

    if not key:
        return False

    try:

        if key.startswith("local:"):

            path = _safe_local_path(key)

            path.unlink(missing_ok=True)

            return True

        if not settings.storage_configured:

            logger.warning(
                "Cannot delete cloud object because storage is not configured: %s",
                key
            )

            return False

        _client().delete_object(
            Bucket=settings.s3_bucket,
            Key=key
        )

        return True

    except Exception:

        logger.exception(
            "Could not clean up media object %s",
            key
        )

        return False


def signed_media_url(key: str) -> str:
    """
    Create a temporary HTTPS URL for Meta
    to fetch privately stored publishing media.
    """

    if key.startswith("local:"):

        raise RuntimeError(
            "Local development media cannot be used for live publishing. "
            "Configure S3-compatible storage."
        )

    ensure_storage()

    expires_in = settings.s3_signed_url_ttl_seconds

    if not 60 <= expires_in <= 604800:

        raise RuntimeError(
            "S3_SIGNED_URL_TTL_SECONDS must be between "
            "60 and 604800 seconds."
        )

    try:

        return _client(external=True).generate_presigned_url(
            "get_object",

            Params={
                "Bucket": settings.s3_bucket,
                "Key": key,
            },

            ExpiresIn=expires_in,
        )

    except Exception as exc:

        logger.exception(
            "Could not create a signed media URL"
        )

        raise RuntimeError(
            "Could not create a signed HTTPS media URL. "
            "Verify the S3 public endpoint configuration."
        ) from exc