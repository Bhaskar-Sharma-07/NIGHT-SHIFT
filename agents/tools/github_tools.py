"""GitHub REST API integration tools."""

import base64
import os
from typing import Any
import requests


def _get_headers() -> dict[str, str]:
    """Return common headers for GitHub API requests."""
    token = os.getenv("GITHUB_TOKEN", "")
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _api_request(
    method: str,
    endpoint: str,
    json_data: dict[str, Any] | None = None,
    params: dict[str, Any] | None = None,
) -> Any:
    """Make an HTTP request to the GitHub REST API with a 15-second timeout.

    Raises:
        requests.RequestException: If the HTTP request fails.
    """
    url = f"https://api.github.com/{endpoint.lstrip('/')}"
    headers = _get_headers()
    try:
        response = requests.request(
            method=method,
            url=url,
            headers=headers,
            json=json_data,
            params=params,
            timeout=15,
        )
        response.raise_for_status()
        if response.status_code == 204:
            return {}
        return response.json()
    except requests.RequestException as err:
        raise requests.RequestException(f"GitHub API request failed: {err}") from err


def _assert_not_protected_branch(branch_name: str) -> None:
    """Ensure operations are forbidden on protected branches like main/master."""
    if branch_name.lower() in ("main", "master", "default"):
        raise ValueError(
            f"Direct commits/pushes to protected branch '{branch_name}' are forbidden."
        )


def fetch_open_issues(repo: str, per_page: int = 20) -> list[dict[str, Any]]:
    """Fetch open issues for a repository, excluding pull requests."""
    endpoint = f"repos/{repo}/issues"
    data = _api_request("GET", endpoint, params={"state": "open", "per_page": per_page})
    if not isinstance(data, list):
        return []
    return [item for item in data if "pull_request" not in item]


def search_similar_issues(
    repo: str, query_title: str, limit: int = 3
) -> list[dict[str, Any]]:
    """Search for issues with similar titles in a repository."""
    q = f"repo:{repo} is:issue {query_title}"
    data = _api_request("GET", "search/issues", params={"q": q, "per_page": limit})
    if isinstance(data, dict) and "items" in data:
        return data["items"][:limit]
    return []


def label_already_applied(issue: dict[str, Any], label_name: str) -> bool:
    """Check if a label is already applied to an issue."""
    labels = issue.get("labels", [])
    for label in labels:
        if isinstance(label, dict) and label.get("name") == label_name:
            return True
        if isinstance(label, str) and label == label_name:
            return True
    return False


def add_labels(
    repo: str, issue_number: int, labels: list[str]
) -> list[dict[str, Any]]:
    """Add labels to an issue in a repository."""
    endpoint = f"repos/{repo}/issues/{issue_number}/labels"
    res = _api_request("POST", endpoint, json_data={"labels": labels})
    return res if isinstance(res, list) else []


def comment_marker_exists(repo: str, issue_number: int, marker: str) -> bool:
    """Check if any comment on the issue contains the specified marker."""
    endpoint = f"repos/{repo}/issues/{issue_number}/comments"
    comments = _api_request("GET", endpoint)
    if isinstance(comments, list):
        for comment in comments:
            if isinstance(comment, dict) and marker in str(comment.get("body", "")):
                return True
    return False


def post_comment_once(
    repo: str, issue_number: int, body: str, idempotency_key: str
) -> dict[str, Any] | None:
    """Post a comment to an issue embedding an idempotency marker tag."""
    marker = f"<!-- nightshift:{idempotency_key} -->"
    if comment_marker_exists(repo, issue_number, marker):
        return None
    full_body = f"{body}\n\n{marker}"
    endpoint = f"repos/{repo}/issues/{issue_number}/comments"
    res = _api_request("POST", endpoint, json_data={"body": full_body})
    return res if isinstance(res, dict) else None


def get_default_branch(repo: str) -> str:
    """Fetch the default branch name for a repository."""
    data = _api_request("GET", f"repos/{repo}")
    if isinstance(data, dict) and "default_branch" in data:
        return str(data["default_branch"])
    return "main"


def branch_exists(repo: str, branch_name: str) -> bool:
    """Check if a branch exists in the repository."""
    try:
        res = _api_request("GET", f"repos/{repo}/branches/{branch_name}")
        return isinstance(res, dict) and "name" in res
    except requests.RequestException:
        return False


def create_branch(repo: str, branch_name: str, from_branch: str) -> dict[str, Any]:
    """Create a new branch from a specified base branch."""
    _assert_not_protected_branch(branch_name)
    ref_data = _api_request("GET", f"repos/{repo}/git/ref/heads/{from_branch}")
    sha = ref_data["object"]["sha"]
    endpoint = f"repos/{repo}/git/refs"
    payload = {"ref": f"refs/heads/{branch_name}", "sha": sha}
    res = _api_request("POST", endpoint, json_data=payload)
    return res if isinstance(res, dict) else {}


def commit_file(
    repo: str, branch_name: str, file_path: str, content: str, message: str
) -> dict[str, Any]:
    """Commit content to a file in a non-default branch."""
    _assert_not_protected_branch(branch_name)
    encoded = base64.b64encode(content.encode("utf-8")).decode("utf-8")
    get_url = f"repos/{repo}/contents/{file_path}"
    sha = None
    try:
        existing = _api_request("GET", get_url, params={"ref": branch_name})
        if isinstance(existing, dict) and "sha" in existing:
            sha = existing["sha"]
    except requests.RequestException:
        sha = None

    payload: dict[str, Any] = {
        "message": message,
        "content": encoded,
        "branch": branch_name,
    }
    if sha:
        payload["sha"] = sha
    res = _api_request("PUT", get_url, json_data=payload)
    return res if isinstance(res, dict) else {}


def create_draft_pr(
    repo: str, title: str, body: str, head_branch: str, base_branch: str
) -> dict[str, Any]:
    """Create a draft pull request."""
    payload = {
        "title": title,
        "body": body,
        "head": head_branch,
        "base": base_branch,
        "draft": True,
    }
    res = _api_request("POST", f"repos/{repo}/pulls", json_data=payload)
    return res if isinstance(res, dict) else {}


def open_pr_for_branch(repo: str, branch_name: str) -> dict[str, Any]:
    """Open a pull request from branch_name to the repository's default branch."""
    default_branch = get_default_branch(repo)
    title = f"Automated updates from {branch_name}"
    body = "Pull request automatically created by NightShift agent."
    return create_draft_pr(repo, title, body, branch_name, default_branch)
