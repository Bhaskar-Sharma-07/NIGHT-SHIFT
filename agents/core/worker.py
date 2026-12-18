"""Worker module for executing automation tasks statelessly."""

import copy
from typing import Any
from agents.registry import get_plugin


def run_worker(job_state: dict[str, Any]) -> dict[str, Any]:
    """Execute plugin logic for a given job state without remote writes."""
    state = copy.deepcopy(job_state)
    plugin_name = state.get("plugin", "")

    try:
        plugin = get_plugin(plugin_name)
        result = plugin.execute(state)
        state["worker_output"] = result
        state["status"] = "worked"
        state["current_step"] = 3
    except (ValueError, KeyError, RuntimeError, TypeError, OSError) as err:
        state["error"] = str(err)
        state["status"] = "failed"

    return state
