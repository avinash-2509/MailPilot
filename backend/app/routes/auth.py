import secrets

import httpx
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import delete, select

from ..config import get_settings
from ..dependencies import CurrentUser, DB
from ..models import OAuthCredential
from ..services.google_auth import flow, upsert_user
from ..services.vector_store import delete_user_vectors

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.get("/google")
async def google_login(request: Request):
    state = secrets.token_urlsafe(32); request.session["oauth_state"] = state
    url, _ = flow(state).authorization_url(access_type="offline", include_granted_scopes="true", prompt="consent")
    return RedirectResponse(url)


@router.get("/google/callback")
async def google_callback(request: Request, db: DB, code: str, state: str):
    if not secrets.compare_digest(state, request.session.pop("oauth_state", "")):
        raise HTTPException(400, "Invalid OAuth state")
    oauth = flow(state); oauth.fetch_token(code=code)
    user = await upsert_user(db, oauth.credentials); request.session["user_id"] = str(user.id)
    return RedirectResponse(f"{get_settings().frontend_url}/dashboard")


@router.get("/me")
async def me(user: CurrentUser, db: DB):
    cred = await db.scalar(select(OAuthCredential).where(OAuthCredential.user_id == user.id))
    scopes = cred.granted_scopes if cred else []
    return {"id": user.id, "name": user.name, "email": user.email, "profile_picture": user.profile_picture, "ai_processing_consent": user.ai_processing_consent, "gmail_connected": bool(cred), "calendar_connected": any("calendar" in s for s in scopes)}


@router.post("/consent")
async def consent(enabled: bool, user: CurrentUser, db: DB):
    user.ai_processing_consent = enabled; await db.commit(); return {"ai_processing_consent": enabled}


@router.post("/logout")
async def logout(request: Request): request.session.clear(); return {"ok": True}


@router.post("/disconnect")
async def disconnect(request: Request, user: CurrentUser, db: DB):
    credential = await db.scalar(select(OAuthCredential).where(OAuthCredential.user_id == user.id))
    if credential:
        from ..security import decrypt_token
        token = decrypt_token(credential.encrypted_access_token)
        if token:
            async with httpx.AsyncClient() as client:
                try: await client.post("https://oauth2.googleapis.com/revoke", params={"token": token})
                except httpx.HTTPError: pass
        await db.delete(credential); await db.commit()
    try: await delete_user_vectors(str(user.id))
    except Exception: pass
    request.session.clear(); return {"ok": True}

