from typing import Any, TypedDict


class EmailAgentState(TypedDict, total=False):
    user_id: str
    workflow_id: str
    email_id: str
    thread_id: str
    email_subject: str
    email_content: str
    conversation_context: list[dict[str, Any]]
    category: str
    priority: str
    summary: str
    reply_required: bool
    extracted_tasks: list[str]
    meeting_details: dict[str, Any]
    user_preferences: dict[str, Any]
    matched_automation_rules: list[dict[str, Any]]
    retrieved_memories: list[dict[str, Any]]
    proposed_action: str
    tool_arguments: dict[str, Any]
    draft_reply: str
    approval_required: bool
    approval_status: str
    execution_result: dict[str, Any]
    error: str
    status: str

