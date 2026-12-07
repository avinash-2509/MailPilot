import asyncio
import base64
import hashlib
from datetime import datetime, timezone
from email.header import decode_header, make_header
from email.utils import parseaddr, parsedate_to_datetime
from typing import Any

from google.auth.transport.requests import Request as GoogleRequest
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import Email, OAuthCredential, SyncState, User, now
from ..security import decrypt_token, encrypt_token, sanitize_email_html


def _decode(value: str | None) -> str:
    return str(make_header(decode_header(value or "")))


def _body(payload: dict) -> tuple[str, str | None, list[dict]]:
    text, html, attachments = "", None, []
    def walk(part: dict) -> None:
        nonlocal text, html
        filename = part.get("filename")
        body = part.get("body", {})
        if filename and body.get("attachmentId"):
            attachments.append({"id": body["attachmentId"], "name": filename, "mime_type": part.get("mimeType"), "size": body.get("size", 0)})
        data = body.get("data")
        if data:
            decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4)).decode(errors="replace")
            if part.get("mimeType") == "text/plain": text += decoded
            elif part.get("mimeType") == "text/html": html = sanitize_email_html(decoded)
        for child in part.get("parts", []): walk(child)
    walk(payload)
    if not text and html:
        from bs4 import BeautifulSoup
        text = BeautifulSoup(html, "html.parser").get_text("\n", strip=True)
    return text, html, attachments


class GmailService:
    def __init__(self, credentials: Credentials):
        self.credentials = credentials

    @classmethod
    async def for_user(cls, db: AsyncSession, user_id) -> "GmailService":
        stored = await db.scalar(select(OAuthCredential).where(OAuthCredential.user_id == user_id))
        if not stored:
            raise RuntimeError("Google account is not connected")
        settings = get_settings()
        creds = Credentials(token=decrypt_token(stored.encrypted_access_token), refresh_token=decrypt_token(stored.encrypted_refresh_token), token_uri="https://oauth2.googleapis.com/token", client_id=settings.google_client_id, client_secret=settings.google_client_secret, scopes=stored.granted_scopes)
        if creds.expired and creds.refresh_token:
            await asyncio.to_thread(creds.refresh, GoogleRequest())
            stored.encrypted_access_token = encrypt_token(creds.token) or ""
            stored.expires_at = creds.expiry
            await db.commit()
        return cls(creds)

    async def _call(self, fn):
        return await asyncio.to_thread(fn)

    def _api(self):
        return build("gmail", "v1", credentials=self.credentials, cache_discovery=False)

    async def list_ids(self, query: str = "", page_token: str | None = None, limit: int = 50) -> dict:
        return await self._call(lambda: self._api().users().messages().list(userId="me", q=query or None, pageToken=page_token, maxResults=min(limit, 100)).execute())

    async def get_message(self, message_id: str) -> dict:
        return await self._call(lambda: self._api().users().messages().get(userId="me", id=message_id, format="full").execute())

    async def get_attachment(self, message_id: str, attachment_id: str) -> bytes:
        result = await self._call(lambda: self._api().users().messages().attachments().get(userId="me", messageId=message_id, id=attachment_id).execute())
        data = result.get("data", "")
        return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))

    async def modify_labels(self, message_id: str, add: list[str] | None = None, remove: list[str] | None = None) -> dict:
        return await self._call(lambda: self._api().users().messages().modify(userId="me", id=message_id, body={"addLabelIds": add or [], "removeLabelIds": remove or []}).execute())

    async def send_raw(self, raw: str, thread_id: str | None = None, draft: bool = False) -> dict:
        body = {"message": {"raw": raw, **({"threadId": thread_id} if thread_id else {})}}
        if draft: return await self._call(lambda: self._api().users().drafts().create(userId="me", body=body).execute())
        return await self._call(lambda: self._api().users().messages().send(userId="me", body=body["message"]).execute())


def parse_message(raw: dict, user_id) -> Email:
    headers = {h["name"].lower(): h["value"] for h in raw.get("payload", {}).get("headers", [])}
    sender_name, sender = parseaddr(_decode(headers.get("from")))
    body_text, body_html, attachments = _body(raw.get("payload", {}))
    labels = set(raw.get("labelIds", []))
    try: received = parsedate_to_datetime(headers.get("date", "")).astimezone(timezone.utc)
    except Exception: received = datetime.fromtimestamp(int(raw.get("internalDate", "0")) / 1000, timezone.utc)
    return Email(user_id=user_id, gmail_message_id=raw["id"], gmail_thread_id=raw.get("threadId", raw["id"]), sender=sender, sender_name=sender_name or None, recipients=[x.strip() for x in headers.get("to", "").split(",") if x.strip()], subject=_decode(headers.get("subject")) or "(No subject)", snippet=raw.get("snippet", ""), body_text=body_text, body_html=body_html, received_at=received, is_read="UNREAD" not in labels, is_starred="STARRED" in labels, is_important="IMPORTANT" in labels, is_sent="SENT" in labels, is_archived="INBOX" not in labels and "SENT" not in labels, has_attachments=bool(attachments), attachments=attachments, content_hash=hashlib.sha256(body_text.encode()).hexdigest())


async def sync_mailbox(db: AsyncSession, user: User, limit: int | None = None) -> int:
    service = await GmailService.for_user(db, user.id)
    listing = await service.list_ids(limit=limit or get_settings().initial_email_sync_limit)
    count = 0
    for item in listing.get("messages", []):
        if await db.scalar(select(Email.id).where(Email.user_id == user.id, Email.gmail_message_id == item["id"])): continue
        db.add(parse_message(await service.get_message(item["id"]), user.id)); count += 1
    state = await db.get(SyncState, user.id) or SyncState(user_id=user.id)
    db.add(state); state.last_sync_at = now(); state.sync_status = "success"; state.last_error = None
    await db.commit()
    return count

