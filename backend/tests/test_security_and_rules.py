import pytest
from pydantic import ValidationError

from app.agents.graph import route_action
from app.schemas import AutomationRuleDraft
from app.security import decrypt_token, encrypt_token, sanitize_email_html
from app.services.ai import deterministic_priority


def test_token_encryption_round_trip():
    encrypted = encrypt_token("secret-token")
    assert encrypted != "secret-token"
    assert decrypt_token(encrypted) == "secret-token"


def test_sanitizes_tracking_and_scripts():
    output = sanitize_email_html('<script>alert(1)</script><img src="https://tracker"><p>Hello</p>')
    assert "<script" not in output and "<img" not in output and "Hello" in output


def test_rule_allowlist_rejects_arbitrary_trigger():
    with pytest.raises(ValidationError):
        AutomationRuleDraft(name="Unsafe", trigger={"type": "run_python"}, actions=[{"type": "generate_reply"}])


def test_rule_allowlist_rejects_arbitrary_action():
    with pytest.raises(ValidationError):
        AutomationRuleDraft(name="Unsafe", trigger={"type": "new_email"}, actions=[{"type": "forward_secrets"}])


def test_priority_policy_raises_tomorrow_deadline():
    priority, reason = deterministic_priority("Please respond tomorrow", "Low")
    assert priority == "High" and reason


def test_graph_routes_reply_through_memory():
    assert route_action({"proposed_action": "generate_reply"}) == "retrieve_memory"
    assert route_action({"proposed_action": "no_action"}) == "save_result"

