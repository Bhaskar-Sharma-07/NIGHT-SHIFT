"""Unit tests for agent relay pipeline (scout, worker, reviewer) and plugins."""

import json
from unittest.mock import MagicMock, patch
import pytest

from agents.core.scout import run_scout
from agents.core.worker import run_worker
from agents.core.reviewer import run_reviewer
from agents.base_plugin import TaskPlugin


class MockIssueTriagePlugin(TaskPlugin):
    """Mock plugin for testing issue triage relay."""
    name = "issue_triage"

    def discover(self, context: dict) -> list[dict]:
        return [{"job_id": "issue-1", "target_id": "100", "payload": "bug report"}]

    def execute(self, job_state: dict) -> dict:
        return {"triage_result": "categorized", "confidence": 0.9, "destructive": False}

    def verify(self, job_state: dict) -> dict:
        wo = job_state.get("worker_output", {})
        return {
            "approved": True,
            "passed": True,
            "confidence": wo.get("confidence", 0.9),
            "destructive": wo.get("destructive", False),
        }

    def apply(self, job_state: dict, dry_run: bool = False) -> dict:
        if dry_run:
            return {"planned_actions": ["label", "comment"]}
        return {"actions_taken": ["added_label", "posted_comment"], "summary_line": "Issue triaged."}


class MockDocsSyncPlugin(TaskPlugin):
    """Mock plugin for testing docs sync relay."""
    name = "docs_sync"

    def discover(self, context: dict) -> list[dict]:
        return [{"job_id": "doc-1", "target_id": "README.md", "payload": "drift"}]

    def execute(self, job_state: dict) -> dict:
        return {"drift_detected": True, "target_doc_path": "README.md", "content": "updated"}

    def verify(self, job_state: dict) -> dict:
        wo = job_state.get("worker_output", {})
        if wo.get("target_doc_path") == "blocked.md":
            return {"approved": False, "passed": False, "summary_line": "Blocked path."}
        return {"approved": True, "passed": True, "confidence": 0.95, "destructive": False}

    def apply(self, job_state: dict, dry_run: bool = False) -> dict:
        if dry_run:
            return {"planned_actions": ["branch", "commit", "pr"]}
        return {"actions_taken": ["created_branch", "committed", "opened_pr"], "summary_line": "Docs synced."}


@patch("agents.core.scout.get_enabled_plugins")
def test_scout_skips_processed(mock_get_plugins: MagicMock) -> None:
    """Test run_scout skips items already in processed_ids."""
    plugin = MockIssueTriagePlugin()
    mock_get_plugins.return_value = {"issue_triage": plugin}
    config = {"enabled_tasks": {"issue_triage": {"enabled": True}}, "max_jobs_per_cycle": 3}
    
    jobs = run_scout(config, processed_ids=["issue-1"])
    assert jobs == []


@patch("agents.core.worker.get_plugin")
def test_worker_stateless(mock_get_plugin: MagicMock) -> None:
    """Test run_worker executes statelessly and returns worked state."""
    mock_plugin = MockIssueTriagePlugin()
    mock_get_plugin.return_value = mock_plugin
    job = {
        "job_id": "issue-1",
        "plugin": "issue_triage",
        "target_id": "100",
        "idempotency_key": "k1",
        "status": "discovered",
        "current_step": 1,
        "total_steps": 6,
    }
    res = run_worker(job)
    assert res["status"] == "worked"
    assert res["current_step"] == 3
    assert json.dumps(res)


@patch("agents.core.reviewer.get_plugin")
def test_reviewer_dry_run(mock_get_plugin: MagicMock) -> None:
    """Test run_reviewer with dry_run=True performs zero remote writes."""
    mock_plugin = MockIssueTriagePlugin()
    mock_get_plugin.return_value = mock_plugin
    job = {
        "job_id": "issue-1",
        "plugin": "issue_triage",
        "target_id": "100",
        "idempotency_key": "k1",
        "status": "worked",
        "current_step": 3,
        "total_steps": 6,
        "worker_output": {"confidence": 0.9},
    }
    res = run_reviewer(job, dry_run=True)
    assert res["status"] == "dry_run_complete"
    assert res["current_step"] == 6
    assert json.dumps(res)


@patch("agents.core.reviewer.get_plugin")
def test_reviewer_safety_gate_failure(mock_get_plugin: MagicMock) -> None:
    """Test low confidence or destructive operation sets needs_review."""
    mock_plugin = MockIssueTriagePlugin()
    mock_get_plugin.return_value = mock_plugin
    job = {
        "job_id": "issue-1",
        "plugin": "issue_triage",
        "target_id": "100",
        "idempotency_key": "k1",
        "status": "worked",
        "current_step": 3,
        "total_steps": 6,
        "worker_output": {"confidence": 0.5, "destructive": True},
        "min_confidence": 0.75,
    }
    res = run_reviewer(job, dry_run=False)
    assert res["status"] == "needs_review"
    assert res["needs_human_review"] is True
    assert res["approved_for_auto_action"] is False
    assert json.dumps(res)


@patch("agents.core.scout.get_enabled_plugins")
def test_scout_fault_isolation(mock_get_plugins: MagicMock) -> None:
    """Test that an exception in one plugin does not crash other plugins."""
    faulty_plugin = MagicMock()
    faulty_plugin.discover.side_effect = RuntimeError("Broken plugin")
    good_plugin = MockIssueTriagePlugin()
    
    mock_get_plugins.return_value = {"faulty": faulty_plugin, "good": good_plugin}
    config = {"enabled_tasks": {"faulty": {"enabled": True}, "good": {"enabled": True}}}
    
    jobs = run_scout(config, processed_ids=[])
    assert len(jobs) == 1
    assert jobs[0]["job_id"] == "issue-1"
    assert json.dumps(jobs[0])
