from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        extra="ignore",
        case_sensitive=False
    )

    app_env: str = "development"
    database_url: str = "postgresql+psycopg://massmedia:massmedia@localhost:5432/massmedia"
    redis_url: str = "redis://localhost:6379/0"
    frontend_origin: str = "http://localhost:5173"
    api_base_url: str = "http://localhost:8000"

    admin_username: str = "operator"
    admin_password: str = ""
    default_workspace_id: str = "primary"

    session_secret: str = ""
    session_https_only: bool = False

    token_encryption_key: str = ""
    oauth_state_ttl_seconds: int = 600

    meta_app_id: str = ""
    meta_app_secret: str = ""
    meta_api_version: str = "v27.0"
    meta_redirect_uri: str = "http://localhost:8000/api/oauth/callback"
    meta_scopes: str = "instagram_business_basic,instagram_business_content_publish"

    # S3-compatible storage settings
    aws_access_key_id: str = ""
    aws_secret_access_key: str = ""
    aws_region: str = "us-east-1"

    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_public_endpoint_url: str = ""

    # Signed URL expiry: 6 hours by default
    s3_signed_url_ttl_seconds: int = Field(
        default=21600,
        ge=60,
        le=604800
    )

    max_upload_mb: int = 300
    max_cover_mb: int = 8

    local_media_storage: bool = False
    local_media_dir: str = "/app/media"

    @property
    def meta_configured(self) -> bool:
        return bool(
            self.meta_app_id
            and self.meta_app_secret
            and self.meta_redirect_uri
        )

    @property
    def storage_configured(self) -> bool:
        endpoint_can_sign_publicly = (
            not self.s3_endpoint_url
            or bool(self.s3_public_endpoint_url)
        )

        return bool(
            self.s3_bucket
            and self.aws_access_key_id
            and self.aws_secret_access_key
            and endpoint_can_sign_publicly
        )

    @property
    def local_uploads_configured(self) -> bool:
        return (
            self.app_env == "development"
            and self.local_media_storage
        )

    @property
    def publishing_ready(self) -> bool:
        return (
            self.meta_configured
            and self.storage_configured
            and bool(self.token_encryption_key)
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()