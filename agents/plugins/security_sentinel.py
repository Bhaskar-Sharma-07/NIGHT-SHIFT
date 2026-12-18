"""Security Sentinel plugin for addressing security vulnerabilities."""

from typing import Any, Dict, List
from agents.base_plugin import TaskPlugin


class SecuritySentinelPlugin(TaskPlugin):
    """Plugin to detect and remediate security vulnerabilities using SonarQube and Tirion."""

    name = "security_sentinel"

import os
from typing import Any, Dict, List
from agents.base_plugin import TaskPlugin
from agents.tools.sensitive_paths import is_sensitive_security_target
from agents.tools.safety import resolve_safe_path, redact_secrets
from agents.tools.tirion_bridge import build_task_brief, dispatch_to_tirion
from agents.tools.shell_runner import run_allowed_command
from agents.tools.sonarqube_client import SonarQubeClient
from agents.tools.github_tools import get_default_branch, create_branch, commit_file, create_draft_pr


class SecuritySentinelPlugin(TaskPlugin):
    """Plugin to detect and remediate security vulnerabilities using SonarQube and Tirion."""

    name = "security_sentinel"

    def __init__(self, sonar_client=None, tirion_executor=None):
        self.sonar = sonar_client if sonar_client is not None else SonarQubeClient()
        self.tirion_executor = tirion_executor

    def discover(self, context: dict[str, Any]) -> List[Dict[str, Any]]:
        if not self.sonar.is_configured():
            return []

        res = self.sonar.fetch_issues(
            types="VULNERABILITY",
            severities="BLOCKER,CRITICAL,HIGH,MAJOR,MINOR,INFO",
            statuses="OPEN",
        )
        issues = res.get("issues", []) if isinstance(res, dict) else []
        if not isinstance(issues, list):
            issues = []

        config = context.get("config", {}) if isinstance(context, dict) else {}
        repo_root = config.get("repo_root", ".")
        target_repo = config.get("target_repo", os.getenv("TARGET_REPO", ""))
        allowed_paths = config.get("allowed_paths", [])
        allowed_commands = config.get("allowed_commands", [])
        min_confidence = config.get("min_confidence", 0.75)

        severity_order = {
            "BLOCKER": 0,
            "CRITICAL": 1,
            "HIGH": 2,
            "MAJOR": 3,
            "MINOR": 4,
            "INFO": 5,
        }

        job_list = []
        for issue in issues:
            if not isinstance(issue, dict):
                continue
            component = issue.get("component", "")
            file_path = component.split(":", 1)[1] if ":" in component else component
            severity = str(issue.get("severity", "INFO")).upper()
            issue_key = issue.get("key", "")
            message = issue.get("message", "")

            job = {
                "plugin": self.name,
                "job_id": f"sec-{issue_key}",
                "issue_key": issue_key,
                "file_path": file_path,
                "message": message,
                "severity": severity,
                "repo_root": repo_root,
                "target_repo": target_repo,
                "allowed_paths": allowed_paths,
                "allowed_commands": allowed_commands,
                "min_confidence": min_confidence,
            }
            job_list.append(job)

        job_list.sort(key=lambda j: severity_order.get(j.get("severity", "INFO"), 99))
        return job_list

    def execute(self, job_state: dict[str, Any]) -> Dict[str, Any]:
        file_path = job_state.get("file_path", "")
        message = job_state.get("message", "")
        is_sens, reason = is_sensitive_security_target(file_path, message)
        if is_sens:
            return {
                "agent": "Security Sentinel",
                "sensitive_mechanism": True,
                "needs_human_review": True,
                "modified_files": [],
                "summary": reason,
                "confidence": 0.0,
            }

        repo_root = job_state.get("repo_root", ".")
        allowed_paths = job_state.get("allowed_paths", [])

        try:
            resolved_p = resolve_safe_path(repo_root, file_path, allowed_paths)
            source_snippet = resolved_p.read_text(encoding="utf-8") if resolved_p.is_file() else ""
        except (PermissionError, OSError) as err:
            return {
                "agent": "Security Sentinel",
                "needs_human_review": True,
                "modified_files": [],
                "summary": redact_secrets(str(err)),
                "confidence": 0.0,
            }

        brief = build_task_brief(
            agent_name="Security Sentinel",
            issue_key=job_state.get("issue_key", ""),
            file_path=file_path,
            instructions=message,
            source_snippet=source_snippet,
            severity=job_state.get("severity", "MEDIUM"),
        )

        dispatch_args = {"brief": brief, "repo_root": repo_root}
        if self.tirion_executor:
            dispatch_args["executor"] = self.tirion_executor

        result = dispatch_to_tirion(**dispatch_args)
        modified_files = result.get("modified_files", [])
        status = result.get("status", "")
        generated = (status == "generated" and bool(modified_files)) or (status == "completed" and bool(modified_files))
        # Note: instructions state: generated means status=="generated" and non-empty modified_files.
        generated = (status == "generated" and bool(modified_files))

        out = dict(result)
        out["agent"] = "Security Sentinel"
        out["needs_human_review"] = not generated
        return out

    def verify(self, job_state: dict[str, Any]) -> Dict[str, Any]:
        worker_output = job_state.get("worker_output", {})
        modified_files = worker_output.get("modified_files", [])
        if worker_output.get("needs_human_review") or not modified_files:
            return {
                "approved": False,
                "passed": False,
                "needs_human_review": True,
                "require_quality_gate": True,
            }

        repo_root = job_state.get("repo_root", ".")
        allowed_commands = job_state.get("allowed_commands", ["python"])
        min_confidence = job_state.get("min_confidence", 0.75)

        tests_passed = True
        try:
            cmd_res = run_allowed_command(["python", "-m", "pytest", "-q"], cwd=repo_root, allowed_commands=allowed_commands)
            if cmd_res.get("returncode", 0) != 0:
                tests_passed = False
        except (PermissionError, TimeoutError, OSError):
            tests_passed = False

        qgs = "ERROR"
        nsi = None
        if self.sonar.is_configured():
            qg_res = self.sonar.fetch_quality_gate_status()
            if isinstance(qg_res, dict):
                qgs = qg_res.get("status", "ERROR")
            nsi_res = self.sonar.check_new_security_issues()
            if isinstance(nsi_res, dict) and "issues" in nsi_res:
                nsi = len(nsi_res.get("issues", []))
            elif isinstance(nsi_res, dict) and "total" in nsi_res:
                nsi = nsi_res.get("total")

        security_reanalysis_passed = (nsi is not None and int(nsi) == 0)
        qg_ok = str(qgs).upper() in {"OK", "PASS", "PASSED"}
        passed = approved = (tests_passed and qg_ok and security_reanalysis_passed)

        confidence = 0.9 if passed else 0.4

        return {
            "approved": approved,
            "passed": passed,
            "require_quality_gate": True,
            "tests_passed": tests_passed,
            "quality_gate_status": qgs,
            "new_security_issues": nsi,
            "security_reanalysis_passed": security_reanalysis_passed,
            "confidence": confidence,
            "min_confidence": min_confidence,
            "needs_human_review": False,
            "planned_actions": modified_files,
        }

    def apply(self, job_state: dict[str, Any], dry_run: bool = False) -> Dict[str, Any]:
        worker_output = job_state.get("worker_output", {})
        modified_files = worker_output.get("modified_files", [])
        if dry_run or not modified_files:
            return {"actions_taken": [], "dry_run": dry_run, "branch": None, "pr_url": None}

        job_id = job_state.get("job_id", "")
        short_id = job_id.replace("sec-", "") if job_id else "fix"
        if not short_id:
            short_id = "fix"

        target_repo = job_state.get("target_repo", os.getenv("TARGET_REPO", ""))
        repo_root = job_state.get("repo_root", ".")
        allowed_paths = job_state.get("allowed_paths", [])

        default_branch = get_default_branch(target_repo)
        branch = f"nightshift/security-{short_id}"
        create_branch(target_repo, branch, default_branch)

        actions_taken = []
        files_to_commit = []

        for rel_path in modified_files:
            is_sens, _ = is_sensitive_security_target(rel_path, "")
            if is_sens:
                return {"actions_taken": [], "dry_run": False, "branch": branch, "pr_url": None}
            try:
                resolved_p = resolve_safe_path(repo_root, rel_path, allowed_paths)
                if not resolved_p.is_file():
                    return {"actions_taken": [], "dry_run": False, "branch": branch, "pr_url": None}
                content = resolved_p.read_text(encoding="utf-8")
                files_to_commit.append((rel_path, content))
            except (PermissionError, OSError):
                return {"actions_taken": [], "dry_run": False, "branch": branch, "pr_url": None}

        for rel_path, content in files_to_commit:
            commit_res = commit_file(
                repo=target_repo,
                branch_name=branch,
                file_path=rel_path,
                content=content,
                message=f"fix(security): remediate vulnerability in {rel_path}",
            )
            actions_taken.append({
                "action": "commit_file",
                "file": rel_path,
                "commit": commit_res,
            })

        pr_url = None
        if actions_taken:
            pr_res = create_draft_pr(
                repo=target_repo,
                title=f"fix(security): remediate {job_id}",
                body=f"Draft security fix generated by Security Sentinel for {job_id}.",
                head_branch=branch,
                base_branch=default_branch,
            )
            pr_url = pr_res.get("html_url") if isinstance(pr_res, dict) else None
            actions_taken.append({"action": "create_draft_pr", "pr": pr_res})

        return {
            "actions_taken": actions_taken,
            "dry_run": False,
            "branch": branch,
            "pr_url": pr_url,
        }
