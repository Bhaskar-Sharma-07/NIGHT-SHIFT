"""State storage and recovery for Night Shift orchestration."""

import json
import os
from pathlib import Path
from typing import Any, Dict, Optional


def _validate_path(path: str, allowed_dir: Optional[str] = None) -> Path:
    """Validate that path is safely contained within allowed_dir and has no traversal attacks."""
    base_dir = Path(allowed_dir).resolve() if allowed_dir else Path.cwd().resolve()
    target_path = Path(path)
    if not target_path.is_absolute():
        target_path = (base_dir / target_path).resolve()
    else:
        target_path = target_path.resolve()

    if not target_path.is_relative_to(base_dir):
        raise ValueError(f"Path '{path}' escapes allowed directory '{base_dir}'")
    return target_path


def load_state(path: str, allowed_dir: Optional[str] = None) -> dict:
    """Load persisted state from a JSON file atomically."""
    safe_path = _validate_path(path, allowed_dir)
    if not safe_path.exists():
        return {"processed_ids": [], "job_states": {}}

    try:
        with open(safe_path, "r", encoding="utf-8") as file:
                    data = json.load(file)
        return {
            "processed_ids": data.get("processed_ids", []),
            "job_states": data.get("job_states", {})
        }
    except (OSError, json.JSONDecodeError) as err:
        raise ValueError(f"Failed to load state from '{path}': {err}") from err



def save_state(path: str, state: dict, allowed_dir: Optional[str] = None) -> None:
    """Persist state to a JSON file atomically."""
    safe_path = _validate_path(path, allowed_dir)
    safe_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = safe_path.with_suffix(safe_path.suffix + ".temp")
    try:
        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(state, file, indent=2, ensure_ascii=False)
        os.replace(temp_path, safe_path)
    except OSError as err:
        raise OSError(f"Failed to save state to '{safe_path}': {err}") from err
