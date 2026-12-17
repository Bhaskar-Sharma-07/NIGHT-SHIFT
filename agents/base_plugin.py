"""Abstract base plugin interface for task automation."""

from abc import ABC, abstractmethod
from typing import Any, Dict, List


class TaskPlugin(ABC):
    """Abstract base class defining required plugin interface."""

    name: str = ""

    @abstractmethod
    def discover(self, context: dict[str, Any]) -> List[Dict[str, Any]]:
        """Discover work items based on given context."""

    @abstractmethod
    def execute(self, job_state: dict[str, Any]) -> Dict[str, Any]:
        """Execute task logic for given job state."""

    @abstractmethod
    def verify(self, job_state: dict[str, Any]) -> Dict[str, Any]:
        """Verify task output against target criteria."""

    @abstractmethod
    def apply(self, job_state: dict[str, Any], dry_run: bool = False) -> Dict[str, Any]:
        """Apply verified changes or execute dry run."""
