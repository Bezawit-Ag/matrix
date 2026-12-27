"""
Step 6 collector script: Halstead metrics (Q1.3), Maintainability Index (Q1.4),
and Basic Organic COCOMO Effort Estimate (Q5.2) on `src/main/java`.

- Parses Java 17 source code using `tree-sitter` + `tree-sitter-java` (real CST/AST).
- Reports any file with `root_node.has_error == True` explicitly instead of skipping silently.
- Reuses per-file LOC (`raw/<version>/loc_files.csv`) and method CC (`raw/<version>/lizard.csv`)
  from Step 4.
- Writes raw per-file details to `raw/<version>/halstead_mi_files.json`,
  `data/<version>/g1_halstead_mi.json` (Q1.3, Q1.4), and
  `data/<version>/g5_cost.json` (Q5.2).

Usage:
  python scripts/halstead_mi.py --version all
  python scripts/halstead_mi.py --version v1.14.0
"""

from __future__ import annotations

import argparse
import csv
import math
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

import tree_sitter_java
from tree_sitter import Language, Node, Parser

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.collect_code_metrics import discover_main_java_files  # noqa: E402
from scripts.common import (  # noqa: E402
    ROOT_DIR,
    load_config,
    make_metric,
    resolve_target_versions,
    write_json,
)

JAVA_LANGUAGE = Language(tree_sitter_java.language())

COMMENT_NODE_TYPES = {"line_comment", "block_comment"}
PAIRED_CLOSING_TOKENS = {")", "]", "}"}

# Leaf CST node types classified as Halstead operands
OPERAND_LEAF_TYPES = {
    "identifier",
    "type_identifier",
    "this",
    "super",
    "decimal_integer_literal",
    "hex_integer_literal",
    "octal_integer_literal",
    "binary_integer_literal",
    "decimal_floating_point_literal",
    "hex_floating_point_literal",
    "true",
    "false",
    "null_literal",
    "character_literal",
}

# Compound literal nodes counted as a single operand (not broken into quotes/fragments)
WHOLE_OPERAND_NODES = {"string_literal", "character_literal"}


def build_java_parser() -> Parser:
    """Create a tree-sitter Java 17 parser using the 0.27 API."""
    return Parser(JAVA_LANGUAGE)


def extract_halstead_tokens(source_bytes: bytes, parser: Parser | None = None) -> dict[str, Any]:
    """
    Walk the tree-sitter Java CST and collect operators and operands.
    Returns counts + lists of operator/operand tokens + parse error flag.
    """
    java_parser = parser or build_java_parser()
    tree = java_parser.parse(source_bytes)
    has_error = bool(tree.root_node.has_error)

    operators: list[str] = []
    operands: list[str] = []

    def visit(node: Node) -> None:
        ntype = node.type
        if ntype in COMMENT_NODE_TYPES:
            return

        if ntype in WHOLE_OPERAND_NODES:
            text = source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")
            operands.append(text)
            return

        if not node.children:
            text = source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace").strip()
            if not text:
                return
            if ntype in OPERAND_LEAF_TYPES:
                operands.append(text)
            elif text in PAIRED_CLOSING_TOKENS:
                # Count each pair (), [], {} once on the opening delimiter
                return
            else:
                operators.append(text)
            return

        for child in node.children:
            visit(child)

    visit(tree.root_node)

    metrics = compute_halstead_metrics(operators, operands)
    return {
        "has_syntax_error": has_error,
        "operators": operators,
        "operands": operands,
        **metrics,
    }


def compute_halstead_metrics(operators: list[str], operands: list[str]) -> dict[str, int | float]:
    """Compute n1, n2, N1, N2, vocabulary, length, volume, difficulty, effort, estimated_bugs."""
    n1 = len(set(operators))
    n2 = len(set(operands))
    N1 = len(operators)
    N2 = len(operands)
    vocabulary = n1 + n2
    length = N1 + N2

    if vocabulary <= 1 or length == 0:
        volume = 0.0
    else:
        volume = round(length * math.log2(vocabulary), 2)

    difficulty = round((n1 / 2.0) * (N2 / n2), 2) if n2 > 0 else 0.0
    effort = round(volume * difficulty, 2)
    estimated_bugs = round(volume / 3000.0, 4)

    return {
        "n1": n1,
        "n2": n2,
        "N1": N1,
        "N2": N2,
        "vocabulary": vocabulary,
        "length": length,
        "volume": volume,
        "difficulty": difficulty,
        "effort": effort,
        "estimated_bugs": estimated_bugs,
    }


