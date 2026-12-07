import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from ..dependencies import CurrentUser, DB
from ..models import Approval
from ..services.workflows import runtime

router = APIRouter(prefix="/approvals", tags=["Approvals"])


async def owned(db, user_id, approval_id):
    try: aid = uuid.UUID(str(approval_id))
    except ValueError: raise HTTPException(404, "Approval not found")
    item = await db.scalar(select(Approval).where(Approval.id == aid, Approval.user_id == user_id))
    if not item: raise HTTPException(404, "Approval not found")
    return item


@router.get("")
async def approvals(user: CurrentUser, db: DB): return (await db.scalars(select(Approval).where(Approval.user_id == user.id).order_by(Approval.created_at.desc()))).all()


@router.get("/{approval_id}")
async def approval(approval_id: str, user: CurrentUser, db: DB): return await owned(db, user.id, approval_id)


async def resolve(approval_id, approved, user, db):
    item = await owned(db, user.id, approval_id)
    if item.approval_status != "pending": raise HTTPException(409, "Approval is already resolved")
    result = await runtime.resume(item.graph_thread_id, approved); item.approval_status = "approved" if approved else "rejected"; item.resolved_at = datetime.now(timezone.utc); await db.commit(); return {"approval": item, "workflow": result}


@router.post("/{approval_id}/approve")
async def approve(approval_id: str, user: CurrentUser, db: DB): return await resolve(approval_id, True, user, db)


@router.post("/{approval_id}/reject")
async def reject(approval_id: str, user: CurrentUser, db: DB): return await resolve(approval_id, False, user, db)

