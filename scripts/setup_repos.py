"""
Step 2a: Clone the repository once into workdir/_repo (full history) and create
one isolated git worktree per tag in workdir/<version>/.

Safe to re-run: fetches updates if workdir/_repo already exists and recreates or
resets each worktree cleanly without re-cloning.

Usage:
  python scripts/setup_repos.py --version all
  python scripts/setup_repos.py --version v1.14.0
"""

from __future__ import annotations

import argparse
import shutil
import stat
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ROOT_DIR,
    get_repo_url,
    load_config,
    resolve_target_versions,
)


def _handle_remove_readonly(func, path, _exc_info) -> None:
    """Clear read-only bits on Windows .git pack/index files before deleting."""
    Path(path).chmod(stat.S_IWRITE)
    func(path)


def run_git(args: list[str], cwd: Path | None = None) -> str:
    """Execute a git CLI command and return stdout, raising on failure."""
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


def ensure_shared_clone(repo_url: str, shared_repo_dir: Path) -> None:
    """Clone the full repository once into workdir/_repo, or fetch updates if present."""
    if (shared_repo_dir / ".git").exists():
        run_git(["fetch", "--tags", "--prune", "origin"], cwd=shared_repo_dir)
        return

    if shared_repo_dir.exists():
        shutil.rmtree(shared_repo_dir, onerror=_handle_remove_readonly)

    shared_repo_dir.parent.mkdir(parents=True, exist_ok=True)
    run_git(["clone", repo_url, str(shared_repo_dir)])


def ensure_tag_worktree(
    shared_repo_dir: Path,
    version: str,
    workdir_base: Path,
    raw_base: Path,
) -> dict[str, str]:
    """Create or verify a detached git worktree at workdir/<version>/ for the given tag."""
    target_dir = workdir_base / version
    raw_dir = raw_base / version
    raw_dir.mkdir(parents=True, exist_ok=True)

    # Confirm the tag exists in the shared clone
    tag_sha = run_git(["rev-list", "-n", "1", f"refs/tags/{version}"], cwd=shared_repo_dir)

    # If target_dir was a standalone clone (not a worktree), remove it first so worktree add works
    if target_dir.exists():
        git_marker = target_dir / ".git"
        is_worktree_link = git_marker.is_file()
        if not is_worktree_link:
            shutil.rmtree(target_dir, onerror=_handle_remove_readonly)
        else:
            # Reset existing worktree to exact tag commit
            run_git(["checkout", "--force", tag_sha], cwd=target_dir)

    run_git(["worktree", "prune"], cwd=shared_repo_dir)

    if not target_dir.exists():
        run_git(
            ["worktree", "add", "--force", "--detach", str(target_dir), tag_sha],
            cwd=shared_repo_dir,
        )

    commit_sha = run_git(["rev-parse", "HEAD"], cwd=target_dir)
    commit_date = run_git(["show", "-s", "--format=%ci", "HEAD"], cwd=target_dir)
    commit_subject = run_git(["show", "-s", "--format=%s", "HEAD"], cwd=target_dir)

    raw_text = "\n".join(
        [
            f"shared_clone: {shared_repo_dir}",
            f"worktree_path: {target_dir}",
            f"version_tag: {version}",
            f"commit_sha: {commit_sha}",
            f"commit_date: {commit_date}",
            f"commit_subject: {commit_subject}",
            "",
        ]
    )
    raw_file = raw_dir / "checkout_info.txt"
    raw_file.write_text(raw_text, encoding="utf-8")

    return {
        "version": version,
        "commit_sha": commit_sha,
        "commit_date": commit_date,
        "worktree_path": str(target_dir),
        "raw_file": str(raw_file),
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Clone repository once and create one git worktree per tag in workdir/<version>/."
    )
    parser.add_argument(
        "--version",
        default="all",
        help="Target tag (e.g. v1.14.0, v1.15.2) or 'all' (default: all).",
    )
    args = parser.parse_args()

    config = load_config()
    repo_url = get_repo_url(config)
    workdir_base = ROOT_DIR / config["paths"]["workdir"]
    raw_base = ROOT_DIR / config["paths"]["raw"]
    data_base = ROOT_DIR / config["paths"]["data"]
    docs_base = ROOT_DIR / config["paths"]["docs"]

    for folder in (workdir_base, raw_base, data_base, docs_base):
        folder.mkdir(parents=True, exist_ok=True)

    shared_repo_dir = workdir_base / "_repo"
    ensure_shared_clone(repo_url, shared_repo_dir)

    versions = resolve_target_versions(args.version, config)
    for ver in versions:
        info = ensure_tag_worktree(shared_repo_dir, ver, workdir_base, raw_base)
        print(
            f"[setup_repos] {info['version']} -> {info['commit_sha'][:10]} "
            f"({info['commit_date']}) | worktree: {Path(info['worktree_path']).relative_to(ROOT_DIR)}"
        )

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
