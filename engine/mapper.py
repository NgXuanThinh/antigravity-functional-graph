#!/usr/bin/env python3
"""
Antigravity Function Mapper v2 — Zero-Dependency Python Engine
Subcommands:
  scan    Scan source files (Python AST + JS/TS state-machine + Go) -> .antigravity/scan_result.json
  diff    Compare scan_result.json vs cache.json using bodyHash -> .antigravity/need_duty.json
  render  Merge duty_patch.json into cache.json & render 1-tier or 2-tier DIAGRAM.md (0 LLM tokens)
  bench   Measure codebase & diagram metrics and estimate Gemini 4 Hydrogen (Medium) token/cost savings
"""

import argparse
import ast
import hashlib
import json
import os
import re
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

DEFAULT_CONFIG: Dict[str, Any] = {
    "trustDocstrings": False,
    "minDocstringChars": 25,
    "trivialMaxLoc": 10,
    "twoTierFileThreshold": 15,
    "twoTierSymbolThreshold": 80,
    "excludeDirs": [
        ".git", ".antigravity", ".agents", "node_modules", "venv", ".venv",
        "__pycache__", ".pytest_cache", "dist", "build", ".next", ".cache",
        "coverage", "logs", "tests", "test", "__tests__"
    ],
    "extensions": [".py", ".js", ".ts", ".jsx", ".tsx", ".go"],
    "hostRoot": "",
    "extraRoots": []
}


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_body_hash(text: str) -> str:
    """Hash function/symbol body ignoring leading/trailing whitespace & blank lines."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    normalized = "\n".join(lines)
    return hashlib.sha256(normalized.encode("utf-8", errors="ignore")).hexdigest()[:16]


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def get_module_name(rel_path: str) -> str:
    parts = rel_path.replace("\\", "/").split("/")
    if len(parts) >= 3:
        return f"{parts[0]}/{parts[1]}"
    if len(parts) == 2:
        return parts[0]
    return "root"


def sanitize_mermaid_id(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9_]", "_", text)


# ---------------------------------------------------------------------------
# 1. PYTHON AST SCANNER (stdlib `ast`)
# ---------------------------------------------------------------------------

def _format_py_args(args: ast.arguments) -> str:
    params: List[str] = []
    pos_args = getattr(args, "posonlyargs", []) + args.args
    defaults_offset = len(pos_args) - len(args.defaults)
    for idx, arg in enumerate(pos_args):
        if arg.arg in ("self", "cls"):
            continue
        p = arg.arg
        if idx >= defaults_offset:
            try:
                val = ast.unparse(args.defaults[idx - defaults_offset])
                if len(val) > 24:
                    val = val[:21] + "..."
                p += f"={val}"
            except Exception:
                p += "=..."
        params.append(p)
    if args.vararg:
        params.append(f"*{args.vararg.arg}")
    for idx, kw in enumerate(args.kwonlyargs):
        p = kw.arg
        if idx < len(args.kw_defaults) and args.kw_defaults[idx] is not None:
            try:
                val = ast.unparse(args.kw_defaults[idx])
                if len(val) > 24:
                    val = val[:21] + "..."
                p += f"={val}"
            except Exception:
                p += "=..."
        params.append(p)
    if args.kwarg:
        params.append(f"**{args.kwarg.arg}")
    return ", ".join(params)


def _extract_py_route(decorators: List[ast.expr]) -> Optional[str]:
    http_methods = {"get", "post", "put", "delete", "patch", "options", "head", "route", "api_route", "websocket"}
    for dec in decorators:
        if isinstance(dec, ast.Call) and isinstance(dec.func, ast.Attribute):
            method = dec.func.attr.lower()
            if method in http_methods:
                route_path = ""
                if dec.args and isinstance(dec.args[0], ast.Constant) and isinstance(dec.args[0].value, str):
                    route_path = dec.args[0].value
                verb = method.upper() if method != "route" else "ROUTE"
                return f"{verb} {route_path}".strip()
    return None


def _extract_py_calls(node: ast.AST) -> List[str]:
    calls: List[str] = []
    seen = set()
    builtins_skip = {
        "len", "str", "int", "float", "bool", "list", "dict", "set", "tuple",
        "print", "range", "enumerate", "zip", "min", "max", "sum", "any", "all",
        "isinstance", "issubclass", "getattr", "setattr", "hasattr", "type",
        "super", "open", "round", "sorted", "reversed", "abs", "Exception",
        "ValueError", "TypeError", "KeyError", "RuntimeError", "append", "extend",
        "get", "items", "keys", "values", "strip", "split", "join", "lower", "upper",
        "replace", "format", "startswith", "endswith", "add", "pop", "update"
    }
    for sub in ast.walk(node):
        if isinstance(sub, ast.Call):
            name = None
            if isinstance(sub.func, ast.Name):
                name = sub.func.id
            elif isinstance(sub.func, ast.Attribute):
                name = sub.func.attr
            if name and name not in builtins_skip and name not in seen:
                seen.add(name)
                calls.append(name)
    return calls[:12]


def scan_python_file(file_path: Path, rel_path: str) -> Dict[str, Any]:
    content = file_path.read_text(encoding="utf-8", errors="ignore")
    lines = content.splitlines()
    try:
        tree = ast.parse(content, filename=str(file_path))
    except SyntaxError as e:
        return {
            "relativePath": rel_path,
            "module": get_module_name(rel_path),
            "language": "python",
            "lines": len(lines),
            "chars": len(content),
            "fileHash": normalize_body_hash(content),
            "imports": [],
            "symbols": [],
            "error": str(e),
        }

    imports: List[str] = []
    symbols: List[Dict[str, Any]] = []

    for node in tree.body:
        if isinstance(node, ast.Import):
            for alias in node.names:
                imports.append(alias.name)
        elif isinstance(node, ast.ImportFrom):
            if node.module:
                imports.append(node.module)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            start = node.lineno
            end = node.end_lineno or start
            if node.decorator_list:
                start = min(start, min(d.lineno for d in node.decorator_list))
            body_text = "\n".join(lines[start - 1 : end])
            doc = (ast.get_docstring(node) or "").strip()
            route = _extract_py_route(node.decorator_list)
            symbols.append({
                "id": f"{rel_path}::{node.name}",
                "name": node.name,
                "kind": "route" if route else "function",
                "httpRoute": route,
                "className": None,
                "parameters": _format_py_args(node.args),
                "exported": not node.name.startswith("_"),
                "startLine": start,
                "endLine": end,
                "loc": end - start + 1,
                "bodyHash": normalize_body_hash(body_text),
                "docComment": " ".join(doc.split())[:220] if doc else "",
                "calls": _extract_py_calls(node),
            })
        elif isinstance(node, ast.ClassDef):
            c_start = node.lineno
            c_end = node.end_lineno or c_start
            c_doc = (ast.get_docstring(node) or "").strip()
            bases = []
            for b in node.bases:
                try:
                    bases.append(ast.unparse(b))
                except Exception:
                    pass
            # Record class itself if it has docstring or is a model/schema (no methods)
            methods = [m for m in node.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))]
            if not methods:
                body_text = "\n".join(lines[c_start - 1 : c_end])
                symbols.append({
                    "id": f"{rel_path}::{node.name}",
                    "name": node.name,
                    "kind": "class",
                    "httpRoute": None,
                    "className": node.name,
                    "parameters": ", ".join(bases),
                    "exported": not node.name.startswith("_"),
                    "startLine": c_start,
                    "endLine": c_end,
                    "loc": c_end - c_start + 1,
                    "bodyHash": normalize_body_hash(body_text),
                    "docComment": " ".join(c_doc.split())[:220] if c_doc else "",
                    "calls": [],
                })
            for item in methods:
                m_start = item.lineno
                m_end = item.end_lineno or m_start
                if item.decorator_list:
                    m_start = min(m_start, min(d.lineno for d in item.decorator_list))
                body_text = "\n".join(lines[m_start - 1 : m_end])
                m_doc = (ast.get_docstring(item) or "").strip()
                route = _extract_py_route(item.decorator_list)
                full_name = f"{node.name}.{item.name}"
                symbols.append({
                    "id": f"{rel_path}::{full_name}",
                    "name": full_name,
                    "kind": "route" if route else "method",
                    "httpRoute": route,
                    "className": node.name,
                    "parameters": _format_py_args(item.args),
                    "exported": not item.name.startswith("_"),
                    "startLine": m_start,
                    "endLine": m_end,
                    "loc": m_end - m_start + 1,
                    "bodyHash": normalize_body_hash(body_text),
                    "docComment": " ".join(m_doc.split())[:220] if m_doc else "",
                    "calls": _extract_py_calls(item),
                })

    return {
        "relativePath": rel_path,
        "module": get_module_name(rel_path),
        "language": "python",
        "lines": len(lines),
        "chars": len(content),
        "fileHash": normalize_body_hash(content),
        "imports": sorted(set(imports)),
        "symbols": symbols,
    }


# ---------------------------------------------------------------------------
# 2. JS / TS STATE-MACHINE SCANNER (Handles strings, comments, classes, routes, TS types)
# ---------------------------------------------------------------------------

def _find_matching_brace_line(lines: List[str], start_idx: int) -> int:
    """Find closing brace line starting from start_idx while skipping strings & comments."""
    brace_count = 0
    found_open = False
    in_block_comment = False

    for j in range(start_idx, len(lines)):
        line = lines[j]
        k = 0
        n = len(line)
        in_str: Optional[str] = None
        escaped = False
        while k < n:
            c = line[k]
            nxt = line[k : k + 2]
            if in_block_comment:
                if nxt == "*/":
                    in_block_comment = False
                    k += 2
                    continue
                k += 1
                continue
            if in_str:
                if escaped:
                    escaped = False
                elif c == "\\":
                    escaped = True
                elif c == in_str:
                    in_str = None
                k += 1
                continue
            if nxt == "//":
                break
            if nxt == "/*":
                in_block_comment = True
                k += 2
                continue
            if c in ('"', "'", "`"):
                in_str = c
                k += 1
                continue
            if c == "{":
                brace_count += 1
                found_open = True
            elif c == "}":
                if found_open:
                    brace_count -= 1
                    if brace_count == 0:
                        return j + 1
            k += 1
        # Single-line arrow function without braces
        if not found_open and j > start_idx:
            return start_idx + 1
    return start_idx + 1


def _extract_js_doc_above(lines: List[str], start_idx: int) -> str:
    """Look up to 14 lines above start_idx for JSDoc /** ... */ or contiguous // comment."""
    idx = start_idx - 1
    while idx >= 0 and not lines[idx].strip():
        idx -= 1
    if idx < 0:
        return ""
    if lines[idx].strip().endswith("*/"):
        buf = []
        end_j = idx
        while idx >= max(0, end_j - 20):
            buf.append(lines[idx])
            if "/**" in lines[idx] or "/*" in lines[idx]:
                break
            idx -= 1
        raw = "\n".join(reversed(buf))
        raw = re.sub(r"^/\*\*?|\*/$", "", raw.strip())
        cleaned_lines = []
        for ln in raw.splitlines():
            ln = re.sub(r"^\s*\*\s?", "", ln).strip()
            if ln and not ln.startswith("@"):
                cleaned_lines.append(ln)
        return " ".join(cleaned_lines)[:220]
    if lines[idx].strip().startswith("//"):
        buf = []
        while idx >= 0 and lines[idx].strip().startswith("//"):
            buf.append(re.sub(r"^//+\s*", "", lines[idx].strip()))
            idx -= 1
        return " ".join(reversed(buf))[:220]
    return ""


