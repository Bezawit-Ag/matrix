from fastapi import APIRouter, Depends, Header, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.modules import repository_management
from app.modules.git_checkout import is_local_git_repository, list_tags_via_git
from app.modules.github_integration import GitHubClient, is_github_url, parse_github_url
from app.schemas.repository import (
    GitTagResponse,
    RepositoryConfigUpdateRequest,
    RepositoryRegisterRequest,
    RepositoryResponse,
    RepositoryValidateRequest,
    RepositoryValidationResponse,
    RepositoryVersionResponse,
    VersionSelectRequest,
)

router = APIRouter(prefix="/repositories", tags=["Repositories & Versions"])


@router.post("/validate", response_model=RepositoryValidationResponse)
def validate_repository(
    payload: RepositoryValidateRequest,
    x_github_token: str | None = Header(default=None),
) -> RepositoryValidationResponse:
    result = repository_management.validate_repository_source(
        payload.remote_url, github_token=x_github_token
    )
    return RepositoryValidationResponse(**result)


@router.post("/tags", response_model=list[GitTagResponse])
def preview_tags_for_url(
    payload: RepositoryValidateRequest,
    x_github_token: str | None = Header(default=None),
) -> list[GitTagResponse]:
    cleaned = payload.remote_url.strip()
    if is_github_url(cleaned):
        owner, repo = parse_github_url(cleaned)
        tags = GitHubClient(token=x_github_token).list_tags(owner, repo)
        return [GitTagResponse(**t) for t in tags]
    if is_local_git_repository(cleaned):
        return [GitTagResponse(**t) for t in list_tags_via_git(cleaned)]
    repository_management.validate_repository_source(cleaned, github_token=x_github_token)
    return []


@router.post("", response_model=RepositoryResponse, status_code=status.HTTP_201_CREATED)
def register_repository(
    payload: RepositoryRegisterRequest,
    db: Session = Depends(get_db),
    x_github_token: str | None = Header(default=None),
) -> RepositoryResponse:
    config_overrides = {}
    if payload.include_paths is not None:
        config_overrides["include_paths"] = payload.include_paths
    if payload.exclude_paths is not None:
        config_overrides["exclude_paths"] = payload.exclude_paths
    if payload.branch_patterns is not None:
        config_overrides["branch_patterns"] = payload.branch_patterns

    repo = repository_management.register_repository(
        db=db,
        remote_url=payload.remote_url,
        github_token=x_github_token,
        config_overrides=config_overrides or None,
    )
    return RepositoryResponse.model_validate(repo)


@router.get("", response_model=list[RepositoryResponse])
def list_repositories(db: Session = Depends(get_db)) -> list[RepositoryResponse]:
    repos = repository_management.list_repositories(db)
    return [RepositoryResponse.model_validate(r) for r in repos]


@router.get("/{repository_id}", response_model=RepositoryResponse)
def get_repository(
    repository_id: str, db: Session = Depends(get_db)
) -> RepositoryResponse:
    repo = repository_management.get_repository_or_404(db, repository_id)
    return RepositoryResponse.model_validate(repo)


@router.put("/{repository_id}/config", response_model=RepositoryResponse)
def update_repository_config(
    repository_id: str,
    payload: RepositoryConfigUpdateRequest,
    db: Session = Depends(get_db),
) -> RepositoryResponse:
    updates = {}
    if payload.include_paths is not None:
        updates["include_paths"] = payload.include_paths
    if payload.exclude_paths is not None:
        updates["exclude_paths"] = payload.exclude_paths
    if payload.branch_patterns is not None:
        updates["branch_patterns"] = payload.branch_patterns

    repo = repository_management.update_repository_config(
        db=db,
        repository_id=repository_id,
        default_branch=payload.default_branch,
        config_updates=updates or None,
    )
    return RepositoryResponse.model_validate(repo)


@router.get("/{repository_id}/tags", response_model=list[GitTagResponse])
def get_repository_tags(
    repository_id: str,
    db: Session = Depends(get_db),
    x_github_token: str | None = Header(default=None),
) -> list[GitTagResponse]:
    tags = repository_management.retrieve_repository_tags(
        db=db, repository_id=repository_id, github_token=x_github_token
    )
    return [GitTagResponse(**t) for t in tags]


@router.post(
    "/{repository_id}/versions/select",
    response_model=RepositoryVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def select_version(
    repository_id: str,
    payload: VersionSelectRequest,
    db: Session = Depends(get_db),
) -> RepositoryVersionResponse:
    version = repository_management.select_repository_version(
        db=db,
        repository_id=repository_id,
        ref_name=payload.ref_name,
        ref_type=payload.ref_type,
        commit_sha=payload.commit_sha,
    )
    return RepositoryVersionResponse.model_validate(version)


@router.get("/{repository_id}/versions", response_model=list[RepositoryVersionResponse])
def list_versions(
    repository_id: str, db: Session = Depends(get_db)
) -> list[RepositoryVersionResponse]:
    versions = repository_management.list_selected_versions(db, repository_id)
    return [RepositoryVersionResponse.model_validate(v) for v in versions]
