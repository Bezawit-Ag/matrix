import csv
import io
import json
import shutil
import subprocess
from pathlib import Path
from typing import Any
import xml.etree.ElementTree as ET
import lizard
import requests
from radon.complexity import cc_visit
from radon.metrics import h_visit, mi_visit
from radon.raw import analyze as radon_raw_analyze
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.collectors.base import AnalysisContext, BaseMetricCollector, CollectorResult
from app.core.exceptions import SoftwareMetricsError, ValidationDomainError
from app.models.db_models import AnalysisRun, ExternalToolResult
from app.modules.repository_management import get_repository_or_404


LIZARD_SUPPORTED_LANGUAGES = {
    "Python",
    "Java",
    "JavaScript",
    "TypeScript",
    "C",
    "C++",
    "C#",
    "Go",
    "Rust",
}


def get_wrapped_tools_catalog() -> list[dict[str, Any]]:
    """Inspect which external CLI tools and API/file wrappers are active."""
    git_path = shutil.which("git")
    sonar_scanner_path = shutil.which("sonar-scanner")
    java_path = shutil.which("java")

    return [
        {
            "tool_id": "lizard",
            "name": "Lizard",
            "mode": "cli_wrapper",
            "available": True,
            "version": getattr(lizard, "__version__", "installed"),
            "capabilities": ["SLOC (NLOC)", "Cyclomatic Complexity", "Function Length", "Token Count"],
            "description": "Wrapped multi-language complexity & NLOC analyzer (Java, Python, JS/TS, C/C++, C#, Go).",
        },
        {
            "tool_id": "radon",
            "name": "Radon",
            "mode": "cli_wrapper",
            "available": True,
            "version": "6.x",
            "capabilities": ["Cyclomatic Complexity", "Maintainability Index", "Halstead", "Raw LOC"],
            "description": "Wrapped Python static analyzer for CC, MI, Halstead, and SLOC.",
        },
        {
            "tool_id": "git",
            "name": "Git CLI / GitPython",
            "mode": "cli_wrapper",
            "available": bool(git_path),
            "version": "installed" if git_path else "missing",
            "capabilities": ["Tag Retrieval", "Version Checkout", "Commit Churn", "Traceability"],
            "description": "Wrapped Git version control history and diff miner.",
        },
        {
            "tool_id": "sonarqube",
            "name": "SonarQube",
            "mode": "api_sync",
            "available": True,
            "version": "REST API v9+/v10+",
            "capabilities": ["Maintainability", "Code Smells", "Bugs", "Duplication", "Coverage", "Technical Debt"],
            "description": "Live REST API integration (/api/measures/component) + SonarScanner detection.",
            "scanner_cli_detected": bool(sonar_scanner_path),
        },
        {
            "tool_id": "codeclimate",
            "name": "CodeClimate",
            "mode": "report_import",
            "available": True,
            "version": "JSON Issue Spec",
            "capabilities": ["Complexity Issues", "Duplication Issues", "Remediation Points"],
            "description": "Parses CodeClimate JSON issue reports exported by CodeClimate CLI / CI.",
        },
        {
            "tool_id": "ckjm",
            "name": "CKJM (Java CK Metrics)",
            "mode": "report_import",
            "available": True,
            "version": "XML / Plaintext",
            "capabilities": ["WMC", "DIT", "NOC", "CBO", "RFC", "LCOM", "Ca", "NPM"],
            "description": "Parses CKJM Java bytecode output (plain text or XML).",
            "java_runtime_detected": bool(java_path),
        },
        {
            "tool_id": "metricsreloaded",
            "name": "IntelliJ MetricsReloaded",
            "mode": "report_import",
            "available": True,
            "version": "XML / CSV",
            "capabilities": ["WMC", "DIT", "NOC", "CBO", "RFC", "LCOM", "v(G)", "LOC"],
            "description": "Parses XML/CSV exports from the IntelliJ MetricsReloaded plugin.",
        },
        {
            "tool_id": "jacoco_junit",
            "name": "JaCoCo / Cobertura / JUnit",
            "mode": "report_import",
            "available": True,
            "version": "XML",
            "capabilities": ["Test Coverage %", "Test Pass Rate %", "Executed Tests"],
            "description": "Parses JaCoCo, Cobertura coverage.xml, and Surefire/JUnit XML reports.",
        },
    ]