def scan_js_ts_file(file_path: Path, rel_path: str) -> Dict[str, Any]:
    content = file_path.read_text(encoding="utf-8", errors="ignore")
    lines = content.splitlines()
    ext = file_path.suffix.lower()
    lang = "typescript" if ext in (".ts", ".tsx") else "javascript"

    imports: List[str] = []
    symbols: List[Dict[str, Any]] = []

    import_re = re.compile(r"""(?:import\s+.*?\s+from\s+|require\s*\(\s*)['"]([^'"]+)['"]""")
    func_re = re.compile(r"^\s*(export\s+)?(?:default\s+)?(?:async\s+)?function\s+([a-zA-Z0-9_$]+)\s*(?:<[^>]*>)?\s*\(([^)]*)\)")
    arrow_re = re.compile(r"^\s*(export\s+)?(?:const|let|var)\s+([a-zA-Z0-9_$]+)\s*(?::[^=]+)?=\s*(?:async\s+)?(?:\(([^)]*)\)|([a-zA-Z0-9_$]+))\s*(?::[^=]+)?=>")
    func_expr_re = re.compile(r"^\s*(export\s+)?(?:const|let|var)\s+([a-zA-Z0-9_$]+)\s*=\s*(?:async\s+)?function\s*\(([^)]*)\)")
    class_re = re.compile(r"^\s*(export\s+)?(?:default\s+)?class\s+([a-zA-Z0-9_$]+)")
    ts_type_re = re.compile(r"^\s*(export\s+)?(interface|type|enum)\s+([a-zA-Z0-9_$]+)")
    route_re = re.compile(r"""^\s*(?:app|router)\.(get|post|put|delete|patch)\s*\(\s*['"]([^'"]+)['"]""")

    # Collect CommonJS module.exports names
    exported_names = set()
    m_exp = re.search(r"module\.exports\s*=\s*\{([^}]+)\}", content, re.S)
    if m_exp:
        for tok in re.findall(r"([a-zA-Z0-9_$]+)", m_exp.group(1)):
            exported_names.add(tok)

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        for imp_m in import_re.finditer(line):
            imports.append(imp_m.group(1))

        # Express / Fastify route
        rm = route_re.search(line)
        if rm:
            verb, rpath = rm.group(1).upper(), rm.group(2)
            end_line = _find_matching_brace_line(lines, i)
            body = "\n".join(lines[i:end_line])
            doc = _extract_js_doc_above(lines, i)
            rname = f"{verb} {rpath}"
            symbols.append({
                "id": f"{rel_path}::{rname}",
                "name": rname,
                "kind": "route",
                "httpRoute": rname,
                "className": None,
                "parameters": "",
                "exported": True,
                "startLine": i + 1,
                "endLine": end_line,
                "loc": end_line - i,
                "bodyHash": normalize_body_hash(body),
                "docComment": doc,
                "calls": [],
            })
            i = max(i + 1, end_line)
            continue

        # TS interface / type / enum
        tm = ts_type_re.search(line)
        if tm and lang == "typescript":
            is_exp, tkind, tname = bool(tm.group(1)), tm.group(2), tm.group(3)
            end_line = _find_matching_brace_line(lines, i) if "{" in line else i + 1
            body = "\n".join(lines[i:end_line])
            doc = _extract_js_doc_above(lines, i)
            symbols.append({
                "id": f"{rel_path}::{tname}",
                "name": tname,
                "kind": tkind,
                "httpRoute": None,
                "className": None,
                "parameters": "",
                "exported": is_exp,
                "startLine": i + 1,
                "endLine": end_line,
                "loc": end_line - i,
                "bodyHash": normalize_body_hash(body),
                "docComment": doc,
                "calls": [],
            })
            i = max(i + 1, end_line)
            continue

        # Class declaration
        cm = class_re.search(line)
        if cm:
            is_exp, cname = bool(cm.group(1)) or (cm.group(2) in exported_names), cm.group(2)
            end_line = _find_matching_brace_line(lines, i)
            body = "\n".join(lines[i:end_line])
            doc = _extract_js_doc_above(lines, i)
            symbols.append({
                "id": f"{rel_path}::{cname}",
                "name": cname,
                "kind": "class",
                "httpRoute": None,
                "className": cname,
                "parameters": "",
                "exported": is_exp,
                "startLine": i + 1,
                "endLine": end_line,
                "loc": end_line - i,
                "bodyHash": normalize_body_hash(body),
                "docComment": doc,
                "calls": [],
            })
            # Scan class methods inside
            method_re = re.compile(r"^\s+(?:public\s+|private\s+|protected\s+|static\s+|async\s+)*([a-zA-Z0-9_$]+)\s*\(([^)]*)\)\s*(?::[^{]+)?\{")
            skip_kw = {"if", "for", "while", "switch", "catch", "function"}
            j = i + 1
            while j < end_line - 1:
                mm = method_re.search(lines[j])
                if mm and mm.group(1) not in skip_kw:
                    mname, mparams = mm.group(1), mm.group(2).strip()
                    m_end = _find_matching_brace_line(lines, j)
                    m_body = "\n".join(lines[j:m_end])
                    m_doc = _extract_js_doc_above(lines, j)
                    full = f"{cname}.{mname}"
                    symbols.append({
                        "id": f"{rel_path}::{full}",
                        "name": full,
                        "kind": "method",
                        "httpRoute": None,
                        "className": cname,
                        "parameters": mparams,
                        "exported": is_exp and not mname.startswith("_"),
                        "startLine": j + 1,
                        "endLine": m_end,
                        "loc": m_end - j,
                        "bodyHash": normalize_body_hash(m_body),
                        "docComment": m_doc,
                        "calls": [],
                    })
                    j = max(j + 1, m_end)
                else:
                    j += 1
            i = max(i + 1, end_line)
            continue

        # Top-level function / arrow / function expression
        fm = func_re.search(line) or arrow_re.search(line) or func_expr_re.search(line)
        if fm:
            is_exp = bool(fm.group(1))
            fname = fm.group(2)
            raw_params = (fm.group(3) if fm.lastindex and fm.lastindex >= 3 and fm.group(3) is not None else (fm.group(4) if fm.lastindex and fm.lastindex >= 4 and fm.group(4) else "")).strip()
            end_line = _find_matching_brace_line(lines, i)
            body = "\n".join(lines[i:end_line])
            doc = _extract_js_doc_above(lines, i)
            # In browser extension scripts without exports, treat top-level non-underscore functions as public
            is_public = is_exp or (fname in exported_names) or (not exported_names and not fname.startswith("_"))
            symbols.append({
                "id": f"{rel_path}::{fname}",
                "name": fname,
                "kind": "function",
                "httpRoute": None,
                "className": None,
                "parameters": raw_params,
                "exported": is_public,
                "startLine": i + 1,
                "endLine": end_line,
                "loc": end_line - i,
                "bodyHash": normalize_body_hash(body),
                "docComment": doc,
                "calls": [],
            })
            i = max(i + 1, end_line)
            continue

        i += 1

    return {
        "relativePath": rel_path,
        "module": get_module_name(rel_path),
        "language": lang,
        "lines": len(lines),
        "chars": len(content),
        "fileHash": normalize_body_hash(content),
        "imports": sorted(set(imports)),
        "symbols": symbols,
    }


