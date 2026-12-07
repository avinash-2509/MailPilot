from fastapi import APIRouter

from . import approvals, auth, automations, calendar, chat, dashboard, emails, settings, tasks

api = APIRouter(prefix="/api")
for router in (auth.router, dashboard.router, emails.router, chat.router, automations.router, approvals.router, tasks.router, calendar.router, settings.router):
    api.include_router(router)

