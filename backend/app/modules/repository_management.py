from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.exceptions import (
    ConflictError,
    GitHubApiError,
    ResourceNotFoundError,
    ValidationDomainError,
)
from app.models.db_models import Repository, RepositoryVersion
from app.modules.git_checkout import (
    is_local_git_repository,
    list_tags_via_git,
    validate_local_git_repository,
)
from app.modules.github_integration import (
    GitHubClient,
    is_github_url,
    parse_github_url,
)


DEFAULT_REPO_CONFIG: dict[str, Any] = {
    "branch_patterns": ["main"],
    "include_paths": ["**/*"],
    "exclude_paths": [
        "**/.git/**",
        "**/node_modules/**",
        "**/venv/**",
        "**/.venv/**",
        "**/__pycache__/**",
        "**/dist/**",
        "**/build/**",
    ],
}


def validate_repository_source(remote_url: str, github_token: str | None = None) -> dict[str, Any]:
    """
    Validate a repository URL (GitHub) or local Git repository path.
    Does not fabricate metadata: validates directly against GitHub API or local Git.
    """
    cleaned = remote_url.strip()
    if not cleaned:
        raise ValidationDomainError("Repository URL or path cannot be empty.")

    if is_github_url(cleaned):
        owner, repo_name = parse_github_url(cleaned)
        client = GitHubClient(token=github_token)
        try:
            meta = client.validate_repository(owner, repo_name)
            return {
                "valid": True,
                "provider": "GitHub",
                "remote_url": meta.get("clone_url") or f"https://github.com/{owner}/{repo_name}.git",
                "owner": meta["owner"],
                "name": meta["name"],
                "full_name": meta["full_name"],
                "default_branch": meta["default_branch"],
                "primary_language": meta["primary_language"],
                "private": meta["private"],
                "description": meta["description"],
            }
        except GitHubApiError:
            # Propagate authentic GitHub API errors clearly without fabricating success
            raise

    if is_local_git_repository(cleaned):
        meta = validate_local_git_repository(cleaned)
        return {
            "valid": True,
            "provider": "LocalGit",
            "remote_url": meta["clone_url"],
            "owner": meta["owner"],
            "name": meta["name"],
            "full_name": meta["full_name"],
            "default_branch": meta["default_branch"],
            "primary_language": meta["primary_language"],
            "private": False,
            "description": "Local Git repository",
        }

    raise ValidationDomainError(
        "Unsupported or unreachable repository source. Provide a valid GitHub URL "
        "(https://github.com/<owner>/<repo>) or an existing local Git repository path."
    )


def register_repository(
    db: Session,
    remote_url: str,
    github_token: str | None = None,
    config_overrides: dict[str, Any] | None = None,
) -> Repository:
    """Validate and persist a repository configuration."""
    validation = validate_repository_source(remote_url, github_token=github_token)
    canonical_url = validation["remote_url"]

    existing = db.scalar(select(Repository).where(Repository.remote_url == canonical_url))
    if existing:
        raise ConflictError(
            f"Repository '{canonical_url}' is already registered.",
            details={"repository_id": existing.id},
        )

    merged_config = {**DEFAULT_REPO_CONFIG, **(config_overrides or {})}
    repo = Repository(
        name=validation["name"],
        owner=validation["owner"],
        provider=validation["provider"],
        remote_url=canonical_url,
        default_branch=validation["default_branch"],
        primary_language=validation["primary_language"],
        config_json=merged_config,
    )
    db.add(repo)
    db.commit()
    db.refresh(repo)
    return repo


def list_repositories(db: Session) -> list[Repository]:
    return list(db.scalars(select(Repository).order_by(Repository.created_at.desc())).all())


def get_repository_or_404(db: Session, repository_id: str) -> Repository:
    repo = db.get(Repository, repository_id)
    if not repo:
        raise ResourceNotFoundError(f"Repository '{repository_id}' not found.")
    return repo


def update_repository_config(
    db: Session,
    repository_id: str,
    default_branch: str | None = None,
    config_updates: dict[str, Any] | None = None,
) -> Repository:
    repo = get_repository_or_404(db, repository_id)
    if default_branch:
        repo.default_branch = default_branch
    if config_updates:
        repo.config_json = {**(repo.config_json or {}), **config_updates}
    db.commit()
    db.refresh(repo)
    return repo


def retrieve_repository_tags(
    db: Session,
    repository_id: str,
    github_token: str | None = None,
) -> list[dict[str, Any]]:
    """Fetch real Git tags for a registered repository from GitHub API or Git."""
    repo = get_repository_or_404(db, repository_id)
    if repo.provider == "GitHub" and is_github_url(repo.remote_url):
        owner, repo_name = parse_github_url(repo.remote_url)
        client = GitHubClient(token=github_token)
        try:
            return client.list_tags(owner, repo_name)
        except GitHubApiError:
            # Fall back to git ls-remote if unauthenticated GitHub REST rate limit hits
            return list_tags_via_git(repo.remote_url)

    return list_tags_via_git(repo.remote_url)


def select_repository_version(
    db: Session,
    repository_id: str,
    ref_name: str,
    ref_type: str = "tag",
    commit_sha: str | None = None,
) -> RepositoryVersion:
    """Persist a selected version/tag for tracking and analysis."""
    get_repository_or_404(db, repository_id)
    cleaned_ref = ref_name.strip()
    if not cleaned_ref:
        raise ValidationDomainError("Version reference name cannot be empty.")

    existing = db.scalar(
        select(RepositoryVersion).where(
            RepositoryVersion.repository_id == repository_id,
            RepositoryVersion.ref_name == cleaned_ref,
        )
    )
    if existing:
        existing.is_selected = True
        existing.ref_type = ref_type
        if commit_sha:
            existing.commit_sha = commit_sha
        db.commit()
        db.refresh(existing)
        return existing

    version = RepositoryVersion(
        repository_id=repository_id,
        ref_name=cleaned_ref,
        ref_type=ref_type,
        commit_sha=commit_sha,
        is_selected=True,
    )
    db.add(version)
    db.commit()
    db.refresh(version)
    return version


def list_selected_versions(db: Session, repository_id: str) -> list[RepositoryVersion]:
    get_repository_or_404(db, repository_id)
    return list(
        db.scalars(
            select(RepositoryVersion)
            .where(RepositoryVersion.repository_id == repository_id)
            .order_by(RepositoryVersion.selected_at.desc())
        ).all()
    )