def compute_maintainability_index(volume: float, cc: float, loc: int) -> dict[str, float]:
    """
    Compute both raw SEI Maintainability Index and normalized 0-100 Maintainability Index:
      MI_raw  = 171 - 5.2 * ln(V) - 0.23 * CC - 16.2 * ln(LOC)
      MI_norm = clamp(0, 100, MI_raw * 100 / 171)
    """
    v_safe = max(volume, 1.0)
    loc_safe = max(loc, 1)
    mi_raw = 171.0 - 5.2 * math.log(v_safe) - 0.23 * max(cc, 0.0) - 16.2 * math.log(loc_safe)
    mi_norm = max(0.0, min(100.0, (mi_raw * 100.0) / 171.0))
    return {
        "mi_raw": round(mi_raw, 2),
        "mi_normalized": round(mi_norm, 2),
    }


def compute_basic_cocomo_organic(code_lines: int) -> dict[str, float]:
    """
    Basic COCOMO (Organic mode):
      Effort (PM)   = 2.4 * (KLOC ** 1.05)
      Schedule (mo) = 2.5 * (Effort ** 0.38)
      Team Size     = Effort / Schedule
    """
    kloc = code_lines / 1000.0
    a, b = 2.4, 1.05
    c, d = 2.5, 0.38
    effort_pm = round(a * (kloc**b), 2) if kloc > 0 else 0.0
    schedule_months = round(c * (effort_pm**d), 2) if effort_pm > 0 else 0.0
    avg_staff = round(effort_pm / schedule_months, 2) if schedule_months > 0 else 0.0
    return {
        "kloc": round(kloc, 3),
        "a": a,
        "b": b,
        "c": c,
        "d": d,
        "effort_person_months": effort_pm,
        "effort_hours_at_152_per_pm": round(effort_pm * 152.0, 2),
        "schedule_months": schedule_months,
        "average_staff": avg_staff,
    }


def load_step4_loc_and_cc(worktree_dir: Path, raw_dir: Path) -> tuple[dict[str, int], dict[str, float]]:
    """Read Step 4 per-file SLOC (`loc_files.csv`) and per-file avg CCN (`lizard.csv`)."""
    loc_csv = raw_dir / "loc_files.csv"
    lizard_csv = raw_dir / "lizard.csv"
    if not loc_csv.exists() or not lizard_csv.exists():
        raise RuntimeError(
            f"Missing Step 4 outputs in {raw_dir}. Run `python scripts/collect_code_metrics.py` first."
        )

    loc_by_file: dict[str, int] = {}
    with loc_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            loc_by_file[row["file_path"]] = int(row["code_lines"])

    ccns_by_file: dict[str, list[int]] = defaultdict(list)
    with lizard_csv.open("r", encoding="utf-8", newline="") as fh:
        for row in csv.reader(fh):
            if len(row) < 11 or row[0].strip().upper() == "NLOC":
                continue
            try:
                ccn = int(row[1])
            except ValueError:
                continue
            fpath = Path(row[6])
            try:
                rel = fpath.relative_to(worktree_dir).as_posix()
            except ValueError:
                rel = row[6].replace("\\", "/")
            ccns_by_file[rel].append(ccn)

    avg_cc_by_file = {
        rel: round(sum(vals) / len(vals), 2)
        for rel, vals in ccns_by_file.items()
        if vals
    }
    return loc_by_file, avg_cc_by_file


