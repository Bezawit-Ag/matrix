import ast
from collections import defaultdict
from dataclasses import dataclass
import math
import re
from typing import Any
from app.collectors.base import AnalysisContext, BaseMetricCollector, CollectorResult
from app.modules.brace_parser import analyze_brace_file, strip_comments_and_strings


@dataclass(frozen=True)
class CommentSyntax:
    line_prefix: tuple[str, ...] = ()
    block_start: str | None = None
    block_end: str | None = None
    alt_block_delim: tuple[str, ...] = ()


LANGUAGE_COMMENT_SYNTAX: dict[str, CommentSyntax] = {
    "Python": CommentSyntax(line_prefix=("#",), alt_block_delim=('"""', "'''")),
    "JavaScript": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "TypeScript": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "Java": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "Go": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "C": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "C++": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "C#": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "Rust": CommentSyntax(line_prefix=("//",), block_start="/*", block_end="*/"),
    "CSS": CommentSyntax(block_start="/*", block_end="*/"),
    "HTML": CommentSyntax(block_start="<!--", block_end="-->"),
    "SQL": CommentSyntax(line_prefix=("--",), block_start="/*", block_end="*/"),
    "Shell": CommentSyntax(line_prefix=("#",)),
    "YAML": CommentSyntax(line_prefix=("#",)),
    "TOML": CommentSyntax(line_prefix=("#",)),
}

CODE_LANGUAGES = {
    "Python",
    "JavaScript",
    "TypeScript",
    "Java",
    "Go",
    "C",
    "C++",
    "C#",
    "Rust",
}

GENERIC_BRANCH_REGEX = re.compile(
    r"\b(?:if|else\s+if|elif|for|while|case|catch|switch)\b|&&|\|\||\?"
)
GENERIC_FUNC_REGEX = re.compile(
    r"(?:function\s+([A-Za-z_]\w*)|def\s+([A-Za-z_]\w*)|^[ \t]*(?:(?:public|private|protected|static|final|abstract|synchronized|async)[ \t]+)+[A-Za-z_][\w<>\[\], ?]*[ \t]+([A-Za-z_]\w*)[ \t]*\([^;{}\n]*\)[ \t]*(?:throws[^{;\n]*)?\{)",
    re.MULTILINE,
)
ROUTE_DECORATOR_REGEX = re.compile(
    r"@\w+\.(?:get|post|put|patch|delete|route)\(|@(?:Get|Post|Put|Delete|Request)Mapping|app\.(?:get|post|put|delete)\("
)
HALSTEAD_OPERATOR_REGEX = re.compile(
    r"===|!==|==|!=|<=|>=|&&|\|\||->|=>|\+=|-=|\*=|/=|[+\-*/%&|^~<>!=?:]+|\b(?:if|elif|else|for|while|return|def|class|import|from|try|except|with|and|or|not|in|is|switch|case|break|continue|new|throw)\b"
)
HALSTEAD_OPERAND_REGEX = re.compile(r"\b[A-Za-z_]\w*\b|\b\d+(?:\.\d+)?\b")


def count_file_lines(content: str, language: str) -> dict[str, int]:
    """
    Count physical lines, blank lines, comment lines, and source lines of code (SLOC)
    for a source file without fabricating approximations.
    """
    syntax = LANGUAGE_COMMENT_SYNTAX.get(language, CommentSyntax())
    total_lines = 0
    blank_lines = 0
    comment_lines = 0
    sloc = 0

    in_block = False
    active_alt_delim: str | None = None

    for raw_line in content.splitlines():
        total_lines += 1
        stripped = raw_line.strip()

        if not stripped:
            blank_lines += 1
            continue

        if in_block:
            comment_lines += 1
            if syntax.block_end and syntax.block_end in stripped:
                in_block = False
            continue

        if active_alt_delim is not None:
            comment_lines += 1
            if active_alt_delim in stripped:
                active_alt_delim = None
            continue

        matched_alt = False
        for delim in syntax.alt_block_delim:
            if stripped.startswith(delim):
                comment_lines += 1
                rest = stripped[len(delim) :]
                if delim not in rest:
                    active_alt_delim = delim
                matched_alt = True
                break
        if matched_alt:
            continue

        if syntax.block_start and stripped.startswith(syntax.block_start):
            comment_lines += 1
            after_start = stripped[len(syntax.block_start) :]
            if syntax.block_end and syntax.block_end not in after_start:
                in_block = True
            continue

        if syntax.line_prefix and any(stripped.startswith(p) for p in syntax.line_prefix):
            comment_lines += 1
            continue

        sloc += 1

    return {
        "total_lines": total_lines,
        "sloc": sloc,
        "comment_lines": comment_lines,
        "blank_lines": blank_lines,
    }


