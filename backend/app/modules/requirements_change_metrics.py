from datetime import datetime
from typing import Any
from app.collectors.base import AnalysisContext, BaseMetricCollector, CollectorResult


FEATURE_LABELS = {"enhancement", "feature", "story", "requirement", "type: feature"}


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


class RequirementsChangeMetricsCollector(BaseMetricCollector):
    """
    Module 8: Requirements Change Metrics — Requirements Volatility,
    Requirement Stability, Change Request Closure Rate, Change Implementation Time,
    Change Impact, and Traceability Coverage.
    """

    collector_id = "requirements_change_metrics"
    category = "requirements_change"
    name = "Requirements & Change Volatility Metrics"
    description = (
        "Measures commit change impact and traceability from Git history, plus "
        "requirements volatility, stability, closure rate, and lead time from GitHub Issues."
    )
    implemented = True

    def collect(self, context: AnalysisContext) -> CollectorResult:
        git_hist = context.git_history or {}
        gh = context.github_data or {}
        issues = gh.get("issues") or []
        prs = gh.get("pull_requests") or []

        unavailable_notes: dict[str, str] = {}

        if git_hist.get("available"):
            change_impact = git_hist.get("avg_files_per_commit")
            traceability_pct = git_hist.get("traceability_coverage_pct")
            commits_analyzed = git_hist.get("commits_analyzed", 0)
            total_churn_lines = git_hist.get("total_churn_lines", 0)
            top_churn_files = git_hist.get("top_churn_files", [])
        else:
            reason = git_hist.get("reason") or "Git history unavailable."
            change_impact = None
            traceability_pct = None
            commits_analyzed = 0
            total_churn_lines = 0
            top_churn_files = []
            unavailable_notes["change_impact_avg_files_per_commit"] = reason
            unavailable_notes["traceability_coverage_pct"] = reason

        volatility_pct: float | None = None
        stability_pct: float | None = None
        closure_rate_pct: float | None = None
        impl_time_hours: float | None = None

        if gh.get("available") and issues:
            total_issues = len(issues)
            closed_issues = sum(1 for i in issues if i.get("state") == "closed")
            closure_rate_pct = round((closed_issues / total_issues) * 100, 2)

            feature_issues = [
                i
                for i in issues
                if any(lbl in FEATURE_LABELS or "feature" in lbl or "enhancement" in lbl for lbl in i.get("labels", []))
            ]
            # Proxy assumption: if feature/enhancement labels are present, volatility = feature issues / total issues;
            # otherwise open/active non-bug issues serve as volatile change requests.
            if feature_issues:
                volatility_pct = round((len(feature_issues) / total_issues) * 100, 2)
            else:
                open_issues = total_issues - closed_issues
                volatility_pct = round((open_issues / total_issues) * 100, 2)
            stability_pct = round(max(0.0, 100.0 - volatility_pct), 2)

            durations: list[float] = []
            for item in issues + prs:
                created = _parse_iso_dt(item.get("created_at"))
                done = _parse_iso_dt(item.get("merged_at") or item.get("closed_at"))
                if created and done and done >= created:
                    durations.append((done - created).total_seconds() / 3600.0)
            if durations:
                impl_time_hours = round(sum(durations) / len(durations), 2)
            else:
                unavailable_notes["change_implementation_time_hours"] = (
                    "No closed issues or merged PRs found in fetched sample."
                )
        else:
            reason = (
                gh.get("reason")
                if not gh.get("available")
                else "Repository has 0 GitHub issues."
            )
            unavailable_notes["requirements_volatility_pct"] = reason
            unavailable_notes["requirement_stability_pct"] = reason
            unavailable_notes["change_request_closure_rate_pct"] = reason
            unavailable_notes["change_implementation_time_hours"] = reason

        summary = {
            "commits_analyzed": commits_analyzed,
            "total_churn_lines": total_churn_lines,
            "change_impact_avg_files_per_commit": change_impact,
            "traceability_coverage_pct": traceability_pct,
            "requirements_volatility_pct": volatility_pct,
            "requirement_stability_pct": stability_pct,
            "change_request_closure_rate_pct": closure_rate_pct,
            "change_implementation_time_hours": impl_time_hours,
        }

        return CollectorResult(
            collector_id=self.collector_id,
            category=self.category,
            status="completed",
            summary=summary,
            details={
                "top_churn_files": top_churn_files,
                "unavailable_reasons": unavailable_notes,
            },
        )
