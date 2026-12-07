from typing import Literal

from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from ..schemas import ReplyRequest
from ..services.ai import deterministic_priority, generate_reply, understand_email
from .state import EmailAgentState

SIDE_EFFECTS = {"send_reply", "archive_email", "create_calendar_event"}
ALLOWED_ACTIONS = {"no_action", "generate_reply", "generate_followup", "create_task", "check_calendar", "propose_calendar_event", "archive_email", "generate_notification"}


async def fetch_context(state: EmailAgentState) -> dict:
    return {"status": "context_loaded"}


async def understanding_agent(state: EmailAgentState) -> dict:
    result = await understand_email(state["email_subject"], "unknown", state["email_content"])
    priority, rule_reason = deterministic_priority(state["email_content"], result.priority.value)
    return {"summary": result.summary, "category": result.category.value, "priority": priority, "reply_required": result.reply_required, "extracted_tasks": result.action_items, "meeting_details": result.meeting_details.model_dump(), "tool_arguments": {"priority_reason": rule_reason or result.priority_reason}}


async def decision_agent(state: EmailAgentState) -> dict:
    rules = state.get("matched_automation_rules", [])
    action = "no_action"
    if rules:
        requested = [a.get("type") for a in rules[0].get("actions", [])]
        if "generate_reply" in requested and state.get("reply_required"): action = "generate_reply"
        elif "create_task" in requested and state.get("extracted_tasks"): action = "create_task"
        elif "archive_email" in requested: action = "archive_email"
    return {"proposed_action": action if action in ALLOWED_ACTIONS else "no_action", "status": "action_proposed"}


async def retrieve_memory(state: EmailAgentState) -> dict:
    return {"retrieved_memories": state.get("retrieved_memories", [])[:5]}


async def action_agent(state: EmailAgentState) -> dict:
    action = state.get("proposed_action", "no_action")
    if action in {"generate_reply", "generate_followup"}:
        prefs = state.get("user_preferences", {})
        draft = await generate_reply(state["email_subject"], "unknown", state["email_content"], ReplyRequest(tone=prefs.get("writing_tone", "Professional"), length=prefs.get("reply_length", "Short")), prefs)
        return {"draft_reply": draft, "tool_arguments": {**state.get("tool_arguments", {}), "body": draft}, "approval_required": True}
    return {"tool_arguments": {**state.get("tool_arguments", {}), "tasks": state.get("extracted_tasks", [])}, "approval_required": action in SIDE_EFFECTS or action == "propose_calendar_event"}


async def validate_action(state: EmailAgentState) -> dict:
    action = state.get("proposed_action", "no_action")
    if action not in ALLOWED_ACTIONS: return {"error": "Action is not allowlisted", "status": "failed"}
    return {"approval_required": state.get("approval_required", False) or action in SIDE_EFFECTS, "status": "validated"}


async def approval_node(state: EmailAgentState) -> dict:
    decision = interrupt({"workflow_id": state["workflow_id"], "action": state["proposed_action"], "payload": state.get("tool_arguments", {})})
    approved = bool(decision.get("approved")) if isinstance(decision, dict) else bool(decision)
    return {"approval_status": "approved" if approved else "rejected", "status": "approved" if approved else "rejected"}


async def execute_tool(state: EmailAgentState) -> dict:
    # External side effects are executed by the API service after ownership and idempotency checks.
    return {"execution_result": {"authorized": True, "action": state["proposed_action"], "arguments": state.get("tool_arguments", {})}, "status": "ready_for_execution"}


async def save_result(state: EmailAgentState) -> dict:
    return {"status": state.get("status", "completed")}


def route_action(state: EmailAgentState) -> Literal["save_result", "retrieve_memory", "action_agent"]:
    action = state.get("proposed_action")
    if action == "no_action": return "save_result"
    if action in {"generate_reply", "generate_followup"}: return "retrieve_memory"
    return "action_agent"


def route_approval(state: EmailAgentState) -> Literal["approval", "execute_tool", "save_result"]:
    if state.get("error"): return "save_result"
    return "approval" if state.get("approval_required") else "execute_tool"


def route_after_approval(state: EmailAgentState) -> Literal["execute_tool", "save_result"]:
    return "execute_tool" if state.get("approval_status") == "approved" else "save_result"


def build_graph(checkpointer=None):
    graph = StateGraph(EmailAgentState)
    graph.add_node("fetch_context", fetch_context); graph.add_node("understanding_agent", understanding_agent)
    graph.add_node("decision_agent", decision_agent); graph.add_node("retrieve_memory", retrieve_memory)
    graph.add_node("action_agent", action_agent); graph.add_node("validate_action", validate_action)
    graph.add_node("approval", approval_node); graph.add_node("execute_tool", execute_tool); graph.add_node("save_result", save_result)
    graph.add_edge(START, "fetch_context"); graph.add_edge("fetch_context", "understanding_agent"); graph.add_edge("understanding_agent", "decision_agent")
    graph.add_conditional_edges("decision_agent", route_action); graph.add_edge("retrieve_memory", "action_agent"); graph.add_edge("action_agent", "validate_action")
    graph.add_conditional_edges("validate_action", route_approval); graph.add_conditional_edges("approval", route_after_approval)
    graph.add_edge("execute_tool", "save_result"); graph.add_edge("save_result", END)
    return graph.compile(checkpointer=checkpointer)

