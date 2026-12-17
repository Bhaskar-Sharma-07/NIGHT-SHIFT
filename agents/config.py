"""Configuration parser and validator for Night Shift."""

import os
from typing import Any, Dict
import yaml
from dotenv import load_dotenv


def load_environment() -> None:
    """Optionally load environment variables from .env file."""
    load_dotenv()


def get_credential(key: str, default: str | None = None) -> str | None:
    """Retrieve credential strictly from environment variables."""
    return os.getenv(key, default)


def _validate_task_config(task_name: str, task_cfg: Any) -> None:
    """Validate task configuration structure."""
    if not isinstance(task_cfg, dict):
        raise ValueError(f"Task config for '{task_name}' must be a dictionary")
    if "enabled" not in task_cfg or not isinstance(task_cfg["enabled"], bool):
        raise ValueError(f"Task config for '{task_name}' missing boolean 'enabled'")


def parse_and_validate_config(config_path: str = "nightshift.config.yaml") -> Dict[str, Any]:
    """Parse YAML config and validate required fields."""
    if not os.path.exists(config_path):
        raise ValueError(f"Config file not found: {config_path}")

    try:
        with open(config_path, "r", encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
    except yaml.YAMLError as err:
        raise ValueError(f"Invalid YAML syntax in {config_path}: {err}") from err

    if not isinstance(cfg, dict):
        raise ValueError("Config root must be a dictionary")

    for field in ["mode", "max_jobs_per_cycle", "max_llm_budget_usd", "min_confidence", "enabled_tasks"]:
        if field not in cfg:
            raise ValueError(f"Missing required config field: {field}")

    if not isinstance(cfg.get("enabled_tasks"), dict):
        raise ValueError("Field 'enabled_tasks' must be a dictionary")

    for task_name, task_cfg in cfg["enabled_tasks"].items():
        _validate_task_config(task_name, task_cfg)

    return cfg
