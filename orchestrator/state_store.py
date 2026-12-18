"""State storage and recovery for Night Shift orchestration."""

import json
import os
from typing import Any, Dict


def load_state(path: str) -> dict:
    """Load persisted state from a JSON file atomically."""
    if not os.path.exists(path):
        return {"processed_ids": [], "job_states": {}}

    try:
        with open(path, "r", encoding="utf-8") as file:
                    data = json.load(file)
        return {
            "processed_ids": data.get("processed_ids", []),
            "job_states": data.get("job_states", {})
        }
    except (OSError, json.JSONDecodeError) as err:
        raise ValueError(f"Failed to load state from '{path}': {err}") from err



def save_state(path: str, state: dict) -> None:
    """Persist state to a JSON file atomically."""
    temp_path = f"{path}.temp"
    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(state, file, indent=2, ensure_ascii=False)
        os.replace(temp_path, path)
    except OSError as err:
        raise OSError(f"Failed to save state to '{path}': {err}") from err