class LizardRadonWrapperCollector(BaseMetricCollector):
    """
    Runs real wrapped static analysis tools (Lizard + Radon) over the checked-out
    source tree and stores normalized + per-tool measurements.
    """

    collector_id = "wrapped_tools"
    category = "tool_wrappers"
    name = "Wrapped CLI Tools (Lizard & Radon)"
    description = "Executes Lizard (multi-language) and Radon (Python) and aggregates tool outputs."
    implemented = True

    def collect(self, context: AnalysisContext) -> CollectorResult:
        target_paths = [
            str(entry.absolute_path)
            for entry in context.source_files
            if entry.language in LIZARD_SUPPORTED_LANGUAGES
        ]

        lizard_summary: dict[str, Any] = {
            "tool": "lizard",
            "files_analyzed": 0,
            "total_nloc": 0,
            "functions_count": 0,
            "avg_ccn": None,
            "max_ccn": None,
            "warnings_above_ccn_15": 0,
            "avg_tokens": None,
        }
        lizard_top_functions: list[dict[str, Any]] = []

        if target_paths:
            all_funcs: list[dict[str, Any]] = []
            total_nloc = 0
            files_count = 0
            for file_info in lizard.analyze_files(target_paths):
                files_count += 1
                total_nloc += file_info.nloc
                rel_path = file_info.filename
                try:
                    rel_path = Path(file_info.filename).relative_to(context.checkout_path).as_posix()
                except ValueError:
                    pass
                for fn in file_info.function_list:
                    all_funcs.append(
                        {
                            "name": fn.name,
                            "file_path": rel_path,
                            "line": fn.start_line,
                            "cyclomatic_complexity": fn.cyclomatic_complexity,
                            "nloc": fn.nloc,
                            "token_count": fn.token_count,
                            "parameter_count": len(fn.parameters),
                        }
                    )

            ccns = [f["cyclomatic_complexity"] for f in all_funcs]
            tokens = [f["token_count"] for f in all_funcs]
            lizard_summary = {
                "tool": "lizard",
                "files_analyzed": files_count,
                "total_nloc": total_nloc,
                "functions_count": len(all_funcs),
                "avg_ccn": round(sum(ccns) / len(ccns), 2) if ccns else 0.0,
                "max_ccn": max(ccns) if ccns else 0,
                "warnings_above_ccn_15": sum(1 for c in ccns if c > 15),
                "avg_tokens": round(sum(tokens) / len(tokens), 2) if tokens else 0.0,
            }
            lizard_top_functions = sorted(
                all_funcs, key=lambda f: f["cyclomatic_complexity"], reverse=True
            )[:25]

        # Run Radon on Python files if any exist
        py_entries = [e for e in context.source_files if e.language == "Python"]
        radon_summary: dict[str, Any] = {
            "tool": "radon",
            "applicable": len(py_entries) > 0,
            "files_analyzed": 0,
        }
        if py_entries:
            cc_scores: list[int] = []
            mi_scores: list[float] = []
            total_halstead_vol = 0.0
            total_py_sloc = 0
            for entry in py_entries:
                try:
                    code = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
                    raw_res = radon_raw_analyze(code)
                    total_py_sloc += raw_res.sloc
                    for block in cc_visit(code):
                        cc_scores.append(block.complexity)
                    mi_scores.append(mi_visit(code, multi=True))
                    h_res = h_visit(code)
                    total_halstead_vol += float(h_res.total.volume)
                except Exception:
                    continue

            radon_summary = {
                "tool": "radon",
                "applicable": True,
                "files_analyzed": len(py_entries),
                "total_sloc": total_py_sloc,
                "functions_or_methods": len(cc_scores),
                "avg_cc": round(sum(cc_scores) / len(cc_scores), 2) if cc_scores else 0.0,
                "max_cc": max(cc_scores) if cc_scores else 0,
                "avg_mi": round(sum(mi_scores) / len(mi_scores), 2) if mi_scores else 0.0,
                "halstead_total_volume": round(total_halstead_vol, 2),
            }

        return CollectorResult(
            collector_id=self.collector_id,
            category=self.category,
            status="completed",
            summary={
                "lizard": lizard_summary,
                "radon": radon_summary,
            },
            details={
                "lizard_top_functions": lizard_top_functions,
            },
        )


