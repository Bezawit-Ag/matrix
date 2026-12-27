import re
from typing import Any


CONTROL_FLOW_KEYWORDS = {
    "if",
    "else",
    "for",
    "while",
    "switch",
    "case",
    "catch",
    "try",
    "finally",
    "synchronized",
    "do",
    "return",
    "throw",
    "new",
}

BRANCH_PATTERN = re.compile(
    r"\b(?:if|else[ \t]+if|for|while|case|catch)\b|&&|\|\||\?"
)

CLASS_DECL_PATTERN = re.compile(
    r"\b(?:class|interface|enum)[ \t]+([A-Za-z_]\w*)"
)

IMPORT_TYPE_PATTERN = re.compile(
    r"^\s*import\s+(?:static\s+)?(?:[a-zA-Z_]\w*\.)+([A-Z]\w*)\s*;",
    re.MULTILINE,
)

METHOD_SIG_PATTERN = re.compile(
    r"(?:^|[;{}])[ \t\r\n]*"
    r"(?:@[A-Za-z_]\w*(?:\([^)]*\))?[ \t\r\n]*)*"
    r"(?:(?:public|private|protected|static|final|abstract|synchronized|native|default|async|override|readonly)[ \t]+)*"
    r"(?:<[^>{};\n]+>[ \t]+)?"
    r"(?:[A-Za-z_][\w.<>\[\], ?]*[ \t]+)?"
    r"([A-Za-z_]\w*)[ \t]*\(([^(){};]*)\)"
    r"(?:[ \t\r\n]*throws[ \t]+[A-Za-z0-9_., \t]+)?"
    r"[ \t\r\n]*\{",
)

FIELD_DECL_PATTERN = re.compile(
    r"^[ \t]*(?:(?:public|private|protected|static|final|volatile|transient|readonly)[ \t]+)+"
    r"([A-Za-z_][\w.<>\[\], ?]*)[ \t]+([A-Za-z_]\w*)[ \t]*(?:=[^;]*)?;",
    re.MULTILINE,
)

NEW_TYPE_PATTERN = re.compile(r"\bnew[ \t]+([A-Z][A-Za-z0-9_]*)\b")
CALL_PATTERN = re.compile(r"\b([A-Za-z_]\w*)[ \t]*\(")
IDENT_PATTERN = re.compile(r"\b([A-Za-z_]\w*)\b")


def strip_comments_and_strings(code: str, keep_strings: bool = False) -> str:
    """
    Linear O(n) scanner that masks // comments, /* ... */ block comments, and
    optionally string/char literals with spaces while preserving newlines.
    """
    out: list[str] = []
    n = len(code)
    i = 0
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""

        # Line comment //
        if ch == "/" and nxt == "/":
            out.append("  ")
            i += 2
            while i < n and code[i] != "\n":
                out.append(" ")
                i += 1
            continue

        # Block comment /* ... */
        if ch == "/" and nxt == "*":
            out.append("  ")
            i += 2
            while i < n:
                if code[i] == "*" and i + 1 < n and code[i + 1] == "/":
                    out.append("  ")
                    i += 2
                    break
                out.append("\n" if code[i] == "\n" else " ")
                i += 1
            continue

        # String or char literal
        if not keep_strings and ch in ('"', "'", "`"):
            quote = ch
            out.append(" ")
            i += 1
            while i < n:
                c = code[i]
                if c == "\\":
                    out.append("  " if i + 1 < n else " ")
                    i += 2
                    continue
                if c == quote:
                    out.append(" ")
                    i += 1
                    break
                out.append("\n" if c == "\n" else " ")
                i += 1
            continue

        out.append(ch)
        i += 1

    return "".join(out)


def find_matching_brace(code: str, open_brace_idx: int) -> int:
    """Find the matching '}' index for '{' at open_brace_idx."""
    depth = 0
    n = len(code)
    for i in range(open_brace_idx, n):
        ch = code[i]
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
    return n - 1


