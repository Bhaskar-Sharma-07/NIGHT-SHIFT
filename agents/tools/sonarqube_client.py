"""Client for interacting with SonarQube API."""

import os
import requests
from typing import Optional, Any


def _get_env_or_fail(env_var: str, required: bool = False) -> Optional[str]:
    value = os.getenv(env_var, None)
    if required and not value:
        raise ValueError(f"Environment variable {env_var} is required but missing.")
    return value


class SonarQubeClient:
    """Client to interact with SonarQube using environment configurations."""

    def __init__(self, token: Optional[str] = None, project_key: Optional[str] = None, organization: Optional[str] = None, base_url: Optional[str] = None):
        self.base_url = (base_url or os.getenv("SONARQUBE_URL", "https://sonarcloud.io")).strip("/")
        self.token = token or _get_env_or_fail("SONARQUBE_TOKEN", required=True)
        self.project_key = project_key or _get_env_or_fail("SONARQUBE_PROJECT_KEY", required=True)
        self.organization = (organization if organization is not None else os.getenv("SONARQUBE_ORGANIZATION", "")).strip()
        self.timeout = 15

    def is_configured(self) -> bool:
        return all([self.base_url, self.token, self.project_key])

    def _api_request(self, endpoint: str, params: dict[str, Any] | None = None):
        if not self.is_configured():
            return {"status": "UNAVAILABLE", "checked": False, "count": None}
        url = f"{self.base_url}{endpoint}"
        headers = {"Authorization": f"Bearer {self.token}"}

        try:
            response = requests.get(url, headers=headers, params=params, timeout=self.timeout)
            response.raise_for_status()
            return response.json()
        except (requests.RequestException, ValueError):
            return {"status": "ERROR", "checked": False, "count": None}

    def fetch_issues(self, types: str, severities: str, statuses: str = "OPEN") -> dict:
        endpoint = "/api/issues/search"
        params = {
            "componentKeys": self.project_key,
            "types": types,
            "severities": severities,
            "statuses": statuses,
        }
        if self.organization:
            params["organization"] = self.organization
        return self._api_request(endpoint, params)

    def fetch_hotspots(self, pull_request: Optional[int] = None, branch: Optional[str] = None, status: str = "TO_REVIEW") -> dict:
        endpoint = "/api/hotspots/search"
        params = {
            "projectKey": self.project_key,
            "status": status,
        }
        if pull_request:
            params["pullRequest"] = pull_request
        elif branch:
            params["branch"] = branch
        if self.organization:
            params["organization"] = self.organization
        return self._api_request(endpoint, params)

    def fetch_duplications(self, pull_request: Optional[int] = None, branch: Optional[str] = None) -> dict:
        endpoint = "/api/measures/component"
        params = {
            "component": self.project_key,
            "metricKeys": "duplicated_blocks,duplicated_lines_density",
        }
        if pull_request:
            params["pullRequest"] = pull_request
        elif branch:
            params["branch"] = branch
        if self.organization:
            params["organization"] = self.organization
        return self._api_request(endpoint, params)

    def fetch_quality_gate_status(self, pull_request: Optional[int] = None, branch: Optional[str] = None) -> dict:
        endpoint = "/api/qualitygates/project_status"
        params = {
            "projectKey": self.project_key,
        }
        if pull_request:
            params["pullRequest"] = pull_request
        elif branch:
            params["branch"] = branch
        if self.organization:
            params["organization"] = self.organization
        return self._api_request(endpoint, params)

    def check_new_security_issues(self, pull_request: Optional[int] = None, branch: Optional[str] = None) -> dict:
        result = self.fetch_quality_gate_status(pull_request=pull_request, branch=branch)
        if not isinstance(result, dict):
            return {"status": "ERROR", "checked": False, "count": None}

        ps = result.get("projectStatus")
        status = ps.get("status") if isinstance(ps, dict) else result.get("status")

        if status != "OK":
            return {"status": "ERROR", "checked": False, "count": None}

        endpoint = "/api/issues/search"
        params = {
            "componentKeys": self.project_key,
            "types": "VULNERABILITY,SECURITY_HOTSPOT",
            "statuses": "OPEN",
        }
        if self.organization:
            params["organization"] = self.organization
        if pull_request:
            params["pullRequest"] = pull_request
        elif branch:
            params["branch"] = branch

        search_result = self._api_request(endpoint, params)
        if not isinstance(search_result, dict):
            return {"status": "ERROR", "checked": False, "count": None}
        if search_result.get("checked") is False or search_result.get("status") in ("ERROR", "UNAVAILABLE"):
            return {"status": "ERROR", "checked": False, "count": None}
        if "total" not in search_result and "issues" not in search_result:
            return {"status": "ERROR", "checked": False, "count": None}

        return search_result