def sync_sonarqube_project(
    base_url: str,
    project_key: str,
    token: str | None = None,
) -> dict[str, Any]:
    """Fetch real project measures from a live SonarQube server REST API."""
    clean_url = base_url.strip().rstrip("/")
    clean_key = project_key.strip()
    if not clean_url or not clean_key:
        raise ValidationDomainError("SonarQube base_url and project_key are required.")

    metric_keys = ",".join(
        [
            "ncloc",
            "complexity",
            "cognitive_complexity",
            "duplicated_lines_density",
            "bugs",
            "vulnerabilities",
            "code_smells",
            "sqale_index",
            "coverage",
            "tests",
            "test_success_density",
        ]
    )
    headers: dict[str, str] = {"Accept": "application/json"}
    auth = (token.strip(), "") if token and token.strip() else None

    try:
        resp = requests.get(
            f"{clean_url}/api/measures/component",
            params={"component": clean_key, "metricKeys": metric_keys},
            headers=headers,
            auth=auth,
            timeout=15,
        )
    except requests.RequestException as exc:
        raise SoftwareMetricsError(
            f"Unable to reach SonarQube server at {clean_url}: {exc}",
            status_code=503,
            error_code="sonarqube_unreachable",
        ) from exc

    if resp.status_code in (401, 403):
        raise SoftwareMetricsError(
            "SonarQube authentication failed. Check your SonarQube token.",
            status_code=resp.status_code,
            error_code="sonarqube_auth_error",
        )
    if resp.status_code == 404:
        raise SoftwareMetricsError(
            f"SonarQube project '{clean_key}' not found on {clean_url}.",
            status_code=404,
            error_code="sonarqube_not_found",
        )
    if resp.status_code >= 400:
        raise SoftwareMetricsError(
            f"SonarQube returned HTTP {resp.status_code}.",
            status_code=502,
            error_code="sonarqube_error",
        )

    payload = resp.json()
    measures_raw = (payload.get("component") or {}).get("measures") or []
    measures: dict[str, float] = {}
    for item in measures_raw:
        key = item.get("metric")
        val = item.get("value")
        if key and val is not None:
            try:
                measures[key] = float(val)
            except ValueError:
                pass

    ncloc = measures.get("ncloc")
    bugs = measures.get("bugs")
    defect_density = (
        round(bugs / (ncloc / 1000.0), 3)
        if (bugs is not None and ncloc and ncloc > 0)
        else None
    )

    normalized = {
        "sloc": int(ncloc) if ncloc is not None else None,
        "cyclomatic_complexity_total": measures.get("complexity"),
        "cognitive_complexity_total": measures.get("cognitive_complexity"),
        "duplication_percentage": measures.get("duplicated_lines_density"),
        "bugs": int(bugs) if bugs is not None else None,
        "defect_density_per_ksloc": defect_density,
        "vulnerabilities": int(measures["vulnerabilities"]) if "vulnerabilities" in measures else None,
        "code_smells": int(measures["code_smells"]) if "code_smells" in measures else None,
        "technical_debt_minutes": measures.get("sqale_index"),
        "test_coverage_pct": measures.get("coverage"),
        "test_pass_rate_pct": measures.get("test_success_density"),
    }
    return {
        "normalized": {k: v for k, v in normalized.items() if v is not None},
        "raw_summary": {
            "server_url": clean_url,
            "project_key": clean_key,
            "measures": measures,
        },
    }


