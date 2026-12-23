from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=1, max_length=256)


class AccountOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    username: str
    full_name: str | None
    profile_picture_url: str | None
    account_type: str
    niche: str | None
    followers_count: int | None
    status: str
    last_error: str | None
    token_expires_at: datetime


class CampaignCreate(BaseModel):
    name: str = Field(min_length=1, max_length=180)
    caption: str = Field(default="", max_length=2200)
    video_asset_id: UUID
    cover_asset_id: UUID | None = None
    account_ids: list[UUID] = Field(default_factory=list, max_length=1000)
    scheduled_at: datetime | None = None
    save_as_draft: bool = False
    publishing_authorized: bool = False

    @field_validator("account_ids")
    @classmethod
    def unique_accounts(cls, values):
        if len(values) != len(set(values)):
            raise ValueError("An account can only be selected once per campaign")
        return values


class PublishDraftRequest(BaseModel):
    publishing_authorized: bool = False


class CampaignOut(BaseModel):
    id: UUID
    name: str
    caption: str
    status: str
    scheduled_at: datetime | None
    created_at: datetime
    account_count: int
    published_count: int
    account_ids: list[str] = Field(default_factory=list)
    video_asset_id: UUID | None = None
    cover_asset_id: UUID | None = None
    video_filename: str | None = None
    cover_filename: str | None = None


class JobAccountOut(BaseModel):
    id: UUID
    username: str
    full_name: str | None
    niche: str | None
    profile_picture_url: str | None


class QueueJobOut(BaseModel):
    id: UUID
    campaign_id: UUID
    campaign_name: str
    account: JobAccountOut
    status: str
    scheduled_at: datetime | None
    published_media_id: str | None
    error_code: str | None
    error_message: str | None
    attempts: int
    retry_count: int
    created_at: datetime
    updated_at: datetime


class ResolveJobRequest(BaseModel):
    published: bool
    published_media_id: str | None = None

    @field_validator("published_media_id")
    @classmethod
    def media_id_if_published(cls, value, info):
        if info.data.get("published") and not value:
            raise ValueError("Provide the media ID when confirming a published post")
        return value
