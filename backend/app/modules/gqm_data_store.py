"""
Read-only data loader connecting FastAPI endpoints to the normalized GQM dataset
in data/ and raw tool outputs in raw/.

Zero hardcoded metrics: all goals, questions, values, statuses, and raw file
listings come directly from disk.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Any

from app.core.config import settings
from app.core.exceptions import ResourceNotFoundError, ValidationDomainError


def _load_json_file(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ResourceNotFoundError(f"Unable to read dataset file '{path}': {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ValidationDomainError(f"Invalid JSON in dataset file '{path}': {exc}") from exc


def get_summary_data(goal_id: str | None = None) -> dict[str, Any]:
    """Return data/summary.json, optionally filtered to a single goal_id (e.g. G1)."""
    summary_path = settings.GQM_DATA_DIR / "summary.json"
    if not summary_path.exists():
        raise ResourceNotFoundError(
            f"Summary dataset not found at '{summary_path}'. Run `python scripts/build_summary.py --version all` first."
        )

    summary = _load_json_file(summary_path)
    if not goal_id:
        return summary

    normalized_goal = goal_id.strip().upper()
    matching = [g for g in summary.get("goals", []) if g.get("goal_id") == normalized_goal]
    if not matching:
        raise ResourceNotFoundError(f"Goal '{goal_id}' was not found in data/summary.json.")

    return {
        **summary,
        "goals": matching,
        "status_counts": matching[0].get("status_counts", {}),
    }


def list_goals() -> dict[str, Any]:
    """Return all GQM goals and their question/metric status counts from data/summary.json."""
    summary = get_summary_data()
    goals = []
    for goal in summary.get("goals", []):
        goals.append(
            {
                "goal_id": goal["goal_id"],
                "goal": goal["goal"],
                "status_counts": goal.get("status_counts", {}),
                "question_ids": [q["question_id"] for q in goal.get("questions", [])],
                "questions": goal.get("questions", []),
            }
        )

    return {
        "generated_at": summary.get("generated_at"),
        "project": summary.get("project", {}),
        "status_counts": summary.get("status_counts", {}),
        "goals": goals,
    }


def list_available_versions() -> list[str]:
    """Discover version subdirectories present in data/<version>/."""
    if not settings.GQM_DATA_DIR.exists():
        return []
    return sorted(
        p.name for p in settings.GQM_DATA_DIR.iterdir() if p.is_dir() and not p.name.startswith(".")
    )


def get_goal_metrics(goal_id: str, version: str | None = None) -> dict[str, Any]:
    """
    Read per-version JSON files from data/<version>/*.json matching `goal_id`,
    alongside the merged comparison view from data/summary.json.
    """
    normalized_goal = goal_id.strip().upper()
    summary = get_summary_data(goal_id=normalized_goal)
    goal_summary = summary["goals"][0]

    available_versions = list_available_versions()
    if version:
        if version not in available_versions:
            raise ResourceNotFoundError(
                f"Version '{version}' not found in '{settings.GQM_DATA_DIR}'. Available: {available_versions}"
            )
        target_versions = [version]
    else:
        configured = summary.get("project", {}).get("versions") or available_versions
        target_versions = [v for v in configured if v in available_versions]

    by_version: dict[str, Any] = {}
    for ver in target_versions:
        ver_dir = settings.GQM_DATA_DIR / ver
        metrics: list[dict[str, Any]] = []
        artifacts: dict[str, Any] = {}

        for json_file in sorted(ver_dir.glob("*.json")):
            payload = _load_json_file(json_file)
            if str(payload.get("goal_id", "")).upper() != normalized_goal:
                continue

            for m in payload.get("metrics", []):
                if str(m.get("goal_id", "")).upper() == normalized_goal:
                    metrics.append(m)

            # Preserve domain-specific supporting tables (top complex methods, Halstead, FP items, etc.)
            extra = {
                k: v
                for k, v in payload.items()
                if k not in ("goal_id", "goal", "version", "metrics")
            }
            if extra:
                artifacts[json_file.name] = extra

        by_version[ver] = {
            "version": ver,
            "metrics": metrics,
            "details": artifacts,
        }

    return {
        "goal_id": normalized_goal,
        "goal": goal_summary["goal"],
        "project": summary.get("project", {}),
        "status_counts": goal_summary.get("status_counts", {}),
        "questions": goal_summary.get("questions", []),
        "by_version": by_version,
    }


def list_raw_files(folder: str | None = None) -> dict[str, Any]:
    """List raw tool outputs saved in raw/, optionally filtered by top-level subfolder."""
    raw_dir = settings.RAW_OUTPUT_DIR
    if not raw_dir.exists():
        raise ResourceNotFoundError(f"Raw outputs directory not found at '{raw_dir}'.")

    search_root = raw_dir
    if folder:
        candidate = (raw_dir / folder).resolve()
        if raw_dir.resolve() not in candidate.parents and candidate != raw_dir.resolve():
            raise ValidationDomainError("Invalid raw folder path.")
        if not candidate.exists() or not candidate.is_dir():
            raise ResourceNotFoundError(f"Raw folder '{folder}' not found under '{raw_dir}'.")
        search_root = candidate

    files: list[dict[str, Any]] = []
    total_size = 0
    for path in sorted(search_root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(raw_dir).as_posix()
        parts = rel.split("/")
        top_folder = parts[0] if len(parts) > 1 else ""
        stat = path.stat()
        total_size += stat.st_size
        files.append(
            {
                "relative_path": rel,
                "folder": top_folder,
                "name": path.name,
                "extension": path.suffix.lower(),
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
            }
        )

    folders = sorted({f["folder"] for f in files if f["folder"]})
    return {
        "raw_dir": raw_dir.name,
        "folders": folders,
        "total_files": len(files),
        "total_size_bytes": total_size,
        "files": files,
    }


def resolve_raw_file_path(relative_path: str) -> Path:
    """Resolve a user-supplied relative path safely inside raw/, rejecting path traversal."""
    raw_dir = settings.RAW_OUTPUT_DIR.resolve()
    target = (raw_dir / relative_path).resolve()
    if raw_dir not in target.parents:
        raise ValidationDomainError("Invalid raw file path.")
    if not target.exists() or not target.is_file():
        raise ResourceNotFoundError(f"Raw file '{relative_path}' not found.")
    return target


def read_raw_file_preview(relative_path: str, max_lines: int = 200) -> dict[str, Any]:
    """Safely read up to `max_lines` of a raw file for inspection without loading huge blobs."""
    raw_dir = settings.RAW_OUTPUT_DIR.resolve()
    target = resolve_raw_file_path(relative_path)

    capped_lines = max(1, min(max_lines, 1000))
    lines: list[str] = []
    truncated = False
    with target.open("r", encoding="utf-8", errors="replace") as fh:
        for idx, line in enumerate(fh):
            if idx >= capped_lines:
                truncated = True
                break
            lines.append(line.rstrip("\r\n"))

    return {
        "relative_path": target.relative_to(raw_dir).as_posix(),
        "size_bytes": target.stat().st_size,
        "line_count_returned": len(lines),
        "truncated": truncated,
        "content": "\n".join(lines),
    }
