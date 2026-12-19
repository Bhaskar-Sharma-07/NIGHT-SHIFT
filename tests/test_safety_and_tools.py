"""Unit tests for safety, shell runner, GitHub tools, and registry."""

from pathlib import Path
import pytest
import requests

from agents.tools import safety, shell_runner, github_tools
from agents.schemas import build_idempotency_key
from agents.registry import load_plugin_class


def test_resolve_safe_path(tmp_path: Path) -> None:
    """Test resolve_safe_path blocks traversal and restricted paths."""
    repo_root = str(tmp_path)
    with pytest.raises(PermissionError):
        safety.resolve_safe_path(repo_root, "../outside", [])
    with pytest.raises(PermissionError):
        safety.resolve_safe_path(repo_root, ".env", [])
    with pytest.raises(PermissionError):
        safety.resolve_safe_path(repo_root, ".git/config", [])
    with pytest.raises(PermissionError):
        safety.resolve_safe_path(repo_root, ".github/workflows/ci.yml", [])
    
    valid = safety.resolve_safe_path(repo_root, "agents/tools/safety.py", ["agents/"])
    assert valid.is_relative_to(tmp_path)


def test_redact_secrets() -> None:
    """Test redaction of API keys and tokens."""
    text = "Tokens: ghp_abc123, github_pat_xyz, sk-proj987, AIzaSyTestKey1234567890123456789, Bearer tok123"
    redacted = safety.redact_secrets(text)
    assert "ghp_" not in redacted
    assert "sk-" not in redacted
    assert "[REDACTED]" in redacted


def test_wrap_untrusted_content() -> None:
    """Test wrapping and truncation of untrusted content."""
    wrapped = safety.wrap_untrusted_content("user_input", "hello", max_chars=3)
    assert "<user_input>" in wrapped
    assert "hel\n... [truncated]" in wrapped
    assert "hello" not in wrapped
    assert "</user_input>" in wrapped


def test_run_allowed_command_blocks(tmp_path: Path) -> None:
    """Test run_allowed_command blocks empty args and disallowed commands."""
    with pytest.raises(PermissionError):
        shell_runner.run_allowed_command([], str(tmp_path), ["python"])
    with pytest.raises(PermissionError):
        shell_runner.run_allowed_command(["rm", "-rf"], str(tmp_path), ["python"])


def test_github_tools_protected_branch() -> None:
    """Test GitHub tools forbid commits on protected branches."""
    with pytest.raises(ValueError):
        github_tools.create_branch("owner/repo", "main", "feature")
    with pytest.raises(ValueError):
        github_tools.commit_file("owner/repo", "master", "file.py", "content", "msg")


def test_idempotency_key_and_registry() -> None:
    """Test idempotency key generation and registry unknown plugin error."""
    key = build_idempotency_key("plugin_x", "target_1", "payload")
    assert key.startswith("plugin_x:target_1:")
    assert len(key.split(":")[-1]) == 12

    with pytest.raises(ValueError):
        load_plugin_class("non_existent_plugin")
