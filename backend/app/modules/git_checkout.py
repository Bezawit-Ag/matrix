from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
import re
import shutil
from typing import Any
import uuid
from git import Git, GitCommandError, InvalidGitRepositoryError, NoSuchPathError, Repo
from app.core.config import settings
from app.core.exceptions import GitOperationError


ISSUE_REF_PATTERN = re.compile(r"(?:#\d+|[A-Z]{2,10}-\d+)")


def is_local_git_repository(path_str: str) -> bool:
    """Return True if path_str points to an existing local Git repository."""
    candidate = Path(path_str)
    if not candidate.exists():
        return False
    try:
        Repo(candidate)
        return True
    except (InvalidGitRepositoryError, NoSuchPathError):
        return False


def validate_local_git_repository(path_str: str) -> dict[str, Any]:
    """Inspect a local Git repository and return canonical metadata."""
    candidate = Path(path_str).resolve()
    try:
        repo = Repo(candidate)
    except (InvalidGitRepositoryError, NoSuchPathError) as exc:
        raise GitOperationError(
            f"Path '{path_str}' is not a valid local Git repository."
        ) from exc

    default_branch = "main"
    try:
        if not repo.head.is_detached:
            default_branch = repo.active_branch.name
    except Exception:
        pass

    return {
        "name": candidate.name,
        "owner": "local",
        "full_name": f"local/{candidate.name}",
        "clone_url": str(candidate),
        "default_branch": default_branch,
        "primary_language": None,
        "private": False,
    }


def list_tags_via_git(remote_url: str) -> list[dict[str, Any]]:
    """Retrieve tags from a local Git repository or remote URL."""
    if is_local_git_repository(remote_url):
        repo = Repo(Path(remote_url))
        tags = [
            {
                "name": tag.name,
                "commit_sha": tag.commit.hexsha,
                "zipball_url": None,
                "tarball_url": None,
            }
            for tag in repo.tags
        ]
        tags.reverse()
        return tags

    git_cmd = Git()
    try:
        output = git_cmd.ls_remote("--tags", "--refs", remote_url)
    except GitCommandError as exc:
        raise GitOperationError(
            f"Failed to retrieve tags from Git remote '{remote_url}': {exc.stderr or exc}"
        ) from exc

    tags: list[dict[str, Any]] = []
    if not output:
        return tags

    for line in output.splitlines():
        parts = line.split("\t", 1)
        if len(parts) != 2:
            continue
        sha, ref = parts
        tag_name = ref.removeprefix("refs/tags/")
        tags.append(
            {
                "name": tag_name,
                "commit_sha": sha,
                "zipball_url": None,
                "tarball_url": None,
            }
        )
    tags.reverse()
    return tags


def _resolve_commit_in_repo(repo: Repo, version_ref: str) -> Any | None:
    candidate_refs = [
        f"refs/tags/{version_ref}",
        f"origin/{version_ref}",
        version_ref,
    ]
    for ref in candidate_refs:
        try:
            return repo.commit(ref)
        except Exception:
            continue
    return None


def checkout_version(
    repository_id: str,
    remote_url: str,
    version_ref: str,
) -> tuple[Path, str]:
    """
    Prepare an isolated repository workspace and check out the requested version
    (tag, branch, or commit SHA). Uses shallow cached clones for remote repos
    so repeated tag analyses finish in seconds.
    """
    if is_local_git_repository(remote_url):
        repo_workspace = (
            settings.WORKSPACE_DIR / repository_id / "checkouts" / uuid.uuid4().hex[:10]
        )
        repo_workspace.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(Path(remote_url), repo_workspace)
        repo = Repo(repo_workspace)
    else:
        repo_workspace = settings.WORKSPACE_DIR / repository_id / "repo"
        repo_workspace.parent.mkdir(parents=True, exist_ok=True)
        try:
            if (repo_workspace / ".git").exists():
                repo = Repo(repo_workspace)
                if _resolve_commit_in_repo(repo, version_ref) is None:
                    fetched = False
                    for refspec in (
                        f"+refs/tags/{version_ref}:refs/tags/{version_ref}",
                        f"+refs/heads/{version_ref}:refs/remotes/origin/{version_ref}",
                    ):
                        try:
                            repo.git.fetch("origin", refspec, "--depth=200")
                            if _resolve_commit_in_repo(repo, version_ref) is not None:
                                fetched = True
                                break
                        except GitCommandError:
                            continue
                    if not fetched:
                        repo.git.fetch("origin", "--tags", "--depth=200")
            else:
                try:
                    repo = Repo.clone_from(
                        remote_url,
                        repo_workspace,
                        depth=200,
                        no_single_branch=True,
                        branch=version_ref,
                    )
                except GitCommandError:
                    repo = Repo.clone_from(
                        remote_url,
                        repo_workspace,
                        depth=200,
                        no_single_branch=True,
                    )
        except GitCommandError as exc:
            raise GitOperationError(
                f"Failed to clone or fetch repository '{remote_url}': {exc.stderr or exc}"
            ) from exc

    commit_obj = _resolve_commit_in_repo(repo, version_ref)
    if commit_obj is None:
        raise GitOperationError(
            f"Version reference '{version_ref}' could not be resolved in repository '{remote_url}'."
        )

    repo.head.reference = commit_obj
    repo.head.reset(index=True, working_tree=True)
    return repo_workspace, commit_obj.hexsha


