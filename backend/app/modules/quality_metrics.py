from collections import defaultdict
from datetime import datetime, timedelta
import hashlib
import xml.etree.ElementTree as ET
from typing import Any
from app.collectors.base import AnalysisContext, BaseMetricCollector, CollectorResult
from app.modules.brace_parser import strip_comments_and_strings
from app.modules.size_complexity_metrics import CODE_LANGUAGES, count_file_lines


DUPLICATION_WINDOW_SIZE = 6
BUG_LABELS = {"bug", "defect", "type: bug", "kind/bug", "bugfix"}


def _parse_iso_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None


def _compute_duplication(source_files: list) -> dict[str, Any]:
    """Detect exact duplicated 6-line normalized code blocks (excluding comments/imports)."""
    hash_locations: dict[str, list[tuple[str, int]]] = defaultdict(list)
    total_non_empty_lines = 0

    for entry in source_files:
        if entry.language not in CODE_LANGUAGES:
            continue
        try:
            raw_text = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        if entry.language != "Python":
            raw_text = strip_comments_and_strings(raw_text, keep_strings=True)

        normalized: list[tuple[int, str]] = []
        for idx, line in enumerate(raw_text.splitlines(), start=1):
            stripped = " ".join(line.strip().split())
            if not stripped or stripped in {"{", "}"}:
                continue
            if stripped.startswith(("#", "import ", "package ", "from ")):
                continue
            normalized.append((idx, stripped))

        total_non_empty_lines += len(normalized)
        if len(normalized) < DUPLICATION_WINDOW_SIZE:
            continue

        for i in range(len(normalized) - DUPLICATION_WINDOW_SIZE + 1):
            block_text = "\n".join(item[1] for item in normalized[i : i + DUPLICATION_WINDOW_SIZE])
            digest = hashlib.sha1(block_text.encode("utf-8")).hexdigest()
            hash_locations[digest].append((entry.relative_path, normalized[i][0]))

    duplicated_line_refs: set[tuple[str, int]] = set()
    duplicated_blocks = 0
    for locs in hash_locations.values():
        if len(locs) > 1:
            duplicated_blocks += 1
            for file_path, start_line in locs:
                for offset in range(DUPLICATION_WINDOW_SIZE):
                    duplicated_line_refs.add((file_path, start_line + offset))

    duplicated_lines = len(duplicated_line_refs)
    dup_pct = (
        round((duplicated_lines / total_non_empty_lines) * 100, 2)
        if total_non_empty_lines > 0
        else 0.0
    )

    return {
        "duplication_percentage": dup_pct,
        "duplicated_lines": duplicated_lines,
        "duplicated_blocks": duplicated_blocks,
        "evaluated_code_lines": total_non_empty_lines,
    }


def _discover_test_and_coverage_artifacts(context: AnalysisContext) -> dict[str, Any]:
    """Count real test files and parse coverage.xml / junit.xml if present in checkout."""
    test_files = [
        e.relative_path
        for e in context.source_files
        if (
            "/tests/" in f"/{e.relative_path}"
            or "/test/" in f"/{e.relative_path}"
            or e.absolute_path.name.startswith("test_")
            or e.absolute_path.name.endswith(("_test.py", ".test.js", ".test.ts", ".test.tsx", ".spec.js", ".spec.ts", "Test.java"))
        )
    ]

    coverage_pct: float | None = context.baselines.get("test_coverage_pct")
    coverage_source = "user_baseline" if coverage_pct is not None else None

    if coverage_pct is None:
        cov_xml = context.checkout_path / "coverage.xml"
        if cov_xml.exists():
            try:
                root = ET.parse(cov_xml).getroot()
                line_rate = root.attrib.get("line-rate")
                if line_rate is not None:
                    coverage_pct = round(float(line_rate) * 100, 2)
                    coverage_source = "coverage.xml"
            except Exception:
                pass

    pass_rate_pct: float | None = context.baselines.get("test_pass_rate_pct")
    pass_rate_source = "user_baseline" if pass_rate_pct is not None else None

    if pass_rate_pct is None:
        junit_xml = context.checkout_path / "junit.xml"
        if junit_xml.exists():
            try:
                root = ET.parse(junit_xml).getroot()
                tests = int(root.attrib.get("tests", 0))
                failures = int(root.attrib.get("failures", 0))
                errors = int(root.attrib.get("errors", 0))
                if tests > 0:
                    passed = max(0, tests - failures - errors)
                    pass_rate_pct = round((passed / tests) * 100, 2)
                    pass_rate_source = "junit.xml"
            except Exception:
                pass

    return {
        "test_files_count": len(test_files),
        "test_coverage_pct": coverage_pct,
        "test_coverage_source": coverage_source,
        "test_pass_rate_pct": pass_rate_pct,
        "test_pass_rate_source": pass_rate_source,
    }