# ---------------------------------------------------------------------------
# 3. GO BASIC SCANNER
# ---------------------------------------------------------------------------

def scan_go_file(file_path: Path, rel_path: str) -> Dict[str, Any]:
    content = file_path.read_text(encoding="utf-8", errors="ignore")
    lines = content.splitlines()
    imports = re.findall(r'"([^"]+)"', "\n".join(re.findall(r"import\s*\(([\s\S]*?)\)", content)))
    imports += re.findall(r'import\s+"([^"]+)"', content)
    symbols: List[Dict[str, Any]] = []
    func_re = re.compile(r"^func\s+(?:\([^)]+\)\s+)?([a-zA-Z0-9_]+)\s*\(([^)]*)\)")
    i = 0
    while i < len(lines):
        m = func_re.search(lines[i])
        if m:
            fname, fparams = m.group(1), m.group(2).strip()
            end_line = _find_matching_brace_line(lines, i)
            body = "\n".join(lines[i:end_line])
            doc = _extract_js_doc_above(lines, i)
            symbols.append({
                "id": f"{rel_path}::{fname}",
                "name": fname,
                "kind": "function",
                "httpRoute": None,
                "className": None,
                "parameters": fparams,
                "exported": fname[0].isupper(),
                "startLine": i + 1,
                "endLine": end_line,
                "loc": end_line - i,
                "bodyHash": normalize_body_hash(body),
                "docComment": doc,
                "calls": [],
            })
            i = max(i + 1, end_line)
        else:
            i += 1
    return {
        "relativePath": rel_path,
        "module": get_module_name(rel_path),
        "language": "go",
        "lines": len(lines),
        "chars": len(content),
        "fileHash": normalize_body_hash(content),
        "imports": sorted(set(imports)),
        "symbols": symbols,
    }


