import re
from typing import Any
import requests
from app.core.config import settings
from app.core.exceptions import GitHubApiError, ResourceNotFoundError, ValidationDomainError


GITHUB_HTTPS_PATTERN = re.compile(
    r"^https?://(?:www\.)?github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$"
)
GITHUB_SSH_PATTERN = re.compile(
    r"^git@github\.com:([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?$"
)


def is_github_url(url: str) -> bool:
    cleaned = url.strip()
    return bool(GITHUB_HTTPS_PATTERN.match(cleaned) or GITHUB_SSH_PATTERN.match(cleaned))


def parse_github_url(url: str) -> tuple[str, str]:
    """Extract (owner, repo) from a GitHub HTTPS or SSH URL."""
    cleaned = url.strip()
    match = GITHUB_HTTPS_PATTERN.match(cleaned) or GITHUB_SSH_PATTERN.match(cleaned)
    if not match:
        raise ValidationDomainError(
            "Invalid GitHub repository URL. Expected format: https://github.com/<owner>/<repo>."
        )
    owner, repo = match.group(1), match.group(2)
    return owner, repo


class GitHubClient:
    """Client for GitHub REST API v3 repository, tag, issue, and PR retrieval."""

    def __init__(
        self,
        base_url: str | None = None,
        token: str | None = None,
        timeout: int | None = None,
    ) -> None:
        self.base_url = (base_url or settings.GITHUB_API_BASE_URL).rstrip("/")
        self.token = token if token is not None else settings.GITHUB_TOKEN
        self.timeout = timeout or settings.REQUEST_TIMEOUT_SECONDS
        self.session = requests.Session()
        self.session.headers.update(
            {
                "Accept": "application/vnd.github+json",
                "User-Agent": "SoftwareMetrics-FastAPI/0.1",
            }
        )
        if self.token:
            self.session.headers["Authorization"] = f"Bearer {self.token}"

    def _get(self, path: str, params: dict[str, Any] | None = None) -> requests.Response:
        url = f"{self.base_url}{path}"
        try:
            response = self.session.get(url, params=params, timeout=self.timeout)
        except requests.Timeout as exc:
            raise GitHubApiError(
                "Timed out while contacting the GitHub API.",
                status_code=504,
                details={"url": url},
            ) from exc
        except requests.RequestException as exc:
            raise GitHubApiError(
                f"Unable to reach the GitHub API: {exc}",
                status_code=503,
                details={"url": url},
            ) from exc

        if response.status_code == 404:
            raise ResourceNotFoundError(
                "GitHub repository was not found or is private without credentials.",
                details={"url": url},
            )
        if response.status_code in (401, 403):
            message = "GitHub API authentication or rate-limit error."
            try:
                payload = response.json()
                if isinstance(payload, dict) and payload.get("message"):
                    message = payload["message"]
            except ValueError:
                pass
            raise GitHubApiError(
                message,
                status_code=502 if response.status_code == 403 else 401,
                details={"status_code": response.status_code},
            )
        if response.status_code >= 400:
            raise GitHubApiError(
                f"GitHub API returned unexpected status {response.status_code}.",
                status_code=502,
            )
        return response

    def validate_repository(self, owner: str, repo: str) -> dict[str, Any]:
        """Verify repository existence on GitHub and return canonical metadata."""
        response = self._get(f"/repos/{owner}/{repo}")
        data = response.json()
        return {
            "owner": data.get("owner", {}).get("login", owner),
            "name": data.get("name", repo),
            "full_name": data.get("full_name", f"{owner}/{repo}"),
            "html_url": data.get("html_url"),
            "clone_url": data.get("clone_url"),
            "default_branch": data.get("default_branch", "main"),
            "primary_language": data.get("language"),
            "private": bool(data.get("private", False)),
            "description": data.get("description"),
            "stargazers_count": data.get("stargazers_count", 0),
        }

    def list_tags(
        self, owner: str, repo: str, per_page: int = 100, max_pages: int = 3
    ) -> list[dict[str, Any]]:
        """Retrieve Git tags for a repository from the GitHub REST API."""
        tags: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            response = self._get(
                f"/repos/{owner}/{repo}/tags",
                params={"per_page": per_page, "page": page},
            )
            batch = response.json()
            if not isinstance(batch, list) or not batch:
                break
            for item in batch:
                tags.append(
                    {
                        "name": item.get("name"),
                        "commit_sha": (item.get("commit") or {}).get("sha"),
                        "zipball_url": item.get("zipball_url"),
                        "tarball_url": item.get("tarball_url"),
                    }
                )
            if len(batch) < per_page:
                break
        return tags

    def list_issues(
        self,
        owner: str,
        repo: str,
        state: str = "all",
        per_page: int = 100,
        max_pages: int = 2,
    ) -> list[dict[str, Any]]:
        """Fetch issues (excluding pull requests) for defect and requirements metrics."""
        issues: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            response = self._get(
                f"/repos/{owner}/{repo}/issues",
                params={"state": state, "per_page": per_page, "page": page},
            )
            batch = response.json()
            if not isinstance(batch, list) or not batch:
                break
            for item in batch:
                # GitHub's /issues endpoint returns both issues and PRs; filter out PRs
                if "pull_request" in item:
                    continue
                labels = [
                    lbl.get("name", "").lower()
                    for lbl in (item.get("labels") or [])
                    if isinstance(lbl, dict)
                ]
                issues.append(
                    {
                        "number": item.get("number"),
                        "title": item.get("title"),
                        "state": item.get("state"),
                        "labels": labels,
                        "created_at": item.get("created_at"),
                        "closed_at": item.get("closed_at"),
                        "updated_at": item.get("updated_at"),
                    }
                )
            if len(batch) < per_page:
                break
        return issues

    def list_pull_requests(
        self,
        owner: str,
        repo: str,
        state: str = "all",
        per_page: int = 100,
        max_pages: int = 2,
    ) -> list[dict[str, Any]]:
        """Fetch pull requests for review efficiency and change lead-time metrics."""
        prs: list[dict[str, Any]] = []
        for page in range(1, max_pages + 1):
            response = self._get(
                f"/repos/{owner}/{repo}/pulls",
                params={"state": state, "per_page": per_page, "page": page},
            )
            batch = response.json()
            if not isinstance(batch, list) or not batch:
                break
            for item in batch:
                prs.append(
                    {
                        "number": item.get("number"),
                        "title": item.get("title"),
                        "state": item.get("state"),
                        "created_at": item.get("created_at"),
                        "closed_at": item.get("closed_at"),
                        "merged_at": item.get("merged_at"),
                    }
                )
            if len(batch) < per_page:
                break
        return prs


def fetch_github_activity_safe(
    remote_url: str,
    github_token: str | None = None,
) -> dict[str, Any]:
    """
    Attempt to collect GitHub Issues & PRs for a GitHub repository.
    Never crashes source analysis if offline or rate-limited; instead returns
    available=False with an explicit reason so metrics remain honest.
    """
    if not is_github_url(remote_url):
        return {
            "available": False,
            "reason": "Repository is not hosted on GitHub; GitHub Issues/PRs unavailable.",
            "issues": [],
            "pull_requests": [],
        }

    owner, repo = parse_github_url(remote_url)
    client = GitHubClient(token=github_token, timeout=8)
    try:
        issues = client.list_issues(owner, repo, max_pages=1)
        prs = client.list_pull_requests(owner, repo, max_pages=1)
        return {
            "available": True,
            "owner": owner,
            "repo": repo,
            "issues": issues,
            "pull_requests": prs,
        }
    except (GitHubApiError, ResourceNotFoundError) as exc:
        return {
            "available": False,
            "reason": f"GitHub Issues/PRs could not be fetched: {exc.message}",
            "issues": [],
            "pull_requests": [],
        }