def parse_ckjm_report(raw_text: str) -> dict[str, Any]:
    """
    Parse CKJM Java tool output in either XML (<ckjm><class>...) or standard
    space-delimited text format (ClassName WMC DIT NOC CBO RFC LCOM Ca NPM).
    """
    text = raw_text.strip()
    if not text:
        raise ValidationDomainError("CKJM report content is empty.")

    rows: list[dict[str, Any]] = []
    if text.startswith("<"):
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ValidationDomainError(f"Invalid CKJM XML: {exc}") from exc

        for cls_el in root.findall(".//class"):
            name = (cls_el.findtext("name") or cls_el.attrib.get("name") or "").strip()
            if not name:
                continue
            try:
                rows.append(
                    {
                        "class_name": name,
                        "wmc": float(cls_el.findtext("wmc") or 0),
                        "dit": float(cls_el.findtext("dit") or 0),
                        "noc": float(cls_el.findtext("noc") or 0),
                        "cbo": float(cls_el.findtext("cbo") or 0),
                        "rfc": float(cls_el.findtext("rfc") or 0),
                        "lcom": float(cls_el.findtext("lcom") or 0),
                    }
                )
            except ValueError:
                continue
    else:
        for line in text.splitlines():
            parts = line.strip().split()
            if len(parts) < 7:
                continue
            # Skip header line if present
            if parts[1].upper() == "WMC":
                continue
            try:
                rows.append(
                    {
                        "class_name": parts[0],
                        "wmc": float(parts[1]),
                        "dit": float(parts[2]),
                        "noc": float(parts[3]),
                        "cbo": float(parts[4]),
                        "rfc": float(parts[5]),
                        "lcom": float(parts[6]),
                    }
                )
            except ValueError:
                continue

    if not rows:
        raise ValidationDomainError(
            "No valid CKJM class metric rows found. Expected CKJM text (Class WMC DIT NOC CBO RFC LCOM) or XML."
        )

    n = len(rows)
    normalized = {
        "classes_analyzed": n,
        "avg_wmc": round(sum(r["wmc"] for r in rows) / n, 2),
        "avg_dit": round(sum(r["dit"] for r in rows) / n, 2),
        "avg_noc": round(sum(r["noc"] for r in rows) / n, 2),
        "avg_cbo": round(sum(r["cbo"] for r in rows) / n, 2),
        "avg_rfc": round(sum(r["rfc"] for r in rows) / n, 2),
        "avg_lcom": round(sum(r["lcom"] for r in rows) / n, 2),
        "max_wmc": max(r["wmc"] for r in rows),
        "max_cbo": max(r["cbo"] for r in rows),
    }
    return {
        "normalized": normalized,
        "raw_summary": {
            "classes_count": n,
            "top_classes": sorted(rows, key=lambda r: r["wmc"], reverse=True)[:15],
        },
    }


def parse_codeclimate_report(raw_text: str) -> dict[str, Any]:
    """Parse CodeClimate JSON issue array exported by `codeclimate analyze -f json`."""
    try:
        payload = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise ValidationDomainError(f"Invalid CodeClimate JSON: {exc}") from exc

    if not isinstance(payload, list):
        raise ValidationDomainError("CodeClimate report must be a JSON array of issue objects.")

    issues = [item for item in payload if isinstance(item, dict)]
    complexity_issues = 0
    duplication_issues = 0
    total_remediation_pts = 0
    by_severity: dict[str, int] = {}

    for item in issues:
        cats = [str(c).lower() for c in (item.get("categories") or [])]
        if "complexity" in cats:
            complexity_issues += 1
        if "duplication" in cats:
            duplication_issues += 1
        sev = str(item.get("severity") or "info").lower()
        by_severity[sev] = by_severity.get(sev, 0) + 1
        pts = item.get("remediation_points")
        if isinstance(pts, (int, float)):
            total_remediation_pts += int(pts)

    return {
        "normalized": {
            "total_issues": len(issues),
            "complexity_issues": complexity_issues,
            "duplication_issues": duplication_issues,
            "remediation_points": total_remediation_pts,
        },
        "raw_summary": {
            "severity_breakdown": by_severity,
            "sample_issues": [
                {
                    "check_name": i.get("check_name"),
                    "severity": i.get("severity"),
                    "path": (i.get("location") or {}).get("path"),
                    "description": i.get("description"),
                }
                for i in issues[:15]
            ],
        },
    }


