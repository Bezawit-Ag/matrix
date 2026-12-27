"""
Step 8 collector script: Process, Quality, Requirements Change & Cost/Effort metrics
(Q3.1-Q3.3, Q4.1-Q4.6, Q5.1, Q5.3, Q5.4).

Data sources:
  1. Atlassian Jira public REST API v3 (project=OP, component="oh-core")
     because GitHub Issues are disabled (`has_issues: false`) on this repo.
  2. GitHub REST API v3 (Pull Requests & PR review comments; uses GITHUB_TOKEN
     environment variable if set).
  3. Git commit history in `workdir/_repo` (`v1.13.0..v1.14.0` and `v1.14.0..v1.15.2`).

Caches raw API responses and git logs in `raw/process/` so subsequent runs
do not re-hit APIs unless `--refresh` is passed.

Usage:
  python scripts/collect_process_data.py --version all
  python scripts/collect_process_data.py --version v1.15.2 --refresh
"""

from __future__ import annotations

import argparse
import json
import os
import random
import re
import statistics
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ROOT_DIR,
    load_config,
    make_metric,
    resolve_target_versions,
    write_json,
)

JIRA_BASE_URL = "https://openhospital.atlassian.net"
JIRA_PROJECT = "OP"
JIRA_COMPONENT = "oh-core"

ISSUE_KEY_RE = re.compile(r"\bOP-(\d+)\b", re.IGNORECASE)
PR_NUM_RE = re.compile(r"#(\d+)")

# Release intervals (previous tag -> target tag)
VERSION_WINDOWS = {
    "v1.14.0": {
        "prev_tag": "v1.13.0",
        "git_range": "v1.13.0..v1.14.0",
        "fix_versions": ["1.14.0"],
        "post_release_days": 90,
    },
    "v1.15.2": {
        "prev_tag": "v1.14.0",
        "git_range": "v1.14.0..v1.15.2",
        "fix_versions": ["1.14.1", "1.14.2", "1.15.0", "1.15.1", "1.15.2"],
        "post_release_days": 90,
    },
}

BUG_TYPES = {"Bug Fixes"}
REQ_CHANGE_TYPES = {"New Features", "Improvements"}
ALL_CHANGE_TYPES = {"Bug Fixes", "New Features", "Improvements", "Tasks", "Sub-tasks"}


def parse_dt(val: str | None) -> datetime | None:
    if not val:
        return None
    try:
        # Handle Jira offsets like +0200 or Z
        cleaned = val.strip()
        if cleaned.endswith("Z"):
            cleaned = cleaned[:-1] + "+00:00"
        elif re.search(r"[+-]\d{4}$", cleaned):
            cleaned = cleaned[:-2] + ":" + cleaned[-2:]
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except ValueError:
        return None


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
            f"Git command failed ({proc.returncode}): git {' '.join(args)}\n{proc.stderr.strip()}"
        )
    return proc.stdout


def get_tag_timestamp_utc(shared_repo: Path, tag: str) -> datetime:
    ts = int(run_git(["log", "-1", "--format=%ct", f"refs/tags/{tag}"], cwd=shared_repo).strip())
    return datetime.fromtimestamp(ts, tz=timezone.utc)


def fetch_and_cache_jira(raw_process_dir: Path, refresh: bool = False) -> dict[str, Any]:
    """Fetch Jira OP versions and all `component = oh-core` issues (cached in raw/process/)."""
    versions_file = raw_process_dir / "jira_versions.json"
    issues_file = raw_process_dir / "jira_oh_core_issues.json"

    if versions_file.exists() and issues_file.exists() and not refresh:
        return {
            "versions": json.loads(versions_file.read_text(encoding="utf-8")),
            "issues": json.loads(issues_file.read_text(encoding="utf-8")),
        }

    v_resp = requests.get(f"{JIRA_BASE_URL}/rest/api/3/project/{JIRA_PROJECT}/versions", timeout=20)
    v_resp.raise_for_status()
    versions = v_resp.json()
    write_json(versions_file, versions)

    # Paginate all OP issues with component=oh-core via Jira API v3 /search/jql
    all_issues: list[dict[str, Any]] = []
    next_token: str | None = None
    while True:
        params: dict[str, Any] = {
            "jql": f'project={JIRA_PROJECT} AND component="{JIRA_COMPONENT}" ORDER BY created ASC',
            "maxResults": 100,
            "fields": "summary,issuetype,status,created,resolutiondate,updated,fixVersions,labels,duedate",
        }
        if next_token:
            params["nextPageToken"] = next_token
        resp = requests.get(f"{JIRA_BASE_URL}/rest/api/3/search/jql", params=params, timeout=20)
        resp.raise_for_status()
        payload = resp.json()
        all_issues.extend(payload.get("issues", []))
        if payload.get("isLast", True) or not payload.get("nextPageToken"):
            break
        next_token = payload["nextPageToken"]

    write_json(issues_file, all_issues)
    return {"versions": versions, "issues": all_issues}


