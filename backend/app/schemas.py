from datetime import datetime
from enum import Enum
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Category(str, Enum):
    CAREER = "Career and Recruitment"
    WORK = "Work"
    ACADEMIC = "Academic"
    PERSONAL = "Personal"
    FINANCE = "Finance"
    MEETINGS = "Meetings"
    PROMOTIONAL = "Promotional"
    NOTIFICATIONS = "Notifications"
    OTHER = "Other"


class Priority(str, Enum):
    URGENT = "Urgent"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class MeetingDetails(BaseModel):
    date: str | None = None
    time: str | None = None
    location: str | None = None
    timezone: str | None = None


class EmailUnderstanding(BaseModel):
    summary: str
    category: Category
    category_confidence: float = Field(ge=0, le=1)
    category_reason: str
    priority: Priority
    priority_reason: str
    reply_required: bool
    action_items: list[str] = Field(default_factory=list)
    deadlines: list[str] = Field(default_factory=list)
    meeting_details: MeetingDetails = Field(default_factory=MeetingDetails)


class ReplyRequest(BaseModel):
    tone: Literal["Formal", "Professional", "Friendly", "Casual"] = "Professional"
    length: Literal["Short", "Medium", "Detailed"] = "Short"
    instructions: str = Field("", max_length=2000)


class SendReplyRequest(BaseModel):
    body: str = Field(min_length=1, max_length=100_000)
    confirm: bool


class AutomationAction(BaseModel):
    type: Literal["summarize_email", "classify_email", "generate_reply", "generate_daily_briefing", "create_task", "generate_followup_draft", "check_calendar_availability", "propose_calendar_event", "archive_email"]


class AutomationRuleDraft(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    trigger: dict[str, Any]
    conditions: dict[str, Any] = Field(default_factory=dict)
    actions: list[AutomationAction] = Field(min_length=1)
    require_approval: bool = True
    enabled: bool = False

    @field_validator("trigger")
    @classmethod
    def validate_trigger(cls, value: dict[str, Any]) -> dict[str, Any]:
        allowed = {"new_email", "scheduled_time", "approaching_deadline", "no_reply"}
        if value.get("type") not in allowed:
            raise ValueError(f"Unsupported trigger. Allowed: {', '.join(sorted(allowed))}")
        return value


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class EmailOut(ORMModel):
    id: UUID
    gmail_message_id: str
    gmail_thread_id: str
    sender: str
    sender_name: str | None
    recipients: list[str]
    subject: str
    snippet: str
    received_at: datetime
    category: str
    priority: str
    priority_reason: str | None
    is_read: bool
    is_starred: bool
    has_attachments: bool
    reply_required: bool


class Page(BaseModel):
    items: list[Any]
    page: int
    page_size: int
    total: int


class PreferenceUpdate(BaseModel):
    writing_tone: Literal["Formal", "Professional", "Friendly", "Casual"] | None = None
    reply_length: Literal["Short", "Medium", "Detailed"] | None = None
    email_signature: str | None = Field(None, max_length=5000)
    important_contacts: list[str] | None = None
    important_categories: list[str] | None = None
    timezone: str | None = None
    personalization_enabled: bool | None = None
    auto_sync: bool | None = None
    auto_classify: bool | None = None

