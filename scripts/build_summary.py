"""
Step 9: Merge per-version GQM JSON files in data/<version>/ into data/summary.json.

Produces a version-comparison summary organized by Goal -> Question -> Metric,
with values for both versions, absolute change, percent change, and metric status
('measured', 'proxy', or 'not_available').

Usage:
  python scripts/build_summary.py --version all
"""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from common import (  # noqa: E402
    ROOT_DIR,
    get_configured_versions,
    get_repo_url,
    load_config,
    resolve_target_versions,
    write_json,
)

# Canonical GQM Goal and Question catalog matching config.yaml and Steps 1-8.
GOAL_ORDER: list[dict[str, str]] = [
    {"goal_id": "G1", "goal": "Size and complexity"},
    {"goal_id": "G2", "goal": "Object-oriented design"},
    {"goal_id": "G3", "goal": "Testing and quality"},
    {"goal_id": "G4", "goal": "Requirements change"},
    {"goal_id": "G5", "goal": "Cost and effort"},
]

QUESTION_TEXT: dict[str, str] = {
    "Q1.1": "What is the source code size (LOC) of the main codebase?",
    "Q1.2": "How complex is the control flow (Cyclomatic Complexity)?",
    "Q1.3": "What are the Halstead complexity measures of the source code?",
    "Q1.4": "How maintainable is the codebase (Maintainability Index)?",
    "Q1.5": "What is the estimated functional size in Unadjusted Function Points?",
    "Q2.1": "What is the Weighted Methods per Class (WMC) distribution?",
    "Q2.2": "What is the Depth of Inheritance Tree (DIT) distribution?",
    "Q2.3": "What is the Number of Children (NOC) distribution?",
    "Q2.4": "What is the Coupling Between Objects (CBO) distribution?",
    "Q2.5": "What is the Response for a Class (RFC) distribution?",
    "Q2.6": "What is the Lack of Cohesion in Methods (LCOM) distribution?",
    "Q3.1": "What is the post/release defect density (bugs per KLOC)?",
    "Q3.2": "What is the Mean Time to Repair (MTTR) for reported bugs?",
    "Q3.3": "What is the Defect Removal Efficiency (DRE) before release?",
    "Q3.4": "What is the automated test coverage?",
    "Q3.5": "What is the automated test pass rate?",
    "Q3.6": "What percentage of production code is duplicated (>= 100 tokens)?",
    "Q4.1": "What is the requirements volatility across the release interval?",
    "Q4.2": "What is the requirement stability across the release interval?",
    "Q4.3": "What is the change request closure rate?",
    "Q4.4": "What is the mean change implementation time?",
    "Q4.5": "What is the average change impact (files touched per change commit)?",
    "Q4.6": "What is the traceability coverage between Jira issues and commits/PRs?",
    "Q5.1": "What is the peer-review efficiency / participation rate?",
    "Q5.2": "What is the estimated development effort (Basic COCOMO Organic)?",
    "Q5.3": "What is the release schedule variance?",
    "Q5.4": "What is the release cost variance?",
}


def _question_sort_key(question_id: str) -> tuple[int, int, str]:
    """Sort question IDs naturally: Q1.1, Q1.2, ..., Q5.4."""
    cleaned = question_id.lstrip("Qq")
    parts = cleaned.split(".", 1)
    try:
        major = int(parts[0])
        minor = int(parts[1]) if len(parts) > 1 else 0
        return (major, minor, question_id)
    except ValueError:
        return (999, 999, question_id)


def _classify_status(record: dict[str, Any] | None) -> str:
    """Classify a single metric record as measured, proxy, or not_available."""
    if not record or record.get("value") is None:
        return "not_available"
    tool = str(record.get("tool", "")).lower()
    method = str(record.get("method", "")).lower()
    name = str(record.get("metric", "")).lower()
    if "[proxy]" in tool or method.startswith("proxy") or "(proxy" in name:
        return "proxy"
    return "measured"


def _combine_status(per_version_status: dict[str, str], versions: list[str]) -> str:
    """Determine overall comparison status across versions."""
    statuses = [per_version_status.get(v, "not_available") for v in versions]
    if all(s == "not_available" for s in statuses):
        return "not_available"
    if any(s == "proxy" for s in statuses):
        return "proxy"
    if any(s == "measured" for s in statuses):
        return "measured"
    return "not_available"


def load_version_metrics(data_dir: Path, version: str) -> dict[str, dict[str, Any]]:
    """Load all metric JSON files for one version, keyed by question_id."""
    version_dir = data_dir / version
    if not version_dir.exists():
        raise FileNotFoundError(f"Missing version data directory: {version_dir}")

    by_question: dict[str, dict[str, Any]] = {}
    for json_file in sorted(version_dir.glob("*.json")):
        payload = json.loads(json_file.read_text(encoding="utf-8"))
        for item in payload.get("metrics", []):
            qid = item.get("question_id")
            if not qid:
                continue
            by_question[qid] = {
                **item,
                "_source_file": f"data/{version}/{json_file.name}",
            }
    return by_question