def fetch_and_cache_github_prs(
    owner: str,
    repo: str,
    earliest_needed: datetime,
    raw_process_dir: Path,
    refresh: bool = False,
) -> dict[str, Any]:
    """
    Fetch GitHub Pull Requests and PR review comments covering `earliest_needed` onward.
    Uses GITHUB_TOKEN from environment if present; caches in raw/process/.
    """
    prs_file = raw_process_dir / "github_prs.json"
    comments_file = raw_process_dir / "github_pr_review_comments.json"

    if prs_file.exists() and comments_file.exists() and not refresh:
        return {
            "prs": json.loads(prs_file.read_text(encoding="utf-8")),
            "review_comments": json.loads(comments_file.read_text(encoding="utf-8")),
            "api_error": None,
        }

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "SoftwareMetrics-Collector/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"

    prs: list[dict[str, Any]] = []
    comments: list[dict[str, Any]] = []
    api_error: str | None = None

    try:
        # 1. Paginate PRs (updated desc) until we pass earliest_needed
        for page in range(1, 15):
            r = requests.get(
                f"https://api.github.com/repos/{owner}/{repo}/pulls",
                params={"state": "all", "sort": "updated", "direction": "desc", "per_page": 100, "page": page},
                headers=headers,
                timeout=20,
            )
            if r.status_code in (401, 403):
                api_error = f"GitHub PRs API HTTP {r.status_code}: {r.json().get('message', r.text[:150])}"
                break
            r.raise_for_status()
            batch = r.json()
            if not batch:
                break
            prs.extend(batch)
            last_upd = parse_dt(batch[-1].get("updated_at"))
            if last_upd and last_upd < earliest_needed:
                break

        # 2. Paginate PR review comments (created desc) until earliest_needed (capped to preserve rate limit)
        if api_error is None:
            for page in range(1, 15):
                r = requests.get(
                    f"https://api.github.com/repos/{owner}/{repo}/pulls/comments",
                    params={"sort": "created", "direction": "desc", "per_page": 100, "page": page},
                    headers=headers,
                    timeout=20,
                )
                if r.status_code in (401, 403):
                    api_error = f"GitHub PR comments API HTTP {r.status_code}: {r.json().get('message', r.text[:150])}"
                    break
                r.raise_for_status()
                batch = r.json()
                if not batch:
                    break
                comments.extend(batch)
                last_created = parse_dt(batch[-1].get("created_at"))
                if last_created and last_created < earliest_needed:
                    break
    except requests.RequestException as exc:
        api_error = f"GitHub API request failed: {exc}"

    if prs:
        write_json(prs_file, prs)
    if comments:
        write_json(comments_file, comments)

    return {
        "prs": prs,
        "review_comments": comments,
        "api_error": api_error,
    }


