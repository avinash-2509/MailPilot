import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import delete, select

from ..dependencies import CurrentUser, DB
from ..models import ChatMessage, ChatSession
from ..services.rag import answer

router = APIRouter(prefix="/chat", tags=["AI Assistant"])


class MessageIn(BaseModel): question: str = Field(min_length=1, max_length=4000)


async def owned_session(db, user_id, session_id):
    try: sid = uuid.UUID(str(session_id))
    except ValueError: raise HTTPException(404, "Conversation not found")
    item = await db.scalar(select(ChatSession).where(ChatSession.id == sid, ChatSession.user_id == user_id))
    if not item: raise HTTPException(404, "Conversation not found")
    return item


@router.post("/sessions")
async def create_session(user: CurrentUser, db: DB):
    item = ChatSession(user_id=user.id); db.add(item); await db.commit(); await db.refresh(item); return item


@router.get("/sessions")
async def sessions(user: CurrentUser, db: DB): return (await db.scalars(select(ChatSession).where(ChatSession.user_id == user.id).order_by(ChatSession.updated_at.desc()))).all()


@router.get("/sessions/{session_id}")
async def session(session_id: str, user: CurrentUser, db: DB):
    item = await owned_session(db, user.id, session_id); messages = (await db.scalars(select(ChatMessage).where(ChatMessage.session_id == item.id).order_by(ChatMessage.created_at))).all(); return {"session": item, "messages": messages}


@router.post("/sessions/{session_id}/messages")
async def message(session_id: str, payload: MessageIn, user: CurrentUser, db: DB):
    if not user.ai_processing_consent: raise HTTPException(412, "AI processing consent is required")
    item = await owned_session(db, user.id, session_id); old = (await db.scalars(select(ChatMessage).where(ChatMessage.session_id == item.id).order_by(ChatMessage.created_at).limit(20))).all()
    db.add(ChatMessage(session_id=item.id, role="user", content=payload.question)); response, refs = await answer(str(user.id), payload.question, [{"role": x.role, "content": x.content} for x in old]); assistant = ChatMessage(session_id=item.id, role="assistant", content=response, source_references=refs); db.add(assistant)
    if item.title == "New conversation": item.title = payload.question[:80]
    await db.commit(); await db.refresh(assistant); return assistant


@router.delete("/sessions/{session_id}")
async def remove(session_id: str, user: CurrentUser, db: DB): item = await owned_session(db, user.id, session_id); await db.delete(item); await db.commit(); return {"ok": True}

