"""
Step 2b: Feasibility check per version for openhospital-core.

Reports:
  - whether the tag exists and its date
  - Java file count and class/interface/enum count in src/main
  - build system and required Java version (from pom.xml)
  - number of test classes (in src/test)
  - commit count between the two tags and in the whole repo
  - repo age

Saves raw check output to raw/<version>/feasibility.txt and prints a table.
Does NOT build the project or run tests.

Usage:
  python scripts/feasibility_check.py --version all
  python scripts/feasibility_check.py --version v1.14.0
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ROOT_DIR,
    get_configured_versions,
    load_config,
    resolve_target_versions,
)

# Simple matcher for top-level / inner Java type declarations outside comments
TYPE_DECL_RE = re.compile(r"\b(?:class|interface|enum|record)\s+[A-Za-z_]\w*")
LINE_COMMENT_RE = re.compile(r"//[^\n]*")
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)


def run_git(args: list[str], cwd: Path) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        raise RuntimeError(
            f"Command failed ({proc.returncode}): git {' '.join(args)}\n"
            f"stderr: {proc.stderr.strip()}"
        )
    return proc.stdout.strip()


def count_java_files_and_types(directory: Path) -> tuple[int, int]:
    """Count .java files and declared Java types (class/interface/enum/record) under directory."""
    if not directory.exists():
        return 0, 0

    java_files = sorted(directory.rglob("*.java"))
    type_count = 0
    for java_file in java_files:
        text = java_file.read_text(encoding="utf-8", errors="replace")
        # Remove comments so words like 'class' in Javadoc don't get counted
        cleaned = BLOCK_COMMENT_RE.sub(" ", text)
        cleaned = LINE_COMMENT_RE.sub(" ", cleaned)
        type_count += len(TYPE_DECL_RE.findall(cleaned))

    return len(java_files), type_count


def detect_build_and_java_version(worktree_dir: Path) -> tuple[str, str]:
    """Read pom.xml (or gradle files) to determine build system and required Java version."""
    pom_path = worktree_dir / "pom.xml"
    if pom_path.exists():
        build_system = "Maven (pom.xml)"
        java_ver = "unknown"
        try:
            root = ET.fromstring(pom_path.read_text(encoding="utf-8", errors="replace"))
            # Handle optional XML namespace on <project>
            ns = ""
            if root.tag.startswith("{"):
                ns = root.tag.split("}", 1)[0] + "}"
            props = root.find(f"{ns}properties")
            if props is not None:
                for tag_name in ("java.version", "maven.compiler.release", "maven.compiler.source"):
                    el = props.find(f"{ns}{tag_name}")
                    if el is not None and el.text and el.text.strip():
                        java_ver = f"Java {el.text.strip()}"
                        break
        except ET.ParseError:
            java_ver = "pom.xml parse error"
        return build_system, java_ver

    if (worktree_dir / "build.gradle").exists() or (worktree_dir / "build.gradle.kts").exists():
        return "Gradle", "unknown"

    return "Unknown", "unknown"


def check_repo_history_stats(shared_repo_dir: Path, base_tag: str, target_tag: str) -> dict[str, str]:
    """Compute whole-repo commit count, between-tags commit count, and repo age."""
    whole_repo_commits = run_git(["rev-list", "--count", "--all"], cwd=shared_repo_dir)
    commits_between = run_git(
        ["rev-list", "--count", f"refs/tags/{base_tag}..refs/tags/{target_tag}"],
        cwd=shared_repo_dir,
    )

    # First commit timestamp across history
    first_ts_raw = run_git(
        ["log", "--reverse", "--format=%ct", "--max-parents=0", "--all"],
        cwd=shared_repo_dir,
    )
    first_ts = min(int(line.strip()) for line in first_ts_raw.splitlines() if line.strip().isdigit())
    first_dt = datetime.fromtimestamp(first_ts, tz=timezone.utc)

    latest_ts_raw = run_git(["log", "-1", "--format=%ct", f"refs/tags/{target_tag}"], cwd=shared_repo_dir)
    latest_dt = datetime.fromtimestamp(int(latest_ts_raw.strip()), tz=timezone.utc)

    age_days = (latest_dt - first_dt).days
    age_years = round(age_days / 365.25, 1)

    return {
        "whole_repo_commits": whole_repo_commits,
        "commits_between_tags": commits_between,
        "first_commit_date": first_dt.strftime("%Y-%m-%d"),
        "latest_tag_date": latest_dt.strftime("%Y-%m-%d"),
        "repo_age": f"{age_years} yrs ({first_dt.strftime('%Y-%m-%d')} to {latest_dt.strftime('%Y-%m-%d')})",
    }


def inspect_version(
    shared_repo_dir: Path,
    worktree_dir: Path,
    raw_dir: Path,
    version: str,
    repo_stats: dict[str, str],
    base_tag: str,
    target_tag: str,
) -> dict[str, str]:
    """Run all feasibility checks for one tag and save raw/<version>/feasibility.txt."""
    tag_exists = False
    tag_date = "N/A"
    try:
        run_git(["rev-parse", "--verify", f"refs/tags/{version}"], cwd=shared_repo_dir)
        tag_exists = True
        tag_date = run_git(["log", "-1", "--format=%cs", f"refs/tags/{version}"], cwd=shared_repo_dir)
    except RuntimeError:
        tag_exists = False

    main_files, main_classes = count_java_files_and_types(worktree_dir / "src" / "main")
    test_files, test_classes = count_java_files_and_types(worktree_dir / "src" / "test")
    build_system, java_version = detect_build_and_java_version(worktree_dir)

    row = {
        "version": version,
        "tag_exists": "Yes" if tag_exists else "No",
        "tag_date": tag_date,
        "src_main_java_files": str(main_files),
        "src_main_classes": str(main_classes),
        "build_system": build_system,
        "required_java": java_version,
        "test_classes": f"{test_classes} (in {test_files} files)",
        "commits_between_tags": f"{repo_stats['commits_between_tags']} ({base_tag}..{target_tag})",
        "whole_repo_commits": repo_stats["whole_repo_commits"],
        "repo_age": repo_stats["repo_age"],
    }

    raw_out_dir = raw_dir / version
    raw_out_dir.mkdir(parents=True, exist_ok=True)
    raw_lines = [f"{k}: {v}" for k, v in row.items()]
    (raw_out_dir / "feasibility.txt").write_text("\n".join(raw_lines) + "\n", encoding="utf-8")

    return row


def print_table(rows: list[dict[str, str]]) -> None:
    """Print feasibility metrics as a clean Markdown table."""
    fields = [
        ("Version", "version"),
        ("Tag Exists", "tag_exists"),
        ("Tag Date", "tag_date"),
        ("src/main Java Files", "src_main_java_files"),
        ("src/main Classes", "src_main_classes"),
        ("Build System", "build_system"),
        ("Required Java", "required_java"),
        ("Test Classes (src/test)", "test_classes"),
        ("Commits Between Tags", "commits_between_tags"),
        ("Whole Repo Commits", "whole_repo_commits"),
        ("Repo Age", "repo_age"),
    ]

    headers = ["Metric", *[r["version"] for r in rows]]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for label, key in fields[1:]:
        vals = [r[key] for r in rows]
        lines.append("| " + " | ".join([label, *vals]) + " |")

    print("\n".join(lines))


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run feasibility checks on checked-out openhospital-core tags."
    )
    parser.add_argument(
        "--version",
        default="all",
        help="Target tag (e.g. v1.14.0, v1.15.2) or 'all' (default: all).",
    )
    args = parser.parse_args()

    config = load_config()
    all_tags = get_configured_versions(config)
    base_tag, target_tag = all_tags[0], all_tags[-1]
    target_versions = resolve_target_versions(args.version, config)

    workdir_base = ROOT_DIR / config["paths"]["workdir"]
    raw_base = ROOT_DIR / config["paths"]["raw"]
    shared_repo_dir = workdir_base / "_repo"

    if not (shared_repo_dir / ".git").exists():
        raise RuntimeError(
            f"Shared clone not found at {shared_repo_dir}. Run `python scripts/setup_repos.py` first."
        )

    repo_stats = check_repo_history_stats(shared_repo_dir, base_tag, target_tag)
    rows = [
        inspect_version(
            shared_repo_dir=shared_repo_dir,
            worktree_dir=workdir_base / ver,
            raw_dir=raw_base,
            version=ver,
            repo_stats=repo_stats,
            base_tag=base_tag,
            target_tag=target_tag,
        )
        for ver in target_versions
    ]

    print_table(rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
