from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from .database import SessionLocal
from .models import WorkspaceMembership

ROLE_LEVEL = {"viewer": 1, "operator": 2, "admin": 3, "owner": 4}


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def require_workspace_role(minimum_role: str = "viewer"):
    if minimum_role not in ROLE_LEVEL:
        raise ValueError(f"Unknown role: {minimum_role}")

    def dependency(
        workspace_id: str,
        request: Request,
        db: Session = Depends(get_db),
        # The existing authentication middleware/dependency must set request.state.user.
    ):
        user = getattr(request.state, "user", None)
        user_id = getattr(user, "id", None) if user is not None else None
        if user_id is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")

        membership = db.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == str(workspace_id),
                WorkspaceMembership.user_id == str(user_id),
            )
        )
        if membership is None or membership.role not in ROLE_LEVEL:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace access denied")
        if ROLE_LEVEL[membership.role] < ROLE_LEVEL[minimum_role]:
            raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Insufficient workspace role")
        return {"workspace_id": str(workspace_id), "user_id": str(user_id), "role": membership.role}

    return dependency
