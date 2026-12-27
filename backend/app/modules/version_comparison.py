from typing import Any
from sqlalchemy.orm import Session
from app.core.exceptions import ValidationDomainError
from app.modules.source_analysis import get_latest_completed_run


COMPARABLE_METRICS: list[tuple[str, str, str]] = [
    ("loc_metrics", "files_analyzed", "Files Analyzed"),
    ("loc_metrics", "total_lines", "Total Physical Lines"),
    ("loc_metrics", "total_sloc", "Source Lines (SLOC)"),
    ("loc_metrics", "total_comment_lines", "Comment Lines"),
    ("complexity_metrics", "average_cyclomatic_complexity", "Avg. Cyclomatic Complexity"),
    ("complexity_metrics", "max_cyclomatic_complexity", "Max Cyclomatic Complexity"),
    ("complexity_metrics", "halstead_total_volume", "Halstead Total Volume"),
    ("complexity_metrics", "maintainability_index", "Maintainability Index"),
    ("complexity_metrics", "unadjusted_function_points", "Function Points (UFP)"),
    ("oo_metrics", "classes_analyzed", "Classes Analyzed"),
    ("oo_metrics", "avg_wmc", "Avg. WMC"),
    ("oo_metrics", "avg_cbo", "Avg. CBO"),
    ("oo_metrics", "avg_rfc", "Avg. RFC"),
    ("oo_metrics", "avg_lcom", "Avg. LCOM4"),
    ("quality_metrics", "duplication_percentage", "Code Duplication (%)"),
    ("requirements_change_metrics", "change_impact_avg_files_per_commit", "Change Impact (files/commit)"),
    ("requirements_change_metrics", "traceability_coverage_pct", "Traceability Coverage (%)"),
    ("cost_effort_metrics", "effort_estimate_person_months", "COCOMO Effort (PM)"),
]


def _by_collector(metric_results: list) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for item in metric_results:
        if item.status == "completed":
            out[item.collector_id] = {
                "summary": item.summary_json or {},
                "details": item.details_json or {},
            }
    return out


def compare_analyzed_versions(
    db: Session,
    repository_id: str,
    base_version: str,
    target_version: str,
) -> dict[str, Any]:
    """
    Compare two analyzed repository versions strictly from persisted metric results.
    Raises 404 if either version has not been analyzed yet.
    """
    if not base_version.strip() or not target_version.strip():
        raise ValidationDomainError("Both base_version and target_version are required.")

    base_run = get_latest_completed_run(db, repository_id, version_ref=base_version.strip())
    target_run = get_latest_completed_run(db, repository_id, version_ref=target_version.strip())

    base_map = _by_collector(base_run.metric_results)
    target_map = _by_collector(target_run.metric_results)

    summary_deltas: list[dict[str, Any]] = []
    unavailable_comparisons: list[str] = []

    for collector_id, key, label in COMPARABLE_METRICS:
        b_val = (base_map.get(collector_id) or {}).get("summary", {}).get(key)
        t_val = (target_map.get(collector_id) or {}).get("summary", {}).get(key)

        if isinstance(b_val, (int, float)) and isinstance(t_val, (int, float)):
            delta = round(t_val - b_val, 3) if isinstance(t_val, float) or isinstance(b_val, float) else (t_val - b_val)
            pct_change = round((delta / b_val) * 100, 2) if b_val else None
            summary_deltas.append(
                {
                    "metric_key": key,
                    "label": label,
                    "base_value": b_val,
                    "target_value": t_val,
                    "delta": delta,
                    "percent_change": pct_change,
                }
            )
        else:
            unavailable_comparisons.append(key)

    base_files = {
        f["file_path"]: f
        for f in ((base_map.get("loc_metrics") or {}).get("details", {}).get("files") or [])
    }
    target_files = {
        f["file_path"]: f
        for f in ((target_map.get("loc_metrics") or {}).get("details", {}).get("files") or [])
    }
    all_paths = sorted(set(base_files.keys()) | set(target_files.keys()))

    file_diffs: list[dict[str, Any]] = []
    for path in all_paths:
        b_file = base_files.get(path)
        t_file = target_files.get(path)
        if b_file and not t_file:
            file_diffs.append(
                {
                    "file_path": path,
                    "change_type": "removed",
                    "base_sloc": b_file["sloc"],
                    "target_sloc": 0,
                    "sloc_delta": -b_file["sloc"],
                }
            )
        elif t_file and not b_file:
            file_diffs.append(
                {
                    "file_path": path,
                    "change_type": "added",
                    "base_sloc": 0,
                    "target_sloc": t_file["sloc"],
                    "sloc_delta": t_file["sloc"],
                }
            )
        elif b_file and t_file and b_file["sloc"] != t_file["sloc"]:
            file_diffs.append(
                {
                    "file_path": path,
                    "change_type": "modified",
                    "base_sloc": b_file["sloc"],
                    "target_sloc": t_file["sloc"],
                    "sloc_delta": t_file["sloc"] - b_file["sloc"],
                }
            )

    return {
        "repository_id": repository_id,
        "base_version": base_run.version_ref,
        "base_commit_sha": base_run.commit_sha,
        "target_version": target_run.version_ref,
        "target_commit_sha": target_run.commit_sha,
        "summary_deltas": summary_deltas,
        "changed_files": file_diffs,
        "unimplemented_comparisons": unavailable_comparisons,
    }