def _extract_top_level_class_header(clean_code: str, match_end: int) -> tuple[int | None, list[str]]:
    """Scan from class name end to its opening '{' and extract extends/implements types."""
    n = len(clean_code)
    i = match_end
    angle_depth = 0
    while i < n:
        ch = clean_code[i]
        if ch == "<":
            angle_depth += 1
        elif ch == ">":
            angle_depth = max(0, angle_depth - 1)
        elif ch == ";" and angle_depth == 0:
            return None, []
        elif ch == "{" and angle_depth == 0:
            header_tail = clean_code[match_end:i]
            bases: list[str] = []
            ext_match = re.search(r"\bextends[ \t]+([A-Za-z_]\w*)", header_tail)
            if ext_match:
                bases.append(ext_match.group(1))
            imp_match = re.search(r"\bimplements[ \t]+([A-Za-z0-9_., \t\r\n<>]+)", header_tail)
            if imp_match:
                for token in re.split(r"[, \t\r\n]+", imp_match.group(1)):
                    clean_tok = token.split("<", 1)[0].strip()
                    if clean_tok and clean_tok[0].isupper():
                        bases.append(clean_tok)
            return i, bases
        i += 1
    return None, []


def _top_level_body_text(class_body: str) -> str:
    """Mask nested {...} blocks inside a class body so fields are extracted cleanly."""
    out: list[str] = []
    depth = 0
    for ch in class_body:
        if ch == "{":
            depth += 1
            out.append("{")
        elif ch == "}":
            depth = max(0, depth - 1)
            out.append("}")
        elif depth == 0:
            out.append(ch)
        else:
            out.append("\n" if ch == "\n" else " ")
    return "".join(out)


def count_brace_cyclomatic_complexity(method_body: str) -> int:
    """Compute McCabe cyclomatic complexity for a cleaned method body."""
    return 1 + len(BRANCH_PATTERN.findall(method_body))


