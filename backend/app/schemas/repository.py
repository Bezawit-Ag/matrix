from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, field_validator


class RepositoryValidateRequest(BaseModel):
    remote_url: str = Field(..., min_length=1, max_length=1000)

    @field_validator("remote_url")
    @classmethod
    def strip_remote_url(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("remote_url must not be empty.")
        return cleaned


class RepositoryValidationResponse(BaseModel):
    valid: bool
    provider: str
    remote_url: str
    owner: str
    name: str
    full_name: str
    default_branch: str
    primary_language: str | None = None
    private: bool = False
    description: str | None = None


class RepositoryRegisterRequest(RepositoryValidateRequest):
    include_paths: list[str] | None = None
    exclude_paths: list[str] | None = None
    branch_patterns: list[str] | None = None


class RepositoryConfigUpdateRequest(BaseModel):
    default_branch: str | None = Field(default=None, min_length=1, max_length=150)
    include_paths: list[str] | None = None
    exclude_paths: list[str] | None = None
    branch_patterns: list[str] | None = None


class RepositoryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    owner: str
    provider: str
    remote_url: str
    default_branch: str
    primary_language: str | None = None
    config_json: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class GitTagResponse(BaseModel):
    name: str
    commit_sha: str | None = None
    zipball_url: str | None = None
    tarball_url: str | None = None


class VersionSelectRequest(BaseModel):
    ref_name: str = Field(..., min_length=1, max_length=255)
    ref_type: Literal["tag", "branch", "commit"] = "tag"
    commit_sha: str | None = Field(default=None, max_length=64)

    @field_validator("ref_name")
    @classmethod
    def strip_ref(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("ref_name must not be empty.")
        return cleaned


class RepositoryVersionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    repository_id: str
    ref_name: str
    ref_type: str
    commit_sha: str | None = None
    is_selected: bool
    selected_at: datetime
