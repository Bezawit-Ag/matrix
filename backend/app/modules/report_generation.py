from typing import Any
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.exceptions import ResourceNotFoundError
from app.models.db_models import AnalysisRun, GeneratedReport
from app.modules.gqm_mapping import evaluate_gqm_for_run
from app.modules.repository_management import get_repository_or_404
from app.modules.source_analysis import get_latest_completed_run
from app.modules.version_comparison import compare_analyzed_versions


def _build_insights_and_recommendations(
    run: AnalysisRun,
    gqm_goals: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Generate strengths, weaknesses, and actionable recommendations strictly
    from real measured metrics and benchmark evaluations.
    """
    by_collector = {m.collector_id: m for m in run.metric_results if m.status == "completed"}
    complexity_details = (by_collector.get("complexity_metrics").details_json or {}) if "complexity_metrics" in by_collector else {}
    oo_details = (by_collector.get("oo_metrics").details_json or {}) if "oo_metrics" in by_collector else {}
    req_summary = (by_collector.get("requirements_change_metrics").summary_json or {}) if "requirements_change_metrics" in by_collector else {}
    qual_summary = (by_collector.get("quality_metrics").summary_json or {}) if "quality_metrics" in by_collector else {}

    strengths: list[str] = []
    weaknesses: list[str] = []

    for goal in gqm_goals:
        for question in goal["questions"]:
            for metric in question["metrics"]:
                status = metric["benchmark_status"]
                if status == "meets":
                    strengths.append(
                        f"{metric['label']}: {metric['value']} {metric['unit']} meets benchmark ({metric['benchmark']})."
                    )
                elif status in ("warning", "below"):
                    weaknesses.append(
                        f"{metric['label']}: {metric['value']} {metric['unit']} is {status} benchmark ({metric['benchmark']})."
                    )

    refactoring: list[str] = []
    top_complex = complexity_details.get("top_complex_functions") or []
    high_cc_funcs = [f for f in top_complex if f.get("cyclomatic_complexity", 0) > 15]
    if high_cc_funcs:
        samples = ", ".join(
            f"{f['name']} ({f['file_path']}, CC={f['cyclomatic_complexity']})"
            for f in high_cc_funcs[:3]
        )
        refactoring.append(
            f"Decompose high-complexity functions exceeding CC > 15 using Extract Method / Strategy patterns: {samples}."
        )

    low_mi_files = [
        f
        for f in (complexity_details.get("lowest_maintainability_files") or [])
        if f.get("maintainability_index", 100) < 65
    ]
    if low_mi_files:
        samples = ", ".join(
            f"{f['file_path']} (MI={f['maintainability_index']})"
            for f in low_mi_files[:3]
        )
        refactoring.append(
            f"Prioritize modularization in low-maintainability files (MI < 65): {samples}."
        )

    oo_classes = oo_details.get("classes") or []
    high_coupling_classes = [c for c in oo_classes if c.get("cbo", 0) > 10 or c.get("lcom", 0) > 2]
    if high_coupling_classes:
        samples = ", ".join(
            f"{c['class_name']} (CBO={c['cbo']}, LCOM4={c['lcom']})"
            for c in high_coupling_classes[:3]
        )
        refactoring.append(
            f"Reduce class coupling and split multi-responsibility classes: {samples}."
        )

    dup_pct = qual_summary.get("duplication_percentage")
    if isinstance(dup_pct, (int, float)) and dup_pct > 3.0:
        refactoring.append(
            f"Code duplication is {dup_pct}%; extract repeated 6+ line blocks into shared helpers or base utilities."
        )

    if not refactoring:
        refactoring.append(
            "Measured complexity, maintainability, and duplication are within healthy thresholds; focus refactoring only on newly added high-churn files."
        )

    process: list[str] = []
    trace_pct = req_summary.get("traceability_coverage_pct")
    if isinstance(trace_pct, (int, float)) and trace_pct < 75.0:
        process.append(
            f"Commit-to-issue traceability is {trace_pct}%; enforce issue references (#ID) in commit message templates or CI commitlint checks."
        )
    if qual_summary.get("test_coverage_pct") is None:
        process.append(
            "Publish coverage.xml and junit.xml artifacts in CI so Test Coverage and Test Pass Rate are automatically tracked per release tag."
        )
    if not process:
        process.append(
            "Maintain automated release tagging and continuous tracking of baseline schedule/cost metrics alongside Git releases."
        )

    code_review: list[str] = [
        "Block PR merges that introduce functions with Cyclomatic Complexity > 15 or reduce file Maintainability Index below 65.",
        "Require peer review sign-off when a pull request modifies high-churn hotspot files or increases class CBO above 10.",
    ]

    return {
        "strengths": strengths,
        "weaknesses": weaknesses,
        "recommendations": {
            "refactoring": refactoring,
            "process_improvements": process,
            "code_review_policy": code_review,
        },
    }


def _build_markdown_report(
    repo_name: str,
    version_ref: str,
    commit_sha: str | None,
    summaries: dict[str, dict[str, Any]],
    gqm_goals: list[dict[str, Any]],
    insights: dict[str, Any],
    comparison: dict[str, Any] | None,
) -> str:
    loc = summaries.get("loc_metrics") or {}
    comp = summaries.get("complexity_metrics") or {}
    oo = summaries.get("oo_metrics") or {}
    qual = summaries.get("quality_metrics") or {}

    lines = [
        f"# SoftwareMetrics Report — {repo_name} ({version_ref})",
        "",
        f"- **Commit SHA:** `{commit_sha or 'N/A'}`",
        "",
        "## 1. Executive Metric Summary",
        f"- Files Analyzed: **{loc.get('files_analyzed', 0)}** | Total SLOC: **{loc.get('total_sloc', 0)}** | Physical Lines: **{loc.get('total_lines', 0)}**",
        f"- Avg. Cyclomatic Complexity: **{comp.get('average_cyclomatic_complexity', 'N/A')}** | Max CC: **{comp.get('max_cyclomatic_complexity', 'N/A')}**",
        f"- Maintainability Index: **{comp.get('maintainability_index', 'N/A')}** | Halstead Volume: **{comp.get('halstead_total_volume', 'N/A')}**",
        f"- OO Classes Analyzed: **{oo.get('classes_analyzed', 0)}** | Avg. WMC: **{oo.get('avg_wmc', 'N/A')}** | Avg. CBO: **{oo.get('avg_cbo', 'N/A')}** | Avg. LCOM4: **{oo.get('avg_lcom', 'N/A')}**",
        f"- Code Duplication: **{qual.get('duplication_percentage', 'N/A')}%** | Defect Density: **{qual.get('defect_density_per_ksloc', 'Unavailable')}**",
        "",
        "## 2. GQM Goals, Metrics & Benchmarks",
    ]

    for goal in gqm_goals:
        lines.append(f"### {goal['goal_id']}: {goal['goal']}")
        for q in goal["questions"]:
            lines.append(f"- **{q['question_id']}** {q['question']}")
            for m in q["metrics"]:
                if m["value"] is not None:
                    lines.append(
                        f"  - **{m['label']}**: `{m['value']} {m['unit']}` — Benchmark: {m['benchmark']} (**{m['benchmark_status']}**)"
                    )
                else:
                    lines.append(
                        f"  - **{m['label']}**: _Unavailable_ ({m['unavailable_reason']})"
                    )

    if comparison:
        lines.extend(
            [
                "",
                f"## 3. Version Comparison ({comparison['base_version']} -> {comparison['target_version']})",
            ]
        )
        for delta in comparison["summary_deltas"]:
            lines.append(
                f"- **{delta['label']}**: {delta['base_value']} -> {delta['target_value']} (delta: {delta['delta']})"
            )

    lines.extend(["", "## 4. Strengths & Weaknesses"])
    lines.append("### Strengths")
    for s in insights["strengths"] or ["No benchmark-verified strengths available."]:
        lines.append(f"- {s}")
    lines.append("### Weaknesses")
    for w in insights["weaknesses"] or ["No benchmark violations detected."]:
        lines.append(f"- {w}")

    lines.extend(["", "## 5. Recommendations"])
    lines.append("### Refactoring Strategies")
    for r in insights["recommendations"]["refactoring"]:
        lines.append(f"- {r}")
    lines.append("### Process Improvements")
    for p in insights["recommendations"]["process_improvements"]:
        lines.append(f"- {p}")
    lines.append("### Code Review Policy Changes")
    for c in insights["recommendations"]["code_review_policy"]:
        lines.append(f"- {c}")

    return "\n".join(lines)


def create_report(
    db: Session,
    repository_id: str,
    version_ref: str | None = None,
    compare_to_version: str | None = None,
    title: str | None = None,
    report_format: str = "json",
) -> GeneratedReport:
    """
    Generate and persist a full GQM + benchmark + comparison + recommendations
    report strictly from real measured analysis data.
    """
    repo = get_repository_or_404(db, repository_id)
    run = get_latest_completed_run(db, repository_id, version_ref=version_ref)

    summaries = {
        m.collector_id: (m.summary_json or {})
        for m in run.metric_results
        if m.status == "completed"
    }
    loc_result = next(
        (m for m in run.metric_results if m.collector_id == "loc_metrics" and m.status == "completed"),
        None,
    )

    gqm_goals = evaluate_gqm_for_run(run)
    insights = _build_insights_and_recommendations(run, gqm_goals)

    comparison_data = None
    if compare_to_version:
        comparison_data = compare_analyzed_versions(
            db,
            repository_id=repository_id,
            base_version=compare_to_version,
            target_version=run.version_ref,
        )

    collector_statuses = [
        {
            "collector_id": m.collector_id,
            "category": m.category,
            "status": m.status,
        }
        for m in run.metric_results
    ]

    content_json = {
        "repository": {
            "id": repo.id,
            "owner": repo.owner,
            "name": repo.name,
            "remote_url": repo.remote_url,
        },
        "analysis_run_id": run.id,
        "version_ref": run.version_ref,
        "commit_sha": run.commit_sha,
        "loc_summary": summaries.get("loc_metrics", {}),
        "summaries_by_collector": summaries,
        "language_breakdown": (
            (loc_result.details_json or {}).get("language_breakdown", [])
            if loc_result
            else []
        ),
        "collector_statuses": collector_statuses,
        "gqm_evaluation": gqm_goals,
        "insights": insights,
        "comparison": comparison_data,
    }

    markdown = _build_markdown_report(
        repo_name=f"{repo.owner}/{repo.name}",
        version_ref=run.version_ref,
        commit_sha=run.commit_sha,
        summaries=summaries,
        gqm_goals=gqm_goals,
        insights=insights,
        comparison=comparison_data,
    )

    report = GeneratedReport(
        repository_id=repo.id,
        title=title or f"Metrics Report — {repo.name} ({run.version_ref})",
        version_ref=run.version_ref,
        compare_to_version=compare_to_version,
        format=report_format,
        content_json=content_json,
        content_markdown=markdown,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def list_reports(db: Session, repository_id: str | None = None) -> list[GeneratedReport]:
    stmt = select(GeneratedReport).order_by(GeneratedReport.created_at.desc())
    if repository_id:
        get_repository_or_404(db, repository_id)
        stmt = stmt.where(GeneratedReport.repository_id == repository_id)
    return list(db.scalars(stmt).all())


def get_report_or_404(db: Session, report_id: str) -> GeneratedReport:
    report = db.get(GeneratedReport, report_id)
    if not report:
        raise ResourceNotFoundError(f"Report '{report_id}' not found.")
    return report
