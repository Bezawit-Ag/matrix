from typing import Any
from app.collectors.base import AnalysisContext, BaseMetricCollector, CollectorResult
from app.modules.size_complexity_metrics import CODE_LANGUAGES, count_file_lines


class CostEffortMetricsCollector(BaseMetricCollector):
    """
    Module 9: Cost and Effort Metrics — Review Efficiency, Effort Estimate (COCOMO),
    Schedule Variance, and Cost Variance.
    """

    collector_id = "cost_effort_metrics"
    category = "cost_and_effort"
    name = "Cost & Effort Estimation Metrics"
    description = (
        "Computes COCOMO effort estimates from measured KSLOC, PR review efficiency "
        "when GitHub PR data exists, and schedule/cost variances when project baselines are supplied."
    )
    implemented = True

    def collect(self, context: AnalysisContext) -> CollectorResult:
        total_sloc = 0
        for entry in context.source_files:
            if entry.language in CODE_LANGUAGES:
                try:
                    txt = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
                    total_sloc += count_file_lines(txt, entry.language)["sloc"]
                except OSError:
                    continue

        ksloc = total_sloc / 1000.0
        # Basic Organic COCOMO: Effort = 2.4 * (KSLOC ** 1.05) person-months
        cocomo_pm = round(2.4 * (ksloc**1.05), 3) if ksloc > 0 else 0.0
        cocomo_hours = round(cocomo_pm * 152.0, 2)  # Standard 152 dev hours/person-month
        cocomo_schedule_months = round(2.5 * (cocomo_pm**0.38), 2) if cocomo_pm > 0 else 0.0

        gh = context.github_data or {}
        prs = gh.get("pull_requests") or []
        unavailable_notes: dict[str, str] = {}

        review_efficiency_pct: float | None = None
        if gh.get("available") and prs:
            closed_prs = [p for p in prs if p.get("state") == "closed"]
            merged_prs = [p for p in closed_prs if p.get("merged_at")]
            if closed_prs:
                review_efficiency_pct = round((len(merged_prs) / len(closed_prs)) * 100, 2)
            else:
                unavailable_notes["review_efficiency_pct"] = (
                    "No closed pull requests found to evaluate PR review/merge efficiency."
                )
        else:
            unavailable_notes["review_efficiency_pct"] = (
                gh.get("reason")
                if not gh.get("available")
                else "Repository has 0 pull requests in fetched sample."
            )

        baselines = context.baselines or {}
        schedule_variance_pct: float | None = None
        cost_variance_pct: float | None = None

        planned_days = baselines.get("planned_duration_days")
        actual_days = baselines.get("actual_duration_days")
        if planned_days and actual_days is not None and float(planned_days) > 0:
            schedule_variance_pct = round(
                ((float(actual_days) - float(planned_days)) / float(planned_days)) * 100,
                2,
            )
        else:
            unavailable_notes["schedule_variance_pct"] = (
                "No planned/actual schedule baseline exists in Git/GitHub metadata; provide baseline parameters to compute."
            )

        planned_cost = baselines.get("planned_cost")
        actual_cost = baselines.get("actual_cost")
        if planned_cost and actual_cost is not None and float(planned_cost) > 0:
            cost_variance_pct = round(
                ((float(actual_cost) - float(planned_cost)) / float(planned_cost)) * 100,
                2,
            )
        else:
            unavailable_notes["cost_variance_pct"] = (
                "No planned/actual budget baseline exists in Git/GitHub metadata; provide baseline parameters to compute."
            )

        summary: dict[str, Any] = {
            "ksloc": round(ksloc, 3),
            "effort_estimate_person_months": cocomo_pm,
            "effort_estimate_hours": cocomo_hours,
            "estimated_schedule_months": cocomo_schedule_months,
            "effort_model": "Basic Organic COCOMO (a=2.4, b=1.05; 152 hrs/PM)",
            "review_efficiency_pct": review_efficiency_pct,
            "schedule_variance_pct": schedule_variance_pct,
            "cost_variance_pct": cost_variance_pct,
        }

        return CollectorResult(
            collector_id=self.collector_id,
            category=self.category,
            status="completed",
            summary=summary,
            details={"unavailable_reasons": unavailable_notes},
        )
