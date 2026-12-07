import asyncio
from datetime import datetime, timedelta, timezone

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy import select

from ..database import SessionLocal
from ..models import Followup, Notification, Task, User, UserPreference
from .gmail import sync_mailbox

_scheduler: AsyncIOScheduler | None = None
_locks: dict[str, asyncio.Lock] = {}


async def synchronize_users() -> None:
    async with SessionLocal() as db:
        users = (await db.scalars(select(User).join(UserPreference, UserPreference.user_id == User.id).where(UserPreference.auto_sync.is_(True)))).all()
        for user in users:
            lock = _locks.setdefault(str(user.id), asyncio.Lock())
            if lock.locked(): continue
            async with lock:
                try: await sync_mailbox(db, user)
                except Exception: pass


async def monitor_deadlines() -> None:
    async with SessionLocal() as db:
        upcoming = (await db.scalars(select(Task).where(Task.status == "pending", Task.deadline <= datetime.now(timezone.utc) + timedelta(days=1)))).all()
        for task in upcoming:
            db.add(Notification(user_id=task.user_id, notification_type="deadline", title="Deadline approaching", message=task.title))
        due = (await db.scalars(select(Followup).where(Followup.status == "pending", Followup.followup_date <= datetime.now(timezone.utc)))).all()
        for item in due:
            db.add(Notification(user_id=item.user_id, notification_type="followup", title="Follow-up due", message="A tracked conversation is due for follow-up.")); item.status = "due"
        await db.commit()


def start_scheduler(interval: int) -> AsyncIOScheduler:
    global _scheduler
    _scheduler = AsyncIOScheduler(timezone="UTC")
    _scheduler.add_job(synchronize_users, "interval", minutes=interval, id="email-sync", max_instances=1, coalesce=True)
    _scheduler.add_job(monitor_deadlines, "interval", minutes=10, id="deadline-monitor", max_instances=1, coalesce=True)
    _scheduler.start(); return _scheduler


def stop_scheduler() -> None:
    if _scheduler and _scheduler.running: _scheduler.shutdown(wait=False)

