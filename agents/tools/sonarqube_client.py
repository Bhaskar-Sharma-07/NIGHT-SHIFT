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

    def __init__(self):
        self.base_url = os.getenv("SONARQUBE_URL", "https://sonarcloud.io").strip("/")
        self.token = _get_env_or_fail("SONARQUBE_TOKEN", required=True)
        self.project_key = _get_env_or_fail("SONARQUBE_PROJECT_KEY", required=True)
        self.organization = os.getenv("SONARQUBE_ORGANIZATION", "")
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
            "organization": self.organization,
            "types": types,
            "severities": severities,
            "statuses": statuses,
        }
        return self._api_request(endpoint, params)

    def fetch_hotspots(self) -> dict:
        endpoint = "/api/hotspots/search"
        params = {
            "projectKey": self.project_key
        }
        return self._api_request(endpoint, params)

    def fetch_duplications(self) -> dict:
        endpoint = "/api/measures/component"
        params = {
            "component": self.project_key,
            "metricKeys": "duplicated_blocks,duplicated_lines_density",
        }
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
        return self._api_request(endpoint, params)

    def check_new_security_issues(self, pull_request: Optional[int] = None, branch: Optional[str] = None) -> dict:
        result = self.fetch_quality_gate_status(pull_request=pull_request, branch=branch)
        if result.get("status") != "OK":
            return {"status": "ERROR", "checked": False, "count": None}
        endpoint = "/api/issues/search"
        params = {
            "componentKeys": self.project_key,
            "organization": self.organization,
            "types": "VULNERABILITY,SECURITY_HOTSPOT",
            "statuses": "OPEN",
        }
        if pull_request:
            params["pullRequest"] = pull_request
        elif branch:
            params["branch"] = branch
        return self._api_request(endpoint, params)
