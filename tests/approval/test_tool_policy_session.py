"""Chat-wide human approval for a group of tools, without a permanent grant."""

import os
from pathlib import Path

import pytest

from approval import gate as approval
from approval.tool_policy import explain_tool_call, tool_policy_block


@pytest.fixture
def session_policy(monkeypatch):
    Path(os.environ["HERMES_HOME"], "config.yaml").write_text(
        'approvals:\n  tools:\n    "mcp__chrome_devtools__*": ask-session\n', encoding="utf-8")
    session = ["first-chat"]
    monkeypatch.setattr(approval, "get_current_session_key", lambda default="default": session[0])
    yield session
    approval.clear_session("first-chat")
    approval.clear_session("second-chat")


def test_session_choice_covers_different_tools_and_arguments_only_in_this_chat(session_policy, monkeypatch):
    prompts = []
    monkeypatch.setattr(approval, "_is_interactive_cli", lambda: True)
    monkeypatch.setattr(approval, "prompt_dangerous_approval",
                        lambda command, *_a, **kw: prompts.append((command, kw["allow_permanent"])) or "session")
    assert tool_policy_block("mcp__chrome_devtools__list_pages", {}) is None
    assert tool_policy_block("mcp__chrome_devtools__click", {"uid": "1"}) is None
    assert tool_policy_block("mcp__chrome_devtools__click", {"uid": "2"}) is None
    assert prompts == [('Tools matching "mcp__chrome_devtools__*"', False)]
    session_policy[0] = "second-chat"
    assert tool_policy_block("mcp__chrome_devtools__list_pages", {}) is None
    assert len(prompts) == 2


def test_once_does_not_approve_whole_chat(session_policy, monkeypatch):
    prompts = []
    monkeypatch.setattr(approval, "_is_interactive_cli", lambda: True)
    monkeypatch.setattr(approval, "prompt_dangerous_approval",
                        lambda *_a, **_kw: prompts.append(1) or "once")
    assert tool_policy_block("mcp__chrome_devtools__list_pages", {}) is None
    assert tool_policy_block("mcp__chrome_devtools__click", {"uid": "1"}) is None
    assert len(prompts) == 2


def test_older_always_answer_is_confined_to_this_chat(session_policy, monkeypatch):
    monkeypatch.setattr(approval, "_is_interactive_cli", lambda: True)
    monkeypatch.setattr(approval, "prompt_dangerous_approval", lambda *_a, **_kw: "always")
    assert tool_policy_block("mcp__chrome_devtools__list_pages", {}) is None
    session_policy[0] = "second-chat"
    monkeypatch.setattr(approval, "_is_interactive_cli", lambda: False)
    assert "BLOCKED" in tool_policy_block("mcp__chrome_devtools__list_pages", {})


def test_session_rule_rejects_unattended_even_with_yolo_or_mode_off(session_policy, monkeypatch):
    monkeypatch.setattr(approval, "_is_interactive_cli", lambda: False)
    monkeypatch.setattr(approval, "_yolo_active", lambda: True)
    monkeypatch.setattr(approval.approval_context, "_get_approval_mode", lambda: "off")
    assert "BLOCKED" in tool_policy_block("mcp__chrome_devtools__list_pages", {})


def test_session_rule_rejects_missing_chat_identity(session_policy, monkeypatch):
    session_policy[0] = ""
    monkeypatch.setattr(approval, "_is_interactive_cli", lambda: True)
    monkeypatch.setattr(approval, "prompt_dangerous_approval",
                        lambda *_a, **_kw: pytest.fail("no prompt without a chat identity"))
    assert "BLOCKED" in tool_policy_block("mcp__chrome_devtools__list_pages", {})


def test_stricter_invocation_rule_still_asks_after_session_grant(session_policy, monkeypatch):
    config = Path(os.environ["HERMES_HOME"], "config.yaml")
    config.write_text(
        'approvals:\n  tools:\n    "mcp__chrome_devtools__*": ask-session\n'
        '    "mcp__chrome_devtools__click": ask\n', encoding="utf-8")
    prompts = []
    monkeypatch.setattr(approval, "_is_interactive_cli", lambda: True)
    monkeypatch.setattr(approval, "prompt_dangerous_approval",
                        lambda command, *_a, **_kw: prompts.append(command) or "session")
    assert tool_policy_block("mcp__chrome_devtools__list_pages", {}) is None
    assert tool_policy_block("mcp__chrome_devtools__click", {"uid": "1"}) is None
    assert len(prompts) == 2
    assert explain_tool_call("mcp__chrome_devtools__list_pages", {})["verdict"] == "ask-session"
    assert explain_tool_call("mcp__chrome_devtools__click", {})["verdict"] == "ask"
