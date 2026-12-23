from __future__ import annotations

import tempfile
import uuid
from pathlib import Path
from typing import BinaryIO

import boto3
from boto3.s3.transfer import TransferConfig
from botocore.config import Config

from .config import settings

ALLOWED_TYPES = {
    "reel": {"video/mp4": ".mp4", "video/quicktime": ".mov"},
    "cover": {"image/jpeg": ".jpg"},
}


class StorageConfigurationError(RuntimeError):
    pass


class MediaValidationError(ValueError):
    pass


class S3MediaStorage:
    def __init__(self, s3_client=None):
        if not settings.s3_bucket:
            raise StorageConfigurationError("S3_BUCKET is not configured")
        if s3_client is None:
            kwargs = {
                "region_name": settings.aws_region,
                "config": Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
            }
            if settings.aws_access_key_id and settings.aws_secret_access_key:
                kwargs["aws_access_key_id"] = settings.aws_access_key_id
                kwargs["aws_secret_access_key"] = settings.aws_secret_access_key
            if settings.s3_public_endpoint_url:
                kwargs["endpoint_url"] = settings.s3_public_endpoint_url
            s3_client = boto3.client("s3", **kwargs)
        self.client = s3_client
        self.bucket = settings.s3_bucket

    def upload_stream(
        self,
        *,
        fileobj: BinaryIO,
        filename: str,
        content_type: str,
        media_kind: str,
    ) -> str:
        if media_kind not in ALLOWED_TYPES:
            raise MediaValidationError("media_kind must be 'reel' or 'cover'")
        allowed = ALLOWED_TYPES[media_kind]
        if content_type not in allowed:
            raise MediaValidationError(f"Unsupported {media_kind} content type: {content_type}")

        max_bytes = settings.max_reel_bytes if media_kind == "reel" else settings.max_cover_bytes
        # Spool large uploads to disk so concurrent 300 MB uploads do not consume
        # 300 MB of RAM each. boto3 upload_fileobj performs multipart uploads.
        with tempfile.SpooledTemporaryFile(max_size=8 * 1024 * 1024, mode="w+b") as spool:
            total = 0
            signature = bytearray()
            while True:
                chunk = fileobj.read(1024 * 1024)
                if not chunk:
                    break
                total += len(chunk)
                if total > max_bytes:
                    raise MediaValidationError(f"File exceeds the {max_bytes}-byte limit")
                if len(signature) < 32:
                    signature.extend(chunk[: 32 - len(signature)])
                spool.write(chunk)

            if total == 0:
                raise MediaValidationError("Uploaded file is empty")

            # Basic signature checks prevent trusting only the browser-supplied MIME type.
            if media_kind == "cover" and not bytes(signature).startswith(b"\xff\xd8\xff"):
                raise MediaValidationError("Cover must be a JPEG image")
            if media_kind == "reel" and b"ftyp" not in bytes(signature[:32]):
                raise MediaValidationError("Reel file does not look like an MP4/MOV container")

            ext = allowed[content_type]
            key = f"media/{media_kind}/{uuid.uuid4().hex}{ext}"
            spool.seek(0)
            self.client.upload_fileobj(
                spool,
                self.bucket,
                key,
                ExtraArgs={
                    "ContentType": content_type,
                    "Metadata": {"original-filename": Path(filename).name[:200]},
                    "ServerSideEncryption": "AES256",
                },
                Config=TransferConfig(
                    multipart_threshold=8 * 1024 * 1024,
                    multipart_chunksize=8 * 1024 * 1024,
                    max_concurrency=2,
                    use_threads=True,
                ),
            )
        return key

    def verify_object(self, key: str) -> dict:
        if not key or key.startswith("/") or ".." in Path(key).parts:
            raise MediaValidationError("Invalid object key")
        result = self.client.head_object(Bucket=self.bucket, Key=key)
        return {"content_length": result.get("ContentLength"), "content_type": result.get("ContentType")}

    def create_read_url(self, key: str, *, expires_seconds: int = 600) -> str:
        if not key or key.startswith("/") or ".." in Path(key).parts:
            raise MediaValidationError("Invalid object key")
        expires = min(max(60, expires_seconds), settings.signed_media_url_max_seconds)
        self.verify_object(key)
        return self.client.generate_presigned_url(
            "get_object",
            Params={"Bucket": self.bucket, "Key": key},
            ExpiresIn=expires,
        )

    def delete_object(self, key: str) -> None:
        if not key or key.startswith("/") or ".." in Path(key).parts:
            raise MediaValidationError("Invalid object key")
        self.client.delete_object(Bucket=self.bucket, Key=key)
