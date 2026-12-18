"""Plugin registry for lazy-loading task plugins."""

import importlib
from typing import Dict, Type
from agents.base_plugin import TaskPlugin

_PLUGIN_MAP: Dict[str, str] = {
    "issue_triage": "agents.plugins.issue_triage.IssueTriagePlugin",
    "docs_sync": "agents.plugins.docs_sync.DocsSyncPlugin",
    "dep_updater": "agents.plugins.dep_updater.DepUpdaterPlugin",
    "flaky_test_fixer": "agents.plugins.flaky_test_fixer.FlakyTestFixerPlugin",
    "custom_task": "agents.plugins.custom_task.CustomTaskPlugin",
    "security_sentinel": "agents.plugins.security_sentinel.SecuritySentinelPlugin",
    "bug_hunter": "agents.plugins.bug_hunter.BugHunterPlugin",
    "code_quality_engineer": "agents.plugins.code_quality_engineer.CodeQualityEngineerPlugin",
}


def load_plugin_class(plugin_name: str) -> Type[TaskPlugin]:
    """Dynamically import and return TaskPlugin class by plugin name."""
    if plugin_name not in _PLUGIN_MAP:
        raise ValueError(f"Unknown plugin name: '{plugin_name}'")

    import_path = _PLUGIN_MAP[plugin_name]
    module_path, class_name = import_path.rsplit(".", 1)

    try:
        module = importlib.import_module(module_path)
        cls = getattr(module, class_name)
    except (ImportError, AttributeError) as err:
        raise ValueError(f"Failed to lazy load plugin '{plugin_name}': {err}") from err

    return cls


def get_plugin(plugin_name: str) -> TaskPlugin:
    """Instantiate and return a single TaskPlugin by name."""
    plugin_cls = load_plugin_class(plugin_name)
    return plugin_cls()


def get_enabled_plugins(config: dict) -> Dict[str, TaskPlugin]:
    """Instantiate enabled plugins based on configuration."""
    enabled_tasks = config.get("enabled_tasks", {})
    instances: Dict[str, TaskPlugin] = {}

    for name, cfg in enabled_tasks.items():
        if isinstance(cfg, dict) and cfg.get("enabled", False):
            plugin_cls = load_plugin_class(name)
            instances[name] = plugin_cls()

    return instances
