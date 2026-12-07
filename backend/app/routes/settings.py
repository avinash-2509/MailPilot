from fastapi import APIRouter, HTTPException
from sqlalchemy import delete, select

from ..dependencies import CurrentUser, DB
from ..models import ChatMessage, ChatSession, Notification, UserPreference
from ..schemas import PreferenceUpdate
from ..services.vector_store import delete_user_vectors

router = APIRouter(tags=["Settings and memory"])


async def preference(db, user_id):
    item = await db.scalar(select(UserPreference).where(UserPreference.user_id == user_id))
    if not item: item = UserPreference(user_id=user_id); db.add(item); await db.commit(); await db.refresh(item)
    return item


@router.get("/settings/preferences")
async def get_preferences(user: CurrentUser, db: DB): return await preference(db, user.id)


@router.patch("/settings/preferences")
async def update_preferences(payload: PreferenceUpdate, user: CurrentUser, db: DB):
    item = await preference(db, user.id)
    for key, value in payload.model_dump(exclude_unset=True).items(): setattr(item, key, value)
    await db.commit(); await db.refresh(item); return item


@router.get("/memory")
async def memory(user: CurrentUser, db: DB):
    item = await preference(db, user.id); return {"preferences": item, "explanation": "Preferences are stored in PostgreSQL. Historical email chunks are stored in Qdrant and always filtered by your user ID."}


@router.delete("/memory")
async def clear_memory(user: CurrentUser, db: DB):
    try: await delete_user_vectors(str(user.id))
    except Exception as exc: raise HTTPException(503, f"Vector memory service unavailable: {exc}")
    sessions = select(ChatSession.id).where(ChatSession.user_id == user.id); await db.execute(delete(ChatMessage).where(ChatMessage.session_id.in_(sessions))); await db.execute(delete(ChatSession).where(ChatSession.user_id == user.id)); await db.commit(); return {"ok": True}


@router.get("/notifications")
async def notifications(user: CurrentUser, db: DB): return (await db.scalars(select(Notification).where(Notification.user_id == user.id).order_by(Notification.created_at.desc()).limit(100))).all()


@router.patch("/notifications/{notification_id}")
async def read_notification(notification_id: str, user: CurrentUser, db: DB):
    import uuid
    try: nid = uuid.UUID(notification_id)
    except ValueError: raise HTTPException(404, "Notification not found")
    item = await db.scalar(select(Notification).where(Notification.id == nid, Notification.user_id == user.id))
    if not item: raise HTTPException(404, "Notification not found")
    item.is_read = True; await db.commit(); return item