def python_ast_cyclomatic_complexity(node: ast.AST) -> int:
    """Compute McCabe cyclomatic complexity for a Python AST function node."""
    complexity = 1
    for child in ast.walk(node):
        if isinstance(
            child,
            (
                ast.If,
                ast.While,
                ast.For,
                ast.AsyncFor,
                ast.ExceptHandler,
                ast.With,
                ast.AsyncWith,
                ast.IfExp,
                ast.Assert,
            ),
        ):
            complexity += 1
        elif isinstance(child, ast.comprehension):
            complexity += 1 + len(child.ifs)
        elif isinstance(child, ast.BoolOp):
            complexity += max(0, len(child.values) - 1)
    return complexity


def compute_python_halstead(tree: ast.AST) -> dict[str, float | int]:
    """Extract operators & operands from Python AST and calculate Halstead metrics."""
    operators: list[str] = []
    operands: list[str] = []

    for node in ast.walk(tree):
        if isinstance(node, ast.BinOp):
            operators.append(type(node.op).__name__)
        elif isinstance(node, ast.UnaryOp):
            operators.append(type(node.op).__name__)
        elif isinstance(node, ast.BoolOp):
            operators.append(type(node.op).__name__)
        elif isinstance(node, ast.Compare):
            for op in node.ops:
                operators.append(type(op).__name__)
        elif isinstance(node, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Return, ast.If, ast.For, ast.While, ast.Call)):
            operators.append(type(node).__name__)
        elif isinstance(node, ast.Name):
            operands.append(node.id)
        elif isinstance(node, ast.Constant):
            operands.append(repr(node.value))

    return _finalize_halstead(operators, operands)


def compute_lexical_halstead(content: str) -> dict[str, float | int]:
    """Compute Halstead metrics via lexical operator/operand extraction for non-Python languages."""
    operators = HALSTEAD_OPERATOR_REGEX.findall(content)
    raw_tokens = HALSTEAD_OPERAND_REGEX.findall(content)
    operator_set = set(operators)
    operands = [t for t in raw_tokens if t not in operator_set]
    return _finalize_halstead(operators, operands)


def _finalize_halstead(operators: list[str], operands: list[str]) -> dict[str, float | int]:
    n1 = len(set(operators))
    n2 = len(set(operands))
    N1 = len(operators)
    N2 = len(operands)
    vocabulary = n1 + n2
    length = N1 + N2

    if vocabulary <= 1 or length == 0:
        return {
            "n1_distinct_operators": n1,
            "n2_distinct_operands": n2,
            "N1_total_operators": N1,
            "N2_total_operands": N2,
            "vocabulary": vocabulary,
            "length": length,
            "volume": 0.0,
            "difficulty": 0.0,
            "effort": 0.0,
        }

    volume = round(length * math.log2(vocabulary), 2)
    difficulty = round(((n1 / 2.0) * (N2 / n2)), 2) if n2 > 0 else 0.0
    effort = round(volume * difficulty, 2)
    return {
        "n1_distinct_operators": n1,
        "n2_distinct_operands": n2,
        "N1_total_operators": N1,
        "N2_total_operands": N2,
        "vocabulary": vocabulary,
        "length": length,
        "volume": volume,
        "difficulty": difficulty,
        "effort": effort,
    }


def compute_maintainability_index(volume: float, cyclomatic: float, sloc: int) -> float:
    """Compute normalized Maintainability Index (0-100 scale)."""
    if sloc <= 0:
        return 100.0
    v_term = 5.2 * math.log(max(volume, 1.0))
    c_term = 0.23 * max(cyclomatic, 1.0)
    loc_term = 16.2 * math.log(max(sloc, 1))
    raw_mi = 171.0 - v_term - c_term - loc_term
    normalized = max(0.0, min(100.0, (raw_mi * 100.0) / 171.0))
    return round(normalized, 2)


