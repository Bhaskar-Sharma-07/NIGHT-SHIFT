"""Utilities for identifying sensitive file paths."""

import re


SENSITIVE_PATTERNS = re.compile(
    r"auth|authn|authz|login|oauth|oidc|jwt|session|rbac|permission|crypto|cipher|encrypt|decrypt|password|secret|tls|ssl|payment|billing",
    re.IGNORECASE,
)


def is_sensitive_security_target(file_path: str, description: str = "") -> tuple[bool, str]:
    """Check if a file path or description implies sensitive security targets.

    Returns:
        tuple(bool, str): Whether it matches, and the reason if True.
    """
    for target in (file_path, description):
        if SENSITIVE_PATTERNS.search(target):
            return True, f"Sensitive target matched: {target}"

    return False, ""
