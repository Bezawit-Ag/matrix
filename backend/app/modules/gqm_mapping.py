from typing import Any, Callable
from app.models.db_models import AnalysisRun


def _check_max(warn: float, fail: float) -> Callable[[float], str]:
    def evaluator(val: float) -> str:
        if val <= warn:
            return "meets"
        if val <= fail:
            return "warning"
        return "below"

    return evaluator


def _check_min(good: float, warn: float) -> Callable[[float], str]:
    def evaluator(val: float) -> str:
        if val >= good:
            return "meets"
        if val >= warn:
            return "warning"
        return "below"

    return evaluator


GQM_GOALS: list[dict[str, Any]] = [
    {
        "goal_id": "G1",
        "goal": "Evaluate codebase size, structural complexity, and maintainability to control technical debt.",
        "questions": [
            {
                "question_id": "Q1.1",
                "question": "What is the physical and logical size of the software system?",
                "metrics": [
                    {
                        "collector_id": "loc_metrics",
                        "key": "total_sloc",
                        "label": "Lines of Code (SLOC)",
                        "unit": "lines",
                        "benchmark": "Informational",
                        "evaluator": None,
                        "interpretation": "Measures executable source lines excluding blanks and comments.",
                        "assumption": "Computed directly from recognized source file extensions.",
                    },
                    {
                        "collector_id": "complexity_metrics",
                        "key": "unadjusted_function_points",
                        "label": "Function Points (UFP)",
                        "unit": "pts",
                        "benchmark": "Informational",
                        "evaluator": None,
                        "interpretation": "Estimates functional size from detected API endpoints and domain entities.",
                        "assumption": "Uses user-supplied FP baseline if given; otherwise structural proxy (4*endpoints + 7*classes).",
                    },
                ],
            },
            {
                "question_id": "Q1.2",
                "question": "How complex and maintainable is the control flow?",
                "metrics": [
                    {
                        "collector_id": "complexity_metrics",
                        "key": "average_cyclomatic_complexity",
                        "label": "Cyclomatic Complexity",
                        "unit": "avg/fn",
                        "benchmark": "<= 10 (warn <= 15)",
                        "evaluator": _check_max(10.0, 15.0),
                        "interpretation": "Average number of linearly independent paths per function.",
                        "assumption": "Exact AST branch counting for Python; keyword/operator branch scan for other languages.",
                    },
                    {
                        "collector_id": "complexity_metrics",
                        "key": "halstead_total_volume",
                        "label": "Halstead Volume",
                        "unit": "bits",
                        "benchmark": "Informational (lower per module is simpler)",
                        "evaluator": None,
                        "interpretation": "Information content of program vocabulary and operator/operand length.",
                        "assumption": "Extracted from Python AST operators/operands or lexical token rules.",
                    },
                    {
                        "collector_id": "complexity_metrics",
                        "key": "maintainability_index",
                        "label": "Maintainability Index",
                        "unit": "/100",
                        "benchmark": ">= 65 (warn >= 50)",
                        "evaluator": _check_min(65.0, 50.0),
                        "interpretation": "Composite score (0–100) combining Halstead volume, cyclomatic complexity, and SLOC.",
                        "assumption": "Normalized Microsoft/SEI MI formula across analyzed code files.",
                    },
                ],
            },
        ],
    },
    {
        "goal_id": "G2",
        "goal": "Assess object-oriented design modularity, inheritance depth, coupling, and cohesion.",
        "questions": [
            {
                "question_id": "Q2.1",
                "question": "Are classes appropriately sized and inheritance hierarchies kept shallow?",
                "metrics": [
                    {
                        "collector_id": "oo_metrics",
                        "key": "avg_wmc",
                        "label": "Weighted Methods per Class (WMC)",
                        "unit": "avg",
                        "benchmark": "<= 20 (warn <= 35)",
                        "evaluator": _check_max(20.0, 35.0),
                        "interpretation": "Sum of method cyclomatic complexities per class; high values indicate god classes.",
                        "assumption": "Calculated over detected class definitions in source files.",
                    },
                    {
                        "collector_id": "oo_metrics",
                        "key": "avg_dit",
                        "label": "Depth of Inheritance Tree (DIT)",
                        "unit": "levels",
                        "benchmark": "<= 3 (warn <= 5)",
                        "evaluator": _check_max(3.0, 5.0),
                        "interpretation": "Maximum inheritance path length from root class; deep trees hinder comprehension.",
                        "assumption": "Internal hierarchy resolved via AST; external base classes count as depth 2.",
                    },
                    {
                        "collector_id": "oo_metrics",
                        "key": "avg_noc",
                        "label": "Number of Children (NOC)",
                        "unit": "subclasses",
                        "benchmark": "<= 5 (warn <= 10)",
                        "evaluator": _check_max(5.0, 10.0),
                        "interpretation": "Direct subclasses inheriting from a class; measures reuse vs. abstraction risk.",
                        "assumption": "Counts direct subclasses found within the analyzed repository.",
                    },
                ],
            },
            {
                "question_id": "Q2.2",
                "question": "How tightly coupled and cohesive are the classes?",
                "metrics": [
                    {
                        "collector_id": "oo_metrics",
                        "key": "avg_cbo",
                        "label": "Coupling Between Objects (CBO)",
                        "unit": "refs",
                        "benchmark": "<= 8 (warn <= 12)",
                        "evaluator": _check_max(8.0, 12.0),
                        "interpretation": "Distinct external types referenced by a class; high CBO reduces modularity.",
                        "assumption": "Counts distinct external symbols/bases/attributes referenced per class.",
                    },
                    {
                        "collector_id": "oo_metrics",
                        "key": "avg_rfc",
                        "label": "Response for a Class (RFC)",
                        "unit": "methods",
                        "benchmark": "<= 35 (warn <= 50)",
                        "evaluator": _check_max(35.0, 50.0),
                        "interpretation": "Class methods plus external methods invoked; correlates with testing effort.",
                        "assumption": "Counts class methods + distinct external call names inside method bodies.",
                    },
                    {
                        "collector_id": "oo_metrics",
                        "key": "avg_lcom",
                        "label": "Lack of Cohesion in Methods (LCOM4)",
                        "unit": "components",
                        "benchmark": "<= 1.5 (warn <= 2.5)",
                        "evaluator": _check_max(1.5, 2.5),
                        "interpretation": "Connected method components sharing fields/self-calls; >1 suggests splitting class.",
                        "assumption": "LCOM4 graph components over self.<attr> and self.<method> usage.",
                    },
                ],
            },
        ],
    },
    {
        "goal_id": "G3",
        "goal": "Measure software quality, redundancy, testing adequacy, and defect responsiveness.",
        "questions": [
            {
                "question_id": "Q3.1",
                "question": "How prevalent is code duplication and what is the reported defect rate?",
                "metrics": [
                    {
                        "collector_id": "quality_metrics",
                        "key": "duplication_percentage",
                        "label": "Code Duplication",
                        "unit": "%",
                        "benchmark": "<= 3% (warn <= 5%)",
                        "evaluator": _check_max(3.0, 5.0),
                        "interpretation": "Percentage of normalized code lines repeated in >=6-line blocks.",
                        "assumption": "Exact 6-line normalized sliding window hash across code files.",
                    },
                    {
                        "collector_id": "quality_metrics",
                        "key": "defect_density_per_ksloc",
                        "label": "Defect Density",
                        "unit": "bugs/KSLOC",
                        "benchmark": "<= 1.0 (warn <= 3.0)",
                        "evaluator": _check_max(1.0, 3.0),
                        "interpretation": "Reported defects per 1,000 source lines of code.",
                        "assumption": "Derived from GitHub issues labeled bug/defect in fetched sample.",
                    },
                    {
                        "collector_id": "quality_metrics",
                        "key": "mttr_hours",
                        "label": "Mean Time to Repair (MTTR)",
                        "unit": "hrs",
                        "benchmark": "<= 72h (warn <= 168h)",
                        "evaluator": _check_max(72.0, 168.0),
                        "interpretation": "Average time from bug issue creation to closure.",
                        "assumption": "Measured across closed GitHub issues labeled bug/defect.",
                    },
                    {
                        "collector_id": "quality_metrics",
                        "key": "defect_removal_efficiency_pct",
                        "label": "Defect Removal Efficiency (DRE)",
                        "unit": "%",
                        "benchmark": ">= 85% (warn >= 70%)",
                        "evaluator": _check_min(85.0, 70.0),
                        "interpretation": "Percentage of defects caught pre-release versus total pre + post-release defects.",
                        "assumption": "Compares bugs closed before tag date vs. bugs opened within 30 days post-tag.",
                    },
                ],
            },
            {
                "question_id": "Q3.2",
                "question": "How well is the codebase covered and verified by automated tests?",
                "metrics": [
                    {
                        "collector_id": "quality_metrics",
                        "key": "test_coverage_pct",
                        "label": "Test Coverage",
                        "unit": "%",
                        "benchmark": ">= 80% (warn >= 60%)",
                        "evaluator": _check_min(80.0, 60.0),
                        "interpretation": "Percentage of source lines exercised by automated tests.",
                        "assumption": "Parsed from coverage.xml in repo or user-supplied baseline.",
                    },
                    {
                        "collector_id": "quality_metrics",
                        "key": "test_pass_rate_pct",
                        "label": "Test Pass Rate",
                        "unit": "%",
                        "benchmark": ">= 98% (warn >= 95%)",
                        "evaluator": _check_min(98.0, 95.0),
                        "interpretation": "Percentage of executed automated tests passing without errors.",
                        "assumption": "Parsed from junit.xml in repo or user-supplied baseline.",
                    },
                ],
            },
        ],
    },
    {
        "goal_id": "G4",
        "goal": "Track requirements volatility, change traceability, review efficiency, and delivery effort/cost.",
        "questions": [
            {
                "question_id": "Q4.1",
                "question": "How volatile are requirements and how effectively are changes tracked and closed?",
                "metrics": [
                    {
                        "collector_id": "requirements_change_metrics",
                        "key": "requirements_volatility_pct",
                        "label": "Requirements Volatility",
                        "unit": "%",
                        "benchmark": "<= 20% (warn <= 35%)",
                        "evaluator": _check_max(20.0, 35.0),
                        "interpretation": "Proportion of enhancement/change issues relative to total tracked issues.",
                        "assumption": "Uses GitHub enhancement/feature issues (or open issues if unlabeled) as proxy.",
                    },
                    {
                        "collector_id": "requirements_change_metrics",
                        "key": "requirement_stability_pct",
                        "label": "Requirement Stability",
                        "unit": "%",
                        "benchmark": ">= 80% (warn >= 65%)",
                        "evaluator": _check_min(80.0, 65.0),
                        "interpretation": "Complement of requirements volatility (100% - volatility).",
                        "assumption": "Derived from requirements volatility proxy.",
                    },
                    {
                        "collector_id": "requirements_change_metrics",
                        "key": "change_request_closure_rate_pct",
                        "label": "Change Request Closure Rate",
                        "unit": "%",
                        "benchmark": ">= 75% (warn >= 55%)",
                        "evaluator": _check_min(75.0, 55.0),
                        "interpretation": "Share of tracked change requests/issues resolved.",
                        "assumption": "Closed issues divided by total fetched GitHub issues.",
                    },
                    {
                        "collector_id": "requirements_change_metrics",
                        "key": "change_implementation_time_hours",
                        "label": "Change Implementation Time",
                        "unit": "hrs",
                        "benchmark": "<= 120h (warn <= 240h)",
                        "evaluator": _check_max(120.0, 240.0),
                        "interpretation": "Average lead time from issue/PR creation to closure or merge.",
                        "assumption": "Measured from GitHub issue/PR timestamps.",
                    },
                    {
                        "collector_id": "requirements_change_metrics",
                        "key": "change_impact_avg_files_per_commit",
                        "label": "Change Impact",
                        "unit": "files/commit",
                        "benchmark": "<= 5 (warn <= 10)",
                        "evaluator": _check_max(5.0, 10.0),
                        "interpretation": "Average number of files modified per commit; measures blast radius of changes.",
                        "assumption": "Computed from up to 200 commits prior to the analyzed tag.",
                    },
                    {
                        "collector_id": "requirements_change_metrics",
                        "key": "traceability_coverage_pct",
                        "label": "Traceability Coverage",
                        "unit": "%",
                        "benchmark": ">= 75% (warn >= 50%)",
                        "evaluator": _check_min(75.0, 50.0),
                        "interpretation": "Percentage of commits referencing an issue or ticket ID (#123 / PROJ-123).",
                        "assumption": "Regex scan on Git commit messages.",
                    },
                ],
            },
            {
                "question_id": "Q4.2",
                "question": "How efficient are reviews and how do effort, schedule, and cost compare to baselines?",
                "metrics": [
                    {
                        "collector_id": "cost_effort_metrics",
                        "key": "review_efficiency_pct",
                        "label": "Review Efficiency",
                        "unit": "%",
                        "benchmark": ">= 80% (warn >= 60%)",
                        "evaluator": _check_min(80.0, 60.0),
                        "interpretation": "Percentage of closed pull requests successfully merged rather than abandoned.",
                        "assumption": "Uses merged/closed PR ratio from GitHub PR history as review proxy.",
                    },
                    {
                        "collector_id": "cost_effort_metrics",
                        "key": "effort_estimate_person_months",
                        "label": "Effort Estimate (COCOMO)",
                        "unit": "person-months",
                        "benchmark": "Informational",
                        "evaluator": None,
                        "interpretation": "Estimated engineering effort required to build the measured KSLOC.",
                        "assumption": "Basic Organic COCOMO: 2.4 * (KSLOC ^ 1.05).",
                    },
                    {
                        "collector_id": "cost_effort_metrics",
                        "key": "schedule_variance_pct",
                        "label": "Schedule Variance",
                        "unit": "%",
                        "benchmark": "<= 10% (warn <= 20%)",
                        "evaluator": _check_max(10.0, 20.0),
                        "interpretation": "Deviation between actual and planned delivery duration.",
                        "assumption": "Requires user-supplied planned_duration_days & actual_duration_days.",
                    },
                    {
                        "collector_id": "cost_effort_metrics",
                        "key": "cost_variance_pct",
                        "label": "Cost Variance",
                        "unit": "%",
                        "benchmark": "<= 10% (warn <= 20%)",
                        "evaluator": _check_max(10.0, 20.0),
                        "interpretation": "Deviation between actual and planned project cost.",
                        "assumption": "Requires user-supplied planned_cost & actual_cost.",
                    },
                ],
            },
        ],
    },
]