# ---------------------------------------------------------------------------
# SUBCOMMAND: SCAN
# ---------------------------------------------------------------------------

def cmd_scan(args: argparse.Namespace) -> None:
    root = Path(args.root).resolve()
    ag_dir = root / ".antigravity"
    config = {**DEFAULT_CONFIG, **load_json(ag_dir / "config.json", {})}

    exclude_dirs = set(config["excludeDirs"])
    allowed_exts = set(config["extensions"])

    scan_roots: List[Tuple[Path, str]] = [(root, "")]
    extra_roots = list(config.get("extraRoots", [])) + list(args.extra_root or [])
    for spec in extra_roots:
        if ":" in spec:
            d, pref = spec.split(":", 1)
            p = Path(d).resolve()
            if p.exists():
                scan_roots.append((p, pref.strip("/")))

    scanned_files: List[Dict[str, Any]] = []
    seen_rel = set()

    for base_dir, prefix in scan_roots:
        for cur_root, dirs, files in os.walk(base_dir):
            dirs[:] = sorted([d for d in dirs if d not in exclude_dirs and not d.startswith(".")])
            for fname in sorted(files):
                fpath = Path(cur_root) / fname
                ext = fpath.suffix.lower()
                if ext not in allowed_exts:
                    continue
                rel = fpath.relative_to(base_dir).as_posix()
                if prefix:
                    rel = f"{prefix}/{rel}"
                if rel in seen_rel:
                    continue
                seen_rel.add(rel)

                if ext == ".py":
                    scanned_files.append(scan_python_file(fpath, rel))
                elif ext in (".js", ".ts", ".jsx", ".tsx"):
                    scanned_files.append(scan_js_ts_file(fpath, rel))
                elif ext == ".go":
                    scanned_files.append(scan_go_file(fpath, rel))

    total_symbols = sum(len(f["symbols"]) for f in scanned_files)
    result = {
        "schemaVersion": 2,
        "scannedAt": utc_now_iso(),
        "root": str(root),
        "hostRoot": args.host_root or config.get("hostRoot") or str(root).replace("\\", "/"),
        "stats": {
            "totalFiles": len(scanned_files),
            "totalSymbols": total_symbols,
            "totalLines": sum(f["lines"] for f in scanned_files),
            "totalChars": sum(f["chars"] for f in scanned_files),
        },
        "files": scanned_files,
    }
    save_json(ag_dir / "scan_result.json", result)
    print(f"[scan] OK: {len(scanned_files)} files, {total_symbols} symbols -> {ag_dir / 'scan_result.json'}")


# ---------------------------------------------------------------------------
# SUBCOMMAND: DIFF (bodyHash Delta Filter — 0 LLM tokens)
# ---------------------------------------------------------------------------

def _is_trivial_symbol(sym: Dict[str, Any], trivial_max_loc: int) -> bool:
    name = sym["name"]
    short = name.split(".")[-1]
    loc = sym["loc"]
    if sym.get("httpRoute") or sym["kind"] in ("class", "interface", "type", "enum"):
        return False
    if short == "__init__" and loc <= trivial_max_loc:
        return True
    if not sym.get("exported", True) and loc <= trivial_max_loc:
        return True
    if loc <= 5 and short in (
        "cleanText", "clearSelection", "formatTokenCount", "formatInOutLabel",
        "scrollChatToBottom", "updateFooterTokenIndicator", "greet", "square",
        "calculateSum", "subtract", "multiply", "power"
    ):
        return True
    return False


