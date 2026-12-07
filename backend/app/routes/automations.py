import uuid

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

from ..dependencies import CurrentUser, DB
from ..models import AutomationRule, AutomationRun
from ..schemas import AutomationRuleDraft
from ..services.ai import generate_rule

router = APIRouter(prefix="/automations", tags=["Automations"])


class Instruction(BaseModel): instruction: str = Field(min_length=10, max_length=4000)


async def owned(db, user_id, rule_id):
    try: rid = uuid.UUID(str(rule_id))
    except ValueError: raise HTTPException(404, "Automation not found")
    item = await db.scalar(select(AutomationRule).where(AutomationRule.id == rid, AutomationRule.user_id == user_id))
    if not item: raise HTTPException(404, "Automation not found")
    return item


@router.post("/generate")
async def generate(payload: Instruction, user: CurrentUser):
    if not user.ai_processing_consent: raise HTTPException(412, "AI processing consent is required")
    return await generate_rule(payload.instruction)


@router.post("")
async def create(payload: AutomationRuleDraft, user: CurrentUser, db: DB):
    item = AutomationRule(user_id=user.id, name=payload.name, natural_language_instruction="Confirmed structured rule", trigger_config=payload.trigger, conditions=payload.conditions, actions=[a.model_dump() for a in payload.actions], require_approval=payload.require_approval, enabled=payload.enabled); db.add(item); await db.commit(); await db.refresh(item); return item


@router.get("")
async def list_rules(user: CurrentUser, db: DB): return (await db.scalars(select(AutomationRule).where(AutomationRule.user_id == user.id).order_by(AutomationRule.created_at.desc()))).all()


@router.get("/{rule_id}")
async def get_rule(rule_id: str, user: CurrentUser, db: DB): return await owned(db, user.id, rule_id)


@router.patch("/{rule_id}")
async def update(rule_id: str, payload: AutomationRuleDraft, user: CurrentUser, db: DB):
    item = await owned(db, user.id, rule_id)
    for key, value in {"name": payload.name, "trigger_config": payload.trigger, "conditions": payload.conditions, "actions": [a.model_dump() for a in payload.actions], "require_approval": payload.require_approval, "enabled": payload.enabled}.items(): setattr(item, key, value)
    await db.commit(); return item


@router.delete("/{rule_id}")
async def remove(rule_id: str, user: CurrentUser, db: DB): item = await owned(db, user.id, rule_id); await db.delete(item); await db.commit(); return {"ok": True}


@router.get("/{rule_id}/history")
async def history(rule_id: str, user: CurrentUser, db: DB):
    item = await owned(db, user.id, rule_id); return (await db.scalars(select(AutomationRun).where(AutomationRun.user_id == user.id, AutomationRun.automation_rule_id == item.id).order_by(AutomationRun.started_at.desc()))).all()

