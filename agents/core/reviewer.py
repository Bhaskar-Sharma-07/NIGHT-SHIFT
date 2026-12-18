"""Reviewer module for verifying safety and applying automation actions."""

import copy
from typing import Any
from agents.registry import get_plugin


def _check_hard_quality_gate(rev_out: dict[str, Any]) -> tuple[bool, str]:
    """Strict hard quality gate check."""
    if rev_out.get("tests_passed") is not True:
        return False, "Tests failed or tests_passed is not True."
    qgs = str(rev_out.get("quality_gate_status", "")).upper()
    if qgs and qgs not in {"OK", "PASS", "PASSED"}:
        return False, f"Quality gate status '{qgs}' is invalid."
    nsi = rev_out.get("new_security_issues")
    if nsi is not None and int(nsi) > 0:
        return False, f"New security issues detected: {nsi}."
    return True, "Hard quality gate passed."


def _evaluate_safety_gate(
    state: dict[str, Any], rev_out: dict[str, Any]
) -> tuple[bool, str]:
    """Evaluate reviewer safety gate and return whether safe along with reason."""
    if rev_out.get("approved") is False or rev_out.get("passed") is False:
        return False, "Verification failed or was not approved."

    min_conf = float(state.get("min_confidence", rev_out.get("min_confidence", 0.75)))
    conf = float(rev_out.get("confidence", 0.0))
    if conf < min_conf:
        return False, f"Confidence {conf:.2f} is below min_confidence {min_conf:.2f}."

    if bool(rev_out.get("destructive") or state.get("destructive")):
        return False, "Operation is destructive; requires human review."

    if bool(rev_out.get("needs_human_review") or state.get("needs_human_review")):
        return False, "Verification flagged item as requiring human review."

    if bool(rev_out.get("require_quality_gate") or state.get("require_quality_gate")):
        passed_hqg, reason = _check_hard_quality_gate(rev_out)
        if not passed_hqg:
            return False, reason

    # Even when require_quality_gate is not set, apply strict checks if keys are present / failed
    if "tests_passed" in rev_out and rev_out.get("tests_passed") is not True:
        return False, "Tests failed or tests_passed is not True."
    qgs = str(rev_out.get("quality_gate_status", "")).upper()
    if qgs and qgs not in {"OK", "PASS", "PASSED"}:
        return False, f"Quality gate status '{qgs}' is invalid."
    nsi = rev_out.get("new_security_issues")
    if nsi is not None and int(nsi) > 0:
        return False, f"New security issues detected: {nsi}."

    return True, "Safety gate checks passed."


def _handle_apply(
    plugin: Any, state: dict[str, Any], dry_run: bool
) -> dict[str, Any]:
    """Execute dry-run or remote apply stage for approved state."""
    rev_out = state["reviewer_output"]
    if dry_run:
        rev_out["planned_actions"] = rev_out.get("planned_actions", [])
        rev_out["summary_line"] = "Dry run completed: no remote writes performed."
        state["status"] = "dry_run_complete"
        state["current_step"] = 6
        return state

    try:
        apply_res = plugin.apply(state, dry_run=False)
        rev_out["actions_taken"] = apply_res.get("actions_taken", [])
        rev_out["summary_line"] = apply_res.get(
            "summary_line", "Changes successfully applied."
        )
        state["status"] = "completed"
        state["current_step"] = 6
    except (ValueError, KeyError, RuntimeError, TypeError, OSError) as err:
        state["error"] = str(err)
        state["status"] = "failed"
    return state


def run_reviewer(
    job_state: dict[str, Any], dry_run: bool = False
) -> dict[str, Any]:
    """Verify and conditionally apply automated changes for a job."""
    state = copy.deepcopy(job_state)
    plugin = get_plugin(state.get("plugin", ""))

    try:
        state["reviewer_output"] = plugin.verify(state)
        state["current_step"] = 4
    except (ValueError, KeyError, RuntimeError, TypeError, OSError) as err:
        state["error"] = str(err)
        state["status"] = "failed"
        return state

    safe, reason = _evaluate_safety_gate(state, state["reviewer_output"])
    if not safe:
        state["needs_human_review"] = True
        state["approved_for_auto_action"] = False
        state["status"] = "needs_review"
        state["current_step"] = 6
        state["reviewer_output"]["summary_line"] = reason
        return state

    state["approved_for_auto_action"] = True
    return _handle_apply(plugin, state, dry_run)