def parse_metrics_reloaded_export(raw_text: str) -> dict[str, Any]:
    """Parse IntelliJ MetricsReloaded CSV or XML exports."""
    text = raw_text.strip()
    if not text:
        raise ValidationDomainError("MetricsReloaded export is empty.")

    aggregates: dict[str, list[float]] = {}

    if text.startswith("<"):
        try:
            root = ET.fromstring(text)
        except ET.ParseError as exc:
            raise ValidationDomainError(f"Invalid MetricsReloaded XML: {exc}") from exc

        for metric_el in root.findall(".//METRIC"):
            m_name = (metric_el.attrib.get("name") or metric_el.attrib.get("abbreviation") or "").strip()
            for val_el in metric_el.findall(".//VALUE"):
                val_str = val_el.attrib.get("value") or val_el.text
                if m_name and val_str is not None:
                    try:
                        aggregates.setdefault(m_name, []).append(float(val_str))
                    except ValueError:
                        continue
    else:
        reader = csv.DictReader(io.StringIO(text))
        for row in reader:
            for key, val_str in row.items():
                if not key or val_str is None:
                    continue
                try:
                    aggregates.setdefault(key.strip(), []).append(float(val_str.strip()))
                except ValueError:
                    continue

    if not aggregates:
        raise ValidationDomainError(
            "No numeric MetricsReloaded values found in XML or CSV payload."
        )

    averages = {
        k: round(sum(vals) / len(vals), 2)
        for k, vals in aggregates.items()
        if vals
    }
    return {
        "normalized": averages,
        "raw_summary": {
            "metrics_parsed": list(averages.keys()),
            "averages": averages,
        },
    }


def parse_jacoco_or_junit_report(raw_text: str, tool_name: str) -> dict[str, Any]:
    """Parse JaCoCo/Cobertura coverage XML or Surefire/JUnit test XML."""
    try:
        root = ET.fromstring(raw_text.strip())
    except ET.ParseError as exc:
        raise ValidationDomainError(f"Invalid XML report: {exc}") from exc

    normalized: dict[str, Any] = {}
    if tool_name in {"jacoco", "coverage_xml"}:
        # JaCoCo <counter type="LINE" missed="..." covered="..."/>
        line_counters = [
            c for c in root.findall("./counter") if c.attrib.get("type") == "LINE"
        ]
        if line_counters:
            missed = int(line_counters[0].attrib.get("missed", 0))
            covered = int(line_counters[0].attrib.get("covered", 0))
            total = missed + covered
            if total > 0:
                normalized["test_coverage_pct"] = round((covered / total) * 100, 2)
        elif "line-rate" in root.attrib:
            normalized["test_coverage_pct"] = round(float(root.attrib["line-rate"]) * 100, 2)

        if not normalized:
            raise ValidationDomainError("Could not find LINE counter or line-rate attribute in coverage XML.")
    else:
        tests = int(root.attrib.get("tests", 0))
        failures = int(root.attrib.get("failures", 0))
        errors = int(root.attrib.get("errors", 0))
        if tests <= 0:
            raise ValidationDomainError("Could not find positive 'tests' count in JUnit XML.")
        passed = max(0, tests - failures - errors)
        normalized["tests_total"] = tests
        normalized["tests_passed"] = passed
        normalized["test_pass_rate_pct"] = round((passed / tests) * 100, 2)

    return {
        "normalized": normalized,
        "raw_summary": normalized,
    }


