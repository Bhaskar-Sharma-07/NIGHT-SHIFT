"""Scout module for discovering automation jobs from enabled plugins."""

import logging
from typing import Any
from agents.registry import get_enabled_plugins
from agents.schemas import JobState, build_idempotency_key

logger = logging.getLogger(__name__)


def _to_job_state_dict(plugin_name: str, item: dict[str, Any]) -> dict[str, Any]:
    """Convert raw discovered item to standardized JobState dictionary."""
    target_id = str(item.get("target_id") or item.get("id") or "")
    payload_str = str(item.get("payload") or item.get("raw_item") or item)
    idem_key = str(
        item.get("idempotency_key")
        or build_idempotency_key(plugin_name, target_id, payload_str)
    )
    job_id = str(item.get("job_id") or idem_key)
    state = JobState(
        job_id=job_id,
        plugin=plugin_name,
        target_id=target_id,
        idempotency_key=idem_key,
        status="discovered",
        current_step=1,
        total_steps=6,
        raw_item=item.get("raw_item", item),
    )
    return state.to_dict()


def run_scout(
    config: dict[str, Any], processed_ids: list[str]
) -> list[dict[str, Any]]:
    """Discover jobs across all enabled plugins up to the configured limit."""
    plugins = get_enabled_plugins(config)
    context = {"config": config, "processed_ids": processed_ids}
    max_jobs = int(config.get("max_jobs_per_cycle", 3))
    processed_set = set(processed_ids)
    discovered_jobs: list[dict[str, Any]] = []

    for name, plugin in plugins.items():
        if len(discovered_jobs) >= max_jobs:
            break
        try:
            items = plugin.discover(context)
        except (ValueError, KeyError, RuntimeError, TypeError, OSError) as err:
            logger.warning("Plugin '%s' failed discovery: %s", name, err)
            continue
        for item in items:
            if len(discovered_jobs) >= max_jobs:
                break
            job_state = _to_job_state_dict(name, item)
            if (
                job_state["job_id"] in processed_set
                or job_state["idempotency_key"] in processed_set
            ):
                continue
            discovered_jobs.append(job_state)

    return discovered_jobs
