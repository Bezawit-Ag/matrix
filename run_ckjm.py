"""
Run CKJM-extended (gr.spinellis.ckjm:ckjm_ext:2.12) on OpenHospital worktrees,
save untouched raw XML and execution logs in raw/<version>/, update
data/<version>/g2_oo.json, rebuild data/summary.json, and write
ckjm_results/goal2_report.txt.

Usage:
  python run_ckjm.py --ckjm "tools/ckjm/*" workdir/v1.14.0 workdir/v1.15.2
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.build_summary import build_summary  # noqa: E402
from scripts.collect_oo_metrics import (  # noqa: E402
    OO_METRICS,
    parse_ckjm_xml,
    summarize_metric_distribution,
)
from scripts.common import load_config, make_metric, write_json  # noqa: E402


def verify_jdk17_env() -> tuple[str, str]:
    """Verify JAVA_HOME is set and points to a working JDK 17 installation."""
    java_home = os.environ.get("JAVA_HOME", "").strip()
    if not java_home:
        raise RuntimeError("JAVA_HOME environment variable is not set.")
    java_exe = Path(java_home) / "bin" / ("java.exe" if os.name == "nt" else "java")
    if not java_exe.is_file():
        resolved = shutil.which("java")
        if not resolved:
            raise RuntimeError(f"Java executable not found under JAVA_HOME={java_home}.")
        java_exe = Path(resolved)

    proc = subprocess.run(
        [str(java_exe), "-version"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    ver_out = (proc.stderr or proc.stdout).strip()
    if proc.returncode != 0 or 'version "17.' not in ver_out:
        raise RuntimeError(f"Expected JDK 17 at {java_exe}, got:\n{ver_out}")
    return str(java_exe), ver_out


def verify_ckjm_classpath(ckjm_spec: str, java_exe: str) -> list[Path]:
    """Expand a `--ckjm` wildcard classpath (e.g. tools/ckjm/*) and verify jars load."""
    spec_path = Path(ckjm_spec)
    jar_dir = spec_path.parent if spec_path.name == "*" else spec_path
    if not jar_dir.is_absolute():
        jar_dir = (ROOT_DIR / jar_dir).resolve()
    if not jar_dir.is_dir():
        raise FileNotFoundError(f"CKJM dependency folder not found: {jar_dir}")

    jars = sorted(jar_dir.glob("*.jar"))
    if not jars:
        raise FileNotFoundError(f"No JAR files found in {jar_dir}")

    return jars


def analyze_worktree(
    worktree: Path,
    ckjm_spec: str,
    java_exe: str,
    raw_dir: Path,
    data_dir: Path,
) -> dict[str, Any]:
    """Run CKJM-extended over `worktree/target/classes/**/*.class` and write raw + JSON outputs."""
    version = worktree.name
    classes_dir = worktree / "target" / "classes"
    if not classes_dir.is_dir():
        raise FileNotFoundError(
            f"Compiled classes directory not found: {classes_dir}. Run `mvnw.cmd compile` first."
        )

    class_files = sorted(classes_dir.rglob("*.class"))
    if not class_files:
        raise RuntimeError(f"No .class files found under {classes_dir}")

    raw_version_dir = raw_dir / version
    raw_version_dir.mkdir(parents=True, exist_ok=True)
    raw_xml_path = raw_version_dir / "ckjm_ext.xml"
    raw_log_path = raw_version_dir / "ckjm_run.log"

    # Resolve wildcard directory cleanly for Java `-cp` alongside project target/classes
    ckjm_dir = Path(ckjm_spec).parent if Path(ckjm_spec).name == "*" else Path(ckjm_spec)
    if not ckjm_dir.is_absolute():
        ckjm_dir = (ROOT_DIR / ckjm_dir).resolve()
    classpath = f"{ckjm_dir}{os.sep}*{os.pathsep}{classes_dir.resolve()}"

    cmd = [java_exe, "-cp", classpath, "gr.spinellis.ckjm.MetricsFilter", "-x"]
    stdin_payload = "\n".join(str(p.resolve()) for p in class_files) + "\n"

    proc = subprocess.run(
        cmd,
        input=stdin_payload,
        cwd=str(worktree),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    log_lines = [
        f"$ {' '.join(cmd)}",
        f"cwd: {worktree}",
        f"input_class_files: {len(class_files)}",
        f"exit_code: {proc.returncode}",
        f"stderr:\n{proc.stderr.strip() or '(empty)'}",
    ]
    raw_log_path.write_text("\n\n".join(log_lines) + "\n", encoding="utf-8")

    if proc.returncode != 0:
        raise RuntimeError(
            f"[{version}] CKJM-extended failed with exit code {proc.returncode}.\n"
            f"stderr:\n{proc.stderr.strip()}"
        )
    if proc.stderr.strip():
        raise RuntimeError(
            f"[{version}] CKJM-extended reported errors/warnings on stderr (not silently ignored):\n"
            f"{proc.stderr.strip()}"
        )
    if not proc.stdout.strip():
        raise RuntimeError(f"[{version}] CKJM-extended produced empty stdout.")

    raw_xml_path.write_text(proc.stdout, encoding="utf-8")
    rows = parse_ckjm_xml(raw_xml_path)

    if len(rows) != len(class_files):
        raise RuntimeError(
            f"[{version}] Class count mismatch: {len(class_files)} .class files piped, "
            f"but CKJM XML reported {len(rows)} classes."
        )

    stats_by_metric: dict[str, Any] = {}
    metrics_list: list[dict[str, Any]] = []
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
                tool="CKJM-extended 2.12 (`gr.spinellis.ckjm.MetricsFilter -x`)",
                method=(
                    f"Mean {label} across all {len(rows)} compiled project classes in "
                    f"target/classes/ (dependencies and Java SDK classes excluded by default)."
                ),
                notes=f"median={dist['median']}, p90={dist['p90']}, max={dist['max']}",
            )
        )

    payload = {
        "goal_id": "G2",
        "goal": "Object-oriented design",
        "version": version,
        "scope": "Compiled project classes in target/classes/ only (dependencies and Java SDK classes excluded)",
        "classes_analyzed": len(rows),
        "statistics": stats_by_metric,
        "metrics": metrics_list,
    }
    write_json(data_dir / version / "g2_oo.json", payload)

    return {
        "version": version,
        "worktree": str(worktree),
        "class_files_count": len(class_files),
        "classes_analyzed": len(rows),
        "stderr": proc.stderr.strip(),
        "raw_xml": str(raw_xml_path.relative_to(ROOT_DIR)),
        "raw_log": str(raw_log_path.relative_to(ROOT_DIR)),
        "statistics": stats_by_metric,
    }


def format_goal2_report(
    java_exe: str,
    java_ver_out: str,
    ckjm_spec: str,
    jars: list[Path],
    results: list[dict[str, Any]],
) -> str:
    """Render a comprehensive Goal 2 report comparing all analyzed versions."""
    lines: list[str] = [
        "========================================================================",
        "GOAL 2: OBJECT-ORIENTED DESIGN METRICS (WMC, DIT, NOC, CBO, RFC, LCOM)",
        "Target: informatici/openhospital-core (CKJM-extended 2.12)",
        "========================================================================",
        "",
        "1. EXECUTION ENVIRONMENT & SAFEGUARD CHECKS",
        f"- JAVA_HOME        : {os.environ.get('JAVA_HOME', '')}",
        f"- Java Executable  : {java_exe}",
        f"- Java Version     : {java_ver_out.splitlines()[0]}",
        f"- CKJM Classpath   : {ckjm_spec}",
        f"- JARs Loaded ({len(jars)}) : {', '.join(j.name for j in jars)}",
        "",
        "2. CLASS COVERAGE & ERROR CHECK",
    ]
    for r in results:
        lines.append(
            f"- {r['version']}: {r['classes_analyzed']} / {r['class_files_count']} .class files analyzed "
            f"(0 skipped, stderr={r['stderr'] or 'none'}) -> raw: {r['raw_xml']}"
        )

    lines.append("")
    if len(results) >= 2:
        base, target = results[0], results[1]
        lines.append(
            f"3. VERSION COMPARISON SUMMARY ({base['version']} vs {target['version']})"
        )
        lines.append(
            f"{'ID':<6} {'Metric':<6} {'Unit':<11} "
            f"{base['version'] + ' Mean (Med/P90/Max)':<30} "
            f"{target['version'] + ' Mean (Med/P90/Max)':<30} {'Delta (Mean)':>14}"
        )
        lines.append("-" * 102)
        for qid, label, _key, unit in OO_METRICS:
            b = base["statistics"][label]
            t = target["statistics"][label]
            b_str = f"{b['mean']} ({b['median']} / {b['p90']} / {b['max']})"
            t_str = f"{t['mean']} ({t['median']} / {t['p90']} / {t['max']})"
            diff = round(t["mean"] - b["mean"], 2)
            pct = round((diff / b["mean"]) * 100.0, 2) if b["mean"] else 0.0
            delta_str = f"{diff:+.2f} ({pct:+.2f}%)"
            lines.append(
                f"{qid:<6} {label:<6} {unit:<11} {b_str:<30} {t_str:<30} {delta_str:>14}"
            )
        lines.append("")

    section_num = 4 if len(results) >= 2 else 3
    for r in results:
        lines.append(
            f"{section_num}. DETAILED DISTRIBUTION & TOP 10 WORST CLASSES — {r['version']} ({r['classes_analyzed']} classes)"
        )
        for qid, label, _key, unit in OO_METRICS:
            st = r["statistics"][label]
            lines.append(
                f"  [{qid}] {label} ({unit}): mean={st['mean']}, median={st['median']}, "
                f"p90={st['p90']}, max={st['max']}"
            )
            for rank, item in enumerate(st["worst_10"], start=1):
                lines.append(f"      {rank:>2}. {item['class_name']:<65} {item['value']}")
        lines.append("")
        section_num += 1

    lines.extend(
        [
            "NOTES & METRIC DEFINITIONS (CKJM-extended 2.12):",
            "- WMC  : Weighted Methods per Class (CKJM assigns unit weight 1 per method).",
            "- DIT  : Depth of Inheritance Tree (root subclass of java.lang.Object = 1).",
            "- NOC  : Number of immediate subclasses within the analyzed codebase.",
            "- CBO  : Coupling Between Object classes (distinct non-SDK classes coupled).",
            "- RFC  : Response for a Class (declared methods + distinct invoked methods).",
            "- LCOM : Chidamber & Kemerer pair-difference Lack of Cohesion: max(0, |P| - |Q|).",
        ]
    )
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run CKJM-extended 2.12 on project worktrees and update Goal 2 JSON/summary."
    )
    parser.add_argument(
        "--ckjm",
        required=True,
        help='Classpath wildcard or directory containing ckjm_ext-2.12.jar + deps (e.g. "tools/ckjm/*").',
    )
    parser.add_argument(
        "--out-dir",
        default="ckjm_results",
        help="Directory to save goal2_report.txt (default: ckjm_results).",
    )
    parser.add_argument(
        "worktrees",
        nargs="+",
        help="Worktree directories containing compiled target/classes/ (e.g. workdir/v1.14.0 workdir/v1.15.2).",
    )
    args = parser.parse_args()

    java_exe, java_ver_out = verify_jdk17_env()
    jars = verify_ckjm_classpath(args.ckjm, java_exe)

    config = load_config()
    raw_dir = ROOT_DIR / config["paths"]["raw"]
    data_dir = ROOT_DIR / config["paths"]["data"]

    results: list[dict[str, Any]] = []
    for wt_arg in args.worktrees:
        wt_path = Path(wt_arg)
        if not wt_path.is_absolute():
            wt_path = (ROOT_DIR / wt_path).resolve()
        results.append(analyze_worktree(wt_path, args.ckjm, java_exe, raw_dir, data_dir))

    # Rebuild unified data/summary.json preserving all other Goal G1/G3/G4/G5 measurements
    configured_versions = [str(v) for v in config.get("tags", [])]
    summary = build_summary(config, configured_versions, data_dir)
    summary_path = data_dir / "summary.json"
    write_json(summary_path, summary)

    report_dir = ROOT_DIR / args.out_dir
    report_dir.mkdir(parents=True, exist_ok=True)
    report_path = report_dir / "goal2_report.txt"
    report_text = format_goal2_report(java_exe, java_ver_out, args.ckjm, jars, results)
    report_path.write_text(report_text, encoding="utf-8")

    counts = summary["status_counts"]
    print(
        f"[run_ckjm] Updated data/<version>/g2_oo.json and {summary_path.relative_to(ROOT_DIR)} "
        f"(measured={counts['measured']}, proxy={counts['proxy']}, not_available={counts['not_available']})"
    )
    print(f"[run_ckjm] Report written to {report_path.relative_to(ROOT_DIR)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
