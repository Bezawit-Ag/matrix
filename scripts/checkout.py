"""
Step 1 collector script: Check out target Git tags into workdir/<version>/ and
save raw Git checkout metadata into raw/<version>/checkout_info.txt.

Usage:
  python scripts/checkout.py --version v1.14.0
  python scripts/checkout.py --version v1.15.2
  python scripts/checkout.py --version all
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

# Allow running directly as `python scripts/checkout.py` from repo root
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import ROOT_DIR, load_config, resolve_target_versions  # noqa: E402


def run_git(args: list[str], cwd: Path | None = None) -> str:
    """Run a git command and raise a clear RuntimeError if it fails."""
    proc = subprocess.run(
        ["git", *args],
        cwd=str(cwd) if cwd else None,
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


def checkout_single_version(repo_url: str, version: str, workdir_base: Path, raw_base: Path) -> dict[str, str]:
    """
    Clone or reset workdir/<version>/ to the exact Git tag and capture raw
    Git metadata in raw/<version>/checkout_info.txt.
    """
    target_dir = workdir_base / version
    raw_dir = raw_base / version
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Fresh shallow clone of the exact tag keeps checkout fast and isolated
    if target_dir.exists():
        # Verify whether existing folder already points to the exact tag commit
        try:
            existing_sha = run_git(["rev-parse", "HEAD"], cwd=target_dir)
            tag_sha = run_git(["rev-list", "-n", "1", version], cwd=target_dir)
            if existing_sha != tag_sha:
                shutil.rmtree(target_dir)
        except RuntimeError:
            shutil.rmtree(target_dir)

    if not target_dir.exists():
        target_dir.parent.mkdir(parents=True, exist_ok=True)
        run_git(
            [
                "clone",
                "--depth",
                "1",
                "--branch",
                version,
                repo_url,
                str(target_dir),
            ]
        )

    commit_sha = run_git(["rev-parse", "HEAD"], cwd=target_dir)
    commit_date = run_git(["show", "-s", "--format=%ci", "HEAD"], cwd=target_dir)
    commit_subject = run_git(["show", "-s", "--format=%s", "HEAD"], cwd=target_dir)
    top_entries = sorted(p.name for p in target_dir.iterdir() if p.name != ".git")

    raw_report = "\n".join(
        [
            f"repository_url: {repo_url}",
            f"version_tag: {version}",
            f"commit_sha: {commit_sha}",
            f"commit_date: {commit_date}",
            f"commit_subject: {commit_subject}",
            f"checkout_path: {target_dir}",
            f"top_level_entries ({len(top_entries)}): {', '.join(top_entries)}",
            "",
        ]
    )
    raw_file = raw_dir / "checkout_info.txt"
    raw_file.write_text(raw_report, encoding="utf-8")

    return {
        "version": version,
        "commit_sha": commit_sha,
        "commit_date": commit_date,
        "checkout_path": str(target_dir),
        "raw_file": str(raw_file),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Check out openhospital-core tag(s) into workdir/<version>/."
    )
    parser.add_argument(
        "--version",
        required=True,
        help="Target tag (e.g. v1.14.0, v1.15.2) or 'all'.",
    )
    args = parser.parse_args()

    config = load_config()
    repo_url = config["project"]["repository_url"]
    workdir_base = ROOT_DIR / config["paths"]["workdir"]
    raw_base = ROOT_DIR / config["paths"]["raw"]

    versions = resolve_target_versions(args.version, config)
    for ver in versions:
        info = checkout_single_version(repo_url, ver, workdir_base, raw_base)
        print(
            f"[checkout] {info['version']} -> {info['commit_sha'][:10]} "
            f"({info['commit_date']}) | raw: {Path(info['raw_file']).relative_to(ROOT_DIR)}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