def build_summary(config: dict[str, Any], versions: list[str], data_dir: Path) -> dict[str, Any]:
    """Merge per-version normalized JSON files into a unified GQM comparison summary."""
    per_version_data = {v: load_version_metrics(data_dir, v) for v in versions}

    base_version = versions[0]
    target_version = versions[-1]

    # Collect all question IDs discovered across versions
    all_qids: set[str] = set()
    for v_map in per_version_data.values():
        all_qids.update(v_map.keys())

    # Group questions by goal_id
    goals_output: list[dict[str, Any]] = []
    overall_counts = {"measured": 0, "proxy": 0, "not_available": 0, "total": 0}

    for goal_meta in GOAL_ORDER:
        goal_id = goal_meta["goal_id"]
        goal_qids = sorted(
            [
                qid
                for qid in all_qids
                if any(
                    per_version_data[v].get(qid, {}).get("goal_id") == goal_id
                    for v in versions
                )
            ],
            key=_question_sort_key,
        )

        goal_counts = {"measured": 0, "proxy": 0, "not_available": 0, "total": 0}
        questions_output: list[dict[str, Any]] = []

        for qid in goal_qids:
            records = {v: per_version_data[v].get(qid) for v in versions}
            sample_rec = next((r for r in records.values() if r is not None), {})

            values = {v: (records[v].get("value") if records[v] else None) for v in versions}
            status_by_version = {v: _classify_status(records[v]) for v in versions}
            overall_status = _combine_status(status_by_version, versions)

            v_base = values.get(base_version)
            v_target = values.get(target_version)
            abs_change: float | None = None
            pct_change: float | None = None
            if (
                len(versions) >= 2
                and isinstance(v_base, (int, float))
                and isinstance(v_target, (int, float))
                and not isinstance(v_base, bool)
                and not isinstance(v_target, bool)
            ):
                diff = v_target - v_base
                abs_change = round(diff, 4) if isinstance(diff, float) else diff
                if v_base != 0:
                    pct_change = round((diff / v_base) * 100.0, 2)

            metric_entry: dict[str, Any] = {
                "metric": sample_rec.get("metric", qid),
                "goal_id": goal_id,
                "question_id": qid,
                "unit": sample_rec.get("unit", ""),
                "status": overall_status,
                "status_by_version": status_by_version,
                "values": values,
                "absolute_change": abs_change,
                "percent_change": pct_change,
                "tools": {v: records[v].get("tool") for v in versions if records[v]},
                "methods": {v: records[v].get("method") for v in versions if records[v]},
                "notes": {v: records[v].get("notes", "") for v in versions if records[v]},
                "source_files": {
                    v: records[v].get("_source_file") for v in versions if records[v]
                },
            }

            assumptions = {
                v: records[v]["assumption"]
                for v in versions
                if records[v] and records[v].get("assumption")
            }
            if assumptions:
                metric_entry["assumptions"] = assumptions

            reasons = {
                v: records[v]["reason"]
                for v in versions
                if records[v] and records[v].get("reason")
            }
            if reasons:
                metric_entry["reasons"] = reasons

            goal_counts[overall_status] += 1
            goal_counts["total"] += 1
            overall_counts[overall_status] += 1
            overall_counts["total"] += 1

            questions_output.append(
                {
                    "question_id": qid,
                    "question": QUESTION_TEXT.get(qid, sample_rec.get("metric", qid)),
                    "metrics": [metric_entry],
                }
            )

        goals_output.append(
            {
                "goal_id": goal_id,
                "goal": goal_meta["goal"],
                "status_counts": goal_counts,
                "questions": questions_output,
            }
        )

    return {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "project": {
            "repo_url": get_repo_url(config),
            "github_owner": config.get("github_owner"),
            "github_repo": config.get("github_repo"),
            "versions": versions,
            "base_version": base_version,
            "target_version": target_version,
        },
        "status_counts": overall_counts,
        "goals": goals_output,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Merge per-version GQM metrics JSON files into data/summary.json."
    )
    parser.add_argument(
        "--version",
        default="all",
        help="Target version tag or 'all' (summary always merges configured versions when 'all').",
    )
    args = parser.parse_args()

    config = load_config()
    configured = get_configured_versions(config)
    versions = resolve_target_versions(args.version, config)
    if len(versions) == 1 and len(configured) >= 2:
        # Summary compares both versions; keep --version CLI compatibility while defaulting to all
        print(f"[summary] Note: --version {versions[0]} validated; building full comparison across {configured}.")
        versions = configured

    data_dir = ROOT_DIR / config.get("paths", {}).get("data_dir", "data")
    summary = build_summary(config, versions, data_dir)
    out_path = data_dir / "summary.json"
    write_json(out_path, summary)

    counts = summary["status_counts"]
    print(
        f"[summary] Wrote {out_path.relative_to(ROOT_DIR)} | "
        f"total={counts['total']} measured={counts['measured']} "
        f"proxy={counts['proxy']} not_available={counts['not_available']}"
    )
    print("\n| ID | Metric | v1.14.0 | v1.15.2 | Abs Change | % Change | Status |")
    print("| --- | --- | ---: | ---: | ---: | ---: | --- |")
    for goal in summary["goals"]:
        for q in goal["questions"]:
            for m in q["metrics"]:
                v1 = m["values"].get(versions[0])
                v2 = m["values"].get(versions[-1])
                abs_c = m["absolute_change"]
                pct_c = f"{m['percent_change']}%" if m["percent_change"] is not None else "null"
                print(
                    f"| {m['question_id']} | {m['metric']} | "
                    f"{v1 if v1 is not None else 'null'} | "
                    f"{v2 if v2 is not None else 'null'} | "
                    f"{abs_c if abs_c is not None else 'null'} | {pct_c} | {m['status']} |"
                )


if __name__ == "__main__":
    main()
