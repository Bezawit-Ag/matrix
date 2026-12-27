"""
Step 4 collector script: LOC, Cyclomatic Complexity, and 100-token Duplication
(Q1.1, Q1.2, Q3.6) on main Java source code only (`src/main/java`).

Tools wrapped / used:
  - Python line classifier (cloc-equivalent for Java: total, code, comment, blank)
  - Lizard CLI (`python -m lizard`, already installed in backend/venv) for
    method count, average/max CCN, NLOC, and top 10 most complex methods
  - Pygments Java lexer + 100-token sliding window detector (PMD CPD-equivalent)
    for duplicated-lines percentage (minimum 100 tokens)

Excludes tests (`src/test`), generated code, `target/`, config/resources, and
third-party directories defined in `config.yaml`.

Usage:
  python scripts/collect_code_metrics.py --version all
  python scripts/collect_code_metrics.py --version v1.14.0
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import os
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from pygments.lexers import JavaLexer
from pygments.token import Token

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.common import (  # noqa: E402
    ROOT_DIR,
    get_configured_versions,
    load_config,
    make_metric,
    resolve_target_versions,
    write_json,
)

# Matches Java class / interface / enum / record declarations after stripping comments
JAVA_TYPE_RE = re.compile(r"\b(?:class|interface|enum|record)\s+[A-Za-z_]\w*")
LINE_COMMENT_RE = re.compile(r"//[^\n]*")
BLOCK_COMMENT_RE = re.compile(r"/\*.*?\*/", re.DOTALL)

MIN_CPD_TOKENS = 100


def discover_main_java_files(worktree_dir: Path, config: dict[str, Any]) -> list[Path]:
    """
    Collect `.java` files strictly under `src/main/java`, respecting directory
    and extension exclusions from `config.yaml`.
    """
    main_java_root = worktree_dir / "src" / "main" / "java"
    if not main_java_root.exists():
        raise RuntimeError(f"Expected main Java source folder not found: {main_java_root}")

    excluded_dirs = set(config.get("exclusions", {}).get("directories", []))
    excluded_exts = set(config.get("exclusions", {}).get("extensions", []))

    java_files: list[Path] = []
    for root, dirs, files in os.walk(main_java_root, topdown=True):
        # Prune any excluded directory names
        dirs[:] = sorted(d for d in dirs if d not in excluded_dirs)
        root_path = Path(root)
        for fname in sorted(files):
            fpath = root_path / fname
            if fpath.suffix.lower() != ".java" or fpath.suffix.lower() in excluded_exts:
                continue
            rel_posix = fpath.relative_to(worktree_dir).as_posix()
            # Ensure no excluded path prefix (like src/main/resources) matched
            if any(rel_posix.startswith(ex + "/") for ex in excluded_dirs if "/" in ex):
                continue
            java_files.append(fpath)

    return java_files


def classify_java_lines(content: str) -> dict[str, int]:
    """
    Classify lines in a Java file into total_loc, code_lines, comment_lines,
    and blank_lines (cloc-style rules for Java `//` and `/* ... */` comments).
    """
    total_loc = 0
    code_lines = 0
    comment_lines = 0
    blank_lines = 0
    in_block_comment = False

    for raw_line in content.splitlines():
        total_loc += 1
        stripped = raw_line.strip()
        if not stripped:
            blank_lines += 1
            continue

        if in_block_comment:
            comment_lines += 1
            if "*/" in stripped:
                # Handle rare case where code appears after `*/` on the same line
                after_end = stripped.split("*/", 1)[1].strip()
                in_block_comment = False
                if after_end and not after_end.startswith("//"):
                    # Reclassify line as code if executable tokens follow `*/`
                    comment_lines -= 1
                    code_lines += 1
            continue

        if stripped.startswith("//"):
            comment_lines += 1
            continue

        if stripped.startswith("/*"):
            after_start = stripped[2:]
            if "*/" in after_start:
                after_end = after_start.split("*/", 1)[1].strip()
                if after_end and not after_end.startswith("//"):
                    code_lines += 1
                else:
                    comment_lines += 1
            else:
                comment_lines += 1
                in_block_comment = True
            continue

        code_lines += 1

    return {
        "total_loc": total_loc,
        "code_lines": code_lines,
        "comment_lines": comment_lines,
        "blank_lines": blank_lines,
    }


def collect_loc_and_classes(
    worktree_dir: Path, java_files: list[Path], raw_dir: Path
) -> dict[str, Any]:
    """Compute per-file and aggregate LOC counts + Java class count, saving raw output."""
    total_loc = 0
    code_lines = 0
    comment_lines = 0
    blank_lines = 0
    class_count = 0

    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(["file_path", "total_loc", "code_lines", "comment_lines", "blank_lines", "classes"])

    for fpath in java_files:
        text = fpath.read_text(encoding="utf-8", errors="replace")
        counts = classify_java_lines(text)

        cleaned = BLOCK_COMMENT_RE.sub(" ", text)
        cleaned = LINE_COMMENT_RE.sub(" ", cleaned)
        file_classes = len(JAVA_TYPE_RE.findall(cleaned))

        total_loc += counts["total_loc"]
        code_lines += counts["code_lines"]
        comment_lines += counts["comment_lines"]
        blank_lines += counts["blank_lines"]
        class_count += file_classes

        rel = fpath.relative_to(worktree_dir).as_posix()
        writer.writerow(
            [
                rel,
                counts["total_loc"],
                counts["code_lines"],
                counts["comment_lines"],
                counts["blank_lines"],
                file_classes,
            ]
        )

    (raw_dir / "loc_files.csv").write_text(csv_buf.getvalue(), encoding="utf-8")

    summary = {
        "file_count": len(java_files),
        "class_count": class_count,
        "total_loc": total_loc,
        "code_lines": code_lines,
        "comment_lines": comment_lines,
        "blank_lines": blank_lines,
    }
    summary_text = "\n".join(f"{k}: {v}" for k, v in summary.items()) + "\n"
    (raw_dir / "loc_summary.txt").write_text(summary_text, encoding="utf-8")
    return summary


def run_lizard_cli(worktree_dir: Path, raw_dir: Path) -> dict[str, Any]:
    """
    Invoke Lizard (`python -m lizard`) on `src/main/java` only, save raw tabular
    and CSV outputs in `raw/<version>/`, then parse method complexity stats.
    """
    target_dir = worktree_dir / "src" / "main" / "java"

    # 1. Save untouched human-readable Lizard output
    txt_proc = subprocess.run(
        [sys.executable, "-m", "lizard", "-l", "java", str(target_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if txt_proc.returncode not in (0, 1):
        # Note: lizard exits 0 normally; only treat >=2 or empty output as failure
        raise RuntimeError(f"Lizard CLI failed ({txt_proc.returncode}): {txt_proc.stderr}")
    (raw_dir / "lizard.txt").write_text(txt_proc.stdout, encoding="utf-8")

    # 2. Save untouched Lizard CSV output (`--csv` has no header row in lizard 1.26)
    csv_proc = subprocess.run(
        [sys.executable, "-m", "lizard", "-l", "java", "--csv", str(target_dir)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if csv_proc.returncode not in (0, 1):
        raise RuntimeError(f"Lizard CSV failed ({csv_proc.returncode}): {csv_proc.stderr}")
    (raw_dir / "lizard.csv").write_text(csv_proc.stdout, encoding="utf-8")

    # Parse Lizard CSV:
    # Columns: NLOC, CCN, token, PARAM, length, location, file, function, long_name, start_line, end_line
    methods: list[dict[str, Any]] = []
    reader = csv.reader(io.StringIO(csv_proc.stdout))
    for row in reader:
        if len(row) < 11:
            continue
        # Skip header row if present
        if row[0].strip().upper() == "NLOC":
            continue
        try:
            nloc = int(row[0])
            ccn = int(row[1])
            start_line = int(row[9])
        except ValueError:
            continue

        file_abs = Path(row[6])
        try:
            rel_file = file_abs.relative_to(worktree_dir).as_posix()
        except ValueError:
            rel_file = row[6].replace("\\", "/")

        methods.append(
            {
                "name": row[7],
                "file": rel_file,
                "start_line": start_line,
                "nloc": nloc,
                "ccn": ccn,
            }
        )

    method_count = len(methods)
    avg_ccn = round(sum(m["ccn"] for m in methods) / method_count, 2) if method_count else 0.0
    max_ccn = max((m["ccn"] for m in methods), default=0)
    top_10 = sorted(methods, key=lambda m: (m["ccn"], m["nloc"]), reverse=True)[:10]

    return {
        "method_count": method_count,
        "average_ccn": avg_ccn,
        "max_ccn": max_ccn,
        "top_10_complex_methods": [
            {"name": m["name"], "file": m["file"], "ccn": m["ccn"], "line": m["start_line"]}
            for m in top_10
        ],
    }


def collect_cpd_100_tokens(
    worktree_dir: Path,
    java_files: list[Path],
    total_code_lines: int,
    raw_dir: Path,
    min_tokens: int = MIN_CPD_TOKENS,
) -> dict[str, Any]:
    """
    PMD CPD-equivalent clone detector over Java tokens (minimum 100 tokens).

    Uses Pygments JavaLexer to tokenize code while skipping comments and
    whitespace, slides a 100-token window to find matching token sequences,
    merges overlapping windows into maximal clone blocks, and computes the
    exact percentage of code lines involved in duplicated blocks.
    """
    lexer = JavaLexer()
    # Map token_hash -> list of (file_idx, start_tok_idx)
    window_index: dict[str, list[tuple[int, int]]] = defaultdict(list)
    file_tokens: list[list[tuple[str, int]]] = []
    file_rel_paths: list[str] = []

    for f_idx, fpath in enumerate(java_files):
        text = fpath.read_text(encoding="utf-8", errors="replace")
        rel = fpath.relative_to(worktree_dir).as_posix()
        file_rel_paths.append(rel)

        tokens: list[tuple[str, int]] = []
        line_num = 1
        for tok_type, val in lexer.get_tokens(text):
            newlines = val.count("\n")
            if tok_type not in Token.Comment and tok_type not in Token.Text.Whitespace:
                stripped = val.strip()
                if stripped:
                    tokens.append((stripped, line_num))
            line_num += newlines

        file_tokens.append(tokens)
        if len(tokens) < min_tokens:
            continue

        # Slide window of `min_tokens` tokens
        for start in range(len(tokens) - min_tokens + 1):
            seq = "\x1f".join(t[0] for t in tokens[start : start + min_tokens])
            digest = hashlib.sha1(seq.encode("utf-8")).hexdigest()
            window_index[digest].append((f_idx, start))

    # Collect per-file duplicated token indices from every window occurring >= 2 times
    dup_token_flags: list[set[int]] = [set() for _ in range(len(java_files))]
    duplicate_windows = 0

    for occurrences in window_index.values():
        # Filter out self-overlaps in the same file unless far apart
        if len(occurrences) < 2:
            continue
        # Ensure at least two distinct locations
        distinct_locs = set(occurrences)
        if len(distinct_locs) < 2:
            continue
        duplicate_windows += 1
        for f_idx, start in distinct_locs:
            for offset in range(min_tokens):
                dup_token_flags[f_idx].add(start + offset)

    # Convert duplicated token indices into unique duplicated line numbers per file
    duplicated_line_set: set[tuple[int, int]] = set()
    clone_regions: list[dict[str, Any]] = []

    for f_idx, idx_set in enumerate(dup_token_flags):
        if not idx_set:
            continue
        sorted_idx = sorted(idx_set)
        tokens = file_tokens[f_idx]
        for ti in sorted_idx:
            duplicated_line_set.add((f_idx, tokens[ti][1]))

        # Group contiguous duplicated token indices into readable regions for raw report
        reg_start = sorted_idx[0]
        reg_prev = sorted_idx[0]
        for ti in sorted_idx[1:]:
            if ti == reg_prev + 1:
                reg_prev = ti
            else:
                clone_regions.append(
                    {
                        "file": file_rel_paths[f_idx],
                        "start_line": tokens[reg_start][1],
                        "end_line": tokens[reg_prev][1],
                        "tokens": reg_prev - reg_start + 1,
                    }
                )
                reg_start = ti
                reg_prev = ti
        clone_regions.append(
            {
                "file": file_rel_paths[f_idx],
                "start_line": tokens[reg_start][1],
                "end_line": tokens[reg_prev][1],
                "tokens": reg_prev - reg_start + 1,
            }
        )

    duplicated_lines = len(duplicated_line_set)
    dup_pct = (
        round((duplicated_lines / total_code_lines) * 100, 2)
        if total_code_lines > 0
        else 0.0
    )

    clone_regions.sort(key=lambda r: r["tokens"], reverse=True)

    raw_txt_lines = [
        f"PMD-CPD Equivalent Java Token Clone Report (min_tokens={min_tokens})",
        f"files_scanned: {len(java_files)}",
        f"total_code_lines: {total_code_lines}",
        f"duplicated_lines: {duplicated_lines}",
        f"duplication_percentage: {dup_pct}%",
        f"matched_100token_windows: {duplicate_windows}",
        f"clone_regions_count: {len(clone_regions)}",
        "",
        "Top 25 duplicated token regions:",
    ]
    for reg in clone_regions[:25]:
        raw_txt_lines.append(
            f"  {reg['tokens']} tokens | lines {reg['start_line']}-{reg['end_line']} | {reg['file']}"
        )

    (raw_dir / "cpd_100tokens.txt").write_text("\n".join(raw_txt_lines) + "\n", encoding="utf-8")
    write_json(
        raw_dir / "cpd_100tokens.json",
        {
            "min_tokens": min_tokens,
            "files_scanned": len(java_files),
            "total_code_lines": total_code_lines,
            "duplicated_lines": duplicated_lines,
            "duplication_percentage": dup_pct,
            "clone_regions": clone_regions,
        },
    )

    return {
        "min_tokens": min_tokens,
        "duplicated_lines": duplicated_lines,
        "total_code_lines": total_code_lines,
        "duplication_percentage": dup_pct,
        "clone_regions_count": len(clone_regions),
    }


def collect_for_version(
    version: str, config: dict[str, Any], workdir_base: Path, raw_base: Path, data_base: Path
) -> dict[str, Any]:
    worktree_dir = workdir_base / version
    raw_dir = raw_base / version
    raw_dir.mkdir(parents=True, exist_ok=True)

    java_files = discover_main_java_files(worktree_dir, config)
    loc_stats = collect_loc_and_classes(worktree_dir, java_files, raw_dir)
    lizard_stats = run_lizard_cli(worktree_dir, raw_dir)
    cpd_stats = collect_cpd_100_tokens(
        worktree_dir=worktree_dir,
        java_files=java_files,
        total_code_lines=loc_stats["code_lines"],
        raw_dir=raw_dir,
        min_tokens=MIN_CPD_TOKENS,
    )

    g1_metrics = [
        make_metric(
            metric="Lines of code (SLOC)",
            goal_id="G1",
            question_id="Q1.1",
            version=version,
            value=loc_stats["code_lines"],
            unit="lines",
            tool="Python Java LOC classifier (cloc equivalent)",
            method="Counts physical, code (SLOC), comment, and blank lines in src/main/java only (excludes tests, config, generated, target/).",
            notes=(
                f"total_loc={loc_stats['total_loc']}, comment_lines={loc_stats['comment_lines']}, "
                f"blank_lines={loc_stats['blank_lines']}, files={loc_stats['file_count']}, classes={loc_stats['class_count']}"
            ),
        ),
        make_metric(
            metric="Cyclomatic complexity",
            goal_id="G1",
            question_id="Q1.2",
            version=version,
            value=lizard_stats["average_ccn"],
            unit="avg CCN/method",
            tool="Lizard 1.26.1 (python -m lizard -l java --csv)",
            method="McCabe cyclomatic complexity averaged across all Java methods in src/main/java.",
            notes=(
                f"method_count={lizard_stats['method_count']}, "
                f"max_ccn={lizard_stats['max_ccn']}"
            ),
        ),
    ]

    g1_payload = {
        "goal_id": "G1",
        "goal": "Size and complexity",
        "version": version,
        "scope": "src/main/java only (tests, generated code, target/, resources, and third-party dirs excluded)",
        "summary": {
            "total_loc": loc_stats["total_loc"],
            "code_lines": loc_stats["code_lines"],
            "comment_lines": loc_stats["comment_lines"],
            "blank_lines": loc_stats["blank_lines"],
            "file_count": loc_stats["file_count"],
            "class_count": loc_stats["class_count"],
            "method_count": lizard_stats["method_count"],
            "average_cyclomatic_complexity": lizard_stats["average_ccn"],
            "max_cyclomatic_complexity": lizard_stats["max_ccn"],
            "top_10_most_complex_methods": lizard_stats["top_10_complex_methods"],
        },
        "metrics": g1_metrics,
    }
    write_json(data_base / version / "g1_size.json", g1_payload)

    # Also store Q3.6 (Code duplication) into data/<version>/goal_3.json preserving Q3.4/Q3.5
    goal3_path = data_base / version / "goal_3.json"
    existing_goal3 = (
        json.loads(goal3_path.read_text(encoding="utf-8"))
        if goal3_path.exists()
        else {"goal_id": "G3", "goal": "Testing and quality", "version": version, "metrics": []}
    )
    other_g3_metrics = [
        m for m in existing_goal3.get("metrics", []) if m.get("question_id") != "Q3.6"
    ]
    q36_metric = make_metric(
        metric="Code duplication",
        goal_id="G3",
        question_id="Q3.6",
        version=version,
        value=cpd_stats["duplication_percentage"],
        unit="%",
        tool="Pygments JavaLexer 100-token clone detector (PMD CPD equivalent)",
        method=f"Minimum {MIN_CPD_TOKENS} normalized Java tokens (excluding whitespace & comments); duplicated_lines / code_lines * 100.",
        notes=(
            f"duplicated_lines={cpd_stats['duplicated_lines']} of {cpd_stats['total_code_lines']} code lines "
            f"across {cpd_stats['clone_regions_count']} clone regions."
        ),
    )
    existing_goal3["metrics"] = [*other_g3_metrics, q36_metric]
    existing_goal3["duplication_summary"] = cpd_stats
    write_json(goal3_path, existing_goal3)

    return {
        "version": version,
        "summary": g1_payload["summary"],
        "duplication": cpd_stats,
    }


def print_comparison_table(results: list[dict[str, Any]]) -> None:
    """Print v1.14.0 vs v1.15.2 comparison with absolute delta and percent change."""
    if len(results) < 2:
        for r in results:
            print(json.dumps(r, indent=2))
        return

    base, target = results[0], results[1]
    b_sum, t_sum = base["summary"], target["summary"]
    b_dup, t_dup = base["duplication"], target["duplication"]

    rows = [
        ("Q1.1 Total LOC", b_sum["total_loc"], t_sum["total_loc"]),
        ("Q1.1 Code lines (SLOC)", b_sum["code_lines"], t_sum["code_lines"]),
        ("Q1.1 Comment lines", b_sum["comment_lines"], t_sum["comment_lines"]),
        ("Q1.1 Blank lines", b_sum["blank_lines"], t_sum["blank_lines"]),
        ("Q1.1 File count", b_sum["file_count"], t_sum["file_count"]),
        ("Q1.1 Class count", b_sum["class_count"], t_sum["class_count"]),
        ("Q1.2 Method count", b_sum["method_count"], t_sum["method_count"]),
        ("Q1.2 Avg CCN", b_sum["average_cyclomatic_complexity"], t_sum["average_cyclomatic_complexity"]),
        ("Q1.2 Max CCN", b_sum["max_cyclomatic_complexity"], t_sum["max_cyclomatic_complexity"]),
        ("Q3.6 Duplicated lines", b_dup["duplicated_lines"], t_dup["duplicated_lines"]),
        ("Q3.6 Duplication (%)", b_dup["duplication_percentage"], t_dup["duplication_percentage"]),
    ]

    print(f"| Metric | {base['version']} | {target['version']} | Delta | % Change |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for label, b_val, t_val in rows:
        delta = round(t_val - b_val, 2) if isinstance(b_val, float) or isinstance(t_val, float) else (t_val - b_val)
        pct = f"{round((delta / b_val) * 100, 2):+.2f}%" if b_val else "N/A"
        d_str = f"{delta:+.2f}" if isinstance(delta, float) else f"{delta:+d}"
        print(f"| {label} | {b_val} | {t_val} | {d_str} | {pct} |")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Collect LOC, Lizard Cyclomatic Complexity, and 100-token duplication on src/main/java."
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

    versions = resolve_target_versions(args.version, config)
    results = [
        collect_for_version(ver, config, workdir_base, raw_base, data_base)
        for ver in versions
    ]

    print_comparison_table(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