def cmd_diff(args: argparse.Namespace) -> None:
    root = Path(args.root).resolve()
    ag_dir = root / ".antigravity"
    config = {**DEFAULT_CONFIG, **load_json(ag_dir / "config.json", {})}
    if args.trust_docstrings is not None:
        config["trustDocstrings"] = args.trust_docstrings

    scan_data = load_json(ag_dir / "scan_result.json", None)
    if not scan_data:
        print("[diff] ERROR: .antigravity/scan_result.json not found. Run `scan` first.", file=sys.stderr)
        sys.exit(1)

    cache = load_json(ag_dir / "cache.json", {"schemaVersion": 2, "modules": {}, "symbols": {}})
    # Migrate v1 cache (list of functions) transparently if present
    cached_symbols: Dict[str, Dict[str, Any]] = {}
    if isinstance(cache.get("symbols"), dict):
        cached_symbols = cache["symbols"]
    elif isinstance(cache.get("functions"), list):
        for fn in cache["functions"]:
            fid = f"{fn.get('file', '')}::{fn.get('name', '')}"
            cached_symbols[fid] = {
                "duty": fn.get("duty", ""),
                "bodyHash": fn.get("bodyHash", ""),
                "startLine": fn.get("startLine"),
                "endLine": fn.get("endLine"),
            }
    cached_modules: Dict[str, str] = cache.get("modules", {}) if isinstance(cache.get("modules"), dict) else {}

    trust_doc = bool(config["trustDocstrings"])
    min_doc = int(config["minDocstringChars"])
    trivial_max = int(config["trivialMaxLoc"])

    need_modules: List[str] = []
    need_files: Dict[str, List[Dict[str, Any]]] = defaultdict(list)

    unchanged_count = 0
    auto_shifted_count = 0
    auto_doc_count = 0
    skipped_trivial_count = 0
    seen_modules = set()
    seen_ids = set()

    for fobj in scan_data["files"]:
        mod = fobj["module"]
        seen_modules.add(mod)
        if mod not in cached_modules:
            if mod not in need_modules:
                need_modules.append(mod)

        for sym in fobj["symbols"]:
            sid = sym["id"]
            seen_ids.add(sid)
            prev = cached_symbols.get(sid)

            # 1. Exact bodyHash match -> preserve duty, auto-shift lines (0 LLM tokens!)
            if prev and prev.get("bodyHash") and prev["bodyHash"] == sym["bodyHash"] and prev.get("duty"):
                unchanged_count += 1
                if prev.get("startLine") != sym["startLine"] or prev.get("endLine") != sym["endLine"]:
                    auto_shifted_count += 1
                continue

            # 2. Trivial helper -> skip LLM
            if _is_trivial_symbol(sym, trivial_max):
                skipped_trivial_count += 1
                continue

            # 3. Trust good docstring -> auto-describe (0 LLM tokens!)
            doc = sym.get("docComment", "")
            if trust_doc and len(doc) >= min_doc:
                auto_doc_count += 1
                continue

            # 4. Otherwise needs LLM duty
            need_files[fobj["relativePath"]].append({
                "id": sid,
                "name": sym["name"],
                "kind": sym["kind"],
                "httpRoute": sym.get("httpRoute"),
                "lines": f"L{sym['startLine']}-L{sym['endLine']}",
            })

    deleted_count = len([sid for sid in cached_symbols.keys() if sid not in seen_ids])
    need_symbol_count = sum(len(v) for v in need_files.values())

    plan = {
        "generatedAt": utc_now_iso(),
        "trustDocstrings": trust_doc,
        "summary": {
            "unchanged": unchanged_count,
            "autoLineShifted": auto_shifted_count,
            "autoDocstring": auto_doc_count,
            "skippedTrivial": skipped_trivial_count,
            "deleted": deleted_count,
            "needLLMSymbols": need_symbol_count,
            "needLLMFiles": len(need_files),
            "needLLMModules": len(need_modules),
        },
        "needModules": sorted(need_modules),
        "needFiles": dict(need_files),
    }
    save_json(ag_dir / "need_duty.json", plan)

    print(
        f"[diff] unchanged={unchanged_count} (auto_shifted={auto_shifted_count}), "
        f"auto_doc={auto_doc_count}, trivial_skipped={skipped_trivial_count}, "
        f"deleted={deleted_count} | NEED_LLM: {need_symbol_count} symbols in {len(need_files)} files, {len(need_modules)} modules"
    )
    if need_symbol_count == 0 and len(need_modules) == 0:
        print("NO_LLM_NEEDED")


# ---------------------------------------------------------------------------
# SUBCOMMAND: RENDER (Deterministic 1-Tier / 2-Tier Markdown — 0 LLM tokens)
# ---------------------------------------------------------------------------

def _resolve_internal_edges(files: List[Dict[str, Any]]) -> Tuple[Dict[str, List[str]], Dict[str, int]]:
    """Map each file to internal project files it imports, and compute inDegree."""
    stem_to_rel: Dict[str, str] = {}
    for f in files:
        rel = f["relativePath"]
        no_ext = os.path.splitext(rel)[0]
        stem_to_rel[no_ext] = rel
        stem_to_rel[no_ext.replace("/", ".")] = rel
        stem_to_rel[os.path.basename(no_ext)] = rel
        # Strip leading top folder (e.g., backend/context/rag_engine -> context.rag_engine)
        parts = no_ext.split("/")
        if len(parts) > 1:
            stem_to_rel[".".join(parts[1:])] = rel

    file_edges: Dict[str, List[str]] = {}
    in_degree: Dict[str, int] = defaultdict(int)

    for f in files:
        src = f["relativePath"]
        targets = set()
        for imp in f.get("imports", []):
            norm = imp.lstrip("./").replace("\\", "/")
            norm_no_ext = os.path.splitext(norm)[0]
            cand = (
                stem_to_rel.get(norm_no_ext)
                or stem_to_rel.get(norm)
                or stem_to_rel.get(os.path.basename(norm_no_ext))
            )
            if cand and cand != src:
                targets.add(cand)
        file_edges[src] = sorted(targets)
        for t in targets:
            in_degree[t] += 1

    return file_edges, in_degree


