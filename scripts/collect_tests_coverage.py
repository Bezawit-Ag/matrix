"""
Step 3 collector script: Run/parse Maven Surefire & JaCoCo XML reports for Q3.4
(Test coverage) and Q3.5 (Test pass rate).

- Checks whether `java` / `JAVA_HOME` and Maven (`mvn` or `mvnw.cmd`) are available.
- Does NOT install tools or modify the original pom.xml.
- If `jacoco.xml` and `target/test-reports/TEST-*.xml` exist in raw/<version>/
  (or after a Maven run), parses real counts and writes Q3.4 / Q3.5.
- If Java/Maven is missing or tests cannot run, records the real command error
  in raw/<version>/maven_test.log and writes explicit null metrics with reason
  and assumption into data/<version>/goal_3.json.

Usage:
  python scripts/collect_tests_coverage.py --version all
  python scripts/collect_tests_coverage.py --version v1.14.0
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ROOT_DIR,
    load_config,
    make_metric,
    resolve_target_versions,
    write_json,
)

SUREFIRE_SUMMARY_RE = re.compile(
    r"Tests run:\s*(\d+),\s*Failures:\s*(\d+),\s*Errors:\s*(\d+),\s*Skipped:\s*(\d+)"
)


def parse_jacoco_coverage(jacoco_xml: Path) -> dict[str, float | int | None] | None:
    """Extract report-level line and branch coverage metrics from a JaCoCo XML report."""
    if not jacoco_xml.exists():
        return None
    root = ET.parse(jacoco_xml).getroot()
    counters: dict[str, tuple[int, int]] = {}
    for counter in root.findall("./counter"):
        ctype = counter.attrib.get("type")
        if ctype in {"LINE", "BRANCH"}:
            missed = int(counter.attrib.get("missed", 0))
            covered = int(counter.attrib.get("covered", 0))
            counters[ctype] = (covered, missed)

    if "LINE" not in counters:
        return None

    l_cov, l_miss = counters["LINE"]
    l_tot = l_cov + l_miss
    l_pct = round((l_cov / l_tot) * 100, 2) if l_tot > 0 else 0.0

    b_cov, b_miss = counters.get("BRANCH", (0, 0))
    b_tot = b_cov + b_miss
    b_pct = round((b_cov / b_tot) * 100, 2) if "BRANCH" in counters and b_tot > 0 else None

    return {
        "covered": l_cov,
        "missed": l_miss,
        "total": l_tot,
        "pct": l_pct,
        "branch_covered": b_cov if "BRANCH" in counters else None,
        "branch_missed": b_miss if "BRANCH" in counters else None,
        "branch_total": b_tot if "BRANCH" in counters else None,
        "branch_pct": b_pct,
    }


def parse_surefire_reports(surefire_dir: Path) -> dict[str, float | int] | None:
    """Aggregate tests run, failures, errors, skipped, and time from Surefire XML files."""
    if not surefire_dir.exists():
        return None
    xml_files = sorted(surefire_dir.glob("TEST-*.xml"))
    if not xml_files:
        return None

    total_tests = 0
    total_failures = 0
    total_errors = 0
    total_skipped = 0
    total_time = 0.0

    for xml_path in xml_files:
        root = ET.parse(xml_path).getroot()
        total_tests += int(root.attrib.get("tests", 0))
        total_failures += int(root.attrib.get("failures", 0))
        total_errors += int(root.attrib.get("errors", 0))
        total_skipped += int(root.attrib.get("skipped", 0))
        total_time += float(root.attrib.get("time", 0.0))

    executed = max(0, total_tests - total_skipped)
    passed = max(0, executed - total_failures - total_errors)
    pass_rate = round((passed / executed) * 100, 2) if executed > 0 else 0.0

    return {
        "tests_run": total_tests,
        "failures": total_failures,
        "errors": total_errors,
        "skipped": total_skipped,
        "passed": passed,
        "duration_seconds": round(total_time, 2),
        "pass_rate_pct": pass_rate,
    }


def check_maven_java_ready(worktree_dir: Path) -> tuple[bool, str, str]:
    """
    Verify Java and Maven availability without modifying the system.
    Returns (is_ready, java_info, error_log).
    """
    java_cmd = shutil.which("java")
    java_home = os.environ.get("JAVA_HOME", "").strip()
    if not java_home and not java_cmd:
        proc = subprocess.run(
            ["cmd", "/c", "mvnw.cmd", "--version"],
            cwd=str(worktree_dir),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        output = (proc.stdout + "\n" + proc.stderr).strip()
        return (
            False,
            "not installed (JAVA_HOME unset, java not on PATH)",
            output or "JAVA_HOME not found in environment.",
        )

    mvn_cmd = shutil.which("mvn") or str(worktree_dir / "mvnw.cmd")
    proc = subprocess.run(
        ["cmd", "/c", mvn_cmd, "--version"],
        cwd=str(worktree_dir),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    output = (proc.stdout + "\n" + proc.stderr).strip()
    if proc.returncode != 0:
        return False, f"java={java_cmd or java_home}", output
    return True, output.splitlines()[0] if output else "ready", output


def _create_temp_jacoco_pom(worktree_dir: Path) -> Path:
    """
    Create a temporary pom_jacoco.xml copy of pom.xml with jacoco-maven-plugin
    configured and @{argLine} preserved on Surefire, without editing pom.xml.
    """
    orig_text = (worktree_dir / "pom.xml").read_text(encoding="utf-8")
    # Preserve existing Surefire <argLine> flags by prepending @{argLine} so JaCoCo attaches
    updated = orig_text.replace("<argLine>", "<argLine>@{argLine} ", 1)
    jacoco_plugin = """
			<plugin>
				<groupId>org.jacoco</groupId>
				<artifactId>jacoco-maven-plugin</artifactId>
				<version>0.8.12</version>
				<executions>
					<execution>
						<id>prepare-agent</id>
						<goals>
							<goal>prepare-agent</goal>
						</goals>
					</execution>
					<execution>
						<id>report</id>
						<phase>test</phase>
						<goals>
							<goal>report</goal>
						</goals>
					</execution>
				</executions>
			</plugin>
		</plugins>"""
    updated = updated.replace("</plugins>", jacoco_plugin, 1)
    temp_pom = worktree_dir / "pom_jacoco.xml"
    temp_pom.write_text(updated, encoding="utf-8")
    return temp_pom


def process_version(version: str, workdir_base: Path, raw_base: Path, data_base: Path) -> dict:
    worktree_dir = workdir_base / version
    raw_dir = raw_base / version
    raw_dir.mkdir(parents=True, exist_ok=True)
    surefire_raw_dir = raw_dir / "surefire-reports"
    jacoco_raw_file = raw_dir / "jacoco.xml"
    console_log_file = raw_dir / "maven_test.log"

    # First check if raw reports were already generated and saved in raw/<version>/
    cov = parse_jacoco_coverage(jacoco_raw_file)
    sf = parse_surefire_reports(surefire_raw_dir)

    blocker_reason: str | None = None
    if cov is None or sf is None:
        ready, _java_info, env_output = check_maven_java_ready(worktree_dir)
        console_log_file.write_text(
            f"$ mvnw.cmd --version (cwd={worktree_dir})\n{env_output}\n",
            encoding="utf-8",
        )
        if not ready:
            blocker_reason = (
                "JDK 17 / JAVA_HOME is not available for Maven wrapper execution, "
                "so Maven Surefire tests and JaCoCo coverage could not execute."
            )
        else:
            temp_pom = _create_temp_jacoco_pom(worktree_dir)
            cmd = ["cmd", "/c", "mvnw.cmd", "-B", "-f", temp_pom.name, "clean", "test"]
            returncode = 1
            try:
                with console_log_file.open("w", encoding="utf-8", errors="replace") as log_fh:
                    log_fh.write(f"$ {' '.join(cmd)}\n\n")
                    log_fh.flush()
                    proc = subprocess.Popen(
                        cmd,
                        cwd=str(worktree_dir),
                        stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT,
                        text=True,
                        encoding="utf-8",
                        errors="replace",
                        bufsize=1,
                    )
                    assert proc.stdout is not None
                    for line in proc.stdout:
                        log_fh.write(line)
                        log_fh.flush()
                    returncode = proc.wait()
            finally:
                temp_pom.unlink(missing_ok=True)

            # Copy surefire reports and jacoco.xml into raw/<version>/ if produced
            target_sf = worktree_dir / "target" / "test-reports"
            if not target_sf.exists():
                target_sf = worktree_dir / "target" / "surefire-reports"
            if target_sf.exists():
                shutil.copytree(target_sf, surefire_raw_dir, dirs_exist_ok=True)
                sf = parse_surefire_reports(surefire_raw_dir)

            target_jacoco = worktree_dir / "target" / "site" / "jacoco" / "jacoco.xml"
            if target_jacoco.exists():
                shutil.copy2(target_jacoco, jacoco_raw_file)
                cov = parse_jacoco_coverage(jacoco_raw_file)

            if returncode != 0 and sf is None:
                blocker_reason = (
                    f"Maven test execution failed (exit code {returncode}). "
                    f"See {console_log_file.relative_to(ROOT_DIR)}."
                )
            elif returncode != 0 and cov is None:
                blocker_reason = (
                    f"Maven test execution returned exit code {returncode}, so JaCoCo XML was not generated. "
                    f"See {console_log_file.relative_to(ROOT_DIR)}."
                )

    metrics = []
    if cov is not None:
        branch_note = (
            f"; Branch coverage {cov['branch_pct']}% ({cov['branch_covered']}/{cov['branch_total']})"
            if cov.get("branch_pct") is not None
            else ""
        )
        metrics.append(
            make_metric(
                metric="Test coverage",
                goal_id="G3",
                question_id="Q3.4",
                version=version,
                value=cov["pct"],
                unit="%",
                tool="JaCoCo (jacoco-maven-plugin 0.8.12)",
                method="Line coverage = covered_lines / (covered_lines + missed_lines) * 100 from jacoco.xml (via temporary pom_jacoco.xml copy)",
                notes=f"Line coverage {cov['pct']}% ({cov['covered']}/{cov['total']} lines){branch_note}.",
            )
        )
    else:
        metrics.append(
            make_metric(
                metric="Test coverage",
                goal_id="G3",
                question_id="Q3.4",
                version=version,
                value=None,
                unit="%",
                tool="JaCoCo (jacoco-maven-plugin)",
                method="Parsed from raw/<version>/jacoco.xml generated via mvn clean test + JaCoCo",
                notes=f"Raw console log saved at {console_log_file.relative_to(ROOT_DIR)}.",
                reason=blocker_reason or "jacoco.xml not found after test run.",
                assumption="OpenHospital requires JDK 17 (pom.xml <java.version>17</java.version>) and Maven dependency resolution; no coverage value is assumed.",
            )
        )

    if sf is not None:
        metrics.append(
            make_metric(
                metric="Test pass rate",
                goal_id="G3",
                question_id="Q3.5",
                version=version,
                value=sf["pass_rate_pct"],
                unit="%",
                tool="Maven Surefire",
                method="Pass rate = (tests_run - skipped - failures - errors) / (tests_run - skipped) * 100",
                notes=(
                    f"Run={sf['tests_run']}, Failures={sf['failures']}, Errors={sf['errors']}, "
                    f"Skipped={sf['skipped']}, Duration={sf['duration_seconds']}s"
                ),
            )
        )
    else:
        metrics.append(
            make_metric(
                metric="Test pass rate",
                goal_id="G3",
                question_id="Q3.5",
                version=version,
                value=None,
                unit="%",
                tool="Maven Surefire",
                method="Aggregated from raw/<version>/surefire-reports/TEST-*.xml",
                notes=f"Raw console log saved at {console_log_file.relative_to(ROOT_DIR)}.",
                reason=blocker_reason or "No Surefire TEST-*.xml reports found.",
                assumption="Tests configure in-memory H2 (src/test/resources/database.properties) but require JDK 17 and Maven to compile and run; no pass rate is assumed.",
            )
        )

    goal3_file = data_base / version / "goal_3.json"
    # Preserve any existing Goal 3 metrics and summaries (Q3.1-Q3.3, Q3.6, duplication_summary)
    existing_other = []
    preserved_extra: dict[str, object] = {}
    if goal3_file.exists():
        import json

        prev = json.loads(goal3_file.read_text(encoding="utf-8"))
        existing_other = [
            m for m in prev.get("metrics", []) if m.get("question_id") not in {"Q3.4", "Q3.5"}
        ]
        for key, val in prev.items():
            if key not in {"goal_id", "goal", "version", "test_run_summary", "jacoco_summary", "metrics"}:
                preserved_extra[key] = val

    combined_metrics = sorted(
        [*existing_other, *metrics],
        key=lambda m: str(m.get("question_id", "")),
    )

    payload = {
        "goal_id": "G3",
        "goal": "Testing and quality",
        "version": version,
        "test_run_summary": sf
        or {
            "tests_run": None,
            "failures": None,
            "errors": None,
            "skipped": None,
            "duration_seconds": None,
            "status": "failed" if blocker_reason else "blocked_missing_jdk17",
        },
        "jacoco_summary": cov,
        "metrics": combined_metrics,
        **preserved_extra,
    }
    write_json(goal3_file, payload)
    return {"version": version, "cov": cov, "sf": sf, "blocker": blocker_reason, "out": goal3_file}


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run/parse Maven Surefire & JaCoCo reports for Q3.4 and Q3.5."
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

    for ver in resolve_target_versions(args.version, config):
        res = process_version(ver, workdir_base, raw_base, data_base)
        if res["sf"]:
            sf = res["sf"]
            cov = res["cov"]
            cov_str = (
                f"Q3.4 Line={cov['pct']}% Branch={cov.get('branch_pct')}%"
                if cov
                else "Q3.4=None"
            )
            print(
                f"[{ver}] Run={sf['tests_run']} Failed={sf['failures']} Errors={sf['errors']} "
                f"Skipped={sf['skipped']} Duration={sf['duration_seconds']}s | "
                f"{cov_str} Q3.5={sf['pass_rate_pct']}%"
            )
        else:
            print(
                f"[{ver}] BLOCKED -> Q3.4=null, Q3.5=null | wrote {res['out'].relative_to(ROOT_DIR)}"
            )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