class LocMetricCollector(BaseMetricCollector):
    """Real Lines-of-Code (LOC / SLOC / Comments / Blank) collector."""

    collector_id = "loc_metrics"
    category = "size_and_complexity"
    name = "Lines of Code (LOC) Analyzer"
    description = "Counts physical lines, SLOC, comment lines, and blank lines per file and language."
    implemented = True

    def collect(self, context: AnalysisContext) -> CollectorResult:
        per_file: list[dict[str, Any]] = []
        by_language: dict[str, dict[str, int]] = defaultdict(
            lambda: {
                "files": 0,
                "total_lines": 0,
                "sloc": 0,
                "comment_lines": 0,
                "blank_lines": 0,
            }
        )

        total_lines = 0
        total_sloc = 0
        total_comments = 0
        total_blank = 0
        total_bytes = 0

        for entry in context.source_files:
            try:
                text = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue

            counts = count_file_lines(text, entry.language)
            total_lines += counts["total_lines"]
            total_sloc += counts["sloc"]
            total_comments += counts["comment_lines"]
            total_blank += counts["blank_lines"]
            total_bytes += entry.size_bytes

            lang_bucket = by_language[entry.language]
            lang_bucket["files"] += 1
            lang_bucket["total_lines"] += counts["total_lines"]
            lang_bucket["sloc"] += counts["sloc"]
            lang_bucket["comment_lines"] += counts["comment_lines"]
            lang_bucket["blank_lines"] += counts["blank_lines"]

            per_file.append(
                {
                    "file_path": entry.relative_path,
                    "language": entry.language,
                    "size_bytes": entry.size_bytes,
                    **counts,
                }
            )

        files_analyzed = len(per_file)
        comment_ratio = (
            round((total_comments / total_sloc), 4) if total_sloc > 0 else 0.0
        )

        language_breakdown = [
            {"language": lang, **stats}
            for lang, stats in sorted(
                by_language.items(), key=lambda item: item[1]["sloc"], reverse=True
            )
        ]

        summary = {
            "files_analyzed": files_analyzed,
            "total_lines": total_lines,
            "total_sloc": total_sloc,
            "total_comment_lines": total_comments,
            "total_blank_lines": total_blank,
            "total_size_bytes": total_bytes,
            "comment_to_code_ratio": comment_ratio,
        }

        return CollectorResult(
            collector_id=self.collector_id,
            category=self.category,
            status="completed",
            summary=summary,
            details={
                "language_breakdown": language_breakdown,
                "files": sorted(per_file, key=lambda f: f["sloc"], reverse=True),
            },
        )


