"""Data schemas and idempotency key generator for Night Shift."""

from dataclasses import asdict, dataclass, field
import hashlib
from typing import Any, Dict, Optional


def build_idempotency_key(plugin: str, target_id: str, payload: str) -> str:
    """Build a deterministic idempotency key given plugin, target, and payload."""
    payload_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:12]
    return f"{plugin}:{target_id}:{payload_hash}"


@dataclass
class JobState:
    """State tracking dataclass for job processing."""

    job_id: str
    plugin: str
    target_id: str
    idempotency_key: str
    status: str
    current_step: int
    total_steps: int
    raw_item: Dict[str, Any] = field(default_factory=dict)
    worker_output: Dict[str, Any] = field(default_factory=dict)
    reviewer_output: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert dataclass to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JobState":
        """Instantiate JobState from dictionary data."""
        return cls(**data)


@dataclass
class PluginResult:
    """Result data container for plugin execution."""

    success: bool
    data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert dataclass to dictionary."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PluginResult":
        """Instantiate PluginResult from dictionary data."""
        return cls(**data)