def collect_for_version(
    version: str, config: dict[str, Any], workdir_base: Path, raw_base: Path, data_base: Path
) -> dict[str, Any]:
    worktree_dir = workdir_base / version
    raw_dir = raw_base / version
    raw_dir.mkdir(parents=True, exist_ok=True)

    loc_by_file, avg_cc_by_file = load_step4_loc_and_cc(worktree_dir, raw_dir)
    java_files = discover_main_java_files(worktree_dir, config)
    parser = build_java_parser()

    per_file_records: list[dict[str, Any]] = []
    syntax_error_files: list[str] = []
    all_operator_set: set[str] = set()
    all_operand_set: set[str] = set()
    total_N1 = 0
    total_N2 = 0

    for fpath in java_files:
        rel = fpath.relative_to(worktree_dir).as_posix()
        parsed = extract_halstead_tokens(fpath.read_bytes(), parser=parser)
        if parsed["has_syntax_error"]:
            syntax_error_files.append(rel)

        all_operator_set.update(parsed["operators"])
        all_operand_set.update(parsed["operands"])
        total_N1 += parsed["N1"]
        total_N2 += parsed["N2"]

        file_loc = loc_by_file.get(rel, 1)
        file_cc = avg_cc_by_file.get(rel, 1.0)
        mi = compute_maintainability_index(parsed["volume"], file_cc, file_loc)

        per_file_records.append(
            {
                "file": rel,
                "has_syntax_error": parsed["has_syntax_error"],
                "loc": file_loc,
                "avg_cc": file_cc,
                "n1": parsed["n1"],
                "n2": parsed["n2"],
                "N1": parsed["N1"],
                "N2": parsed["N2"],
                "vocabulary": parsed["vocabulary"],
                "length": parsed["length"],
                "volume": parsed["volume"],
                "difficulty": parsed["difficulty"],
                "effort": parsed["effort"],
                "estimated_bugs": parsed["estimated_bugs"],
                "mi_raw": mi["mi_raw"],
                "mi_normalized": mi["mi_normalized"],
            }
        )

    parsed_clean_count = len(java_files) - len(syntax_error_files)

    # Project-level Halstead computed from combined distinct operator/operand vocabularies and totals
    proj_n1 = len(all_operator_set)
    proj_n2 = len(all_operand_set)
    proj_vocab = proj_n1 + proj_n2
    proj_len = total_N1 + total_N2
    proj_volume = round(proj_len * math.log2(proj_vocab), 2) if proj_vocab > 1 and proj_len > 0 else 0.0
    proj_difficulty = round((proj_n1 / 2.0) * (total_N2 / proj_n2), 2) if proj_n2 > 0 else 0.0
    proj_effort = round(proj_volume * proj_difficulty, 2)
    proj_bugs = round(proj_volume / 3000.0, 4)

    project_halstead = {
        "n1": proj_n1,
        "n2": proj_n2,
        "N1": total_N1,
        "N2": total_N2,
        "vocabulary": proj_vocab,
        "length": proj_len,
        "volume": proj_volume,
        "difficulty": proj_difficulty,
        "effort": proj_effort,
        "estimated_bugs": proj_bugs,
        "sum_of_file_volumes": round(sum(r["volume"] for r in per_file_records), 2),
        "sum_of_file_estimated_bugs": round(sum(r["estimated_bugs"] for r in per_file_records), 2),
    }

    mean_mi_raw = round(statistics.mean(r["mi_raw"] for r in per_file_records), 2)
    mean_mi_norm = round(statistics.mean(r["mi_normalized"] for r in per_file_records), 2)
    lowest_10_mi = sorted(per_file_records, key=lambda r: r["mi_normalized"])[:10]

    total_code_lines = sum(loc_by_file.values())
    cocomo = compute_basic_cocomo_organic(total_code_lines)

    # Save untouched/detailed per-file measurements to raw/<version>/halstead_mi_files.json
    write_json(
        raw_dir / "halstead_mi_files.json",
        {
            "version": version,
            "parser": "tree-sitter==0.27.0 / tree-sitter-java==0.23.5",
            "total_files": len(java_files),
            "parsed_clean_files": parsed_clean_count,
            "syntax_error_files": syntax_error_files,
            "project_halstead": project_halstead,
            "mean_mi_raw": mean_mi_raw,
            "mean_mi_normalized": mean_mi_norm,
            "cocomo_organic": cocomo,
            "files": per_file_records,
        },
    )

    g1_metrics = [
        make_metric(
            metric="Halstead volume (project)",
            goal_id="G1",
            question_id="Q1.3",
            version=version,
            value=project_halstead["volume"],
            unit="bits",
            tool="tree-sitter-java 0.23.5 CST parser",
            method="Project-wide Halstead V = (N1+N2)*log2(n1+n2) over all Java tokens in src/main/java (comments excluded).",
            notes=(
                f"n1={proj_n1}, n2={proj_n2}, N1={total_N1}, N2={total_N2}, "
                f"difficulty={proj_difficulty}, effort={proj_effort}, est_bugs={proj_bugs}; "
                f"parsed_clean={parsed_clean_count}/{len(java_files)}"
            ),
        ),
        make_metric(
            metric="Maintainability Index (normalized 0-100)",
            goal_id="G1",
            question_id="Q1.4",
            version=version,
            value=mean_mi_norm,
            unit="0-100 scale",
            tool="tree-sitter-java + Lizard CC + Step 4 SLOC",
            method="Mean per-file MI_norm = clamp(0, 100, (171 - 5.2*ln(V) - 0.23*CC_avg - 16.2*ln(LOC)) * 100 / 171).",
            notes=f"Reported normalized 0-100 MI={mean_mi_norm} (raw SEI mean MI={mean_mi_raw}).",
        ),
    ]

    write_json(
        data_base / version / "g1_halstead_mi.json",
        {
            "goal_id": "G1",
            "goal": "Size and complexity",
            "version": version,
            "parser_status": {
                "total_files": len(java_files),
                "parsed_successfully": parsed_clean_count,
                "syntax_error_files": syntax_error_files,
            },
            "project_halstead": project_halstead,
            "maintainability_index": {
                "reported_scale": "normalized_0_to_100",
                "mean_mi_normalized": mean_mi_norm,
                "mean_mi_raw": mean_mi_raw,
                "lowest_10_files": [
                    {
                        "file": r["file"],
                        "mi_normalized": r["mi_normalized"],
                        "mi_raw": r["mi_raw"],
                        "loc": r["loc"],
                        "avg_cc": r["avg_cc"],
                        "volume": r["volume"],
                    }
                    for r in lowest_10_mi
                ],
            },
            "metrics": g1_metrics,
        },
    )

    # Write Goal 5 (Q5.2 Effort estimate) to data/<version>/g5_cost.json
    g5_metric = make_metric(
        metric="Effort estimate (Basic COCOMO Organic)",
        goal_id="G5",
        question_id="Q5.2",
        version=version,
        value=cocomo["effort_person_months"],
        unit="person-months",
        tool="Basic COCOMO Organic formula",
        method="Effort = 2.4 * (KLOC ** 1.05), Schedule = 2.5 * (Effort ** 0.38) using src/main/java KLOC.",
        notes=(
            f"KLOC={cocomo['kloc']}, schedule_months={cocomo['schedule_months']}, "
            f"avg_staff={cocomo['average_staff']}, hours={cocomo['effort_hours_at_152_per_pm']}"
        ),
    )
    write_json(
        data_base / version / "g5_cost.json",
        {
            "goal_id": "G5",
            "goal": "Cost and effort",
            "version": version,
            "cocomo_organic": cocomo,
            "metrics": [g5_metric],
        },
    )

    return {
        "version": version,
        "parsed": f"{parsed_clean_count}/{len(java_files)}",
        "syntax_errors": syntax_error_files,
        "halstead": project_halstead,
        "mi_raw": mean_mi_raw,
        "mi_norm": mean_mi_norm,
        "cocomo": cocomo,
    }


