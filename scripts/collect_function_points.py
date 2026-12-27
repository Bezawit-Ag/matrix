"""
Step 7 estimator script: Candidate scan & Unadjusted Function Points (Q1.5).

Scans `src/main/java` for:
  - JPA entities / tables (@Entity, @Table) -> ILF (weight 10)
  - REST controllers (@RestController, @Controller)
  - Manager and Service classes + public methods -> EI (4), EO (5), EQ (4)

Saves:
  - raw/<version>/fp_candidates.json  (full scan of entities, controllers, managers, services)
  - raw/<version>/fp_items.csv        (every counted & unclassified item for manual review)
  - data/<version>/g1_fp.json         (UFP estimate with manually_reviewed=false)

Usage:
  python scripts/collect_function_points.py --version all
  python scripts/collect_function_points.py --version v1.14.0
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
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

WEIGHTS = {
    "ILF": 10,
    "EO": 5,
    "EI": 4,
    "EQ": 4,
    "EXCLUDED": 0,
}

BOILERPLATE_METHODS = {"toString", "equals", "hashCode", "compareTo"}

EO_KEYWORDS_RE = re.compile(
    r"(?:report|pdf|excel|export|chart|statistic|\bstats\b|aggregate|summary|count|total|sum|calculate|compute|balance)",
    re.IGNORECASE,
)
EI_PREFIX_RE = re.compile(
    r"^(?:new|create|insert|add|save|store|update|edit|modify|delete|remove|cancel|close|pay|merge|validate|discharge|admit|register|set)[A-Z_]",
)
EI_EXACT_NAMES = {"save", "update", "delete", "remove", "create", "merge", "validate", "pay", "close"}
EQ_PREFIX_RE = re.compile(
    r"^(?:get|find|search|load|list|fetch|read|is|has|check|exists|exist|select|show|print|retrieve|query)[A-Z_]",
)
EQ_EXACT_NAMES = {"get", "find", "list", "search", "load", "read", "exists", "exist"}


def _node_text(node: Node, source_bytes: bytes) -> str:
    return source_bytes[node.start_byte : node.end_byte].decode("utf-8", errors="replace")


def inspect_java_file(fpath: Path, worktree_dir: Path, parser: Parser) -> dict[str, Any]:
    """Extract top-level class/interface annotations and public methods via tree-sitter."""
    source_bytes = fpath.read_bytes()
    tree = parser.parse(source_bytes)
    rel = fpath.relative_to(worktree_dir).as_posix()

    classes: list[dict[str, Any]] = []

    def walk_types(node: Node) -> None:
        if node.type in {"class_declaration", "interface_declaration", "enum_declaration", "record_declaration"}:
            modifiers_text = ""
            class_name = ""
            public_methods: list[dict[str, Any]] = []

            for child in node.children:
                if child.type == "modifiers":
                    modifiers_text = _node_text(child, source_bytes)
                elif child.type == "identifier":
                    class_name = _node_text(child, source_bytes)
                elif child.type == "class_body":
                    for member in child.children:
                        if member.type == "method_declaration":
                            m_mods = ""
                            m_name = ""
                            for mc in member.children:
                                if mc.type == "modifiers":
                                    m_mods = _node_text(mc, source_bytes)
                                elif mc.type == "identifier":
                                    m_name = _node_text(mc, source_bytes)
                            if "public" in m_mods and m_name:
                                public_methods.append(
                                    {
                                        "name": m_name,
                                        "line": member.start_point[0] + 1,
                                    }
                                )

            classes.append(
                {
                    "class_name": class_name,
                    "kind": node.type,
                    "is_interface": node.type == "interface_declaration",
                    "is_abstract": "abstract" in modifiers_text.split(),
                    "annotations": modifiers_text,
                    "has_entity": "@Entity" in modifiers_text,
                    "has_table": "@Table" in modifiers_text,
                    "has_controller": ("@RestController" in modifiers_text or "@Controller" in modifiers_text),
                    "has_service": "@Service" in modifiers_text,
                    "has_component": "@Component" in modifiers_text,
                    "public_methods": public_methods,
                    "line": node.start_point[0] + 1,
                }
            )
            return

        for child in node.children:
            walk_types(child)

    walk_types(tree.root_node)
    return {"file": rel, "classes": classes}


def classify_transaction_method(class_name: str, file_path: str, method_name: str) -> tuple[str, str]:
    """Classify a public transaction method into EO, EI, EQ, or EXCLUDED."""
    if method_name in BOILERPLATE_METHODS:
        return "EXCLUDED", "Standard Java Object/Comparable boilerplate method"

    is_reporting_class = any(
        tok in class_name.lower() or tok in file_path.lower()
        for tok in ("report", "excel", "stat")
    )

    if is_reporting_class and (
        EO_KEYWORDS_RE.search(method_name) or method_name.startswith(("get", "GenericReport"))
    ):
        return "EO", "Reporting/aggregation/export method in reporting class"

    if EO_KEYWORDS_RE.search(method_name) and not method_name.startswith("is"):
        return "EO", "Method name matches report/aggregation/calculation keyword"

    if EI_PREFIX_RE.match(method_name) or method_name in EI_EXACT_NAMES:
        return "EI", "Create/update/delete/validate state-changing operation"

    if EQ_PREFIX_RE.match(method_name) or method_name in EQ_EXACT_NAMES:
        return "EQ", "Read/search/lookup operation without side effects"

    return "EXCLUDED", "Utility/helper method (excluded from FP transaction count; review manually)"


def collect_for_version(
    version: str, config: dict[str, Any], workdir_base: Path, raw_base: Path, data_base: Path
) -> dict[str, Any]:
    worktree_dir = workdir_base / version
    raw_dir = raw_base / version
    raw_dir.mkdir(parents=True, exist_ok=True)

    java_files = discover_main_java_files(worktree_dir, config)
    parser = Parser(JAVA_LANGUAGE)

    entities: list[dict[str, Any]] = []
    controllers: list[dict[str, Any]] = []
    managers: list[dict[str, Any]] = []
    services: list[dict[str, Any]] = []

    for fpath in java_files:
        parsed = inspect_java_file(fpath, worktree_dir, parser)
        rel = parsed["file"]
        for cls in parsed["classes"]:
            entry = {
                "class_name": cls["class_name"],
                "file": rel,
                "line": cls["line"],
                "is_interface": cls["is_interface"],
                "is_abstract": cls["is_abstract"],
                "public_method_count": len(cls["public_methods"]),
                "public_methods": cls["public_methods"],
            }
            if cls["has_entity"] or cls["has_table"]:
                entities.append({**entry, "has_entity": cls["has_entity"], "has_table": cls["has_table"]})
            if cls["has_controller"]:
                controllers.append(entry)
            if "/manager/" in rel or cls["class_name"].endswith("Manager"):
                managers.append(entry)
            if "/service/" in rel or cls["has_service"] or cls["class_name"].endswith("Service"):
                services.append(entry)

    # Track package modules that already have a concrete manager (to avoid double-counting IoOperations)
    manager_modules = {
        m["file"].split("/manager/")[0]
        for m in managers
        if "/manager/" in m["file"] and not m["is_interface"] and not m["is_abstract"]
    }

    counted_items: list[dict[str, Any]] = []

    # 1. Entities -> ILF (weight 10)
    for ent in entities:
        counted_items.append(
            {
                "item_name": ent["class_name"],
                "class_name": ent["class_name"],
                "layer": "Entity",
                "file": ent["file"],
                "line": ent["line"],
                "fp_type": "ILF",
                "weight": WEIGHTS["ILF"],
                "rule_reason": "JPA @Entity / @Table internal logical file",
            }
        )

    # 2. Concrete Manager classes (+ REST controllers if any, + standalone Services without Manager)
    transaction_sources: list[tuple[str, dict[str, Any]]] = []
    for ctrl in controllers:
        if not ctrl["is_interface"] and not ctrl["is_abstract"]:
            transaction_sources.append(("Controller", ctrl))
    for mgr in managers:
        if not mgr["is_interface"] and not mgr["is_abstract"]:
            transaction_sources.append(("Manager", mgr))
    for svc in services:
        if svc["is_interface"] or svc["is_abstract"] or "Repository" in svc["class_name"] or "EventListener" in svc["class_name"]:
            continue
        mod_prefix = svc["file"].split("/service/")[0] if "/service/" in svc["file"] else ""
        if mod_prefix not in manager_modules:
            transaction_sources.append(("Service (standalone)", svc))

    for layer, cls in transaction_sources:
        for meth in cls["public_methods"]:
            fp_type, reason = classify_transaction_method(
                cls["class_name"], cls["file"], meth["name"]
            )
            counted_items.append(
                {
                    "item_name": f"{cls['class_name']}.{meth['name']}",
                    "class_name": cls["class_name"],
                    "layer": layer,
                    "file": cls["file"],
                    "line": meth["line"],
                    "fp_type": fp_type,
                    "weight": WEIGHTS[fp_type],
                    "rule_reason": reason,
                }
            )

    counts = {k: 0 for k in ("ILF", "EI", "EO", "EQ", "EXCLUDED")}
    ufp_by_type = {k: 0 for k in ("ILF", "EI", "EO", "EQ")}
    for item in counted_items:
        ftype = item["fp_type"]
        counts[ftype] += 1
        if ftype in ufp_by_type:
            ufp_by_type[ftype] += item["weight"]

    total_ufp = sum(ufp_by_type.values())

    candidate_summary = {
        "jpa_entities_count": len(entities),
        "rest_controllers_count": len(controllers),
        "manager_classes_total": len(managers),
        "concrete_manager_classes": sum(1 for m in managers if not m["is_interface"] and not m["is_abstract"]),
        "manager_public_methods_total": sum(m["public_method_count"] for m in managers if not m["is_interface"] and not m["is_abstract"]),
        "service_classes_total": len(services),
        "service_public_methods_total": sum(s["public_method_count"] for s in services if not s["is_interface"]),
    }

    # Save raw candidate scan
    write_json(
        raw_dir / "fp_candidates.json",
        {
            "version": version,
            "candidate_summary": candidate_summary,
            "entities": [{"class_name": e["class_name"], "file": e["file"], "line": e["line"]} for e in entities],
            "controllers": [{"class_name": c["class_name"], "file": c["file"], "line": c["line"]} for c in controllers],
            "managers": [
                {
                    "class_name": m["class_name"],
                    "file": m["file"],
                    "is_interface": m["is_interface"],
                    "is_abstract": m["is_abstract"],
                    "public_method_count": m["public_method_count"],
                }
                for m in managers
            ],
            "services": [
                {
                    "class_name": s["class_name"],
                    "file": s["file"],
                    "is_interface": s["is_interface"],
                    "public_method_count": s["public_method_count"],
                }
                for s in services
            ],
        },
    )

    # Save reviewable CSV of every counted/excluded item
    csv_buf = io.StringIO()
    writer = csv.writer(csv_buf)
    writer.writerow(["fp_type", "weight", "layer", "item_name", "file", "line", "rule_reason"])
    for item in counted_items:
        writer.writerow(
            [
                item["fp_type"],
                item["weight"],
                item["layer"],
                item["item_name"],
                item["file"],
                item["line"],
                item["rule_reason"],
            ]
        )
    (raw_dir / "fp_items.csv").write_text(csv_buf.getvalue(), encoding="utf-8")

    fp_metric = make_metric(
        metric="Function Points (estimated UFP)",
        goal_id="G1",
        question_id="Q1.5",
        version=version,
        value=total_ufp,
        unit="UFP (estimated)",
        tool="tree-sitter-java static FP candidate estimator",
        method="IFPUG average weights: ILF(10)*entities + EI(4)*mutators + EO(5)*reports/aggs + EQ(4)*queries on concrete managers.",
        notes="estimated by static scan, manually reviewed: false",
    )

    write_json(
        data_base / version / "g1_fp.json",
        {
            "goal_id": "G1",
            "goal": "Size and complexity",
            "version": version,
            "is_estimate": True,
            "manually_reviewed": False,
            "note": "estimated by static scan, manually reviewed: false",
            "total_ufp": total_ufp,
            "weights_used": {k: v for k, v in WEIGHTS.items() if k != "EXCLUDED"},
            "component_counts": counts,
            "ufp_by_type": ufp_by_type,
            "candidate_summary": candidate_summary,
            "review_csv": f"raw/{version}/fp_items.csv",
            "metrics": [fp_metric],
        },
    )

    return {
        "version": version,
        "candidates": candidate_summary,
        "counts": counts,
        "ufp_by_type": ufp_by_type,
        "total_ufp": total_ufp,
    }


def print_summary(results: list[dict[str, Any]]) -> None:
    for r in results:
        c = r["candidates"]
        print(
            f"[fp] {r['version']} | Entities={c['jpa_entities_count']} | "
            f"Controllers={c['rest_controllers_count']} | "
            f"ConcreteManagers={c['concrete_manager_classes']} ({c['manager_public_methods_total']} public methods) | "
            f"Services={c['service_classes_total']} ({c['service_public_methods_total']} public methods) | "
            f"Est. UFP={r['total_ufp']} (manually reviewed: false)"
        )

    if len(results) >= 2:
        b, t = results[0], results[1]
        print("\n| FP Component (Avg Weight) | v1.14.0 Count (UFP) | v1.15.2 Count (UFP) | UFP Delta |")
        print("| --- | ---: | ---: | ---: |")
        for k in ("ILF", "EI", "EO", "EQ"):
            bu, tu = b["ufp_by_type"][k], t["ufp_by_type"][k]
            print(
                f"| {k} (x{WEIGHTS[k]}) | {b['counts'][k]} ({bu}) | {t['counts'][k]} ({tu}) | {tu - bu:+d} |"
            )
        dtot = t["total_ufp"] - b["total_ufp"]
        pct = round((dtot / b["total_ufp"]) * 100, 2) if b["total_ufp"] else 0.0
        print(f"| **Total Estimated UFP** | **{b['total_ufp']}** | **{t['total_ufp']}** | **{dtot:+d} ({pct:+.2f}%)** |")


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Estimate Unadjusted Function Points (Q1.5) and emit review CSV."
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
