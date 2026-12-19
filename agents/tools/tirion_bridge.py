"""Bridge utility to wrap task brief and call Tirion reliably."""

import os
import shlex
import subprocess
from typing import Optional, Any, Union
from agents.tools.safety import redact_secrets, wrap_untrusted_content


def build_task_brief(
    agent_name: str,
    issue_key: str,
    file_path: str,
    instructions: str,
    source_snippet: str = "",
    severity: str = "MEDIUM",
) -> dict:
    """Construct a task brief summarizing the action required."""
    return {
        "agent_name": agent_name,
        "issue_key": issue_key,
        "file_path": file_path,
        "instructions": instructions,
        "source_snippet": wrap_untrusted_content("code_snippet", source_snippet),
        "severity": severity,
    }


def dispatch_to_tirion(
    brief: dict[str, Any],
    repo_root: str = ".",
    executor: Optional[Any] = None,
    timeout: int = 120,
) -> dict[str, Union[bool, str, list]]:
    """Dispatch task brief to Tirion via CLI or custom executor."""
    cli_cmd = os.getenv("TIRION_CLI_CMD", None)
    if not cli_cmd and not executor:
        return {
            "dispatched": False,
            "status": "not_configured",
            "modified_files": [],
            "summary": "Tirion CLI or executor is not configured.",
        }

    try:
        if executor:
            return executor(brief)

        args = shlex.split(cli_cmd)
        process = subprocess.run(
            args,
            input=redact_secrets(str(brief)),
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
            shell=False,
        )
        return {
            "dispatched": True,
            "status": "completed" if process.returncode == 0 else "failed",
            "modified_files": process.stdout.splitlines(),
            "summary": process.stderr,
        }
    except (OSError, subprocess.SubprocessError) as err:
        return {
            "dispatched": False,
            "status": "error",
            "modified_files": [],
            "summary": str(err),
        }
