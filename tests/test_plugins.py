import pytest
from unittest.mock import MagicMock
from agents.plugins.security_sentinel import SecuritySentinelPlugin
from agents.plugins.bug_hunter import BugHunterPlugin
from agents.plugins.code_quality_engineer import CodeQualityEngineerPlugin

def test_plugin_imports_and_names():
    sonar = MagicMock()
    sec = SecuritySentinelPlugin(sonar_client=sonar)
    bug = BugHunterPlugin(sonar_client=sonar)
    cq = CodeQualityEngineerPlugin(sonar_client=sonar)

    assert sec.name == "security_sentinel"
    assert bug.name == "bug_hunter"
    assert cq.name == "code_quality_engineer"

@pytest.mark.parametrize("plugin_cls", [
    SecuritySentinelPlugin,
    BugHunterPlugin,
    CodeQualityEngineerPlugin,
])
def test_discover_unconfigured_sonar(plugin_cls):
    sonar = MagicMock()
    sonar.is_configured.return_value = False
    plugin = plugin_cls(sonar_client=sonar)
    res = plugin.discover({})
    assert res == []

@pytest.mark.parametrize("plugin_cls,agent_name", [
    (SecuritySentinelPlugin, "Security Sentinel"),
    (BugHunterPlugin, "Bug Hunter"),
    (CodeQualityEngineerPlugin, "Code Quality Engineer"),
])
def test_execute_sensitive_target(plugin_cls, agent_name):
    sonar = MagicMock()
    executor = MagicMock()
    plugin = plugin_cls(sonar_client=sonar, tirion_executor=executor)
    
    job_state = {
        "file_path": "auth/login.py",
        "message": "fix security issue",
        "repo_root": ".",
    }
    res = plugin.execute(job_state)
    assert res.get("needs_human_review") is True
    assert res.get("sensitive_mechanism") is True
    assert res.get("modified_files") == []
    executor.assert_not_called()

@pytest.mark.parametrize("plugin_cls", [
    SecuritySentinelPlugin,
    BugHunterPlugin,
    CodeQualityEngineerPlugin,
])
def test_apply_dry_run_or_empty(plugin_cls):
    sonar = MagicMock()
    plugin = plugin_cls(sonar_client=sonar)

    # dry_run = True
    job_state = {
        "job_id": "test-1",
        "worker_output": {"modified_files": ["foo.py"]},
    }
    res = plugin.apply(job_state, dry_run=True)
    assert res.get("actions_taken") == []
    assert res.get("pr_url") is None

    # empty modified_files
    job_state_empty = {
        "job_id": "test-1",
        "worker_output": {"modified_files": []},
    }
    res2 = plugin.apply(job_state_empty, dry_run=False)
    assert res2.get("actions_taken") == []
    assert res2.get("pr_url") is None

@pytest.mark.parametrize("plugin_cls", [
    SecuritySentinelPlugin,
    BugHunterPlugin,
    CodeQualityEngineerPlugin,
])
def test_verify_fail_closed_needs_review_or_empty(plugin_cls, monkeypatch):
    sonar = MagicMock()
    plugin = plugin_cls(sonar_client=sonar)

    # 1. worker_output has needs_human_review=True or no modified_files
    job_state_1 = {"worker_output": {"needs_human_review": True, "modified_files": ["foo.py"]}}
    res1 = plugin.verify(job_state_1)
    assert res1.get("approved") is False
    assert res1.get("passed") is False
    assert res1.get("needs_human_review") is True
    assert res1.get("require_quality_gate") is True

    job_state_2 = {"worker_output": {"modified_files": []}}
    res2 = plugin.verify(job_state_2)
    assert res2.get("approved") is False
    assert res2.get("passed") is False
    assert res2.get("needs_human_review") is True
    assert res2.get("require_quality_gate") is True

@pytest.mark.parametrize("plugin_cls", [
    SecuritySentinelPlugin,
    BugHunterPlugin,
    CodeQualityEngineerPlugin,
])
def test_verify_tests_fail(plugin_cls, monkeypatch):
    sonar = MagicMock()
    sonar.is_configured.return_value = True
    sonar.fetch_quality_gate_status.return_value = {"status": "OK"}
    sonar.check_new_security_issues.return_value = {"total": 0}
    plugin = plugin_cls(sonar_client=sonar)

    monkeypatch.setattr("agents.plugins.security_sentinel.run_allowed_command", lambda *a, **kw: {"returncode": 1})
    monkeypatch.setattr("agents.plugins.bug_hunter.run_allowed_command", lambda *a, **kw: {"returncode": 1})
    monkeypatch.setattr("agents.plugins.code_quality_engineer.run_allowed_command", lambda *a, **kw: {"returncode": 1})

    job_state = {"worker_output": {"modified_files": ["foo.py"]}}
    res = plugin.verify(job_state)
    assert res.get("approved") is False
    assert res.get("passed") is False
    assert res.get("tests_passed") is False

@pytest.mark.parametrize("plugin_cls", [
    SecuritySentinelPlugin,
    BugHunterPlugin,
    CodeQualityEngineerPlugin,
])
def test_verify_sonar_error_or_issues(plugin_cls, monkeypatch):
    sonar = MagicMock()
    sonar.is_configured.return_value = True
    sonar.fetch_quality_gate_status.return_value = {"status": "ERROR"}
    sonar.check_new_security_issues.return_value = {"total": 1}
    plugin = plugin_cls(sonar_client=sonar)

    monkeypatch.setattr("agents.plugins.security_sentinel.run_allowed_command", lambda *a, **kw: {"returncode": 0})
    monkeypatch.setattr("agents.plugins.bug_hunter.run_allowed_command", lambda *a, **kw: {"returncode": 0})
    monkeypatch.setattr("agents.plugins.code_quality_engineer.run_allowed_command", lambda *a, **kw: {"returncode": 0})

    job_state = {"worker_output": {"modified_files": ["foo.py"]}}
    res = plugin.verify(job_state)
    assert res.get("approved") is False
    assert res.get("passed") is False

@pytest.mark.parametrize("plugin_cls", [
    SecuritySentinelPlugin,
    BugHunterPlugin,
    CodeQualityEngineerPlugin,
])
def test_verify_success(plugin_cls, monkeypatch):
    sonar = MagicMock()
    sonar.is_configured.return_value = True
    sonar.fetch_quality_gate_status.return_value = {"status": "OK"}
    sonar.check_new_security_issues.return_value = {"total": 0}
    plugin = plugin_cls(sonar_client=sonar)

    monkeypatch.setattr("agents.plugins.security_sentinel.run_allowed_command", lambda *a, **kw: {"returncode": 0})
    monkeypatch.setattr("agents.plugins.bug_hunter.run_allowed_command", lambda *a, **kw: {"returncode": 0})
    monkeypatch.setattr("agents.plugins.code_quality_engineer.run_allowed_command", lambda *a, **kw: {"returncode": 0})

    job_state = {"worker_output": {"modified_files": ["foo.py"]}}
    res = plugin.verify(job_state)
    assert res.get("approved") is True
    assert res.get("passed") is True
    assert res.get("needs_human_review") is False
    assert res.get("tests_passed") is True
    assert res.get("quality_gate_status") == "OK"
    assert res.get("new_security_issues") == 0
