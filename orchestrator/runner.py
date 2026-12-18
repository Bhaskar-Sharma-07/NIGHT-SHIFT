"""Runner for managing Night Shift task cycles and transitions."""

import logging
from typing import Any, Optional
from orchestrator.state_store import load_state, save_state
from agents.core.scout import run_scout
from agents.core.worker import run_worker
from agents.core.reviewer import run_reviewer
from agents.tools.safety import redact_secrets

logger = logging.getLogger(__name__)


def run_cycle(
    config: dict[str, Any],
    state_path: str,
    dry_run: bool = False,
    max_jobs: Optional[int] = None,
) -> list[dict[str, Any]]:
    """Run a single task dispatch cycle including jobs recovery, scouting, and execution."""
    state = load_state(state_path)
    processed_ids = set(state.get("processed_ids", []))
    job_states = state.get("job_states", {})
    completed_jobs: list[dict[str, Any]] = []

    # Resume unfinished jobs
    for job_id, job_state in list(job_states.items()):
        try:
            if job_state.get("status") not in {"discovered", "worked"}:
                continue
            current = job_state
            if current["status"] == "discovered":
                current = run_worker(current)
                job_states[job_id] = current
                save_state(state_path, {"processed_ids": list(processed_ids), "job_states": job_states})

            if current["status"] == "worked":
                current = run_reviewer(current, dry_run)
                job_states[job_id] = current
                save_state(state_path, {"processed_ids": list(processed_ids), "job_states": job_states})

            job_states[job_id] = current
            if current["status"] in {"completed", "dry_run_complete", "needs_review", "failed"}:
                completed_jobs.append(current)
                processed_ids.add(job_id)
                del job_states[job_id]
                save_state(state_path, {"processed_ids": list(processed_ids), "job_states": job_states})
        except (ValueError, KeyError, RuntimeError, TypeError, OSError) as err:
            logger.error(
                "Error processing job_id %s: %s",
                redact_secrets(job_id),
                redact_secrets(str(err)),
            )

    # Discover new jobs if below max_jobs
    if max_jobs is None or len(completed_jobs) < max_jobs:
        scouted_jobs = run_scout(config, list(processed_ids))
        if max_jobs is not None:
            scouted_jobs = scouted_jobs[:max_jobs - len(completed_jobs)]
        for job in scouted_jobs:
            job_states[job["job_id"]] = job
        save_state(state_path, {"processed_ids": list(processed_ids), "job_states": job_states})

    return completed_jobs
