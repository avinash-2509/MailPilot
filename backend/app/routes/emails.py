import base64
import uuid
from email.message import EmailMessage

from fastapi import APIRouter, HTTPException, Query, Response
from sqlalchemy import func, or_, select

from ..dependencies import CurrentUser, DB
from ..models import Email, EmailSummary, UserPreference
from ..schemas import EmailOut, ReplyRequest, SendReplyRequest
from ..services.ai import deterministic_priority, generate_reply, understand_email
from ..services.gmail import GmailService, sync_mailbox
from ..services.vector_store import upsert_email

router = APIRouter(prefix="/emails", tags=["Emails"])


async def owned(db, user_id, email_id) -> Email:
    try: value = uuid.UUID(str(email_id))
    except ValueError: raise HTTPException(404, "Email not found")
    email = await db.scalar(select(Email).where(Email.id == value, Email.user_id == user_id))
    if not email: raise HTTPException(404, "Email not found")
    return email


@router.get("")
async def list_emails(user: CurrentUser, db: DB, page: int = Query(1, ge=1), page_size: int = Query(25, ge=1, le=100), search: str = "", category: str | None = None, priority: str | None = None, read: bool | None = None, mailbox: str = "inbox"):
    conditions = [Email.user_id == user.id]
    if search: conditions.append(or_(Email.subject.ilike(f"%{search}%"), Email.sender.ilike(f"%{search}%"), Email.snippet.ilike(f"%{search}%")))
    if category: conditions.append(Email.category == category)
    if priority: conditions.append(Email.priority == priority)
    if read is not None: conditions.append(Email.is_read == read)
    if mailbox == "unread": conditions.append(Email.is_read.is_(False))
    elif mailbox == "sent": conditions.append(Email.is_sent.is_(True))
    elif mailbox == "important": conditions.append(Email.is_important.is_(True))
    elif mailbox == "archived": conditions.append(Email.is_archived.is_(True))
    total = await db.scalar(select(func.count()).select_from(Email).where(*conditions))
    items = (await db.scalars(select(Email).where(*conditions).order_by(Email.received_at.desc()).offset((page-1)*page_size).limit(page_size))).all()
    return {"items": items, "page": page, "page_size": page_size, "total": total}


@router.get("/{email_id}")
async def get_email(email_id: str, user: CurrentUser, db: DB):
    email = await owned(db, user.id, email_id)
    summary = await db.scalar(select(EmailSummary).where(EmailSummary.email_id == email.id, EmailSummary.user_id == user.id))
    return {"email": email, "summary": summary}


@router.get("/{email_id}/thread")
async def thread(email_id: str, user: CurrentUser, db: DB):
    email = await owned(db, user.id, email_id)
    return (await db.scalars(select(Email).where(Email.user_id == user.id, Email.gmail_thread_id == email.gmail_thread_id).order_by(Email.received_at))).all()


@router.post("/sync")
async def sync(user: CurrentUser, db: DB): return {"new_emails": await sync_mailbox(db, user)}


@router.post("/{email_id}/summarize")
async def summarize(email_id: str, user: CurrentUser, db: DB, regenerate: bool = False):
    if not user.ai_processing_consent: raise HTTPException(412, "AI processing consent is required")
    email = await owned(db, user.id, email_id)
    existing = await db.scalar(select(EmailSummary).where(EmailSummary.email_id == email.id, EmailSummary.user_id == user.id))
    if existing and existing.content_hash == email.content_hash and not regenerate: return existing
    result = await understand_email(email.subject, email.sender, email.body_text)
    email.category = result.category.value; email.category_confidence = result.category_confidence; email.category_reason = result.category_reason
    email.priority, rule_reason = deterministic_priority(email.body_text, result.priority.value); email.priority_reason = rule_reason or result.priority_reason; email.reply_required = result.reply_required; email.processed_status = "processed"
    if not existing: existing = EmailSummary(user_id=user.id, email_id=email.id, summary="", content_hash=email.content_hash or ""); db.add(existing)
    existing.summary = result.summary; existing.action_items = result.action_items; existing.extracted_deadlines = result.deadlines; existing.meeting_details = result.meeting_details.model_dump(); existing.content_hash = email.content_hash or ""
    await db.commit(); await db.refresh(existing)
    try: await upsert_email(str(user.id), str(email.id), email.gmail_thread_id, email.subject, email.sender, email.received_at.isoformat(), email.category, email.body_text)
    except Exception: pass
    return existing


