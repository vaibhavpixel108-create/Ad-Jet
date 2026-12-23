import logging
import uuid

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    UploadFile,
)

from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import MediaAsset
from app.security import require_workspace
from app.storage import (
    delete_media_object,
    save_upload,
)


logger = logging.getLogger("massmedia.assets")

router = APIRouter(
    prefix="/api/assets",
    tags=["media assets"]
)


@router.post("", status_code=201)
async def upload_asset(
    file: UploadFile = File(...),

    kind: str = Query(
        ...,
        pattern="^(video|cover)$"
    ),

    workspace_id: str = Depends(require_workspace),

    db: Session = Depends(get_db),
):

    stored = await save_upload(
        file,
        workspace_id,
        kind
    )

    asset = MediaAsset(
        id=uuid.uuid4(),

        workspace_id=workspace_id,

        kind=kind,

        original_filename=stored["filename"],

        content_type=stored["content_type"],

        size_bytes=stored["size_bytes"],

        storage_key=stored["key"],
    )

    db.add(asset)

    try:

        db.commit()

    except SQLAlchemyError as exc:

        db.rollback()

        cleanup_succeeded = delete_media_object(
            stored["key"]
        )

        logger.exception(
            "Could not save media metadata; "
            "storage cleanup succeeded=%s",
            cleanup_succeeded
        )

        raise HTTPException(
            status_code=503,
            detail=(
                "The media was uploaded but its database "
                "record could not be saved. Please retry."
            )
        ) from exc

    db.refresh(asset)

    return {
        "id": asset.id,
        "kind": asset.kind,
        "filename": asset.original_filename,
        "content_type": asset.content_type,
        "size_bytes": asset.size_bytes,
    }