def print_summary(results: list[dict[str, Any]]) -> None:
    for r in results:
        print(
            f"[halstead_mi] {r['version']} | parsed={r['parsed']} (errors={len(r['syntax_errors'])}) | "
            f"V={r['halstead']['volume']} | MI_norm={r['mi_norm']} (raw={r['mi_raw']}) | "
            f"COCOMO={r['cocomo']['effort_person_months']} PM"
        )
        if r["syntax_errors"]:
            print("  Syntax error files:", ", ".join(r["syntax_errors"]))

    if len(results) >= 2:
        b, t = results[0], results[1]
        print("\n| Metric | v1.14.0 | v1.15.2 | Delta | % Change |")
        print("| --- | ---: | ---: | ---: | ---: |")
        rows = [
            ("Q1.3 Distinct operators (n1)", b["halstead"]["n1"], t["halstead"]["n1"]),
            ("Q1.3 Distinct operands (n2)", b["halstead"]["n2"], t["halstead"]["n2"]),
            ("Q1.3 Total operators (N1)", b["halstead"]["N1"], t["halstead"]["N1"]),
            ("Q1.3 Total operands (N2)", b["halstead"]["N2"], t["halstead"]["N2"]),
            ("Q1.3 Halstead Volume (V)", b["halstead"]["volume"], t["halstead"]["volume"]),
            ("Q1.3 Halstead Difficulty (D)", b["halstead"]["difficulty"], t["halstead"]["difficulty"]),
            ("Q1.3 Halstead Effort (E)", b["halstead"]["effort"], t["halstead"]["effort"]),
            ("Q1.3 Estimated Bugs (V/3000)", b["halstead"]["estimated_bugs"], t["halstead"]["estimated_bugs"]),
            ("Q1.4 Mean MI (Raw SEI)", b["mi_raw"], t["mi_raw"]),
            ("Q1.4 Mean MI (0-100 Norm)", b["mi_norm"], t["mi_norm"]),
            ("Q5.2 COCOMO Effort (PM)", b["cocomo"]["effort_person_months"], t["cocomo"]["effort_person_months"]),
            ("Q5.2 COCOMO Schedule (mo)", b["cocomo"]["schedule_months"], t["cocomo"]["schedule_months"]),
        ]
        for label, bv, tv in rows:
            delta = round(tv - bv, 4) if isinstance(bv, float) or isinstance(tv, float) else (tv - bv)
            pct = f"{round((delta / bv) * 100, 2):+.2f}%" if bv else "N/A"
            print(f"| {label} | {bv} | {tv} | {delta:+} | {pct} |")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Compute Halstead metrics, Maintainability Index, and Basic COCOMO effort."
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
        collect_for_version(ver, config, workdir_base, raw_base, data_base)
        for ver in resolve_target_versions(args.version, config)
    ]
    print_summary(results)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
