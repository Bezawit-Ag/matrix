"""
Step 5 collector script: Object-oriented metrics (Q2.1 to Q2.6) via Maven
compile + CKJM-extended on `target/classes` (project classes only).

Metrics (Goal G2):
  Q2.1 WMC | Q2.2 DIT | Q2.3 NOC | Q2.4 CBO | Q2.5 RFC | Q2.6 LCOM

Usage:
  python scripts/collect_oo_metrics.py --version all
  python scripts/collect_oo_metrics.py --version v1.14.0

Prerequisites to execute CKJM-extended live:
  - JDK 17 installed with JAVA_HOME set (`java` on PATH)
  - `ckjm_ext.jar` path provided via `CKJM_JAR` env var or placed at `tools/ckjm_ext.jar`
"""

from __future__ import annotations

import argparse
import math
import os
import shutil
import statistics
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ROOT_DIR,
    load_config,
    make_metric,
    resolve_target_versions,
    write_json,
)

OO_METRICS = [
    ("Q2.1", "WMC", "wmc", "methods"),
    ("Q2.2", "DIT", "dit", "levels"),
    ("Q2.3", "NOC", "noc", "subclasses"),
    ("Q2.4", "CBO", "cbo", "classes"),
    ("Q2.5", "RFC", "rfc", "methods"),
    ("Q2.6", "LCOM", "lcom", "pairs"),
]