def _find_latest_completed_run(
    db: Session,
    repository_id: str,
    version_ref: str | None = None,
) -> AnalysisRun | None:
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
    return db.scalar(stmt)


def import_external_tool_report(
    db: Session,
    repository_id: str,
    tool_name: str,
    raw_content: str,
    version_ref: str | None = None,
) -> ExternalToolResult:
    """Parse an external tool export (CKJM, CodeClimate, MetricsReloaded, JaCoCo, JUnit) and persist."""
    repo = get_repository_or_404(db, repository_id)
    run = _find_latest_completed_run(db, repository_id, version_ref=version_ref)
    target_version = run.version_ref if run else (version_ref or repo.default_branch)

    tool_key = tool_name.strip().lower()
    if tool_key == "ckjm":
        parsed = parse_ckjm_report(raw_content)
    elif tool_key == "codeclimate":
        parsed = parse_codeclimate_report(raw_content)
    elif tool_key == "metricsreloaded":
        parsed = parse_metrics_reloaded_export(raw_content)
    elif tool_key in {"jacoco", "coverage_xml", "junit"}:
        parsed = parse_jacoco_or_junit_report(raw_content, tool_key)
    else:
        raise ValidationDomainError(
            f"Unsupported tool '{tool_name}'. Supported imports: ckjm, codeclimate, metricsreloaded, jacoco, junit."
        )

    record = ExternalToolResult(
        repository_id=repo.id,
        analysis_run_id=run.id if run else None,
        version_ref=target_version,
        tool_name=tool_key,
        source_type="report_import",
        status="completed",
        normalized_metrics_json=parsed["normalized"],
        raw_summary_json=parsed["raw_summary"],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def sync_sonarqube_for_repository(
    db: Session,
    repository_id: str,
    base_url: str,
    project_key: str,
    token: str | None = None,
    version_ref: str | None = None,
) -> ExternalToolResult:
    repo = get_repository_or_404(db, repository_id)
    run = _find_latest_completed_run(db, repository_id, version_ref=version_ref)
    target_version = run.version_ref if run else (version_ref or repo.default_branch)

    synced = sync_sonarqube_project(base_url, project_key, token=token)
    record = ExternalToolResult(
        repository_id=repo.id,
        analysis_run_id=run.id if run else None,
        version_ref=target_version,
        tool_name="sonarqube",
        source_type="api_sync",
        status="completed",
        normalized_metrics_json=synced["normalized"],
        raw_summary_json=synced["raw_summary"],
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


def list_external_tool_results(
    db: Session,
    repository_id: str,
    version_ref: str | None = None,
) -> list[ExternalToolResult]:
    get_repository_or_404(db, repository_id)
    stmt = (
        select(ExternalToolResult)
        .where(ExternalToolResult.repository_id == repository_id)
        .order_by(ExternalToolResult.created_at.desc())
    )
    if version_ref:
        stmt = stmt.where(ExternalToolResult.version_ref == version_ref)
    return list(db.scalars(stmt).all())


def build_aggregated_tool_comparison(
    run: AnalysisRun,
    external_results: list[ExternalToolResult],
) -> dict[str, Any]:
    """
    Aggregate metrics across built-in analyzers, wrapped CLI tools (Lizard, Radon),
    and imported/synced external tools (SonarQube, CKJM, CodeClimate, MetricsReloaded, JaCoCo/JUnit).
    """
    by_col = {m.collector_id: (m.summary_json or {}) for m in run.metric_results if m.status == "completed"}
    loc = by_col.get("loc_metrics", {})
    comp = by_col.get("complexity_metrics", {})
    oo = by_col.get("oo_metrics", {})
    qual = by_col.get("quality_metrics", {})
    wrapped = by_col.get("wrapped_tools", {})
    lizard_data = wrapped.get("lizard", {})
    radon_data = wrapped.get("radon", {})

    ext_by_tool: dict[str, dict[str, Any]] = {}
    for ext in external_results:
        if ext.tool_name not in ext_by_tool:
            ext_by_tool[ext.tool_name] = ext.normalized_metrics_json or {}

    sonar = ext_by_tool.get("sonarqube", {})
    ckjm = ext_by_tool.get("ckjm", {})
    cc_tool = ext_by_tool.get("codeclimate", {})
    mr = ext_by_tool.get("metricsreloaded", {})
    jacoco = ext_by_tool.get("jacoco") or ext_by_tool.get("coverage_xml") or {}
    junit = ext_by_tool.get("junit") or {}

    rows = [
        {
            "metric": "Source Lines (SLOC / NLOC)",
            "builtin": loc.get("total_sloc"),
            "lizard": lizard_data.get("total_nloc"),
            "radon": radon_data.get("total_sloc") if radon_data.get("applicable") else None,
            "sonarqube": sonar.get("sloc"),
            "ckjm": None,
        },
        {
            "metric": "Avg. Cyclomatic Complexity",
            "builtin": comp.get("average_cyclomatic_complexity"),
            "lizard": lizard_data.get("avg_ccn"),
            "radon": radon_data.get("avg_cc") if radon_data.get("applicable") else None,
            "sonarqube": None,
            "ckjm": None,
        },
        {
            "metric": "Max Cyclomatic Complexity",
            "builtin": comp.get("max_cyclomatic_complexity"),
            "lizard": lizard_data.get("max_ccn"),
            "radon": radon_data.get("max_cc") if radon_data.get("applicable") else None,
            "sonarqube": None,
            "ckjm": None,
        },
        {
            "metric": "Maintainability Index",
            "builtin": comp.get("maintainability_index"),
            "lizard": None,
            "radon": radon_data.get("avg_mi") if radon_data.get("applicable") else None,
            "sonarqube": None,
            "ckjm": None,
        },
        {
            "metric": "Avg. WMC",
            "builtin": oo.get("avg_wmc"),
            "lizard": None,
            "radon": None,
            "sonarqube": None,
            "ckjm": ckjm.get("avg_wmc") or mr.get("WMC"),
        },
        {
            "metric": "Avg. CBO",
            "builtin": oo.get("avg_cbo"),
            "lizard": None,
            "radon": None,
            "sonarqube": None,
            "ckjm": ckjm.get("avg_cbo") or mr.get("CBO"),
        },
        {
            "metric": "Avg. LCOM",
            "builtin": oo.get("avg_lcom"),
            "lizard": None,
            "radon": None,
            "sonarqube": None,
            "ckjm": ckjm.get("avg_lcom") or mr.get("LCOM"),
        },
        {
            "metric": "Code Duplication (%)",
            "builtin": qual.get("duplication_percentage"),
            "lizard": None,
            "radon": None,
            "sonarqube": sonar.get("duplication_percentage"),
            "ckjm": None,
        },
        {
            "metric": "Test Coverage (%)",
            "builtin": qual.get("test_coverage_pct"),
            "lizard": None,
            "radon": None,
            "sonarqube": sonar.get("test_coverage_pct") or jacoco.get("test_coverage_pct"),
            "ckjm": None,
        },
        {
            "metric": "Test Pass Rate (%)",
            "builtin": qual.get("test_pass_rate_pct"),
            "lizard": None,
            "radon": None,
            "sonarqube": sonar.get("test_pass_rate_pct") or junit.get("test_pass_rate_pct"),
            "ckjm": None,
        },
    ]

    return {
        "version_ref": run.version_ref,
        "wrapped_tools_active": ["builtin_analyzers", "lizard"] + (["radon"] if radon_data.get("applicable") else []),
        "external_tools_synced": list(ext_by_tool.keys()),
        "codeclimate_summary": cc_tool or None,
        "metricsreloaded_summary": mr or None,
        "comparison_rows": rows,
    }
