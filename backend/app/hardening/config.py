from functools import lru_cache
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class HardeningSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = Field(alias="DATABASE_URL")
    celery_broker_url: str = Field(default="redis://localhost:6379/1", alias="CELERY_BROKER_URL")
    celery_result_backend: str = Field(default="redis://localhost:6379/2", alias="CELERY_RESULT_BACKEND")

    s3_bucket: str = Field(default="", alias="S3_BUCKET")
    aws_access_key_id: str = Field(default="", alias="AWS_ACCESS_KEY_ID")
    aws_secret_access_key: str = Field(default="", alias="AWS_SECRET_ACCESS_KEY")
    aws_region: str = Field(default="ap-south-1", alias="AWS_REGION")
    s3_public_endpoint_url: str | None = Field(default=None, alias="S3_PUBLIC_ENDPOINT_URL")

    job_lease_seconds: int = Field(default=1800, alias="JOB_LEASE_SECONDS", ge=60, le=86400)
    outbox_lease_seconds: int = Field(default=60, alias="OUTBOX_LEASE_SECONDS", ge=10, le=3600)
    signed_media_url_max_seconds: int = Field(default=900, alias="SIGNED_MEDIA_URL_MAX_SECONDS", ge=60, le=3600)
    max_reel_bytes: int = Field(default=300 * 1024 * 1024, alias="MAX_REEL_BYTES", gt=0)
    max_cover_bytes: int = Field(default=8 * 1024 * 1024, alias="MAX_COVER_BYTES", gt=0)
    metrics_enabled: bool = Field(default=True, alias="METRICS_ENABLED")


@lru_cache(maxsize=1)
def get_settings() -> HardeningSettings:
    return HardeningSettings()


settings = get_settings()
