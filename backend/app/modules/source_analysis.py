from datetime import datetime, timezone
from fnmatch import fnmatch
import os
from pathlib import Path
from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.collectors.base import AnalysisContext, CollectorRegistry, SourceFileEntry
from app.core.exceptions import ResourceNotFoundError
from app.models.db_models import AnalysisRun, MetricResult
from app.modules.cost_effort_metrics import CostEffortMetricsCollector
from app.modules.git_checkout import checkout_version, collect_git_history
from app.modules.github_integration import fetch_github_activity_safe
from app.modules.oo_metrics import ObjectOrientedMetricsCollector
from app.modules.quality_metrics import QualityMetricsCollector
from app.modules.repository_management import get_repository_or_404
from app.modules.requirements_change_metrics import RequirementsChangeMetricsCollector
from app.modules.size_complexity_metrics import (
    ComplexityMetricCollector,
    LocMetricCollector,
)
from app.modules.tool_wrappers import LizardRadonWrapperCollector


EXTENSION_LANGUAGE_MAP: dict[str, str] = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".java": "Java",
    ".go": "Go",
    ".c": "C",
    ".h": "C",
    ".cpp": "C++",
    ".hpp": "C++",
    ".cc": "C++",
    ".cs": "C#",
    ".rs": "Rust",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "CSS",
    ".sql": "SQL",
    ".sh": "Shell",
    ".bash": "Shell",
    ".yml": "YAML",
    ".yaml": "YAML",
    ".toml": "TOML",
    ".json": "JSON",
    ".md": "Markdown",
}

DEFAULT_IGNORED_DIRS = {
    ".git",
    "node_modules",
    "venv",
    ".venv",
    "__pycache__",
    "dist",
    "build",
    ".mypy_cache",
    ".pytest_cache",
}


def build_default_collector_registry() -> CollectorRegistry:
    """Register all active and planned metric collectors."""
    registry = CollectorRegistry()
    registry.register(LocMetricCollector())
    registry.register(ComplexityMetricCollector())
    registry.register(ObjectOrientedMetricsCollector())
    registry.register(QualityMetricsCollector())
    registry.register(RequirementsChangeMetricsCollector())
    registry.register(CostEffortMetricsCollector())
    registry.register(LizardRadonWrapperCollector())
    return registry


def _matches_any_glob(rel_path: str, patterns: list[str]) -> bool:
    return any(fnmatch(rel_path, pattern) for pattern in patterns)


def discover_source_files(
    checkout_path: Path, config: dict[str, Any] | None = None
) -> list[SourceFileEntry]:
    """Walk checked-out directory (pruning .git/node_modules/venv) and collect source files."""
    cfg = config or {}
    include_patterns = cfg.get("include_paths") or ["**/*"]
    exclude_patterns = cfg.get("exclude_paths") or []

    discovered: list[SourceFileEntry] = []

    for root, dirs, files in os.walk(checkout_path, topdown=True):
        dirs[:] = sorted(d for d in dirs if d not in DEFAULT_IGNORED_DIRS)
        root_path = Path(root)

        for filename in sorted(files):
            path = root_path / filename
            ext = path.suffix.lower()
            language = EXTENSION_LANGUAGE_MAP.get(ext)
            if not language:
                continue

            rel_posix = path.relative_to(checkout_path).as_posix()

            if exclude_patterns and _matches_any_glob(rel_posix, exclude_patterns):
                continue

            if include_patterns and include_patterns != ["**/*"]:
                if not _matches_any_glob(rel_posix, include_patterns):
                    continue

            try:
                size_bytes = path.stat().st_size
            except OSError:
                continue

            discovered.append(
                SourceFileEntry(
                    relative_path=rel_posix,
                    absolute_path=path,
                    language=language,
                    extension=ext,
                    size_bytes=size_bytes,
                )
            )

    return discovered


def start_and_execute_analysis(
    db: Session,
    repository_id: str,
    version_ref: str | None = None,
    collector_ids: list[str] | None = None,
    baselines: dict[str, Any] | None = None,
    github_token: str | None = None,
) -> AnalysisRun:
    """
    Check out the requested version, mine Git history & GitHub activity,
    scan source files, execute registered collectors, and persist real metric results.
    """
    repo = get_repository_or_404(db, repository_id)
    target_ref = (version_ref or repo.default_branch).strip()

    run = AnalysisRun(
        repository_id=repo.id,
        version_ref=target_ref,
        status="running",
    )
    db.add(run)
    db.commit()
    db.refresh(run)

    try:
        checkout_path, commit_sha = checkout_version(
            repository_id=repo.id,
            remote_url=repo.remote_url,
            version_ref=target_ref,
        )
        source_files = discover_source_files(checkout_path, repo.config_json)
        git_history = collect_git_history(checkout_path, commit_sha)
        github_data = fetch_github_activity_safe(
            repo.remote_url, github_token=github_token
        )
        context = AnalysisContext(
            repository_id=repo.id,
            version_ref=target_ref,
            commit_sha=commit_sha,
            checkout_path=checkout_path,
            source_files=source_files,
            repository_config=repo.config_json or {},
            git_history=git_history,
            github_data=github_data,
            baselines=baselines or {},
        )

        registry = build_default_collector_registry()
        collector_results = registry.run_all(context, collector_ids=collector_ids)

        for result in collector_results:
            metric_row = MetricResult(
                analysis_run_id=run.id,
                repository_id=repo.id,
                version_ref=target_ref,
                collector_id=result.collector_id,
                category=result.category,
                status=result.status,
                summary_json={
                    **result.summary,
                    **({"message": result.message} if result.message else {}),
                },
                details_json=result.details,
            )
            db.add(metric_row)

        repo.local_checkout_path = str(checkout_path)
        run.commit_sha = commit_sha
        run.files_scanned = len(source_files)
        run.status = "completed"
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        return run

    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.completed_at = datetime.now(timezone.utc)
        db.commit()
        db.refresh(run)
        raise


def get_analysis_run_or_404(db: Session, analysis_id: str) -> AnalysisRun:
    run = db.get(AnalysisRun, analysis_id)
    if not run:
        raise ResourceNotFoundError(f"Analysis run '{analysis_id}' not found.")
    return run


def list_repository_analyses(db: Session, repository_id: str) -> list[AnalysisRun]:
    get_repository_or_404(db, repository_id)
    return list(
        db.scalars(
            select(AnalysisRun)
            .where(AnalysisRun.repository_id == repository_id)
            .order_by(AnalysisRun.started_at.desc())
        ).all()
    )


def get_latest_completed_run(
    db: Session,
    repository_id: str,
    version_ref: str | None = None,
) -> AnalysisRun:
    get_repository_or_404(db, repository_id)
    stmt = (
        select(AnalysisRun)
        .where(
            AnalysisRun.repository_id == repository_id,
            AnalysisRun.status == "completed",
        )
        .order_by(AnalysisRun.completed_at.desc())
    )
    if version_ref:
        stmt = stmt.where(AnalysisRun.version_ref == version_ref)

    run = db.scalar(stmt)
    if not run:
        target = f"version '{version_ref}'" if version_ref else "any version"
        raise ResourceNotFoundError(
            f"No completed analysis found for repository '{repository_id}' ({target}). "
            "Run POST /api/v1/repositories/{repo_id}/analyses first."
        )
    return run