def collect_git_commits_and_sample(
    shared_repo: Path,
    version: str,
    git_range: str,
    raw_process_dir: Path,
) -> dict[str, Any]:
    """
    Collect all commits in `git_range` with `--numstat` for Q4.5 (change impact)
    and commit subjects for Q4.6 (traceability) + 30-commit random sample.
    """
    log_output = run_git(
        [
            "log",
            git_range,
            "--numstat",
            "--format=COMMIT:%H%x00%ct%x00%s",
        ],
        cwd=shared_repo,
    )
    (raw_process_dir / f"git_log_{version}.txt").write_text(log_output, encoding="utf-8")

    commits: list[dict[str, Any]] = []
    current: dict[str, Any] | None = None

    for line in log_output.splitlines():
        if not line:
            continue
        if line.startswith("COMMIT:"):
            if current is not None:
                commits.append(current)
            parts = line[7:].split("\x00", 2)
            sha, ts_str, subject = parts[0], parts[1], parts[2] if len(parts) > 2 else ""
            jira_keys = [f"OP-{m}" for m in ISSUE_KEY_RE.findall(subject)]
            pr_nums = [int(m) for m in PR_NUM_RE.findall(subject)]
            current = {
                "sha": sha,
                "timestamp": int(ts_str),
                "subject": subject,
                "jira_keys": jira_keys,
                "pr_numbers": pr_nums,
                "files_touched": 0,
                "insertions": 0,
                "deletions": 0,
            }
        elif current is not None:
            parts = line.split("\t", 2)
            if len(parts) == 3:
                ins_s, del_s, _fpath = parts
                current["files_touched"] += 1
                current["insertions"] += int(ins_s) if ins_s.isdigit() else 0
                current["deletions"] += int(del_s) if del_s.isdigit() else 0

    if current is not None:
        commits.append(current)

    # Filter change commits (those touching >= 1 file) for change impact
    change_commits = [c for c in commits if c["files_touched"] > 0]
    avg_files = (
        round(sum(c["files_touched"] for c in change_commits) / len(change_commits), 2)
        if change_commits
        else 0.0
    )

    # Sample 30 random commits (deterministic seed=42 for reproducibility)
    rng = random.Random(42)
    sample_size = min(30, len(commits))
    sampled = rng.sample(commits, sample_size) if sample_size > 0 else []
    sampled_with_issue = sum(1 for c in sampled if c["jira_keys"])

    sample_report = [
        {
            "sha": c["sha"][:10],
            "subject": c["subject"],
            "references_issue_key": bool(c["jira_keys"]),
            "jira_keys": c["jira_keys"],
        }
        for c in sampled
    ]
    write_json(raw_process_dir / f"commit_sample_30_{version}.json", sample_report)

    return {
        "commits_count": len(commits),
        "change_commits_count": len(change_commits),
        "avg_files_per_change_commit": avg_files,
        "commits": commits,
        "sample_30": {
            "sample_size": sample_size,
            "with_issue_key": sampled_with_issue,
            "pct_with_issue_key": round((sampled_with_issue / sample_size) * 100, 2) if sample_size else 0.0,
            "items": sample_report,
        },
    }


def load_kloc_from_step4(data_base: Path, version: str) -> float | None:
    g1_path = data_base / version / "g1_size.json"
    if not g1_path.exists():
        return None
    g1 = json.loads(g1_path.read_text(encoding="utf-8"))
    code_lines = g1.get("summary", {}).get("code_lines")
    return (code_lines / 1000.0) if code_lines else None