def collect_git_history(
    checkout_path: Path,
    target_commit_sha: str,
    max_commits: int = 200,
) -> dict[str, Any]:
    """
    Mine real commit history up to target_commit_sha using a single git log --numstat
    call (orders of magnitude faster than per-commit GitPython stats subprocesses).
    """
    try:
        repo = Repo(checkout_path)
        target_commit = repo.commit(target_commit_sha)
        log_output = repo.git.log(
            target_commit_sha,
            "-n",
            str(max_commits),
            "--numstat",
            "--format=COMMIT:%H%x00%ct%x00%ae%x00%s",
        )
    except Exception as exc:
        return {
            "available": False,
            "reason": f"Unable to inspect Git commit history: {exc}",
        }

    commit_count = 0
    traceable_commits = 0
    total_files_changed = 0
    total_insertions = 0
    total_deletions = 0
    per_file_churn: dict[str, dict[str, int]] = defaultdict(
        lambda: {"commits": 0, "insertions": 0, "deletions": 0}
    )
    authors: set[str] = set()
    oldest_ts = target_commit.committed_date

    for line in log_output.splitlines():
        if not line:
            continue
        if line.startswith("COMMIT:"):
            commit_count += 1
            parts = line[7:].split("\x00", 3)
            if len(parts) == 4:
                _, ts_str, email, subject = parts
                try:
                    oldest_ts = int(ts_str)
                except ValueError:
                    pass
                if email:
                    authors.add(email)
                if ISSUE_REF_PATTERN.search(subject):
                    traceable_commits += 1
        else:
            parts = line.split("\t", 2)
            if len(parts) == 3:
                ins_str, del_str, file_path = parts
                ins = int(ins_str) if ins_str.isdigit() else 0
                dels = int(del_str) if del_str.isdigit() else 0
                total_files_changed += 1
                total_insertions += ins
                total_deletions += dels
                entry = per_file_churn[file_path]
                entry["commits"] += 1
                entry["insertions"] += ins
                entry["deletions"] += dels

    newest_dt = datetime.fromtimestamp(target_commit.committed_date, tz=timezone.utc)
    oldest_dt = datetime.fromtimestamp(oldest_ts, tz=timezone.utc)

    top_churn_files = [
        {"file_path": path, **counts}
        for path, counts in sorted(
            per_file_churn.items(),
            key=lambda item: (
                item[1]["commits"],
                item[1]["insertions"] + item[1]["deletions"],
            ),
            reverse=True,
        )[:15]
    ]

    return {
        "available": True,
        "commits_analyzed": commit_count,
        "unique_authors": len(authors),
        "target_commit_date": newest_dt.isoformat(),
        "window_start_date": oldest_dt.isoformat(),
        "traceable_commits": traceable_commits,
        "traceability_coverage_pct": (
            round((traceable_commits / commit_count) * 100, 2)
            if commit_count > 0
            else 0.0
        ),
        "avg_files_per_commit": (
            round(total_files_changed / commit_count, 2) if commit_count > 0 else 0.0
        ),
        "total_insertions": total_insertions,
        "total_deletions": total_deletions,
        "total_churn_lines": total_insertions + total_deletions,
        "top_churn_files": top_churn_files,
    }