def evaluate_gqm_for_run(analysis_run: AnalysisRun) -> list[dict[str, Any]]:
    """
    Evaluate all 4 GQM Goals and 27 assignment metrics strictly from persisted
    measurements, preserving unavailable explanations and assumptions.
    """
    by_collector = {m.collector_id: m for m in analysis_run.metric_results}
    goals_output: list[dict[str, Any]] = []

    for goal_def in GQM_GOALS:
        questions_out = []
        for q_def in goal_def["questions"]:
            metrics_out = []
            for m_def in q_def["metrics"]:
                record = by_collector.get(m_def["collector_id"])
                summary = (record.summary_json or {}) if record else {}
                details = (record.details_json or {}) if record else {}
                unavailable_reasons = details.get("unavailable_reasons") or {}

                val = summary.get(m_def["key"]) if (record and record.status == "completed") else None

                if val is not None and isinstance(val, (int, float)):
                    evaluator = m_def.get("evaluator")
                    b_status = evaluator(float(val)) if evaluator else "info"
                    status = "measured"
                    unavailable_reason = None
                else:
                    b_status = "unavailable"
                    status = "unavailable"
                    unavailable_reason = (
                        unavailable_reasons.get(m_def["key"])
                        or summary.get("note")
                        or (record.summary_json.get("message") if record and record.summary_json else None)
                        or "Metric data unavailable for this repository/version."
                    )

                metrics_out.append(
                    {
                        "collector_id": m_def["collector_id"],
                        "metric_key": m_def["key"],
                        "label": m_def["label"],
                        "unit": m_def["unit"],
                        "status": status,
                        "value": val,
                        "benchmark": m_def["benchmark"],
                        "benchmark_status": b_status,
                        "interpretation": m_def["interpretation"],
                        "assumption": m_def["assumption"],
                        "unavailable_reason": unavailable_reason,
                    }
                )

            questions_out.append(
                {
                    "question_id": q_def["question_id"],
                    "question": q_def["question"],
                    "metrics": metrics_out,
                }
            )

        goals_output.append(
            {
                "goal_id": goal_def["goal_id"],
                "goal": goal_def["goal"],
                "questions": questions_out,
            }
        )

    return goals_output