def percentile_90(values: list[float]) -> float | None:
    """Compute the 90th percentile using linear interpolation (nearest-rank/type-7)."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    pos = 0.9 * (len(ordered) - 1)
    lo = math.floor(pos)
    hi = math.ceil(pos)
    if lo == hi:
        return round(ordered[lo], 2)
    val = ordered[lo] + (ordered[hi] - ordered[lo]) * (pos - lo)
    return round(val, 2)


def summarize_metric_distribution(
    rows: list[dict[str, Any]], key: str
) -> dict[str, Any]:
    """Compute mean, median, max, p90, and top 10 worst classes for one CK metric."""
    vals = [float(r[key]) for r in rows]
    worst_10 = [
        {"class_name": r["class_name"], "value": r[key]}
        for r in sorted(rows, key=lambda r: (r[key], r["class_name"]), reverse=True)[:10]
    ]
    return {
        "mean": round(statistics.mean(vals), 2),
        "median": round(statistics.median(vals), 2),
        "max": max(r[key] for r in rows),
        "p90": percentile_90(vals),
        "worst_10": worst_10,
    }


def parse_ckjm_xml(xml_path: Path) -> list[dict[str, Any]]:
    """Parse CKJM-extended `-x` XML output into per-class dictionaries."""
    root = ET.parse(xml_path).getroot()
    rows: list[dict[str, Any]] = []
    for cls_el in root.findall(".//class"):
        name = (cls_el.findtext("name") or cls_el.attrib.get("name") or "").strip()
        if not name:
            continue
        rows.append(
            {
                "class_name": name,
                "wmc": int(float(cls_el.findtext("wmc") or 0)),
                "dit": int(float(cls_el.findtext("dit") or 0)),
                "noc": int(float(cls_el.findtext("noc") or 0)),
                "cbo": int(float(cls_el.findtext("cbo") or 0)),
                "rfc": int(float(cls_el.findtext("rfc") or 0)),
                "lcom": int(float(cls_el.findtext("lcom") or 0)),
            }
        )
    return rows


def find_ckjm_jar() -> Path | None:
    """Locate CKJM-extended jar or classpath folder via CKJM_JAR env var or tools/."""
    env_jar = os.environ.get("CKJM_JAR", "").strip()
    if env_jar and (Path(env_jar).is_file() or Path(env_jar).is_dir()):
        return Path(env_jar)
    for candidate in (
        ROOT_DIR / "tools" / "ckjm",
        ROOT_DIR / "tools" / "ckjm_ext.jar",
        ROOT_DIR / "tools" / "ckjm_ext-2.3.jar",
    ):
        if candidate.is_dir() or candidate.is_file():
            return candidate
    return None


def collect_for_version(
    version: str, workdir_base: Path, raw_base: Path, data_base: Path
) -> dict[str, Any]:
    worktree_dir = workdir_base / version
    raw_dir = raw_base / version
    raw_dir.mkdir(parents=True, exist_ok=True)

    ckjm_xml_path = raw_dir / "ckjm_ext.xml"
    run_log_path = raw_dir / "ckjm_run.log"

    rows: list[dict[str, Any]] | None = None
    blocker_reason: str | None = None

    # If raw CKJM XML output already exists in raw/<version>/ckjm_ext.xml, parse it directly
    if ckjm_xml_path.is_file() and ckjm_xml_path.stat().st_size > 0:
        rows = parse_ckjm_xml(ckjm_xml_path)
    else:
        java_cmd = shutil.which("java")
        java_home = os.environ.get("JAVA_HOME", "").strip()
        ckjm_jar = find_ckjm_jar()

        if not java_cmd and not java_home:
            # Capture real Maven compile failure output into raw/<version>/ckjm_run.log
            proc = subprocess.run(
                ["cmd", "/c", "mvnw.cmd", "compile"],
                cwd=str(worktree_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            log_text = (
                f"$ mvnw.cmd compile (cwd={worktree_dir})\n"
                f"exit_code: {proc.returncode}\n"
                f"{proc.stdout}\n{proc.stderr}"
            ).strip()
            run_log_path.write_text(log_text + "\n", encoding="utf-8")
            blocker_reason = (
                "JDK 17 is not installed (java not on PATH and JAVA_HOME is unset), "
                "so `mvnw.cmd compile` failed and `.class` files could not be generated for CKJM-extended."
            )
        elif ckjm_jar is None:
            # Compile first, then report missing ckjm_ext.jar without faking OO numbers
            comp_proc = subprocess.run(
                ["cmd", "/c", "mvnw.cmd", "compile"],
                cwd=str(worktree_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            run_log_path.write_text(
                f"$ mvnw.cmd compile (cwd={worktree_dir})\n"
                f"exit_code: {comp_proc.returncode}\n"
                f"{comp_proc.stdout}\n{comp_proc.stderr}\n",
                encoding="utf-8",
            )
            blocker_reason = (
                "ckjm_ext.jar was not found (set CKJM_JAR env var or place ckjm_ext.jar in tools/)."
            )
        else:
            comp_proc = subprocess.run(
                ["cmd", "/c", "mvnw.cmd", "compile"],
                cwd=str(worktree_dir),
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            log_parts = [
                f"$ mvnw.cmd compile (cwd={worktree_dir})\nexit_code: {comp_proc.returncode}\n{comp_proc.stdout}\n{comp_proc.stderr}"
            ]
            classes_dir = worktree_dir / "target" / "classes"
            class_files = sorted(classes_dir.rglob("*.class")) if classes_dir.exists() else []

            if comp_proc.returncode != 0 or not class_files:
                run_log_path.write_text("\n\n".join(log_parts) + "\n", encoding="utf-8")
                blocker_reason = (
                    f"Maven compile failed (exit {comp_proc.returncode}) or produced no .class files in target/classes."
                )
            else:
                # Pipe only project's own compiled classes in target/classes/ (not dependencies)
                stdin_list = "\n".join(str(p) for p in class_files)
                if ckjm_jar.is_dir():
                    cp = f"{ckjm_jar}{os.sep}*{os.pathsep}{classes_dir.resolve()}"
                    ckjm_cmd = ["java", "-cp", cp, "gr.spinellis.ckjm.MetricsFilter", "-x"]
                else:
                    ckjm_cmd = ["java", "-jar", str(ckjm_jar), "-x"]
                ckjm_proc = subprocess.run(
                    ckjm_cmd,
                    input=stdin_list,
                    cwd=str(worktree_dir),
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                log_parts.append(
                    f"$ {' '.join(ckjm_cmd)} < ({len(class_files)} .class files from target/classes)\n"
                    f"exit_code: {ckjm_proc.returncode}\nstderr: {ckjm_proc.stderr}"
                )
                run_log_path.write_text("\n\n".join(log_parts) + "\n", encoding="utf-8")
                if ckjm_proc.returncode != 0 or not ckjm_proc.stdout.strip():
                    blocker_reason = f"CKJM-extended exited with code {ckjm_proc.returncode}."
                else:
                    ckjm_xml_path.write_text(ckjm_proc.stdout, encoding="utf-8")
                    rows = parse_ckjm_xml(ckjm_xml_path)

    stats_by_metric: dict[str, Any] = {}
    metrics_list: list[dict[str, Any]] = []

    if rows:
        for qid, label, key, unit in OO_METRICS:
            dist = summarize_metric_distribution(rows, key)
            stats_by_metric[label] = dist
            metrics_list.append(
                make_metric(
                    metric=label,
                    goal_id="G2",
                    question_id=qid,
                    version=version,
                    value=dist["mean"],
                    unit=unit,
                    tool="CKJM-extended (`java -jar ckjm_ext.jar -x`)",
                    method=f"Mean {label} across {len(rows)} compiled project classes in target/classes/ (SDK classes excluded by default).",
                    notes=f"median={dist['median']}, p90={dist['p90']}, max={dist['max']}",
                )
            )
    else:
        for qid, label, _key, unit in OO_METRICS:
            stats_by_metric[label] = {
                "mean": None,
                "median": None,
                "max": None,
                "p90": None,
                "worst_10": [],
            }
            metrics_list.append(
                make_metric(
                    metric=label,
                    goal_id="G2",
                    question_id=qid,
                    version=version,
                    value=None,
                    unit=unit,
                    tool="CKJM-extended (`java -jar ckjm_ext.jar -x`)",
                    method="Bytecode analysis over compiled target/classes/**/*.class (excluding dependencies & Java SDK).",
                    notes=f"Raw compile/execution log saved at {run_log_path.relative_to(ROOT_DIR)}.",
                    reason=blocker_reason or "CKJM-extended raw XML output unavailable.",
                    assumption="Step 5 requires JDK 17 (`mvnw.cmd compile`) and `ckjm_ext.jar`; no source-regex approximations are substituted for CKJM bytecode metrics.",
                )
            )

    payload = {
        "goal_id": "G2",
        "goal": "Object-oriented design",
        "version": version,
        "scope": "Compiled project classes in target/classes/ only (dependencies and Java SDK classes excluded)",
        "classes_analyzed": len(rows) if rows else None,
        "statistics": stats_by_metric,
        "metrics": metrics_list,
    }
    out_path = data_base / version / "g2_oo.json"
    write_json(out_path, payload)
    return {"version": version, "classes_analyzed": payload["classes_analyzed"], "stats": stats_by_metric, "blocker": blocker_reason}


def print_comparison_table(results: list[dict[str, Any]]) -> None:
    if len(results) < 2:
        print(results)
        return
    base, target = results[0], results[1]
    print(
        f"| Metric | {base['version']} Mean (Med / P90 / Max) | "
        f"{target['version']} Mean (Med / P90 / Max) | Status |"
    )
    print("| --- | --- | --- | --- |")
    for qid, label, _key, _unit in OO_METRICS:
        b = base["stats"][label]
        t = target["stats"][label]
        if b["mean"] is None or t["mean"] is None:
            print(f"| {qid} {label} | null | null | Blocked (missing JDK 17 / CKJM-extended) |")
        else:
            b_str = f"{b['mean']} ({b['median']} / {b['p90']} / {b['max']})"
            t_str = f"{t['mean']} ({t['median']} / {t['p90']} / {t['max']})"
            delta = round(t["mean"] - b["mean"], 2)
            print(f"| {qid} {label} | {b_str} | {t_str} | {delta:+.2f} mean |")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compile project classes and collect CKJM-extended OO metrics (Q2.1-Q2.6)."
    )
    parser.add_argument(
        "--version",
        default="all",
        help="Target tag (v1.14.0, v1.15.2) or 'all' (default: all).",
    )
    args = parser.parse_args()

    config = load_config()
    workdir_base = ROOT_DIR / config["paths"]["workdir"]
    raw_base = ROOT_DIR / config["paths"]["raw"]
    data_base = ROOT_DIR / config["paths"]["data"]

    results = [
        collect_for_version(ver, workdir_base, raw_base, data_base)
        for ver in resolve_target_versions(args.version, config)
    ]
    print_comparison_table(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
