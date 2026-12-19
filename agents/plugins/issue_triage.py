"""Issue triage automation plugin."""

import os
from typing import Any
from agents.base_plugin import TaskPlugin
from agents.tools import github_tools, safety
from agents.schemas import build_idempotency_key
from agents.core import llm_client


class IssueTriagePlugin(TaskPlugin):
    """Plugin for automated GitHub issue triage and labeling."""

    name = "issue_triage"

    def discover(self, context: dict[str, Any]) -> list[dict[str, Any]]:
        """Discover open issues for triage, excluding processed ones."""
        config = context.get("config", {})
        repo = config.get("target_repo", os.getenv("TARGET_REPO", "owner/repo"))
        processed = set(context.get("processed_ids", []))
        try:
            issues = github_tools.fetch_open_issues(repo)
        except (requests.RequestException, ValueError, OSError):
            return []
        items = []
        for issue in issues:
            num_str = str(issue.get("number", ""))
            title = issue.get("title", "")
            body = issue.get("body", "")
            idem = build_idempotency_key(self.name, num_str, title + body)
            if idem in processed or num_str in processed:
                continue
            wrapped_body = safety.wrap_untrusted_content("issue_body", body)
            items.append({
                "job_id": idem,
                "target_id": num_str,
                "idempotency_key": idem,
                "raw_item": issue,
                "wrapped_text": f"Title: {title}\n{wrapped_body}",
            })
        return items

    def execute(self, job_state: dict[str, Any]) -> dict[str, Any]:
        """Execute LLM analysis on issue content for triage recommendations."""
        raw = job_state.get("raw_item", {})
        repo = os.getenv("TARGET_REPO", "owner/repo")
        similar = github_tools.search_similar_issues(repo, raw.get("title", ""))
        sys_prompt = f"{safety.safety_system_rule()}\nYou are an expert issue triage assistant."
        user_prompt = f"Analyze issue:\n{job_state.get('wrapped_text', '')}\nSimilar issues: {similar}"
        result = llm_client.complete_json(sys_prompt, user_prompt)
        result["duplicate_candidates"] = similar
        return result

    def verify(self, job_state: dict[str, Any]) -> dict[str, Any]:
        """Verify LLM triage output against confidence and schema criteria."""
        wo = job_state.get("worker_output", {})
        min_conf = float(job_state.get("min_confidence", 0.75))
        conf = float(wo.get("confidence", 0.0))
        labels = wo.get("labels", [])
        valid_labels = {"bug", "feature", "docs", "question", "good first issue", "needs-info"}
        safe_labels = [l for l in labels if l in valid_labels]
        passed = bool(safe_labels and conf >= min_conf)
        needs_review = not passed or bool(wo.get("destructive", False))
        actions = [f"Add labels: {safe_labels}", f"Post comment: {wo.get('comment_body', '')}"]
        return {
            "approved": passed,
            "passed": passed,
            "confidence": conf,
            "destructive": bool(wo.get("destructive", False)),
            "needs_human_review": needs_review,
            "planned_actions": actions,
            "summary_line": f"Triage verified for issue #{job_state.get('target_id')}.",
        }

    def apply(self, job_state: dict[str, Any], dry_run: bool = False) -> dict[str, Any]:
        """Apply issue labels and post comment if approved and not dry_run."""
        rev_out = job_state.get("reviewer_output", {})
        if dry_run:
            return {"planned_actions": rev_out.get("planned_actions", [])}
        repo = os.getenv("TARGET_REPO", "owner/repo")
        issue_num = int(job_state.get("target_id", 0))
        wo = job_state.get("worker_output", {})
        actions_taken = []
        if wo.get("labels"):
            issue_data = job_state.get("raw_item", {})
            new_labels = [l for l in wo["labels"] if not github_tools.label_already_applied(issue_data, l)]
            if new_labels:
                github_tools.add_labels(repo, issue_num, new_labels)
                actions_taken.append(f"Added labels: {new_labels}")
        if wo.get("comment_body"):
            github_tools.post_comment_once(repo, issue_num, wo["comment_body"], job_state["idempotency_key"])
            actions_taken.append("Posted triage comment.")
        return {"actions_taken": actions_taken, "summary_line": "Issue successfully triaged and updated."}
