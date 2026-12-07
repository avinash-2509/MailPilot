from datetime import datetime, timezone

import httpx
from google_auth_oauthlib.flow import Flow
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from ..config import get_settings
from ..models import OAuthCredential, User
from ..security import encrypt_token

SCOPES = [
    "openid", "https://www.googleapis.com/auth/userinfo.email", "https://www.googleapis.com/auth/userinfo.profile",
    "https://www.googleapis.com/auth/gmail.modify", "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events", "https://www.googleapis.com/auth/calendar.readonly",
]


def flow(state: str | None = None) -> Flow:
    settings = get_settings()
    settings.require_google()
    config = {"web": {"client_id": settings.google_client_id, "client_secret": settings.google_client_secret, "auth_uri": "https://accounts.google.com/o/oauth2/auth", "token_uri": "https://oauth2.googleapis.com/token", "redirect_uris": [settings.google_redirect_uri]}}
    instance = Flow.from_client_config(config, scopes=SCOPES, state=state)
    instance.redirect_uri = settings.google_redirect_uri
    return instance


async def upsert_user(db: AsyncSession, credentials) -> User:
    async with httpx.AsyncClient(timeout=15) as client:
        response = await client.get("https://openidconnect.googleapis.com/v1/userinfo", headers={"Authorization": f"Bearer {credentials.token}"})
        response.raise_for_status()
        info = response.json()
    user = await db.scalar(select(User).where(User.google_id == info["sub"]))
    if not user:
        user = User(google_id=info["sub"], email=info["email"], name=info.get("name", info["email"]), profile_picture=info.get("picture"))
        db.add(user)
        await db.flush()
    else:
        user.name, user.email, user.profile_picture = info.get("name", user.name), info["email"], info.get("picture")
    stored = await db.scalar(select(OAuthCredential).where(OAuthCredential.user_id == user.id))
    if not stored:
        stored = OAuthCredential(user_id=user.id, encrypted_access_token="", granted_scopes=[])
        db.add(stored)
    stored.encrypted_access_token = encrypt_token(credentials.token) or ""
    if credentials.refresh_token:
        stored.encrypted_refresh_token = encrypt_token(credentials.refresh_token)
    stored.granted_scopes = list(credentials.scopes or [])
    stored.expires_at = credentials.expiry.replace(tzinfo=timezone.utc) if credentials.expiry and not credentials.expiry.tzinfo else credentials.expiry
    await db.commit()
    await db.refresh(user)
    return user