class ComplexityMetricCollector(BaseMetricCollector):
    """
    Real Cyclomatic Complexity, Halstead Metrics, Maintainability Index, and
    Function Points analyzer using Python AST + structural scanners for other languages.
    """

    collector_id = "complexity_metrics"
    category = "size_and_complexity"
    name = "Complexity, Halstead, MI & Function Points"
    description = (
        "Computes Cyclomatic Complexity, Halstead Volume/Difficulty/Effort, "
        "Maintainability Index, and detected Unadjusted Function Points."
    )
    implemented = True

    def collect(self, context: AnalysisContext) -> CollectorResult:
        function_records: list[dict[str, Any]] = []
        file_records: list[dict[str, Any]] = []

        total_volume = 0.0
        total_difficulty = 0.0
        total_effort = 0.0
        total_mi = 0.0
        code_files_count = 0

        # Function point counters (IFPUG structural proxy)
        detected_endpoints = 0
        detected_data_entities = 0

        for entry in context.source_files:
            if entry.language not in CODE_LANGUAGES:
                continue
            try:
                content = entry.absolute_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue

            counts = count_file_lines(content, entry.language)
            sloc = counts["sloc"]
            detected_endpoints += len(ROUTE_DECORATOR_REGEX.findall(content))

            file_ccs: list[int] = []
            halstead: dict[str, float | int]

            if entry.language == "Python":
                try:
                    tree = ast.parse(content, filename=entry.relative_path)
                    halstead = compute_python_halstead(tree)
                    for node in ast.walk(tree):
                        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                            cc = python_ast_cyclomatic_complexity(node)
                            file_ccs.append(cc)
                            function_records.append(
                                {
                                    "name": node.name,
                                    "file_path": entry.relative_path,
                                    "line": node.lineno,
                                    "cyclomatic_complexity": cc,
                                    "loc": (
                                        (node.end_lineno - node.lineno + 1)
                                        if getattr(node, "end_lineno", None)
                                        else 0
                                    ),
                                }
                            )
                        elif isinstance(node, ast.ClassDef):
                            detected_data_entities += 1
                except SyntaxError:
                    halstead = compute_lexical_halstead(content)
                    cc_est = 1 + len(GENERIC_BRANCH_REGEX.findall(content))
                    file_ccs.append(cc_est)
            else:
                clean_content = strip_comments_and_strings(content)
                halstead = compute_lexical_halstead(clean_content)
                parsed = analyze_brace_file(content, entry.relative_path, entry.language)
                file_funcs = parsed["functions"]
                for fn in file_funcs:
                    file_ccs.append(fn["cyclomatic_complexity"])
                    function_records.append(fn)
                if not file_funcs:
                    file_ccs.append(1)
                detected_data_entities += len(parsed["classes"])

            avg_file_cc = (
                round(sum(file_ccs) / len(file_ccs), 2) if file_ccs else 1.0
            )
            mi = compute_maintainability_index(
                volume=float(halstead["volume"]),
                cyclomatic=avg_file_cc,
                sloc=sloc,
            )

            code_files_count += 1
            total_volume += float(halstead["volume"])
            total_difficulty += float(halstead["difficulty"])
            total_effort += float(halstead["effort"])
            total_mi += mi

            file_records.append(
                {
                    "file_path": entry.relative_path,
                    "language": entry.language,
                    "sloc": sloc,
                    "avg_cyclomatic_complexity": avg_file_cc,
                    "halstead_volume": halstead["volume"],
                    "halstead_difficulty": halstead["difficulty"],
                    "halstead_effort": halstead["effort"],
                    "maintainability_index": mi,
                }
            )

        all_ccs = [f["cyclomatic_complexity"] for f in function_records]
        avg_cc = round(sum(all_ccs) / len(all_ccs), 2) if all_ccs else 0.0
        max_cc = max(all_ccs) if all_ccs else 0
        high_complexity_count = sum(1 for c in all_ccs if c > 15)

        avg_mi = (
            round(total_mi / code_files_count, 2) if code_files_count > 0 else 0.0
        )
        avg_difficulty = (
            round(total_difficulty / code_files_count, 2) if code_files_count > 0 else 0.0
        )

        # Function Points (Unadjusted FP):
        # User-supplied baseline overrides proxy; otherwise EI/EO = detected endpoints (weight 4),
        # ILF = detected classes/models (weight 7).
        if context.baselines.get("function_points") is not None:
            ufp = float(context.baselines["function_points"])
            fp_method = "user_baseline"
        else:
            ufp = (detected_endpoints * 4) + (detected_data_entities * 7)
            fp_method = "detected_structural_proxy (4*endpoints + 7*classes)"

        summary = {
            "code_files_analyzed": code_files_count,
            "functions_analyzed": len(function_records),
            "average_cyclomatic_complexity": avg_cc,
            "max_cyclomatic_complexity": max_cc,
            "functions_above_cc_15": high_complexity_count,
            "halstead_total_volume": round(total_volume, 2),
            "halstead_avg_difficulty": avg_difficulty,
            "halstead_total_effort": round(total_effort, 2),
            "maintainability_index": avg_mi,
            "unadjusted_function_points": ufp,
            "function_points_method": fp_method,
            "detected_endpoints": detected_endpoints,
            "detected_data_entities": detected_data_entities,
        }

        return CollectorResult(
            collector_id=self.collector_id,
            category=self.category,
            status="completed",
            summary=summary,
            details={
                "top_complex_functions": sorted(
                    function_records,
                    key=lambda r: r["cyclomatic_complexity"],
                    reverse=True,
                )[:25],
                "lowest_maintainability_files": sorted(
                    file_records, key=lambda r: r["maintainability_index"]
                )[:25],
                "files": file_records,
            },
        )
