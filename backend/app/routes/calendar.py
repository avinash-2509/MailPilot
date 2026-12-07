from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from ..dependencies import CurrentUser, DB
from ..services.calendar import CalendarService

router = APIRouter(prefix="/calendar", tags=["Calendar"])


class Window(BaseModel): start: datetime; end: datetime
class EventProposal(Window): title: str = Field(min_length=1, max_length=255); description: str = ""; timezone: str = "UTC"


@router.get("/events")
async def events(user: CurrentUser, db: DB, days: int = 14):
    start = datetime.now(timezone.utc); service = await CalendarService.for_user(db, user.id); result = await service.events(start, start + timedelta(days=min(days, 90))); return result.get("items", [])


@router.post("/check-availability")
async def availability(payload: Window, user: CurrentUser, db: DB):
    if payload.end <= payload.start: raise HTTPException(400, "End time must be after start time")
    result = await (await CalendarService.for_user(db, user.id)).events(payload.start, payload.end); conflicts = result.get("items", []); return {"available": not conflicts, "conflicts": conflicts}


@router.post("/propose-event")
async def propose(payload: EventProposal, user: CurrentUser):
    return {"status": "approval_required", "proposal": payload.model_dump(mode="json"), "message": "Event creation requires approval through the workflow."}

