"""Documentation synchronization and auto-update plugin."""

import os
from typing import Any
from agents.base_plugin import TaskPlugin
from agents.tools import github_tools, file_tools, safety
from agents.schemas import build_idempotency_key
from agents.core import llm_client


class DocsSyncPlugin(TaskPlugin):
    """Plugin for synchronizing documentation with code changes."""

    name = "docs_sync"

    def discover(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        """Discover documentation targets needing synchronization."""
        config = context.get("config", {})
        repo_root = config.get("repo_root", ".")
        allowed = config.get("allowed_paths", ["docs/", "README.md"])
        target_doc = config.get("target_doc", "README.md")
        processed = set(context.get("processed_ids", []))
        try:
            content = file_tools.safe_read_text(repo_root, target_doc, allowed, max_chars=4000)
        except (FileNotFoundError, PermissionError, OSError):
            return []
        idem = build_idempotency_key(self.name, target_doc, content)
        if idem in processed or target_doc in processed:
            return []
        return [{
            "job_id": idem,
            "target_id": target_doc,
            "idempotency_key": idem,
            "raw_item": {"doc_path": target_doc, "content": content},
        }]

    def execute(self, job_state: dict[str, Any]) -> dict[str, Any]:
        """Detect doc drift using LLM and propose updated markdown."""
        raw = job_state.get("raw_item", {})
        sys_prompt = f"{safety.safety_system_rule()}\nYou are a documentation sync assistant."
        user_prompt = f"Analyze doc path {raw.get('doc_path')} content:\n{raw.get('content')}\nDetermine if drift exists and return JSON keys: target_doc_path, updated_content, drift_summary, confidence, destructive (false), no_changes (bool)."
        return llm_client.complete_json(sys_prompt, user_prompt)

    def verify(self, job_state: dict[str, Any]) -> dict[str, Any]:
        """Verify proposed documentation updates for safety and validity."""
        wo = job_state.get("worker_output", {})
        if wo.get("no_changes"):
            return {"approved": True, "passed": True, "confidence": 1.0, "destructive": False, "needs_human_review": False, "planned_actions": [], "summary_line": "No doc drift detected."}
        target = wo.get("target_doc_path", "")
        config = job_state.get("config", {})
        allowed = config.get("allowed_paths", ["docs/", "README.md"])
        repo_root = config.get("repo_root", ".")
        try:
            safety.resolve_safe_path(repo_root, target, allowed)
        except (PermissionError, ValueError):
            return {"approved": False, "passed": False, "confidence": 0.0, "destructive": False, "needs_human_review": True, "planned_actions": [], "summary_line": "Target doc path blocked by safety policy."}
        conf = float(wo.get("confidence", 0.9))
        actions = [f"Commit doc update to {target}", "Open draft PR"]
        return {"approved": True, "passed": True, "confidence": conf, "destructive": False, "needs_human_review": conf < 0.75, "planned_actions": actions, "summary_line": f"Doc sync verified for {target}."}

    def apply(self, job_state: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
        """Commit doc changes to a non-main branch and open a draft PR."""
        wo = job_state.get("worker_output", {})
        if wo.get("no_changes") or dry_run:
            return {"summary_line": "No changes or dry run executed; zero remote writes."}
        repo = os.getenv("TARGET_REPO", "owner/repo")
        idem_short = job_state["idempotency_key"].split(":")[-1][:8]
        branch_name = f"nightshift/docs-sync-{idem_short}"
        default_branch = github_tools.get_default_branch(repo)
        if not github_tools.branch_exists(repo, branch_name):
            github_tools.create_branch(repo, branch_name, default_branch)
        github_tools.commit_file(repo, branch_name, wo["target_doc_path"], wo["updated_content"], "Automated doc sync by NightShift")
        github_tools.open_pr_for_branch(repo, branch_name)
        return {"actions_taken": [f"Created branch {branch_name}", "Committed doc", "Opened draft PR"], "summary_line": "Documentation successfully synchronized via PR."}
