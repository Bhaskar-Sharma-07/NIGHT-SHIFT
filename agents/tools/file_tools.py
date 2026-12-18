"""Safe file read and write tools using path resolution checks."""

from agents.tools.safety import resolve_safe_path


def safe_read_text(
    repo_root: str,
    rel_path: str,
    allowed_paths: list[str],
    max_chars: int = 8000,
) -> str:
    """Safely read text content from a file up to max_chars.

    Raises:
        FileNotFoundError: If the resolved path does not exist or is not a file.
        OSError: If reading the file fails.
    """
    path = resolve_safe_path(repo_root, rel_path, allowed_paths)
    if not path.is_file():
        raise FileNotFoundError(f"File not found: {rel_path}")

    try:
        content = path.read_text(encoding="utf-8")
    except OSError as err:
        raise OSError(f"Failed to read file '{rel_path}': {err}") from err

    if len(content) > max_chars:
        return content[:max_chars]
    return content


def safe_write_text(
    repo_root: str,
    rel_path: str,
    content: str,
    allowed_paths: list[str],
) -> None:
    """Safely write text content to a file after validating path.

    Raises:
        OSError: If creating directories or writing file fails.
    """
    path = resolve_safe_path(repo_root, rel_path, allowed_paths)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    except OSError as err:
        raise OSError(f"Failed to write file '{rel_path}': {err}") from err
