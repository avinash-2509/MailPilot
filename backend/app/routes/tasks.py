import uuid
from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..dependencies import CurrentUser, DB
from ..models import Followup, Task

router = APIRouter(tags=["Tasks and follow-ups"])


class TaskIn(BaseModel):
    title: str = Field(min_length=1, max_length=255); description: str = ""; deadline: datetime | None = None; priority: str = "Medium"; status: str = "pending"; source_email_id: uuid.UUID | None = None


class FollowupIn(BaseModel):
    gmail_thread_id: str; source_email_id: uuid.UUID | None = None; followup_date: datetime; max_attempts: int = Field(3, ge=1, le=10); status: str = "pending"


async def owned(db, model, user_id, item_id):
    try: iid = uuid.UUID(str(item_id))
    except ValueError: raise HTTPException(404, "Item not found")
    item = await db.scalar(select(model).where(model.id == iid, model.user_id == user_id))
    if not item: raise HTTPException(404, "Item not found")
    return item


@router.get("/tasks")
async def tasks(user: CurrentUser, db: DB): return (await db.scalars(select(Task).where(Task.user_id == user.id).order_by(Task.deadline.asc().nullslast()))).all()


@router.post("/tasks")
async def create_task(payload: TaskIn, user: CurrentUser, db: DB): item = Task(user_id=user.id, **payload.model_dump()); db.add(item); await db.commit(); await db.refresh(item); return item


@router.patch("/tasks/{item_id}")
async def update_task(item_id: str, payload: TaskIn, user: CurrentUser, db: DB):
    item = await owned(db, Task, user.id, item_id)
    for k, v in payload.model_dump().items(): setattr(item, k, v)
    await db.commit(); return item


@router.delete("/tasks/{item_id}")
async def delete_task(item_id: str, user: CurrentUser, db: DB): item = await owned(db, Task, user.id, item_id); await db.delete(item); await db.commit(); return {"ok": True}


@router.get("/followups")
async def followups(user: CurrentUser, db: DB): return (await db.scalars(select(Followup).where(Followup.user_id == user.id).order_by(Followup.followup_date))).all()


@router.post("/followups")
async def create_followup(payload: FollowupIn, user: CurrentUser, db: DB): item = Followup(user_id=user.id, **payload.model_dump()); db.add(item); await db.commit(); await db.refresh(item); return item


@router.patch("/followups/{item_id}")
async def update_followup(item_id: str, payload: FollowupIn, user: CurrentUser, db: DB):
    item = await owned(db, Followup, user.id, item_id)
    for k, v in payload.model_dump().items(): setattr(item, k, v)
    await db.commit(); return item


@router.delete("/followups/{item_id}")
async def delete_followup(item_id: str, user: CurrentUser, db: DB): item = await owned(db, Followup, user.id, item_id); await db.delete(item); await db.commit(); return {"ok": True}

