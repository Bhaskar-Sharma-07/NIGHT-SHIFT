"""Subprocess execution tool with command allowlisting."""

import subprocess
from typing import Union


def run_allowed_command(
    args: list[str],
    cwd: str,
    allowed_commands: list[str],
    timeout: int = 60,
) -> dict[str, Union[int, str]]:
    """Run an allowed command using subprocess safely without shell expansion.

    Raises:
        PermissionError: If args is empty or command is not in allowed_commands.
        TimeoutError: If execution exceeds specified timeout duration.
    """
    if not args:
        raise PermissionError("Command argument list cannot be empty.")

    cmd = args[0]
    if not any(cmd.startswith(allowed) for allowed in allowed_commands):
        raise PermissionError(f"Command '{cmd}' is not in allowed_commands.")

    try:
        result = subprocess.run(
            args,
            cwd=cwd,
            shell=False,
            timeout=timeout,
            check=False,
            capture_output=True,
            text=True,
        )
        return {
            "returncode": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    except subprocess.TimeoutExpired as err:
        raise TimeoutError(f"Command '{cmd}' timed out after {timeout} seconds.") from err
