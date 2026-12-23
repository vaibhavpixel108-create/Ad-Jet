from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import InstagramAccount
from app.schemas import AccountOut
from app.security import encrypt_token, require_workspace

router = APIRouter(prefix="/api/accounts", tags=["accounts"])


@router.get("")
def list_accounts(workspace_id: str = Depends(require_workspace), db: Session = Depends(get_db), limit: int = Query(1000, ge=1, le=1000), offset: int = Query(0, ge=0)):
    query = select(InstagramAccount).where(InstagramAccount.workspace_id == workspace_id, InstagramAccount.status != "disconnected").order_by(InstagramAccount.username).offset(offset).limit(limit)
    items = [AccountOut.model_validate(a).model_dump(mode="json") for a in db.scalars(query)]
    total = db.scalar(select(func.count()).select_from(InstagramAccount).where(InstagramAccount.workspace_id == workspace_id, InstagramAccount.status != "disconnected")) or 0
    return {"items": items, "total": total, "limit": limit, "offset": offset}


@router.patch("/{account_id}")
def update_account(account_id: UUID, body: dict, workspace_id: str = Depends(require_workspace), db: Session = Depends(get_db)):
    account = db.scalar(select(InstagramAccount).where(InstagramAccount.id == account_id, InstagramAccount.workspace_id == workspace_id))
    if account is None:
        raise HTTPException(404, "Account not found.")
    if "niche" in body:
        niche = body["niche"]
        if niche is not None and (not isinstance(niche, str) or len(niche) > 100):
            raise HTTPException(422, "Niche must be 100 characters or fewer.")
        account.niche = niche.strip() if isinstance(niche, str) and niche.strip() else None
    db.commit()
    return AccountOut.model_validate(account)


@router.delete("/{account_id}", status_code=204)
def disconnect_account(account_id: UUID, workspace_id: str = Depends(require_workspace), db: Session = Depends(get_db)):
    account = db.scalar(select(InstagramAccount).where(InstagramAccount.id == account_id, InstagramAccount.workspace_id == workspace_id))
    if account is None:
        raise HTTPException(404, "Account not found.")
    account.status = "disconnected"
    account.access_token_encrypted = encrypt_token("")
    db.commit()