def _format_symbol_bullet(sym: Dict[str, Any], host_root: str, rel_path: str, duty: str) -> str:
    url = f"file:///{host_root.rstrip('/')}/{rel_path}#L{sym['startLine']}-L{sym['endLine']}"
    sig = f"{sym['name']}({sym['parameters']})" if sym["kind"] in ("function", "method", "route") else sym["name"]
    prefix = f"`{sym['httpRoute']}` " if sym.get("httpRoute") else ""
    kind_tag = f"[{sym['kind']}] " if sym["kind"] in ("class", "interface", "type", "enum") else ""
    calls = sym.get("calls") or []
    calls_suffix = f" *(calls: {', '.join(calls[:5])})*" if calls else ""
    if duty:
        return f"- {prefix}{kind_tag}[{sig}]({url}): {duty}{calls_suffix}"
    return f"- {prefix}{kind_tag}[{sig}]({url}){calls_suffix}"


def cmd_render(args: argparse.Namespace) -> None:
    root = Path(args.root).resolve()
    ag_dir = root / ".antigravity"
    config = {**DEFAULT_CONFIG, **load_json(ag_dir / "config.json", {})}
    if args.trust_docstrings is not None:
        config["trustDocstrings"] = args.trust_docstrings

    scan_data = load_json(ag_dir / "scan_result.json", None)
    if not scan_data:
        print("[render] ERROR: .antigravity/scan_result.json not found.", file=sys.stderr)
        sys.exit(1)

    cache = load_json(ag_dir / "cache.json", {"schemaVersion": 2, "scannerEnv": "local", "modules": {}, "symbols": {}})
    old_symbols: Dict[str, Dict[str, Any]] = {}
    if isinstance(cache.get("symbols"), dict):
        old_symbols = cache["symbols"]
    elif isinstance(cache.get("functions"), list):
        for fn in cache["functions"]:
            fid = f"{fn.get('file', '')}::{fn.get('name', '')}"
            old_symbols[fid] = {"duty": fn.get("duty", ""), "bodyHash": fn.get("bodyHash", "")}

    modules_duty: Dict[str, str] = dict(cache.get("modules", {})) if isinstance(cache.get("modules"), dict) else {}
    patch = load_json(ag_dir / "duty_patch.json", {})
    if isinstance(patch.get("modules"), dict):
        modules_duty.update(patch["modules"])
    patch_symbols: Dict[str, str] = patch.get("symbols", {}) if isinstance(patch.get("symbols"), dict) else {}

    trust_doc = bool(config["trustDocstrings"])
    min_doc = int(config["minDocstringChars"])
    host_root = (args.host_root or scan_data.get("hostRoot") or str(root)).replace("\\", "/")

    # Rebuild synchronized cache.json (only live symbols, relative paths)
    new_symbols_cache: Dict[str, Dict[str, Any]] = {}
    for fobj in scan_data["files"]:
        for sym in fobj["symbols"]:
            sid = sym["id"]
            duty = ""
            if sid in patch_symbols and patch_symbols[sid]:
                duty = patch_symbols[sid].strip()
            elif sid in old_symbols and old_symbols[sid].get("duty"):
                duty = old_symbols[sid]["duty"].strip()
            elif trust_doc and len(sym.get("docComment", "")) >= min_doc:
                duty = sym["docComment"].strip()
            elif sym.get("docComment"):
                # Keep short docstring as fallback only if nothing else exists
                duty = sym["docComment"].strip() if len(sym["docComment"]) >= 12 else ""

            new_symbols_cache[sid] = {
                "file": fobj["relativePath"],
                "module": fobj["module"],
                "name": sym["name"],
                "kind": sym["kind"],
                "httpRoute": sym.get("httpRoute"),
                "startLine": sym["startLine"],
                "endLine": sym["endLine"],
                "bodyHash": sym["bodyHash"],
                "duty": duty,
                "lastScanned": utc_now_iso(),
            }

    new_cache = {
        "schemaVersion": 2,
        "scannerEnv": cache.get("scannerEnv", "local"),
        "lastScanned": utc_now_iso(),
        "modules": modules_duty,
        "symbols": new_symbols_cache,
    }
    save_json(ag_dir / "cache.json", new_cache)

    files = scan_data["files"]
    file_edges, in_degree = _resolve_internal_edges(files)
    langs = sorted({f["language"] for f in files})
    total_files = len(files)
    total_symbols = scan_data["stats"]["totalSymbols"]

    use_two_tier = (
        total_files > int(config["twoTierFileThreshold"])
        or total_symbols > int(config["twoTierSymbolThreshold"])
    )

    # Group files by module
    by_mod: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for f in files:
        by_mod[f["module"]].append(f)

    # Collect all HTTP routes
    all_routes: List[Tuple[str, str, Dict[str, Any]]] = []
    for f in files:
        for sym in f["symbols"]:
            if sym.get("httpRoute"):
                all_routes.append((f["relativePath"], new_symbols_cache[sym["id"]]["duty"], sym))

    if not use_two_tier:
        # ---------------- 1-TIER DIAGRAM.md ----------------
        out: List[str] = [
            "# Project Function Diagram",
            "",
            "This diagram represents the functional structure of the project, including APIs, classes, functions, and dependencies.",
            "",
            "## Project Environment",
            f"- **Primary Languages**: {', '.join(langs) if langs else 'Unknown'}",
            f"- **Execution Environment**: `{new_cache['scannerEnv']}`",
            f"- **Scale**: {total_files} files, {total_symbols} symbols (1-Tier Mode)",
            "",
            "```mermaid",
            "classDiagram",
        ]
        for f in files:
            cid = sanitize_mermaid_id(f["relativePath"])
            out.append(f"    class {cid} {{")
            for sym in f["symbols"]:
                if not sym.get("exported", True) and sym["loc"] <= 10:
                    continue
                sig = f"{sym['name']}({sym['parameters']})" if sym["kind"] in ("function", "method", "route") else sym["name"]
                out.append(f"        +{sig}")
            out.append("    }")
        for src, targets in file_edges.items():
            for dst in targets:
                out.append(f"    {sanitize_mermaid_id(src)} --> {sanitize_mermaid_id(dst)} : imports")
        out += ["```", "", "## Function Details", ""]
        for f in files:
            if not f["symbols"]:
                continue
            out.append(f"### {f['relativePath']}")
            for sym in f["symbols"]:
                duty = new_symbols_cache[sym["id"]]["duty"]
                out.append(_format_symbol_bullet(sym, host_root, f["relativePath"], duty))
            out.append("")

        (root / "DIAGRAM.md").write_text("\n".join(out).rstrip() + "\n", encoding="utf-8")
        print(f"[render] OK (1-Tier): wrote {root / 'DIAGRAM.md'}")
    else:
        # ---------------- 2-TIER STATIC MARKDOWN ----------------
        maps_dir = ag_dir / "maps"
        maps_dir.mkdir(parents=True, exist_ok=True)
        # Clean stale map files
        for old_md in maps_dir.glob("*.md"):
            old_md.unlink()

        # Compute module-to-module edges
        file_to_mod = {f["relativePath"]: f["module"] for f in files}
        mod_edges = set()
        for src, targets in file_edges.items():
            ms = file_to_mod.get(src)
            for dst in targets:
                md = file_to_mod.get(dst)
                if ms and md and ms != md:
                    mod_edges.add((ms, md))

        # Write Tier 2: .antigravity/maps/<module>.md
        mod_map_files: Dict[str, str] = {}
        for mod in sorted(by_mod.keys()):
            mod_slug = sanitize_mermaid_id(mod)
            map_rel = f".antigravity/maps/{mod_slug}.md"
            mod_map_files[mod] = map_rel
            mfiles = by_mod[mod]
            m_sym_count = sum(len(f["symbols"]) for f in mfiles)
            m_duty = modules_duty.get(mod, f"Module containing {len(mfiles)} source files.")

            mout: List[str] = [
                f"# Module Map: `{mod}`",
                "",
                f"> {m_duty}",
                f"> Files: {len(mfiles)} | Symbols: {m_sym_count} | Back to [DIAGRAM.md](../../DIAGRAM.md)",
                "",
            ]
            # Internal file edges within module
            internal_edges = [
                (s, d) for f in mfiles for s in [f["relativePath"]]
                for d in file_edges.get(s, []) if file_to_mod.get(d) == mod
            ]
            if internal_edges:
                mout += ["```mermaid", "flowchart LR"]
                for s, d in internal_edges:
                    mout.append(f'    {sanitize_mermaid_id(s)}["{os.path.basename(s)}"] --> {sanitize_mermaid_id(d)}["{os.path.basename(d)}"]')
                mout += ["```", ""]

            for f in mfiles:
                mout.append(f"## {f['relativePath']} ({f['lines']} lines)")
                if not f["symbols"]:
                    mout.append("- *(No top-level functions/classes — constants or script file)*")
                else:
                    for sym in f["symbols"]:
                        duty = new_symbols_cache[sym["id"]]["duty"]
                        mout.append(_format_symbol_bullet(sym, host_root, f["relativePath"], duty))
                mout.append("")

            (root / map_rel).write_text("\n".join(mout).rstrip() + "\n", encoding="utf-8")

        # Write Tier 1: DIAGRAM.md (Architecture Index < 150 lines)
        t1: List[str] = [
            "# Project Architecture & Function Map (Tier 1 Index)",
            "",
            "High-level module architecture, public APIs, core hubs, and links to per-module function maps. Read this index first, then open only the relevant `.antigravity/maps/<module>.md`.",
            "",
            "## Project Environment",
            f"- **Primary Languages**: {', '.join(langs) if langs else 'Unknown'}",
            f"- **Execution Environment**: `{new_cache['scannerEnv']}`",
            f"- **Scale**: {total_files} files, {total_symbols} symbols across {len(by_mod)} modules (2-Tier Static Mode)",
            "",
            "## Module Architecture",
            "```mermaid",
            "flowchart LR",
        ]
        for mod in sorted(by_mod.keys()):
            t1.append(f'    {sanitize_mermaid_id(mod)}["{mod} ({len(by_mod[mod])} files)"]')
        for ms, md in sorted(mod_edges):
            t1.append(f"    {sanitize_mermaid_id(ms)} --> {sanitize_mermaid_id(md)}")
        t1 += ["```", ""]

        if all_routes:
            t1 += ["## Public HTTP / API Endpoints", ""]
            for rel, duty, sym in all_routes:
                url = f"file:///{host_root.rstrip('/')}/{rel}#L{sym['startLine']}-L{sym['endLine']}"
                t1.append(f"- `{sym['httpRoute']}` → [{sym['name']}()]({url}): {duty or sym.get('docComment', '')}")
            t1.append("")

        t1 += ["## Modules Directory (Tier 2 Maps)", ""]
        for mod in sorted(by_mod.keys()):
            mfiles = by_mod[mod]
            msyms = sum(len(f["symbols"]) for f in mfiles)
            m_duty = modules_duty.get(mod, f"Contains: {', '.join(os.path.basename(f['relativePath']) for f in mfiles[:4])}")
            map_url = f"file:///{host_root.rstrip('/')}/{mod_map_files[mod]}"
            t1.append(f"- [**{mod}**]({map_url}) ({len(mfiles)} files, {msyms} symbols): {m_duty}")
        t1.append("")

        # Core shared hubs by inDegree
        hubs = sorted([(deg, f) for f, deg in in_degree.items() if deg > 0], reverse=True)[:8]
        if hubs:
            t1 += ["## Core Shared Hubs (Most Imported)", ""]
            for deg, rel in hubs:
                t1.append(f"- `{rel}` — imported by **{deg}** internal file(s)")
            t1.append("")

        (root / "DIAGRAM.md").write_text("\n".join(t1).rstrip() + "\n", encoding="utf-8")
        print(f"[render] OK (2-Tier): wrote {root / 'DIAGRAM.md'} + {len(mod_map_files)} module maps in {maps_dir}")

    # Clean up transient files
    for tmp in ("duty_patch.json", "need_duty.json"):
        p = ag_dir / tmp
        if p.exists():
            p.unlink()


