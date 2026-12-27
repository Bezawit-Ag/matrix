"""
Shared helpers for Software Metrics collector scripts.

Uses only the Python standard library so every script runs cleanly without
requiring extra packages to be installed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


ROOT_DIR = Path(__file__).resolve().parents[1]
CONFIG_PATH = ROOT_DIR / "config.yaml"


def load_config(config_path: Path = CONFIG_PATH) -> dict[str, Any]:
    """
    Parse simple two-level YAML (mappings and string lists) from config.yaml
    using only Python stdlib.
    """
    if not config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {config_path}")

    root: dict[str, Any] = {}
    # Stack entries: (indent, container_dict_or_list, parent_dict_or_none, key_in_parent_or_none)
    stack: list[tuple[int, Any, dict[str, Any] | None, str | None]] = [
        (-1, root, None, None)
    ]

    for raw_line in config_path.read_text(encoding="utf-8").splitlines():
        line_no_comment = raw_line.split(" #", 1)[0].rstrip()
        if not line_no_comment.strip() or line_no_comment.lstrip().startswith("#"):
            continue

        indent = len(line_no_comment) - len(line_no_comment.lstrip(" "))
        stripped = line_no_comment.strip()

        while len(stack) > 1 and indent < stack[-1][0]:
            stack.pop()
        if len(stack) > 1 and indent == stack[-1][0] and not stripped.startswith("- "):
            stack.pop()

        _, current, owner_dict, owner_key = stack[-1]

        if stripped.startswith("- "):
            item = stripped[2:].strip().strip("'\"")
            if isinstance(current, dict) and current == {} and owner_dict is not None and owner_key is not None:
                new_list: list[str] = [item]
                owner_dict[owner_key] = new_list
                stack[-1] = (indent, new_list, owner_dict, owner_key)
            elif isinstance(current, list):
                current.append(item)
            continue

        while len(stack) > 1 and indent <= stack[-1][0]:
            stack.pop()
        _, current, _, _ = stack[-1]

        if ":" in stripped:
            key, val = stripped.split(":", 1)
            key = key.strip()
            val = val.strip().strip("'\"")
            if val == "":
                container: dict[str, Any] = {}
                current[key] = container
                stack.append((indent, container, current, key))
            else:
                current[key] = val

    return root


def get_configured_versions(config: dict[str, Any]) -> list[str]:
    """Return the list of tags configured in config.yaml."""
    tags = config.get("tags") or config.get("project", {}).get("versions", [])
    return [str(v) for v in tags]


def get_repo_url(config: dict[str, Any]) -> str:
    """Return the repository clone URL from config.yaml."""
    return str(
        config.get("repo_url") or config.get("project", {}).get("repository_url", "")
    )


def resolve_target_versions(version_arg: str, config: dict[str, Any]) -> list[str]:
    """Expand '--version all' or validate a single requested version string."""
    configured = get_configured_versions(config)
    if version_arg.lower() == "all":
        return configured
    if configured and version_arg not in configured:
        raise ValueError(
            f"Unsupported version '{version_arg}'. Expected one of: {', '.join(configured)} or 'all'."
        )
    return [version_arg]


def make_metric(
    *,
    metric: str,
    goal_id: str,
    question_id: str,
    version: str,
    value: Any,
    unit: str,
    tool: str,
    method: str,
    notes: str = "",
    reason: str | None = None,
    assumption: str | None = None,
) -> dict[str, Any]:
    """
    Build a standardized metric record matching project Rule 2 & Rule 3.

    When value is None, 'reason' and 'assumption' are included explicitly so
    unavailable data is always documented rather than invented.
    """
    record: dict[str, Any] = {
        "metric": metric,
        "goal_id": goal_id,
        "question_id": question_id,
        "version": version,
        "value": value,
        "unit": unit,
        "tool": tool,
        "method": method,
        "notes": notes,
    }
    if value is None:
        record["reason"] = reason or "Required source data is not available."
        record["assumption"] = assumption or "No value assumed or fabricated."
    return record


def write_json(path: Path, payload: Any) -> Path:
    """Write formatted JSON to disk, creating parent directories if needed."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return path
