import asyncio
from datetime import datetime

from googleapiclient.discovery import build
from sqlalchemy.ext.asyncio import AsyncSession

from .gmail import GmailService


class CalendarService:
    def __init__(self, gmail: GmailService): self.credentials = gmail.credentials
    @classmethod
    async def for_user(cls, db: AsyncSession, user_id): return cls(await GmailService.for_user(db, user_id))
    def _api(self): return build("calendar", "v3", credentials=self.credentials, cache_discovery=False)
    async def events(self, time_min: datetime, time_max: datetime):
        return await asyncio.to_thread(lambda: self._api().events().list(calendarId="primary", timeMin=time_min.isoformat(), timeMax=time_max.isoformat(), singleEvents=True, orderBy="startTime").execute())
    async def create(self, event: dict): return await asyncio.to_thread(lambda: self._api().events().insert(calendarId="primary", body=event).execute())