# ---------------------------------------------------------------------------
# SUBCOMMAND: BENCH (Measure Actual Tokens & Gemini 4 Hydrogen Medium Cost)
# ---------------------------------------------------------------------------

def _calc_hydrogen_cost(base_prompt: int, fresh_ins: List[int], vis_outs: List[int], thinks: List[int]) -> Dict[str, Any]:
    prefix = base_prompt
    fresh_tot = base_prompt
    cached_tot = 0
    vo_tot = 0
    th_tot = 0
    for i in range(len(fresh_ins)):
        if i > 0:
            cached_tot += prefix
        fresh_tot += fresh_ins[i]
        vo_tot += vis_outs[i]
        th_tot += thinks[i]
        prefix += fresh_ins[i] + vis_outs[i]
    out_tot = vo_tot + th_tot
    in_tot = fresh_tot + cached_tot
    cost_cached = (fresh_tot / 1e6) * 1.50 + (cached_tot / 1e6) * 0.075 + (out_tot / 1e6) * 7.50
    cost_nocache = (in_tot / 1e6) * 1.50 + (out_tot / 1e6) * 7.50
    return {
        "turns": len(fresh_ins),
        "freshInput": fresh_tot,
        "cachedInput": cached_tot,
        "totalInput": in_tot,
        "visibleOutput": vo_tot,
        "thinkingOutput": th_tot,
        "totalOutput": out_tot,
        "totalTokens": in_tot + out_tot,
        "costCachedUSD": round(cost_cached, 4),
        "costNoCacheUSD": round(cost_nocache, 4),
    }


