import ast
from collections import defaultdict
from typing import Any
from app.collectors.base import AnalysisContext, BaseMetricCollector, CollectorResult
from app.modules.brace_parser import analyze_brace_file
from app.modules.size_complexity_metrics import python_ast_cyclomatic_complexity


OO_LANGUAGES = {"Python", "Java", "TypeScript", "JavaScript", "C#", "C++"}


def _lcom4_from_method_sets(
    methods: list[str],
    method_attrs: dict[str, set[str]],
    method_self_calls: dict[str, set[str]],
) -> int:
    """
    Compute LCOM4 (connected components of methods sharing at least one instance
    attribute or invoking each other via self/this).
    """
    if not methods:
        return 0
    if len(methods) == 1:
        return 1

    adj: dict[str, set[str]] = {m: set() for m in methods}
    for i, m1 in enumerate(methods):
        for m2 in methods[i + 1 :]:
            shared_attrs = method_attrs.get(m1, set()) & method_attrs.get(m2, set())
            calls_each_other = (m2 in method_self_calls.get(m1, set())) or (
                m1 in method_self_calls.get(m2, set())
            )
            if shared_attrs or calls_each_other:
                adj[m1].add(m2)
                adj[m2].add(m1)

    visited: set[str] = set()
    components = 0
    for m in methods:
        if m in visited:
            continue
        components += 1
        stack = [m]
        while stack:
            curr = stack.pop()
            if curr in visited:
                continue
            visited.add(curr)
            stack.extend(adj[curr] - visited)
    return components


def _analyze_python_classes(
    source_files: list,
) -> list[dict[str, Any]]:
    raw_classes: list[dict[str, Any]] = []

    for entry in source_files:
        if entry.language != "Python":
            continue
        try:
            content = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(content, filename=entry.relative_path)
        except (OSError, SyntaxError):
            continue

        for node in ast.walk(tree):
            if not isinstance(node, ast.ClassDef):
                continue

            bases: list[str] = []
            for base in node.bases:
                if isinstance(base, ast.Name):
                    bases.append(base.id)
                elif isinstance(base, ast.Attribute):
                    bases.append(base.attr)

            methods = [
                item
                for item in node.body
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef))
            ]
            method_names = [m.name for m in methods]
            method_set = set(method_names)

            wmc = sum(python_ast_cyclomatic_complexity(m) for m in methods)
            external_calls: set[str] = set()
            coupled_types: set[str] = set(bases) - {"object", "ABC", "BaseModel"}

            method_attrs: dict[str, set[str]] = defaultdict(set)
            method_self_calls: dict[str, set[str]] = defaultdict(set)

            for method in methods:
                for sub in ast.walk(method):
                    if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name):
                        if sub.value.id == "self":
                            if sub.attr in method_set:
                                method_self_calls[method.name].add(sub.attr)
                            else:
                                method_attrs[method.name].add(sub.attr)
                        else:
                            coupled_types.add(sub.value.id)
                    elif isinstance(sub, ast.Call):
                        if isinstance(sub.func, ast.Name):
                            external_calls.add(sub.func.id)
                            if sub.func.id[:1].isupper():
                                coupled_types.add(sub.func.id)
                        elif isinstance(sub.func, ast.Attribute):
                            if not (
                                isinstance(sub.func.value, ast.Name)
                                and sub.func.value.id == "self"
                            ):
                                external_calls.add(sub.func.attr)

            coupled_types.discard(node.name)
            rfc = len(method_names) + len(external_calls)
            lcom = _lcom4_from_method_sets(method_names, method_attrs, method_self_calls)

            raw_classes.append(
                {
                    "class_name": node.name,
                    "file_path": entry.relative_path,
                    "language": "Python",
                    "bases": bases,
                    "method_count": len(method_names),
                    "wmc": wmc,
                    "cbo": len(coupled_types),
                    "rfc": rfc,
                    "lcom": lcom,
                }
            )

    return raw_classes