def analyze_brace_file(raw_code: str, file_path: str, language: str) -> dict[str, Any]:
    """
    Analyze a brace-delimited source file (Java/JS/TS/C#/C++/Go) for exact
    per-method Cyclomatic Complexity and OO CK class metrics.
    """
    clean = strip_comments_and_strings(raw_code)
    imported_types = set(IMPORT_TYPE_PATTERN.findall(clean))

    classes: list[dict[str, Any]] = []
    functions: list[dict[str, Any]] = []
    covered_ranges: list[tuple[int, int]] = []

    idx = 0
    for cls_match in CLASS_DECL_PATTERN.finditer(clean):
        if cls_match.start() < idx:
            continue
        cls_name = cls_match.group(1)
        open_idx, bases = _extract_top_level_class_header(clean, cls_match.end())
        if open_idx is None:
            continue
        close_idx = find_matching_brace(clean, open_idx)
        idx = close_idx + 1
        covered_ranges.append((open_idx, close_idx))

        class_body = clean[open_idx + 1 : close_idx]
        top_text = _top_level_body_text(class_body)

        field_names: set[str] = set()
        field_types: set[str] = set()
        for f_match in FIELD_DECL_PATTERN.finditer(top_text):
            ftype_raw, fname = f_match.group(1), f_match.group(2)
            field_names.add(fname)
            for tok in IDENT_PATTERN.findall(ftype_raw):
                if tok[:1].isupper() and tok not in {"List", "Map", "Set", "String", "Object", "Integer", "Boolean", "Double", "Long"}:
                    field_types.add(tok)

        methods_data: list[dict[str, Any]] = []
        pos = 0
        body_len = len(top_text)
        while pos < body_len:
            m = METHOD_SIG_PATTERN.search(top_text, pos)
            if not m:
                break
            m_name = m.group(1)
            params_str = m.group(2)
            brace_pos = m.end() - 1
            end_brace = find_matching_brace(class_body, brace_pos)

            if m_name in CONTROL_FLOW_KEYWORDS:
                pos = end_brace
                continue

            m_body = class_body[brace_pos + 1 : end_brace]
            cc = count_brace_cyclomatic_complexity(m_body)
            m_loc = m_body.count("\n") + 1
            start_line = clean[: open_idx + 1 + m.start()].count("\n") + 1

            # Param types for CBO
            param_types = {
                tok
                for tok in IDENT_PATTERN.findall(params_str)
                if tok[:1].isupper()
                and tok not in {"List", "Map", "Set", "String", "Object", "Integer", "Boolean", "Double", "Long"}
            }

            used_fields = {
                tok for tok in IDENT_PATTERN.findall(m_body) if tok in field_names
            }
            calls = {
                c for c in CALL_PATTERN.findall(m_body) if c not in CONTROL_FLOW_KEYWORDS
            }
            new_types = set(NEW_TYPE_PATTERN.findall(m_body))

            methods_data.append(
                {
                    "name": m_name,
                    "line": start_line,
                    "cc": cc,
                    "loc": m_loc,
                    "used_fields": used_fields,
                    "calls": calls,
                    "coupled_types": param_types | new_types,
                }
            )
            functions.append(
                {
                    "name": f"{cls_name}.{m_name}",
                    "file_path": file_path,
                    "line": start_line,
                    "cyclomatic_complexity": cc,
                    "loc": m_loc,
                }
            )
            pos = end_brace

        method_names = [md["name"] for md in methods_data]
        method_name_set = set(method_names)

        # Real LCOM4: connected components via shared fields or sibling method calls
        method_attrs: dict[str, set[str]] = {}
        method_self_calls: dict[str, set[str]] = {}
        external_calls: set[str] = set()
        coupled: set[str] = set(bases) | field_types

        for md in methods_data:
            m_name = md["name"]
            method_attrs.setdefault(m_name, set()).update(md["used_fields"])
            sibling_calls = md["calls"] & method_name_set
            method_self_calls.setdefault(m_name, set()).update(sibling_calls)
            external_calls.update(md["calls"] - method_name_set)
            coupled.update(md["coupled_types"])

        # Add imported domain types actually referenced inside the class
        class_tokens = set(IDENT_PATTERN.findall(class_body))
        coupled.update(imported_types & class_tokens)
        coupled.discard(cls_name)
        coupled.discard("Serializable")
        coupled.discard("Object")

        wmc = sum(md["cc"] for md in methods_data)
        rfc = len(method_names) + len(external_calls)

        classes.append(
            {
                "class_name": cls_name,
                "file_path": file_path,
                "language": language,
                "bases": bases,
                "method_count": len(method_names),
                "wmc": wmc,
                "cbo": len(coupled),
                "rfc": rfc,
                "method_names": method_names,
                "method_attrs": method_attrs,
                "method_self_calls": method_self_calls,
            }
        )

    # Also catch standalone functions outside classes (e.g. JS/TS/Go)
    if not classes and language in {"JavaScript", "TypeScript", "Go", "C", "C++"}:
        pos = 0
        while pos < len(clean):
            m = METHOD_SIG_PATTERN.search(clean, pos)
            if not m:
                break
            fn_name = m.group(1)
            brace_pos = m.end() - 1
            end_brace = find_matching_brace(clean, brace_pos)
            if fn_name in CONTROL_FLOW_KEYWORDS:
                pos = end_brace
                continue
            fn_body = clean[brace_pos + 1 : end_brace]
            cc = count_brace_cyclomatic_complexity(fn_body)
            fn_loc = fn_body.count("\n") + 1
            start_line = clean[: m.start()].count("\n") + 1
            functions.append(
                {
                    "name": fn_name,
                    "file_path": file_path,
                    "line": start_line,
                    "cyclomatic_complexity": cc,
                    "loc": fn_loc,
                }
            )
            pos = end_brace

    return {"classes": classes, "functions": functions}