@router.post("/{email_id}/generate-reply")
async def reply(email_id: str, payload: ReplyRequest, user: CurrentUser, db: DB):
    if not user.ai_processing_consent: raise HTTPException(412, "AI processing consent is required")
    email = await owned(db, user.id, email_id); pref = await db.scalar(select(UserPreference).where(UserPreference.user_id == user.id))
    preferences = {"email_signature": pref.email_signature if pref else ""}
    return {"draft": await generate_reply(email.subject, email.sender, email.body_text, payload, preferences)}


def raw_reply(email: Email, body: str, user_email: str) -> str:
    msg = EmailMessage(); msg["To"] = email.sender; msg["From"] = user_email; msg["Subject"] = email.subject if email.subject.lower().startswith("re:") else f"Re: {email.subject}"; msg.set_content(body)
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


@router.post("/{email_id}/send-reply")
async def send_reply(email_id: str, payload: SendReplyRequest, user: CurrentUser, db: DB):
    if not payload.confirm: raise HTTPException(400, "Explicit confirmation is required")
    email = await owned(db, user.id, email_id); service = await GmailService.for_user(db, user.id)
    result = await service.send_raw(raw_reply(email, payload.body, user.email), email.gmail_thread_id)
    return {"status": "sent", "gmail_message_id": result.get("id")}


@router.post("/{email_id}/save-draft")
async def save_draft(email_id: str, payload: SendReplyRequest, user: CurrentUser, db: DB):
    email = await owned(db, user.id, email_id); service = await GmailService.for_user(db, user.id)
    result = await service.send_raw(raw_reply(email, payload.body, user.email), email.gmail_thread_id, draft=True); return {"status": "draft_saved", "draft_id": result.get("id")}


@router.post("/{email_id}/archive")
async def archive(email_id: str, user: CurrentUser, db: DB):
    email = await owned(db, user.id, email_id); await (await GmailService.for_user(db, user.id)).modify_labels(email.gmail_message_id, remove=["INBOX"]); email.is_archived = True; await db.commit(); return {"ok": True}


@router.patch("/{email_id}/read-status")
async def read_status(email_id: str, is_read: bool, user: CurrentUser, db: DB):
    email = await owned(db, user.id, email_id); service = await GmailService.for_user(db, user.id); await service.modify_labels(email.gmail_message_id, remove=["UNREAD"] if is_read else [], add=[] if is_read else ["UNREAD"]); email.is_read = is_read; await db.commit(); return {"ok": True}


@router.patch("/{email_id}/classification")
async def classification(email_id: str, category: str, user: CurrentUser, db: DB):
    email = await owned(db, user.id, email_id); email.category = category; email.category_reason = "Manually corrected by user"; await db.commit(); return {"ok": True}


@router.post("/compose")
async def compose(to: str, subject: str, body: str, confirm: bool, user: CurrentUser, db: DB):
    if not confirm: raise HTTPException(400, "Explicit confirmation is required")
    msg = EmailMessage(); msg["To"] = to; msg["From"] = user.email; msg["Subject"] = subject; msg.set_content(body)
    result = await (await GmailService.for_user(db, user.id)).send_raw(base64.urlsafe_b64encode(msg.as_bytes()).decode()); return {"status": "sent", "gmail_message_id": result.get("id")}


@router.get("/{email_id}/attachments/{attachment_id}")
async def download_attachment(email_id: str, attachment_id: str, user: CurrentUser, db: DB):
    email = await owned(db, user.id, email_id)
    metadata = next((item for item in email.attachments if item.get("id") == attachment_id), None)
    if not metadata:
        raise HTTPException(404, "Attachment not found")
    content = await (await GmailService.for_user(db, user.id)).get_attachment(email.gmail_message_id, attachment_id)
    safe_name = str(metadata.get("name", "attachment")).replace('"', "")
    return Response(content=content, media_type=metadata.get("mime_type") or "application/octet-stream", headers={"Content-Disposition": f'attachment; filename="{safe_name}"', "X-Content-Type-Options": "nosniff"})