def _analyze_brace_oo_classes(source_files: list) -> list[dict[str, Any]]:
    """Extract classes and real CK metrics (including LCOM4) for Java/TS/JS/C#/C++."""
    raw_classes: list[dict[str, Any]] = []
    for entry in source_files:
        if entry.language not in (OO_LANGUAGES - {"Python"}):
            continue
        try:
            content = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue

        parsed = analyze_brace_file(content, entry.relative_path, entry.language)
        for cls in parsed["classes"]:
            lcom = _lcom4_from_method_sets(
                cls["method_names"],
                cls["method_attrs"],
                cls["method_self_calls"],
            )
            raw_classes.append(
                {
                    "class_name": cls["class_name"],
                    "file_path": cls["file_path"],
                    "language": cls["language"],
                    "bases": cls["bases"],
                    "method_count": cls["method_count"],
                    "wmc": cls["wmc"],
                    "cbo": cls["cbo"],
                    "rfc": cls["rfc"],
                    "lcom": lcom,
                }
            )
    return raw_classes


class ObjectOrientedMetricsCollector(BaseMetricCollector):
    """
    Module 6: Object-Oriented Metrics (Chidamber & Kemerer suite):
    WMC, DIT, NOC, CBO, RFC, and LCOM4.
    """

    collector_id = "oo_metrics"
    category = "object_oriented"
    name = "Object-Oriented Metrics (CK Suite)"
    description = "Measures WMC, DIT, NOC, CBO, RFC, and LCOM4 across classes."
    implemented = True

    def collect(self, context: AnalysisContext) -> CollectorResult:
        classes = _analyze_python_classes(context.source_files) + _analyze_brace_oo_classes(
            context.source_files
        )

        if not classes:
            return CollectorResult(
                collector_id=self.collector_id,
                category=self.category,
                status="completed",
                summary={
                    "classes_analyzed": 0,
                    "avg_wmc": None,
                    "max_wmc": None,
                    "avg_dit": None,
                    "max_dit": None,
                    "avg_noc": None,
                    "max_noc": None,
                    "avg_cbo": None,
                    "max_cbo": None,
                    "avg_rfc": None,
                    "max_rfc": None,
                    "avg_lcom": None,
                    "max_lcom": None,
                    "note": "No class definitions found in scanned source files.",
                },
                details={"classes": []},
            )

        base_map: dict[str, list[str]] = {
            c["class_name"]: c["bases"] for c in classes
        }
        children_count: dict[str, int] = defaultdict(int)
        for cls in classes:
            for base in cls["bases"]:
                children_count[base] += 1

        def resolve_dit(name: str, seen: set[str]) -> int:
            bases = base_map.get(name)
            if not bases:
                return 1
            depths = [1]
            for b in bases:
                if b in ("object", "ABC", "BaseModel") or b in seen:
                    depths.append(1)
                elif b in base_map:
                    depths.append(1 + resolve_dit(b, seen | {name}))
                else:
                    depths.append(2)
            return max(depths)

        enriched: list[dict[str, Any]] = []
        for cls in classes:
            dit = resolve_dit(cls["class_name"], set())
            noc = children_count.get(cls["class_name"], 0)
            enriched.append({**cls, "dit": dit, "noc": noc})

        count = len(enriched)
        summary = {
            "classes_analyzed": count,
            "avg_wmc": round(sum(c["wmc"] for c in enriched) / count, 2),
            "max_wmc": max(c["wmc"] for c in enriched),
            "avg_dit": round(sum(c["dit"] for c in enriched) / count, 2),
            "max_dit": max(c["dit"] for c in enriched),
            "avg_noc": round(sum(c["noc"] for c in enriched) / count, 2),
            "max_noc": max(c["noc"] for c in enriched),
            "avg_cbo": round(sum(c["cbo"] for c in enriched) / count, 2),
            "max_cbo": max(c["cbo"] for c in enriched),
            "avg_rfc": round(sum(c["rfc"] for c in enriched) / count, 2),
            "max_rfc": max(c["rfc"] for c in enriched),
            "avg_lcom": round(sum(c["lcom"] for c in enriched) / count, 2),
            "max_lcom": max(c["lcom"] for c in enriched),
        }

        return CollectorResult(
            collector_id=self.collector_id,
            category=self.category,
            status="completed",
            summary=summary,
            details={
                "classes": sorted(
                    enriched, key=lambda c: (c["wmc"], c["cbo"]), reverse=True
                )[:50]
            },
        )