class QualityMetricsCollector(BaseMetricCollector):
    """
    Module 7: Quality Metrics — Code Duplication, Defect Density, MTTR,
    Defect Removal Efficiency, Test Coverage, and Test Pass Rate.
    """

    collector_id = "quality_metrics"
    category = "quality"
    name = "Software Quality Metrics"
    description = (
        "Computes code duplication, test artifacts/coverage, and GitHub issue-based "
        "defect density, MTTR, and defect removal efficiency."
    )
    implemented = True

    def collect(self, context: AnalysisContext) -> CollectorResult:
        dup_stats = _compute_duplication(context.source_files)
        test_stats = _discover_test_and_coverage_artifacts(context)

        total_sloc = 0
        for entry in context.source_files:
            if entry.language in CODE_LANGUAGES:
                try:
                    txt = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
                    total_sloc += count_file_lines(txt, entry.language)["sloc"]
                except OSError:
                    continue

        gh = context.github_data or {}
        issues = gh.get("issues") or []
        github_available = bool(gh.get("available"))

        defect_density: float | None = None
        mttr_hours: float | None = None
        dre_pct: float | None = None
        bug_issues_count = 0
        closed_bugs_count = 0
        unavailable_notes: dict[str, str] = {}

        if github_available:
            bug_issues = [
                iss
                for iss in issues
                if any(lbl in BUG_LABELS or "bug" in lbl for lbl in iss.get("labels", []))
            ]
            bug_issues_count = len(bug_issues)
            if total_sloc > 0:
                defect_density = round(bug_issues_count / (total_sloc / 1000.0), 3)

            resolution_hours: list[float] = []
            for iss in bug_issues:
                created = _parse_iso_dt(iss.get("created_at"))
                closed = _parse_iso_dt(iss.get("closed_at"))
                if created and closed and closed >= created:
                    resolution_hours.append((closed - created).total_seconds() / 3600.0)
            closed_bugs_count = len(resolution_hours)
            if resolution_hours:
                mttr_hours = round(sum(resolution_hours) / len(resolution_hours), 2)
            else:
                unavailable_notes["mttr_hours"] = (
                    "No closed issues labeled as bugs were found in the fetched GitHub issue sample."
                )

            tag_dt = _parse_iso_dt((context.git_history or {}).get("target_commit_date"))
            if tag_dt and bug_issues:
                post_window_end = tag_dt + timedelta(days=30)
                pre_release_bugs = 0
                post_release_bugs = 0
                for iss in bug_issues:
                    created = _parse_iso_dt(iss.get("created_at"))
                    closed = _parse_iso_dt(iss.get("closed_at"))
                    if not created:
                        continue
                    if created <= tag_dt and closed and closed <= tag_dt:
                        pre_release_bugs += 1
                    elif tag_dt < created <= post_window_end:
                        post_release_bugs += 1
                total_rel_bugs = pre_release_bugs + post_release_bugs
                if total_rel_bugs > 0:
                    dre_pct = round((pre_release_bugs / total_rel_bugs) * 100, 2)
                else:
                    unavailable_notes["defect_removal_efficiency_pct"] = (
                        "Insufficient pre-tag and 30-day post-tag bug issues to compute DRE."
                    )
            else:
                unavailable_notes["defect_removal_efficiency_pct"] = (
                    "No bug-labeled GitHub issues or release date available for DRE calculation."
                )
        else:
            reason = gh.get("reason") or "GitHub issue tracking data unavailable."
            unavailable_notes["defect_density_per_ksloc"] = reason
            unavailable_notes["mttr_hours"] = reason
            unavailable_notes["defect_removal_efficiency_pct"] = reason

        if test_stats["test_coverage_pct"] is None:
            unavailable_notes["test_coverage_pct"] = (
                "No coverage.xml found in repository checkout and no baseline test coverage provided."
            )
        if test_stats["test_pass_rate_pct"] is None:
            unavailable_notes["test_pass_rate_pct"] = (
                "No junit.xml found in repository checkout and no baseline test pass rate provided."
            )

        summary = {
            **dup_stats,
            **test_stats,
            "github_issues_analyzed": len(issues) if github_available else 0,
            "bug_issues_found": bug_issues_count,
            "closed_bug_issues": closed_bugs_count,
            "defect_density_per_ksloc": defect_density,
            "mttr_hours": mttr_hours,
            "defect_removal_efficiency_pct": dre_pct,
        }

        return CollectorResult(
            collector_id=self.collector_id,
            category=self.category,
            status="completed",
            summary=summary,
            details={"unavailable_reasons": unavailable_notes},
        )