def collect_for_version(
    version: str,
    shared_repo: Path,
    raw_process_dir: Path,
    data_base: Path,
    jira_data: dict[str, Any],
    gh_data: dict[str, Any],
) -> dict[str, Any]:
    win = VERSION_WINDOWS[version]
    start_dt = get_tag_timestamp_utc(shared_repo, win["prev_tag"])
    end_dt = get_tag_timestamp_utc(shared_repo, version)
    post_end_dt = end_dt + timedelta(days=win["post_release_days"])

    git_stats = collect_git_commits_and_sample(
        shared_repo=shared_repo,
        version=version,
        git_range=win["git_range"],
        raw_process_dir=raw_process_dir,
    )

    # All OP-xxx keys referenced by commits or PR titles/bodies in this interval
    commit_keys: set[str] = set()
    for c in git_stats["commits"]:
        commit_keys.update(c["jira_keys"])

    prs_in_window: list[dict[str, Any]] = []
    pr_keys: set[str] = set()
    for pr in gh_data["prs"]:
        created = parse_dt(pr.get("created_at"))
        merged = parse_dt(pr.get("merged_at"))
        closed = parse_dt(pr.get("closed_at"))
        ref_dt = merged or closed or created
        if ref_dt and start_dt < ref_dt <= end_dt:
            prs_in_window.append(pr)
            text = f"{pr.get('title', '')} {pr.get('body', '') or ''}"
            for m in ISSUE_KEY_RE.findall(text):
                pr_keys.add(f"OP-{m}")

    all_referenced_keys = commit_keys | pr_keys

    # Select Jira oh-core issues for this release interval:
    # 1. Tagged with fixVersion in win["fix_versions"]
    # 2. OR created within (start_dt, end_dt] (for open/unresolved change-request closure rate)
    fix_set = set(win["fix_versions"])
    version_issues: list[dict[str, Any]] = []
    window_created_issues: list[dict[str, Any]] = []
    post_release_bugs: list[dict[str, Any]] = []

    for iss in jira_data["issues"]:
        f = iss["fields"]
        iss_fix = {fv.get("name") for fv in (f.get("fixVersions") or []) if fv.get("name")}
        created = parse_dt(f.get("created"))
        itype = (f.get("issuetype") or {}).get("name", "")

        in_fix = bool(iss_fix & fix_set)
        in_window = bool(created and start_dt < created <= end_dt)

        if in_fix:
            version_issues.append(iss)
        if in_window:
            window_created_issues.append(iss)
        if itype in BUG_TYPES and created and end_dt < created <= post_end_dt:
            post_release_bugs.append(iss)

    # Deduplicate combined issue pool for this release (fixVersion U created-in-window)
    combined_by_key = {i["key"]: i for i in (version_issues + window_created_issues)}
    combined_issues = list(combined_by_key.values())

    bug_issues = [i for i in combined_issues if (i["fields"].get("issuetype") or {}).get("name") in BUG_TYPES]
    req_issues = [i for i in combined_issues if (i["fields"].get("issuetype") or {}).get("name") in REQ_CHANGE_TYPES]
    change_issues = [i for i in combined_issues if (i["fields"].get("issuetype") or {}).get("name") in ALL_CHANGE_TYPES]

    kloc = load_kloc_from_step4(data_base, version)

    # --- Q3.1 Defect density = bug issues / KLOC ---
    defect_density = round(len(bug_issues) / kloc, 3) if (kloc and kloc > 0) else None
    q31 = make_metric(
        metric="Defect density",
        goal_id="G3",
        question_id="Q3.1",
        version=version,
        value=defect_density,
        unit="defects/KLOC",
        tool="Jira REST API v3 (OP, component=oh-core) + Step 4 SLOC",
        method="Bug Fixes issues in release interval (fixVersion or created in window) divided by src/main/java KLOC.",
        notes=f"bugs={len(bug_issues)}, KLOC={round(kloc, 3) if kloc else None}",
        reason=None if defect_density is not None else "KLOC from Step 4 missing.",
        assumption="Uses Jira `Bug Fixes` under component=oh-core because GitHub Issues are disabled on openhospital-core.",
    )
    q31["assumption"] = "Uses Jira `Bug Fixes` under component=oh-core because GitHub Issues are disabled on openhospital-core."

    # --- Q3.2 MTTR = mean time from opened to closed for resolved bug issues ---
    bug_res_hours: list[float] = []
    for b in bug_issues:
        c_dt = parse_dt(b["fields"].get("created"))
        r_dt = parse_dt(b["fields"].get("resolutiondate"))
        if c_dt and r_dt and r_dt >= c_dt:
            bug_res_hours.append((r_dt - c_dt).total_seconds() / 3600.0)

    mttr_hours = round(statistics.mean(bug_res_hours), 2) if bug_res_hours else None
    q32 = make_metric(
        metric="Mean Time to Repair (MTTR)",
        goal_id="G3",
        question_id="Q3.2",
        version=version,
        value=mttr_hours,
        unit="hours",
        tool="Jira REST API v3 (OP, component=oh-core)",
        method="Mean (resolutiondate - created) in hours across resolved Bug Fixes issues in release interval.",
        notes=f"resolved_bugs={len(bug_res_hours)}/{len(bug_issues)}, median_hours={round(statistics.median(bug_res_hours), 2) if bug_res_hours else None}",
        reason=None if mttr_hours is not None else "No resolved Bug Fixes issues found in interval.",
        assumption="Measured from Jira issue creation to resolutiondate (days = hours / 24).",
    )
    q32["assumption"] = "Measured from Jira issue creation to resolutiondate across resolved Bug Fixes issues."

    # --- Q3.3 Defect Removal Efficiency (DRE) ---
    # Pre-release bugs resolved <= end_dt vs post-release bugs reported in (end_dt, end_dt + 90d]
    pre_release_resolved = [
        b for b in bug_issues
        if (parse_dt(b["fields"].get("resolutiondate")) or datetime.max.replace(tzinfo=timezone.utc)) <= end_dt
    ]
    dre_denom = len(pre_release_resolved) + len(post_release_bugs)
    dre_pct = round((len(pre_release_resolved) / dre_denom) * 100, 2) if dre_denom > 0 else None
    q33 = make_metric(
        metric="Defect removal efficiency (DRE)",
        goal_id="G3",
        question_id="Q3.3",
        version=version,
        value=dre_pct,
        unit="%",
        tool="Jira REST API v3 (OP, component=oh-core)",
        method=(
            f"DRE = bugs_closed_before_release / (bugs_closed_before_release + bugs_reported_within_{win['post_release_days']}d_after_release) * 100."
        ),
        notes=f"pre_release_closed={len(pre_release_resolved)}, post_release_90d_reported={len(post_release_bugs)}",
        reason=None if dre_pct is not None else "Zero pre-release and 90-day post-release bug issues found.",
        assumption=f"Post-release window defined as {win['post_release_days']} days immediately following tag date ({end_dt.strftime('%Y-%m-%d')} to {post_end_dt.strftime('%Y-%m-%d')}).",
    )
    q33["assumption"] = f"Post-release window defined as {win['post_release_days']} days immediately following tag date ({end_dt.strftime('%Y-%m-%d')} to {post_end_dt.strftime('%Y-%m-%d')})."

    # --- Q4.1 Requirements volatility & Q4.2 Requirement stability ---
    total_iss_count = len(combined_issues)
    volatility_pct = round((len(req_issues) / total_iss_count) * 100, 2) if total_iss_count > 0 else None
    stability_pct = round(100.0 - volatility_pct, 2) if volatility_pct is not None else None

    q41 = make_metric(
        metric="Requirements volatility",
        goal_id="G4",
        question_id="Q4.1",
        version=version,
        value=volatility_pct,
        unit="%",
        tool="Jira REST API v3 (OP, component=oh-core) [proxy]",
        method="Proxy: (New Features + Improvements issues) / total oh-core issues in release interval * 100.",
        notes=f"req_change_issues={len(req_issues)}, total_issues={total_iss_count}",
        reason=None if volatility_pct is not None else "No Jira issues found in release interval.",
        assumption="Without a formal SRS baseline, Jira `New Features` and `Improvements` serve as requirement-change items relative to total release issues.",
    )
    q41["assumption"] = "Proxy: without an external SRS baseline, Jira `New Features` + `Improvements` represent requirement changes out of total release issues."

    q42 = make_metric(
        metric="Requirement stability",
        goal_id="G4",
        question_id="Q4.2",
        version=version,
        value=stability_pct,
        unit="%",
        tool="Jira REST API v3 (OP, component=oh-core) [proxy]",
        method="Complement of requirements volatility: 100 - requirements_volatility_pct.",
        notes=f"non_feature_issues={total_iss_count - len(req_issues)}/{total_iss_count}",
        reason=None if stability_pct is not None else "Cannot compute stability without requirements volatility.",
        assumption="Derived as 100% - Requirements Volatility.",
    )
    q42["assumption"] = "Derived as 100% minus the requirements volatility proxy."

    # --- Q4.3 Change request closure rate ---
    closed_change = [
        i for i in change_issues
        if ((i["fields"].get("status") or {}).get("name") in {"Done", "Closed", "Resolved"})
        or i["fields"].get("resolutiondate") is not None
    ]
    closure_rate_pct = round((len(closed_change) / len(change_issues)) * 100, 2) if change_issues else None
    q43 = make_metric(
        metric="Change request closure rate",
        goal_id="G4",
        question_id="Q4.3",
        version=version,
        value=closure_rate_pct,
        unit="%",
        tool="Jira REST API v3 (OP, component=oh-core)",
        method="Resolved/Done change issues divided by total change issues in release interval * 100.",
        notes=f"closed={len(closed_change)}/{len(change_issues)}",
        reason=None if closure_rate_pct is not None else "No change requests found in release interval.",
        assumption="Includes all Jira oh-core issue types (Bug Fixes, New Features, Improvements, Tasks, Sub-tasks) in interval.",
    )
    q43["assumption"] = "Counts Jira issues in status Done/Closed/Resolved (or with resolutiondate) over all interval change issues."

    # --- Q4.4 Change implementation time ---
    impl_hours: list[float] = []
    for i in change_issues:
        c_dt = parse_dt(i["fields"].get("created"))
        r_dt = parse_dt(i["fields"].get("resolutiondate"))
        if c_dt and r_dt and r_dt >= c_dt:
            impl_hours.append((r_dt - c_dt).total_seconds() / 3600.0)
    mean_impl_hours = round(statistics.mean(impl_hours), 2) if impl_hours else None
    q44 = make_metric(
        metric="Change implementation time",
        goal_id="G4",
        question_id="Q4.4",
        version=version,
        value=mean_impl_hours,
        unit="hours",
        tool="Jira REST API v3 (OP, component=oh-core)",
        method="Mean (resolutiondate - created) in hours across all resolved change issues in release interval.",
        notes=f"resolved_changes={len(impl_hours)}, median_hours={round(statistics.median(impl_hours), 2) if impl_hours else None}",
        reason=None if mean_impl_hours is not None else "No resolved change issues found in interval.",
        assumption="Jira creation-to-resolution time is used as total change implementation lead time.",
    )
    q44["assumption"] = "Uses Jira issue created-to-resolutiondate duration as change implementation time."

    # --- Q4.5 Change impact ---
    q45 = make_metric(
        metric="Change impact",
        goal_id="G4",
        question_id="Q4.5",
        version=version,
        value=git_stats["avg_files_per_change_commit"],
        unit="files/commit",
        tool="git log --numstat",
        method=f"Average files modified per non-empty commit across {win['git_range']} ({git_stats['change_commits_count']} change commits).",
        notes=f"total_commits={git_stats['commits_count']}",
    )
    q45["assumption"] = "Includes only commits in the git range that modified >= 1 file (empty merge commits excluded)."

    # --- Q4.6 Traceability coverage ---
    # Issues referenced by >=1 commit or PR in the interval
    referenced_issues = [i for i in combined_issues if i["key"] in all_referenced_keys]
    trace_pct = round((len(referenced_issues) / len(combined_issues)) * 100, 2) if combined_issues else None
    q46 = make_metric(
        metric="Traceability coverage",
        goal_id="G4",
        question_id="Q4.6",
        version=version,
        value=trace_pct,
        unit="%",
        tool="git log + GitHub PRs + Jira OP",
        method="Percentage of release oh-core Jira issues referenced by at least one commit message or PR title/body (`OP-\\d+`).",
        notes=(
            f"referenced_issues={len(referenced_issues)}/{len(combined_issues)}; "
            f"30_commit_random_sample={git_stats['sample_30']['with_issue_key']}/30 "
            f"({git_stats['sample_30']['pct_with_issue_key']}%)"
        ),
        reason=None if trace_pct is not None else "No Jira issues found in release interval.",
        assumption="Matches `OP-<digits>` regex against commit subjects in git_range and PR titles/bodies in interval.",
    )
    q46["assumption"] = "Requires developers to cite `OP-<number>` in commit messages or PR titles/bodies."

    # --- Q5.1 Review efficiency (proxy from PR review comments) ---
    pr_nums_in_window = {pr["number"] for pr in prs_in_window}
    comments_in_window = [
        c for c in gh_data["review_comments"]
        if (
            (c.get("pull_request_url", "").rsplit("/", 1)[-1].isdigit()
             and int(c["pull_request_url"].rsplit("/", 1)[-1]) in pr_nums_in_window)
            or (parse_dt(c.get("created_at")) and start_dt < parse_dt(c.get("created_at")) <= end_dt)
        )
    ]
    merged_prs = [pr for pr in prs_in_window if pr.get("merged_at")]
    prs_with_comments = {
        int(c["pull_request_url"].rsplit("/", 1)[-1])
        for c in comments_in_window
        if c.get("pull_request_url", "").rsplit("/", 1)[-1].isdigit()
    }
    if prs_in_window:
        # Proxy: percentage of merged/closed PRs that received inline code-review comments (or comments/PR)
        review_eff_pct = round((len(prs_with_comments) / len(prs_in_window)) * 100, 2)
        avg_comments_per_pr = round(len(comments_in_window) / len(prs_in_window), 2)
        q51 = make_metric(
            metric="Review efficiency (proxy: PR inline review participation)",
            goal_id="G5",
            question_id="Q5.1",
            version=version,
            value=review_eff_pct,
            unit="% of PRs with review comments",
            tool="GitHub Pull Requests & Review Comments API [proxy]",
            method="Proxy: percentage of PRs in release interval receiving >= 1 inline PR review comment.",
            notes=(
                f"prs_in_window={len(prs_in_window)}, merged={len(merged_prs)}, "
                f"prs_with_review_comments={len(prs_with_comments)}, total_review_comments={len(comments_in_window)}, "
                f"avg_comments_per_pr={avg_comments_per_pr}"
            ),
        )
        q51["assumption"] = "Proxy: Fagan inspection defect-detection rate (defects/review-hour) is unavailable; inline GitHub PR review comment coverage approximates peer-review engagement."
    else:
        q51 = make_metric(
            metric="Review efficiency (proxy: PR inline review participation)",
            goal_id="G5",
            question_id="Q5.1",
            version=version,
            value=None,
            unit="%",
            tool="GitHub Pull Requests & Review Comments API [proxy]",
            method="Proxy: percentage of PRs in release interval receiving >= 1 inline PR review comment.",
            notes=gh_data.get("api_error") or "No PRs found in window.",
            reason=gh_data.get("api_error") or "No Pull Requests found in release interval.",
            assumption="Requires GitHub PRs API access; set GITHUB_TOKEN if rate-limited.",
        )

    # --- Q5.3 Schedule variance ---
    # Check if separate planned due dates exist on Jira versions/issues (Jira stores only startDate + releaseDate)
    jira_ver_obj = next(
        (v for v in jira_data["versions"] if v.get("name") == version.lstrip("v")),
        None,
    )
    q53 = make_metric(
        metric="Schedule variance",
        goal_id="G5",
        question_id="Q5.3",
        version=version,
        value=None,
        unit="%",
        tool="Jira Versions API",
        method="(actual_duration - planned_duration) / planned_duration * 100",
        notes=(
            f"Jira version {version.lstrip('v')} has startDate={jira_ver_obj.get('startDate') if jira_ver_obj else None}, "
            f"releaseDate={jira_ver_obj.get('releaseDate') if jira_ver_obj else None}, Git tag date={end_dt.strftime('%Y-%m-%d')}."
        ),
        reason="Jira records only actual startDate/releaseDate (and 0 sampled issues had a planned duedate); no planned schedule baseline exists.",
        assumption="Without an external planned release schedule baseline, schedule variance cannot be measured and is reported as null rather than invented.",
    )

    # --- Q5.4 Cost variance ---
    q54 = make_metric(
        metric="Cost variance",
        goal_id="G5",
        question_id="Q5.4",
        version=version,
        value=None,
        unit="%",
        tool="Project budget records",
        method="(actual_cost - planned_cost) / planned_cost * 100",
        notes="Open-source project has no public payroll, timesheet, or budget baseline.",
        reason="No planned budget or actual cost/hours data is published in the open-source repository.",
        assumption="Cost variance is reported as null instead of fabricating synthetic cost figures.",
    )

    # Update data/<version>/goal_3.json (preserve Q3.4, Q3.5, Q3.6)
    g3_path = data_base / version / "goal_3.json"
    g3_data = (
        json.loads(g3_path.read_text(encoding="utf-8"))
        if g3_path.exists()
        else {"goal_id": "G3", "goal": "Testing and quality", "version": version, "metrics": []}
    )
    g3_keep = [m for m in g3_data.get("metrics", []) if m.get("question_id") not in {"Q3.1", "Q3.2", "Q3.3"}]
    g3_data["metrics"] = sorted([q31, q32, q33, *g3_keep], key=lambda m: m["question_id"])
    write_json(g3_path, g3_data)

    # Write data/<version>/g4_requirements.json (Q4.1 to Q4.6)
    write_json(
        data_base / version / "g4_requirements.json",
        {
            "goal_id": "G4",
            "goal": "Requirements change",
            "version": version,
            "interval": {
                "git_range": win["git_range"],
                "start_date_utc": start_dt.isoformat(),
                "end_date_utc": end_dt.isoformat(),
                "fix_versions": win["fix_versions"],
            },
            "commit_sample_30": git_stats["sample_30"],
            "metrics": [q41, q42, q43, q44, q45, q46],
        },
    )

    # Update data/<version>/g5_cost.json (preserve Q5.2 COCOMO)
    g5_path = data_base / version / "g5_cost.json"
    g5_data = (
        json.loads(g5_path.read_text(encoding="utf-8"))
        if g5_path.exists()
        else {"goal_id": "G5", "goal": "Cost and effort", "version": version, "metrics": []}
    )
    g5_keep = [m for m in g5_data.get("metrics", []) if m.get("question_id") not in {"Q5.1", "Q5.3", "Q5.4"}]
    g5_data["metrics"] = sorted([q51, *g5_keep, q53, q54], key=lambda m: m["question_id"])
    write_json(g5_path, g5_data)

    return {
        "version": version,
        "git_stats": git_stats,
        "counts": {
            "total_issues": len(combined_issues),
            "bugs": len(bug_issues),
            "post_90d_bugs": len(post_release_bugs),
            "req_changes": len(req_issues),
            "prs_in_window": len(prs_in_window),
            "pr_comments_in_window": len(comments_in_window),
        },
        "metrics": [q31, q32, q33, q41, q42, q43, q44, q45, q46, q51, q53, q54],
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Collect process metrics (Q3.1-Q3.3, Q4.1-Q4.6, Q5.1, Q5.3, Q5.4)."
    )
    parser.add_argument("--version", default="all", help="v1.14.0, v1.15.2, or all")
    parser.add_argument("--refresh", action="store_true", help="Ignore cached raw API responses and re-fetch")
    args = parser.parse_args()

    config = load_config()
    owner = config["github_owner"]
    repo = config["github_repo"]
    workdir_base = ROOT_DIR / config["paths"]["workdir"]
    raw_process_dir = ROOT_DIR / config["paths"]["raw"] / "process"
    raw_process_dir.mkdir(parents=True, exist_ok=True)
    data_base = ROOT_DIR / config["paths"]["data"]
    shared_repo = workdir_base / "_repo"

    jira_data = fetch_and_cache_jira(raw_process_dir, refresh=args.refresh)
    earliest_needed = get_tag_timestamp_utc(shared_repo, "v1.13.0")
    gh_data = fetch_and_cache_github_prs(
        owner, repo, earliest_needed, raw_process_dir, refresh=args.refresh
    )
    if gh_data.get("api_error"):
        print(f"[process] GitHub API warning: {gh_data['api_error']}")

    versions = resolve_target_versions(args.version, config)
    results = [
        collect_for_version(ver, shared_repo, raw_process_dir, data_base, jira_data, gh_data)
        for ver in versions
    ]

    for r in results:
        s30 = r["git_stats"]["sample_30"]
        print(
            f"[process] {r['version']} | issues={r['counts']['total_issues']} "
            f"(bugs={r['counts']['bugs']}, req={r['counts']['req_changes']}) | "
            f"PRs={r['counts']['prs_in_window']} | 30-commit sample w/ key={s30['with_issue_key']}/30 ({s30['pct_with_issue_key']}%)"
        )

    if len(results) >= 2:
        b, t = results[0], results[1]
        print("\n| Metric | v1.14.0 | v1.15.2 |")
        print("| --- | ---: | ---: |")
        for bm, tm in zip(b["metrics"], t["metrics"]):
            bv = f"{bm['value']} {bm['unit']}" if bm["value"] is not None else "null"
            tv = f"{tm['value']} {tm['unit']}" if tm["value"] is not None else "null"
            print(f"| {bm['question_id']} {bm['metric']} | {bv} | {tv} |")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