def cmd_bench(args: argparse.Namespace) -> None:
    root = Path(args.root).resolve()
    ag_dir = root / ".antigravity"
    scan_data = load_json(ag_dir / "scan_result.json", None)
    if not scan_data:
        print("[bench] ERROR: run `scan` first.", file=sys.stderr)
        sys.exit(1)

    files = scan_data["files"]
    total_files = len(files)
    total_symbols = scan_data["stats"]["totalSymbols"]
    total_code_tok = round(scan_data["stats"]["totalChars"] / 3.6)

    diag_path = root / "DIAGRAM.md"
    diag_tok = round(len(diag_path.read_text(encoding="utf-8")) / 3.6) if diag_path.exists() else 0
    maps_dir = ag_dir / "maps"
    map_toks = [round(len(p.read_text(encoding="utf-8")) / 3.6) for p in maps_dir.glob("*.md")] if maps_dir.exists() else []
    avg_map_tok = round(sum(map_toks) / len(map_toks)) if map_toks else 0

    # Estimate v1 parallel baseline vs v2 Mode A on THIS codebase
    read_turns_v1 = max(1, (total_symbols + 9) // 10)
    per_turn_in_v1 = round((total_code_tok * 0.72 + total_symbols * 65) / read_turns_v1)
    est_cache_tok = total_symbols * 100
    est_diag_v1_tok = total_symbols * 95
    v1_create = _calc_hydrogen_cost(
        10000,
        [200, 500, 1000, total_symbols * 64] + [per_turn_in_v1] * read_turns_v1 + [100, 100],
        [100, 200, 1950, 300] + [260] * read_turns_v1 + [est_cache_tok, est_diag_v1_tok],
        [300, 450, 800, 500] + [450] * read_turns_v1 + [1000, 1000],
    )

    batch_turns_v2 = max(1, (total_files + 6) // 7)
    per_turn_in_v2 = round(total_code_tok / batch_turns_v2)
    non_trivial = sum(1 for f in files for s in f["symbols"] if not _is_trivial_symbol(s, 10))
    mods = len({f["module"] for f in files})
    patch_tok = (non_trivial + mods) * 32
    v2_create = _calc_hydrogen_cost(
        10000,
        [200, 1500] + [per_turn_in_v2] * batch_turns_v2 + [300],
        [100, 200] + [220] * batch_turns_v2 + [patch_tok + 250],
        [300, 450] + [500] * batch_turns_v2 + [1000],
    )

    report = {
        "measuredAt": utc_now_iso(),
        "model": "gemini-4-hydrogen (medium)",
        "codebase": scan_data["stats"],
        "artifacts": {
            "diagramTokens": diag_tok,
            "tier2MapCount": len(map_toks),
            "avgTier2MapTokens": avg_map_tok,
            "coldStartTokens": diag_tok + avg_map_tok if map_toks else diag_tok,
        },
        "createComparison": {
            "v1ParallelBaseline": v1_create,
            "v2ImprovedModeA": v2_create,
            "costSavingsPct": round((1 - v2_create["costCachedUSD"] / max(0.0001, v1_create["costCachedUSD"])) * 100, 1),
            "outputSavingsPct": round((1 - v2_create["totalOutput"] / max(1, v1_create["totalOutput"])) * 100, 1),
        },
    }
    save_json(ag_dir / "benchmark_report.json", report)
    print(json.dumps(report, indent=2, ensure_ascii=False))


def main() -> None:
    parser = argparse.ArgumentParser(description="Antigravity Function Mapper v2 Engine (Python)")
    sub = parser.add_subparsers(dest="command", required=True)

    for name in ("scan", "diff", "render", "bench"):
        p = sub.add_parser(name)
        p.add_argument("--root", default=".", help="Project root directory")
        if name in ("scan", "render"):
            p.add_argument("--host-root", default="", help="Host path prefix for clickable links (useful in Docker)")
        if name == "scan":
            p.add_argument("--extra-root", action="append", default=[], help="Extra root dir in format <path>:<prefix>")
        if name in ("diff", "render"):
            p.add_argument("--trust-docstrings", type=lambda x: x.lower() == "true", default=None)

    args = parser.parse_args()
    {"scan": cmd_scan, "diff": cmd_diff, "render": cmd_render, "bench": cmd_bench}[args.command](args)


if __name__ == "__main__":
    main()
