"""Strict structural parser and best-practice linter for a TMDL semantic model folder.

Two layers, one exit code:

1. Structure. Every .tmdl file is parsed with the indentation and delimiter rules of the TMDL
   specification (tabs only, `:` for properties, `=` for expressions, object keywords, quoting).
   References are resolved: `ref` lines, relationship columns, sortByColumn, hierarchy levels,
   table/column/measure references inside DAX, user-defined functions, role table permissions,
   partitions, and the PBIP/PBISM/PBIR JSON siblings.
2. Best practice. A subset of the Best Practice Analyzer rules published in
   github.com/microsoft/Analysis-Services (BestPracticeRules/BPARules.json), under their exact
   official names.

Usage:  python scripts/tmdl_lint.py powerbi/Thornvale.SemanticModel/definition [--json out.json]
Exit code 1 when any violation is found.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable

# --------------------------------------------------------------------------------------
# Grammar tables
# --------------------------------------------------------------------------------------

OBJECT_KEYWORDS = {
    "database", "model", "table", "column", "measure", "partition", "hierarchy", "level", "relationship",
    "role", "tablePermission", "expression", "function", "calculationItem", "annotation", "ref", "perspective",
    "culture", "dataSource", "kpi", "calculationGroup", "columnPermission",
}
BARE_OBJECTS = {"calculationGroup"}  # objects declared without a name

PROPERTIES: dict[str, set[str]] = {
    "database": {"compatibilityLevel", "name", "description"},
    "model": {"culture", "defaultPowerBIDataSourceVersion", "discourageImplicitMeasures", "sourceQueryCulture",
              "defaultMeasure", "description", "selectionExpressionBehavior", "defaultMode"},
    "table": {"isHidden", "dataCategory", "lineageTag", "description", "isPrivate", "excludeFromModelRefresh",
              "showAsVariationsOnly", "sourceLineageTag"},
    "column": {"dataType", "isKey", "isHidden", "formatString", "dataCategory", "lineageTag", "summarizeBy",
               "sourceColumn", "sortByColumn", "isDataTypeInferred", "isNameInferred", "displayFolder",
               "description", "isAvailableInMdx", "isUnique", "isNullable", "sourceLineageTag", "type"},
    "measure": {"formatString", "displayFolder", "lineageTag", "isHidden", "description", "dataCategory",
                "formatStringDefinition", "isSimpleMeasure", "sourceLineageTag"},
    "partition": {"mode", "source", "queryGroup", "dataView", "description"},
    "hierarchy": {"lineageTag", "isHidden", "displayFolder", "description"},
    "level": {"column", "lineageTag", "ordinal", "description"},
    "relationship": {"fromColumn", "toColumn", "isActive", "crossFilteringBehavior", "joinOnDateBehavior",
                     "relyOnReferentialIntegrity", "securityFilteringBehavior", "fromCardinality", "toCardinality"},
    "role": {"modelPermission", "description"},
    "tablePermission": set(),
    "expression": {"lineageTag", "queryGroup", "description", "sourceLineageTag"},
    "function": {"lineageTag", "description", "isHidden"},
    "calculationGroup": {"precedence", "description", "multipleOrEmptySelectionExpression", "noSelectionExpression"},
    "calculationItem": {"ordinal", "formatStringDefinition", "description"},
    "annotation": set(),
    "ref": set(),
}
ENUMS = {
    "dataType": {"string", "int64", "decimal", "double", "dateTime", "boolean", "binary", "variant"},
    "summarizeBy": {"none", "sum", "min", "max", "count", "average", "distinctCount", "default"},
    "mode": {"import", "directQuery", "dual", "directLake"},
    "modelPermission": {"read", "readRefresh", "refresh", "administrator", "none"},
    "crossFilteringBehavior": {"oneDirection", "bothDirections", "automatic"},
}
NUMERIC_TYPES = {"int64", "decimal", "double"}
REF_KINDS = {"table", "role", "culture", "perspective", "expression", "function"}

# --------------------------------------------------------------------------------------
# Data model
# --------------------------------------------------------------------------------------


@dataclass
class Violation:
    rule: str
    message: str
    file: str = ""
    line: int = 0
    kind: str = "bpa"  # "structure" or "bpa"

    def format(self) -> str:
        loc = f"{self.file}:{self.line}" if self.file else "<model>"
        return f"{loc}: [{self.rule}] {self.message}"


@dataclass
class Node:
    kind: str
    name: str
    file: str
    line: int
    depth: int
    expression: str | None = None
    description: str = ""
    props: dict[str, str] = field(default_factory=dict)
    prop_lines: dict[str, int] = field(default_factory=dict)
    flags: set[str] = field(default_factory=set)
    children: list["Node"] = field(default_factory=list)
    parent: "Node | None" = None

    def prop(self, key: str, default: str | None = None) -> str | None:
        return self.props.get(key, default)

    def has(self, key: str) -> bool:
        return key in self.props or key in self.flags

    def bool_prop(self, key: str) -> bool:
        if key in self.flags:
            return True
        return self.props.get(key, "false").lower() == "true"

    def kids(self, kind: str) -> list["Node"]:
        return [c for c in self.children if c.kind == kind]


class TmdlParseError(Exception):
    pass


def split_name(text: str, stop_dot: bool = False) -> tuple[str, str]:
    """Read one (possibly single-quoted) TMDL name from the start of text; return (name, rest)."""
    text = text.lstrip()
    if text.startswith("'"):
        i, out = 1, []
        while i < len(text):
            if text[i] == "'":
                if i + 1 < len(text) and text[i + 1] == "'":
                    out.append("'")
                    i += 2
                    continue
                return "".join(out), text[i + 1:]
            out.append(text[i])
            i += 1
        raise TmdlParseError("unterminated quoted name")
    m = re.match(r"[^\s=:.]+" if stop_dot else r"[^\s=:]+", text)
    if not m:
        raise TmdlParseError("missing object name")
    return m.group(0), text[m.end():]


def split_qualified(text: str) -> tuple[str, str]:
    """Split Table.Column where either side may be single-quoted."""
    table, rest = split_name(text, stop_dot=True)
    rest = rest.strip()
    if not rest.startswith("."):
        raise TmdlParseError(f"expected Table.Column, got {text!r}")
    column, tail = split_name(rest[1:], stop_dot=True)
    if tail.strip():
        raise TmdlParseError(f"unexpected trailing text in {text!r}")
    return table, column


def ref_name(value: str) -> str:
    """Name used by reference properties such as sortByColumn: bare or single-quoted."""
    value = value.strip()
    return split_name(value)[0] if value.startswith("'") else value


def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == '"' and value[-1] == '"':
        return value[1:-1].replace('""', '"')
    return value


# --------------------------------------------------------------------------------------
# Parser
# --------------------------------------------------------------------------------------

PROP_RE = re.compile(r"^([A-Za-z][A-Za-z0-9]*)\s*:\s*(.*)$")
EXPR_PROP_RE = re.compile(r"^([A-Za-z][A-Za-z0-9]*)\s*=\s*(.*)$")
FLAG_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
OBJ_RE = re.compile(r"^([A-Za-z]+)\s+(.+)$")


def parse_tmdl(text: str, file: str) -> tuple[list[Node], list[Violation]]:
    problems: list[Violation] = []
    roots: list[Node] = []
    lines = text.split("\n")
    stack: list[Node] = []
    pending_desc: list[str] = []
    i = 0

    def bad(msg: str, line_no: int) -> None:
        problems.append(Violation("TMDL syntax", msg, file, line_no, "structure"))

    def collect_expression(start: int, threshold: int) -> tuple[str, int]:
        """Collect continuation lines at depth >= threshold; return (text, next index)."""
        out: list[str] = []
        j = start
        while j < len(lines):
            raw = lines[j]
            if not raw.strip():
                # blank lines belong to the expression only if more expression follows
                k = j
                while k < len(lines) and not lines[k].strip():
                    k += 1
                if k < len(lines) and len(lines[k]) - len(lines[k].lstrip("\t")) >= threshold and lines[k].strip():
                    out.extend([""] * (k - j))
                    j = k
                    continue
                break
            d = len(raw) - len(raw.lstrip("\t"))
            if d < threshold:
                break
            out.append(raw[threshold:])
            j += 1
        return "\n".join(out).strip("\n"), j

    while i < len(lines):
        raw = lines[i].rstrip("\r")
        lines[i] = raw
        line_no = i + 1
        if not raw.strip():
            i += 1
            continue
        if raw.startswith(" ") or re.match(r"^\t* +\S", raw):
            bad("indentation must use tabs only", line_no)
            i += 1
            continue
        depth = len(raw) - len(raw.lstrip("\t"))
        body = raw.strip()

        if body.startswith("///"):
            pending_desc.append(body[3:].strip())
            i += 1
            continue

        # find parent
        while stack and stack[-1].depth >= depth:
            stack.pop()
        parent = stack[-1] if stack else None
        if parent is None and depth > 0:
            bad(f"unexpected indentation at depth {depth} with no parent object", line_no)
            i += 1
            continue

        if body.startswith("```"):
            bad("stray code fence", line_no)
            i += 1
            continue

        m = OBJ_RE.match(body)
        is_object = False
        kw = ""
        rest = ""
        if m and m.group(1) in OBJECT_KEYWORDS and not PROP_RE.match(body):
            is_object, kw, rest = True, m.group(1), m.group(2)
        elif body in BARE_OBJECTS:
            is_object, kw, rest = True, body, ""
        # a property like `column: Year` never matches OBJ_RE because of the colon

        if is_object:
            try:
                node = build_object(kw, rest, file, line_no, depth)
            except TmdlParseError as exc:
                bad(f"{kw}: {exc}", line_no)
                i += 1
                continue
            node.description = " ".join(pending_desc)
            pending_desc = []
            # default-property expression
            expr_text = node.expression
            if expr_text is not None:
                if expr_text == "":
                    text_expr, j = collect_expression(i + 1, depth + 2)
                    node.expression = text_expr
                    i = j - 1
                    if not text_expr:
                        bad(f"{kw} '{node.name}' has an empty expression", line_no)
                elif expr_text.startswith("```"):
                    j = i + 1
                    block: list[str] = []
                    while j < len(lines) and lines[j].strip() != "```":
                        block.append(lines[j])
                        j += 1
                    if j >= len(lines):
                        bad("unterminated ``` expression block", line_no)
                    node.expression = "\n".join(block)
                    i = j
            if parent is not None:
                node.parent = parent
                parent.children.append(node)
            else:
                roots.append(node)
            stack.append(node)
            i += 1
            continue

        # properties of the current parent
        if pending_desc:
            bad("description (///) must directly precede an object declaration", line_no)
            pending_desc = []
        assert parent is not None
        pm = PROP_RE.match(body)
        em = EXPR_PROP_RE.match(body)
        if pm:
            key, value = pm.group(1), pm.group(2).strip()
            check_property(parent, key, value, file, line_no, problems)
            parent.props[key] = unquote(value)
            parent.prop_lines[key] = line_no
        elif em:
            key, value = em.group(1), em.group(2)
            allowed = PROPERTIES.get(parent.kind, set())
            if key not in allowed:
                bad(f"unknown expression property '{key}' on {parent.kind}", line_no)
            if value.strip() == "":
                text_expr, j = collect_expression(i + 1, depth + 1)
                parent.props[key] = text_expr
                i = j - 1
            elif value.strip().startswith("```"):
                j = i + 1
                block = []
                while j < len(lines) and lines[j].strip() != "```":
                    block.append(lines[j])
                    j += 1
                parent.props[key] = "\n".join(block)
                i = j
            else:
                parent.props[key] = value.strip()
            parent.prop_lines[key] = line_no
        elif FLAG_RE.match(body):
            allowed = PROPERTIES.get(parent.kind, set())
            if body not in allowed:
                bad(f"unknown flag '{body}' on {parent.kind}", line_no)
            parent.flags.add(body)
        else:
            bad(f"cannot parse line: {body[:70]!r}", line_no)
        i += 1

    if pending_desc:
        bad("dangling description (///) at end of file", len(lines))
    return roots, problems


def build_object(kw: str, rest: str, file: str, line_no: int, depth: int) -> Node:
    expr: str | None = None
    if kw in BARE_OBJECTS:
        return Node(kw, "", file, line_no, depth)
    if kw == "ref":
        ref_kind, tail = split_name(rest)
        if ref_kind not in REF_KINDS:
            raise TmdlParseError(f"unknown ref kind '{ref_kind}'")
        name, tail2 = split_name(tail)
        if tail2.strip():
            raise TmdlParseError("unexpected text after ref name")
        n = Node("ref", name, file, line_no, depth)
        n.props["refKind"] = ref_kind
        return n
    name, tail = split_name(rest)
    tail = tail.strip()
    if kw == "annotation":
        if not tail.startswith("="):
            raise TmdlParseError("annotation needs '= value'")
        n = Node(kw, name, file, line_no, depth)
        n.props["value"] = tail[1:].strip()
        return n
    if tail:
        if not tail.startswith("="):
            raise TmdlParseError(f"unexpected text after name: {tail[:40]!r}")
        expr = tail[1:].strip()
    elif kw in {"measure", "calculationItem", "function", "tablePermission", "expression"}:
        expr = None
    n = Node(kw, name, file, line_no, depth, expression=expr)
    if kw == "partition" and expr is not None:
        n.props["sourceType"] = expr
        n.expression = None
    # names with a trailing "=" and nothing else (multi-line default expression)
    if kw in {"measure", "calculationItem", "function", "tablePermission", "expression"} and tail == "=":
        n.expression = ""
    return n


def check_property(parent: Node, key: str, value: str, file: str, line_no: int, problems: list[Violation]) -> None:
    allowed = PROPERTIES.get(parent.kind)
    if allowed is None or key not in allowed:
        problems.append(Violation("TMDL syntax", f"unknown property '{key}' on {parent.kind}", file, line_no, "structure"))
        return
    if key in ENUMS and unquote(value) not in ENUMS[key]:
        problems.append(Violation("TMDL syntax", f"invalid value '{value}' for {key}", file, line_no, "structure"))
    if key in {"precedence", "ordinal", "compatibilityLevel"} and not re.fullmatch(r"-?\d+", value):
        problems.append(Violation("TMDL syntax", f"{key} must be an integer", file, line_no, "structure"))
    if key == "lineageTag" and not re.fullmatch(r"[0-9a-fA-F-]{36}", value):
        problems.append(Violation("TMDL syntax", "lineageTag must be a GUID", file, line_no, "structure"))


# --------------------------------------------------------------------------------------
# Semantic model assembled from the parse
# --------------------------------------------------------------------------------------


@dataclass
class Model:
    root: Path
    nodes: list[Node] = field(default_factory=list)
    tables: dict[str, Node] = field(default_factory=dict)
    relationships: list[Node] = field(default_factory=list)
    roles: dict[str, Node] = field(default_factory=dict)
    expressions: dict[str, Node] = field(default_factory=dict)
    functions: dict[str, Node] = field(default_factory=dict)
    model: Node | None = None
    database: Node | None = None
    annotations: dict[str, str] = field(default_factory=dict)
    structure: list[Violation] = field(default_factory=list)
    files: list[str] = field(default_factory=list)

    def columns(self, table: str) -> dict[str, Node]:
        return {c.name: c for c in self.tables[table].kids("column")} if table in self.tables else {}

    def measures(self, table: str) -> dict[str, Node]:
        return {c.name: c for c in self.tables[table].kids("measure")} if table in self.tables else {}

    def all_measures(self) -> dict[str, tuple[str, Node]]:
        out: dict[str, tuple[str, Node]] = {}
        for t, node in self.tables.items():
            for m in node.kids("measure"):
                out[m.name] = (t, m)
        return out

    def relationship_ends(self) -> list[tuple[Node, tuple[str, str], tuple[str, str]]]:
        out = []
        for r in self.relationships:
            try:
                out.append((r, split_qualified(r.props.get("fromColumn", "")), split_qualified(r.props.get("toColumn", ""))))
            except TmdlParseError:
                continue
        return out


def load_model(folder: Path) -> Model:
    model = Model(root=folder)
    if not folder.is_dir():
        model.structure.append(Violation("Folder", f"{folder} is not a directory", "", 0, "structure"))
        return model
    for path in sorted(folder.rglob("*.tmdl")):
        rel = path.relative_to(folder).as_posix()
        model.files.append(rel)
        raw = path.read_bytes()
        if raw.startswith(b"\xef\xbb\xbf"):
            model.structure.append(Violation("Encoding", "TMDL files must be UTF-8 without BOM", rel, 1, "structure"))
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            model.structure.append(Violation("Encoding", "file is not valid UTF-8", rel, 1, "structure"))
            continue
        nodes, problems = parse_tmdl(text.replace("\r\n", "\n"), rel)
        model.structure.extend(problems)
        model.nodes.extend(nodes)
    for n in model.nodes:
        register(model, n)
    return model


def register(model: Model, n: Node) -> None:
    def dup(bucket: dict, kind: str) -> None:
        if n.name in bucket:
            model.structure.append(Violation("Duplicate object", f"{kind} '{n.name}' is declared twice", n.file, n.line, "structure"))
        bucket[n.name] = n

    if n.kind == "table":
        dup(model.tables, "table")
    elif n.kind == "relationship":
        model.relationships.append(n)
    elif n.kind == "role":
        dup(model.roles, "role")
    elif n.kind == "expression":
        dup(model.expressions, "expression")
    elif n.kind == "function":
        dup(model.functions, "function")
    elif n.kind == "model":
        model.model = n
    elif n.kind == "database":
        model.database = n
    elif n.kind == "annotation":
        model.annotations[n.name] = n.props.get("value", "")


# --------------------------------------------------------------------------------------
# DAX reference extraction
# --------------------------------------------------------------------------------------

STRING_RE = re.compile(r'"(?:[^"]|"")*"')
QUALIFIED_RE = re.compile(r"(?:'((?:[^']|'')+)'|\b([A-Za-z_][A-Za-z0-9_]*))\[((?:[^\]]|\]\])+)\]")
UNQUALIFIED_RE = re.compile(r"(?<![\w'\]])\[((?:[^\]]|\]\])+)\]")
CALL_RE = re.compile(r"\b([A-Za-z_][A-Za-z0-9_]*(?:\.[A-Za-z_][A-Za-z0-9_]*)+)\s*\(")


def strip_dax(expr: str) -> str:
    expr = STRING_RE.sub('""', expr)
    expr = re.sub(r"/\*.*?\*/", " ", expr, flags=re.S)
    expr = re.sub(r"//[^\n]*", " ", expr)
    expr = re.sub(r"(?m)--[^\n]*", " ", expr)
    return expr


@dataclass
class DaxRefs:
    qualified: list[tuple[str, str]]
    unqualified: list[str]
    calls: list[str]


def dax_refs(expr: str) -> DaxRefs:
    clean = strip_dax(expr)
    qualified: list[tuple[str, str]] = []
    for m in QUALIFIED_RE.finditer(clean):
        table = (m.group(1) or m.group(2)).replace("''", "'")
        qualified.append((table, m.group(3).replace("]]", "]")))
    remainder = QUALIFIED_RE.sub(" ", clean)
    unq = [m.group(1).replace("]]", "]") for m in UNQUALIFIED_RE.finditer(remainder)]
    return DaxRefs(qualified, unq, CALL_RE.findall(clean))


def dax_nodes(model: Model) -> Iterable[tuple[str, Node, str]]:
    """Yield (what, node, expression) for each DAX-bearing object."""
    for tname, t in model.tables.items():
        for m in t.kids("measure"):
            yield "measure", m, m.expression or ""
        for c in t.kids("column"):
            if c.expression:
                yield "calculated column", c, c.expression
        for cg in t.kids("calculationGroup"):
            for ci in cg.kids("calculationItem"):
                yield "calculation item", ci, ci.expression or ""
    for role in model.roles.values():
        for tp in role.kids("tablePermission"):
            yield "table permission", tp, tp.expression or ""
    for fn in model.functions.values():
        yield "function", fn, fn.expression or ""


# --------------------------------------------------------------------------------------
# Structural checks
# --------------------------------------------------------------------------------------


def structure_checks(model: Model) -> list[Violation]:
    out: list[Violation] = []

    def v(rule: str, msg: str, node: Node | None = None) -> None:
        out.append(Violation(rule, msg, node.file if node else "", node.line if node else 0, "structure"))

    if model.database is None:
        v("Structure", "database.tmdl with a database object is missing")
    elif not model.database.props.get("compatibilityLevel"):
        v("Structure", "database needs compatibilityLevel", model.database)
    if model.model is None:
        v("Structure", "model.tmdl with a model object is missing")

    # ref lines resolve
    refs = [n for n in model.nodes if n.kind == "ref"]
    buckets = {"table": model.tables, "role": model.roles, "expression": model.expressions, "function": model.functions}
    for r in refs:
        kind = r.props["refKind"]
        if kind in buckets and r.name not in buckets[kind]:
            v("Unresolved reference", f"ref {kind} '{r.name}' has no definition", r)
    ref_tables = {r.name for r in refs if r.props["refKind"] == "table"}
    for t in model.tables.values():
        if ref_tables and t.name not in ref_tables:
            v("Unresolved reference", f"table '{t.name}' is not listed with `ref table` in model.tmdl", t)

    # tables
    measure_names: dict[str, Node] = {}
    for tname, t in model.tables.items():
        cols = {}
        for c in t.kids("column"):
            if c.name in cols:
                v("Duplicate object", f"column '{c.name}' declared twice in table '{tname}'", c)
            cols[c.name] = c
        for m in t.kids("measure"):
            if m.name in measure_names:
                v("Duplicate object", f"measure '{m.name}' exists in more than one table", m)
            if m.name in cols:
                v("Duplicate object", f"measure '{m.name}' collides with a column of '{tname}'", m)
            measure_names[m.name] = m
            if not m.expression:
                v("Measure expression", f"measure '{m.name}' has no expression", m)
        is_calc_group = bool(t.kids("calculationGroup"))
        parts = t.kids("partition")
        if not parts:
            v("Partition", f"table '{tname}' has no partition", t)
        for p in parts:
            stype = p.props.get("sourceType", "")
            if is_calc_group:
                if stype != "calculationGroup":
                    v("Partition", f"calculation group '{tname}' needs a calculationGroup partition", p)
                continue
            if stype != "m":
                v("Partition", f"partition '{p.name}' must use `= m` with an M source", p)
            src = p.props.get("source", "")
            if "let" not in src or "in" not in src:
                v("Partition", f"partition '{p.name}' needs an M `let ... in` source", p)
            if p.props.get("mode") is None:
                v("Partition", f"partition '{p.name}' needs `mode`", p)
            for param in re.findall(r"\b(ExportFolder)\b", src):
                if param not in model.expressions:
                    v("Unresolved reference", f"partition '{p.name}' uses undefined parameter {param}", p)
        for c in t.kids("column"):
            if "sortByColumn" in c.props and ref_name(c.props["sortByColumn"]) not in cols:
                v("Unresolved reference", f"sortByColumn '{c.props['sortByColumn']}' not found in '{tname}'", c)
            if c.props.get("dataType") is None and not is_calc_group:
                v("Structure", f"column '{c.name}' needs dataType", c)
        for h in t.kids("hierarchy"):
            for lvl in h.kids("level"):
                if ref_name(lvl.props.get("column", "")) not in cols:
                    v("Unresolved reference", f"hierarchy level column '{lvl.props.get('column')}' not found in '{tname}'", lvl)
        if sum(1 for c in t.kids("column") if c.has("isKey")) > 1:
            v("Structure", f"table '{tname}' marks more than one column as isKey", t)
        for cg in t.kids("calculationGroup"):
            if not any(c.props.get("sourceColumn") == "Name" for c in t.kids("column")):
                v("Structure", f"calculation group '{tname}' needs a column with sourceColumn: Name", t)
            ords = [ci.props.get("ordinal") for ci in cg.kids("calculationItem")]
            if len(set(ords)) != len(ords):
                v("Structure", f"calculation items in '{tname}' share an ordinal", cg)
            if model.model and not model.model.has("discourageImplicitMeasures"):
                v("Structure", "calculation groups require `discourageImplicitMeasures` on the model", model.model)

    # relationships
    seen_pairs: set[tuple] = set()
    for r in model.relationships:
        try:
            frm = split_qualified(r.props.get("fromColumn", ""))
            to = split_qualified(r.props.get("toColumn", ""))
        except TmdlParseError as exc:
            v("Relationship", f"relationship {r.name}: {exc}", r)
            continue
        for end, label in ((frm, "fromColumn"), (to, "toColumn")):
            if end[0] not in model.tables:
                v("Unresolved reference", f"relationship {r.name}: {label} table '{end[0]}' not found", r)
            elif end[1] not in model.columns(end[0]):
                v("Unresolved reference", f"relationship {r.name}: {label} column '{end[0]}.{end[1]}' not found", r)
        pair = (frm, to)
        if pair in seen_pairs:
            v("Relationship", f"relationship {r.name} duplicates another between the same columns", r)
        seen_pairs.add(pair)
    active_pairs: dict[frozenset, Node] = {}
    for r, frm, to in model.relationship_ends():
        if r.props.get("isActive", "true").lower() == "false":
            continue
        key = frozenset((frm[0], to[0]))
        if key in active_pairs:
            v("Relationship", f"two active relationships connect {frm[0]} and {to[0]} (ambiguous path)", r)
        active_pairs[key] = r

    # DAX references
    functions = set(model.functions)
    for what, node, expr in dax_nodes(model):
        refs_ = dax_refs(expr)
        for table, member in refs_.qualified:
            if table not in model.tables:
                v("Unresolved reference", f"{what} '{node.name}' references unknown table '{table}'", node)
            elif member not in model.columns(table) and member not in model.measures(table):
                v("Unresolved reference", f"{what} '{node.name}' references unknown column or measure '{table}[{member}]'", node)
        for member in refs_.unqualified:
            if member not in measure_names and not any(member in model.columns(t) for t in model.tables):
                v("Unresolved reference", f"{what} '{node.name}' references unknown [{member}]", node)
        for call in refs_.calls:
            if call not in functions:
                v("Unresolved reference", f"{what} '{node.name}' calls undefined function {call}", node)
        if what != "function" and not expr.strip():
            v("Structure", f"{what} '{node.name}' has an empty expression", node)

    # roles
    for rname, role in model.roles.items():
        if "modelPermission" not in role.props:
            v("Structure", f"role '{rname}' needs modelPermission", role)
        for tp in role.kids("tablePermission"):
            if tp.name not in model.tables:
                v("Unresolved reference", f"role '{rname}' filters unknown table '{tp.name}'", tp)
            elif not tp.expression:
                v("Structure", f"tablePermission '{tp.name}' in role '{rname}' has no filter expression", tp)
    out.extend(check_json_siblings(model))
    return out


def check_json_siblings(model: Model) -> list[Violation]:
    """definition.pbism next to the definition folder, plus the .pbip and report pointers."""
    out: list[Violation] = []
    sm_dir = model.root.parent if model.root.name == "definition" else model.root
    pbism = sm_dir / "definition.pbism"
    if model.root.name == "definition":
        if not pbism.exists():
            out.append(Violation("PBIP", "definition.pbism is missing next to the definition folder", "definition.pbism", 0, "structure"))
        else:
            try:
                data = json.loads(pbism.read_text(encoding="utf-8"))
                if "$schema" not in data or "version" not in data:
                    out.append(Violation("PBIP", "definition.pbism needs $schema and version", "definition.pbism", 1, "structure"))
                elif not re.fullmatch(r"\d+\.\d+", str(data["version"])) or float(data["version"]) < 4.0:
                    out.append(Violation("PBIP", "definition.pbism version must be 4.0 or above to store TMDL", "definition.pbism", 1, "structure"))
                if "definitionProperties" not in data.get("$schema", ""):
                    out.append(Violation("PBIP", "definition.pbism $schema is not the definitionProperties schema", "definition.pbism", 1, "structure"))
            except json.JSONDecodeError as exc:
                out.append(Violation("PBIP", f"definition.pbism is not valid JSON: {exc}", "definition.pbism", 1, "structure"))
        project_dir = sm_dir.parent
        for pbip in project_dir.glob("*.pbip"):
            try:
                data = json.loads(pbip.read_text(encoding="utf-8"))
                for art in data.get("artifacts", []):
                    path = art.get("report", {}).get("path")
                    if path and not (project_dir / path).exists():
                        out.append(Violation("PBIP", f"{pbip.name} points at missing report folder '{path}'", pbip.name, 1, "structure"))
            except json.JSONDecodeError as exc:
                out.append(Violation("PBIP", f"{pbip.name} is not valid JSON: {exc}", pbip.name, 1, "structure"))
        for pbir in project_dir.glob("*.Report/definition.pbir"):
            try:
                data = json.loads(pbir.read_text(encoding="utf-8"))
                by_path = data.get("datasetReference", {}).get("byPath", {}).get("path")
                if by_path and not (pbir.parent / by_path).resolve().exists():
                    out.append(Violation("PBIP", f"{pbir.parent.name}/definition.pbir points at missing model '{by_path}'", f"{pbir.parent.name}/definition.pbir", 1, "structure"))
            except json.JSONDecodeError as exc:
                out.append(Violation("PBIP", f"{pbir} is not valid JSON: {exc}", str(pbir.name), 1, "structure"))
    return out


# --------------------------------------------------------------------------------------
# Best Practice Analyzer rules (official names)
# --------------------------------------------------------------------------------------


@dataclass
class Rule:
    name: str
    check: Callable[[Model], list[Violation]]


def bpa(rule: str, msg: str, node: Node | None = None) -> Violation:
    return Violation(rule, msg, node.file if node else "", node.line if node else 0, "bpa")


def is_hidden(model: Model, table: Node, col: Node | None = None) -> bool:
    return table.bool_prop("isHidden") or bool(col and col.bool_prop("isHidden"))


def many_side_columns(model: Model) -> set[tuple[str, str]]:
    return {frm for _, frm, _ in model.relationship_ends()}


def one_side_columns(model: Model) -> set[tuple[str, str]]:
    return {to for _, _, to in model.relationship_ends()}


def r_format_string(model: Model) -> list[Violation]:
    rule = "[Formatting] Provide format string for measures"
    return [bpa(rule, f"measure '{m.name}' has no formatString", m)
            for t in model.tables.values() for m in t.kids("measure") if not m.has("formatString")]


def r_no_description(model: Model) -> list[Violation]:
    rule = "[Maintenance] Visible objects with no description"
    out = []
    for t in model.tables.values():
        if not t.bool_prop("isHidden") and not t.description:
            out.append(bpa(rule, f"table '{t.name}' has no description", t))
        for m in t.kids("measure"):
            if not m.bool_prop("isHidden") and not m.description:
                out.append(bpa(rule, f"measure '{m.name}' has no description", m))
        for c in t.kids("column"):
            if not c.bool_prop("isHidden") and not t.bool_prop("isHidden") and not c.description:
                out.append(bpa(rule, f"column '{t.name}[{c.name}]' has no description", c))
        for cg in t.kids("calculationGroup"):
            if not t.description:
                out.append(bpa(rule, f"calculation group '{t.name}' has no description", t))
    return out


def r_hide_fk(model: Model) -> list[Violation]:
    rule = "[Formatting] Hide foreign keys"
    out = []
    for tname, cname in many_side_columns(model):
        col = model.columns(tname).get(cname)
        if col is not None and not (col.bool_prop("isHidden") or model.tables[tname].bool_prop("isHidden")):
            out.append(bpa(rule, f"foreign key '{tname}[{cname}]' is visible", col))
    return out


def r_do_not_summarize(model: Model) -> list[Violation]:
    rule = "[Formatting] Do not summarize numeric columns"
    out = []
    for t in model.tables.values():
        for c in t.kids("column"):
            if c.props.get("dataType") in NUMERIC_TYPES and c.props.get("summarizeBy", "default") != "none":
                out.append(bpa(rule, f"numeric column '{t.name}[{c.name}]' is summarized ({c.props.get('summarizeBy', 'default')})", c))
    return out


def r_bidirectional(model: Model) -> list[Violation]:
    rule = "[Performance] Avoid excessive bi-directional or many-to-many relationships"
    out = []
    for r in model.relationships:
        if r.props.get("crossFilteringBehavior") == "bothDirections":
            out.append(bpa(rule, f"relationship {r.name} filters in both directions", r))
        if r.props.get("fromCardinality") == "many" and r.props.get("toCardinality") == "many":
            out.append(bpa(rule, f"relationship {r.name} is many-to-many", r))
    return out


def r_date_table(model: Model) -> list[Violation]:
    rule = "[Performance] Date/calendar tables should be marked as a date table"
    out = []
    for t in model.tables.values():
        looks_like_date = t.name.lower() in {"date", "calendar", "dates"}
        if looks_like_date:
            has_time = t.props.get("dataCategory") == "Time"
            key_date = any(c.has("isKey") and c.props.get("dataType") == "dateTime" for c in t.kids("column"))
            if not (has_time and key_date):
                out.append(bpa(rule, f"table '{t.name}' needs dataCategory: Time and a dateTime isKey column", t))
    if not any(t.props.get("dataCategory") == "Time" for t in model.tables.values()):
        out.append(bpa("[Performance] Model should have a date table", "no table is marked dataCategory: Time"))
    return out


def r_floating_point(model: Model) -> list[Violation]:
    rule = "[Performance] Do not use floating point data types"
    return [bpa(rule, f"column '{t.name}[{c.name}]' uses double", c)
            for t in model.tables.values() for c in t.kids("column") if c.props.get("dataType") == "double"]


def r_source_column(model: Model) -> list[Violation]:
    rule = "[Error Prevention] Data columns must have a source column"
    return [bpa(rule, f"column '{t.name}[{c.name}]' has no sourceColumn", c)
            for t in model.tables.values() for c in t.kids("column") if not c.expression and "sourceColumn" not in c.props]


def r_same_type(model: Model) -> list[Violation]:
    rule = "[Error Prevention] Relationship columns should be of the same data type"
    out = []
    for r, frm, to in model.relationship_ends():
        a, b = model.columns(frm[0]).get(frm[1]), model.columns(to[0]).get(to[1])
        if a is not None and b is not None and a.props.get("dataType") != b.props.get("dataType"):
            out.append(bpa(rule, f"relationship {r.name} joins {a.props.get('dataType')} to {b.props.get('dataType')}", r))
    return out


def r_integer_keys(model: Model) -> list[Violation]:
    rule = "[Formatting] Relationship columns should be of integer data type"
    out = []
    for r, frm, to in model.relationship_ends():
        for end in (frm, to):
            col = model.columns(end[0]).get(end[1])
            if col is not None and col.props.get("dataType") != "int64":
                out.append(bpa(rule, f"relationship {r.name} uses non-integer column '{end[0]}[{end[1]}]'", r))
    return out


def r_partition_name(model: Model) -> list[Violation]:
    rule = "[Naming Conventions] Partition name should match table name for single partition tables"
    return [bpa(rule, f"partition '{p.name}' differs from table '{t.name}'", p)
            for t in model.tables.values() if len(t.kids("partition")) == 1 for p in t.kids("partition") if p.name != t.name]


def r_empty_calc_group(model: Model) -> list[Violation]:
    rule = "[Maintenance] Calculation groups with no calculation items"
    return [bpa(rule, f"calculation group '{t.name}' has no items", t)
            for t in model.tables.values() for cg in t.kids("calculationGroup") if not cg.kids("calculationItem")]


def r_date_format(model: Model) -> list[Violation]:
    rule = '[Formatting] Provide format string for "Date" columns'
    return [bpa(rule, f"date column '{t.name}[{c.name}]' has no formatString", c)
            for t in model.tables.values() for c in t.kids("column")
            if c.props.get("dataType") == "dateTime" and not c.has("formatString")]


def r_primary_keys(model: Model) -> list[Violation]:
    rule = "[Formatting] Mark primary keys"
    out = []
    for tname in sorted({to[0] for to in one_side_columns(model)}):
        if not any(c.has("isKey") for c in model.tables[tname].kids("column")):
            out.append(bpa(rule, f"table '{tname}' is on the one side of a relationship but has no isKey column", model.tables[tname]))
    return out


def r_month_sorted(model: Model) -> list[Violation]:
    rule = "[Formatting] Month (as a string) must be sorted"
    return [bpa(rule, f"string column '{t.name}[{c.name}]' needs sortByColumn", c)
            for t in model.tables.values() for c in t.kids("column")
            if "month" in c.name.lower() and c.props.get("dataType") == "string" and "sortByColumn" not in c.props]


PCT_FORMAT = "#,0.0%;-#,0.0%;#,0.0%"


def r_percent_format(model: Model) -> list[Violation]:
    rule = "[Formatting] Percentages should be formatted with thousands separators and 1 decimal"
    return [bpa(rule, f"measure '{m.name}' uses '{m.props['formatString']}' instead of {PCT_FORMAT}", m)
            for t in model.tables.values() for m in t.kids("measure")
            if "%" in m.props.get("formatString", "") and m.props["formatString"] != PCT_FORMAT]


def r_whole_number_format(model: Model) -> list[Violation]:
    rule = "[Formatting] Whole numbers should be formatted with thousands separators and no decimals"
    return [bpa(rule, f"measure '{m.name}' uses formatString '0'; use #,0", m)
            for t in model.tables.values() for m in t.kids("measure") if m.props.get("formatString") == "0"]


DIVISION_RE = re.compile(r"(?<![/*])/(?![/*])")


def r_divide(model: Model) -> list[Violation]:
    rule = "[DAX Expressions] Use the DIVIDE function for division"
    return [bpa(rule, f"{what} '{node.name}' uses the / operator", node)
            for what, node, expr in dax_nodes(model) if what in {"measure", "calculation item"} and DIVISION_RE.search(strip_dax(expr))]


def r_column_refs(model: Model) -> list[Violation]:
    rule = "[DAX Expressions] Column references should be fully qualified"
    out = []
    measure_names = set(model.all_measures())
    for what, node, expr in dax_nodes(model):
        for member in dax_refs(expr).unqualified:
            if member not in measure_names:
                out.append(bpa(rule, f"{what} '{node.name}' uses unqualified column reference [{member}]", node))
    return out


def r_measure_refs(model: Model) -> list[Violation]:
    rule = "[DAX Expressions] Measure references should be unqualified"
    out = []
    for what, node, expr in dax_nodes(model):
        for table, member in dax_refs(expr).qualified:
            if member in model.measures(table) and member not in model.columns(table):
                out.append(bpa(rule, f"{what} '{node.name}' qualifies measure {table}[{member}]", node))
    return out


def r_auto_date(model: Model) -> list[Violation]:
    rule = "[Performance] Remove auto-date table"
    if model.annotations.get("__PBI_TimeIntelligenceEnabled", "").strip() != "0":
        return [bpa(rule, "model must set annotation __PBI_TimeIntelligenceEnabled = 0 (auto date/time off)", model.model)]
    return []


def r_hide_fact_columns(model: Model) -> list[Violation]:
    rule = "[Formatting] Hide fact table columns"
    facts = {frm[0] for frm in many_side_columns(model)}
    out = []
    for tname in sorted(facts):
        t = model.tables[tname]
        for c in t.kids("column"):
            if c.props.get("dataType") in NUMERIC_TYPES and not c.bool_prop("isHidden") and not t.bool_prop("isHidden"):
                out.append(bpa(rule, f"numeric fact column '{tname}[{c.name}]' is visible; expose a measure instead", c))
    return out


def r_duplicate_measures(model: Model) -> list[Violation]:
    rule = "[DAX Expressions] No two measures should have the same definition"
    seen: dict[str, Node] = {}
    out = []
    for t in model.tables.values():
        for m in t.kids("measure"):
            key = re.sub(r"\s+", "", m.expression or "")
            if key in seen:
                out.append(bpa(rule, f"measure '{m.name}' duplicates '{seen[key].name}'", m))
            seen[key] = m
    return out


def r_iferror(model: Model) -> list[Violation]:
    rule = "[DAX Expressions] Avoid using the IFERROR function"
    return [bpa(rule, f"{what} '{node.name}' uses IFERROR", node)
            for what, node, expr in dax_nodes(model) if re.search(r"\bIFERROR\s*\(", strip_dax(expr), re.I)]


def r_capitalized(model: Model) -> list[Violation]:
    rule = "[Formatting] First letter of objects must be capitalized"
    out = []
    for t in model.tables.values():
        if t.name[:1].islower():
            out.append(bpa(rule, f"table '{t.name}' starts with a lower-case letter", t))
        for m in t.kids("measure"):
            if m.name[:1].islower():
                out.append(bpa(rule, f"measure '{m.name}' starts with a lower-case letter", m))
    return out


def r_expression_present(model: Model) -> list[Violation]:
    rule = "[Error Prevention] Expression-reliant objects must have an expression"
    return [bpa(rule, f"{what} '{node.name}' has no expression", node)
            for what, node, expr in dax_nodes(model) if what in {"measure", "calculation item"} and not expr.strip()]


def r_trim_names(model: Model) -> list[Violation]:
    rule = "[Naming Conventions] Trim object names"
    out = []
    for t in model.tables.values():
        for node in [t, *t.kids("measure"), *t.kids("column")]:
            if node.name != node.name.strip():
                out.append(bpa(rule, f"{node.kind} '{node.name}' has leading or trailing spaces", node))
    return out


RULES: list[Rule] = [
    Rule("[Formatting] Provide format string for measures", r_format_string),
    Rule("[Maintenance] Visible objects with no description", r_no_description),
    Rule("[Formatting] Hide foreign keys", r_hide_fk),
    Rule("[Formatting] Do not summarize numeric columns", r_do_not_summarize),
    Rule("[Performance] Avoid excessive bi-directional or many-to-many relationships", r_bidirectional),
    Rule("[Performance] Date/calendar tables should be marked as a date table", r_date_table),
    Rule("[Performance] Do not use floating point data types", r_floating_point),
    Rule("[Error Prevention] Data columns must have a source column", r_source_column),
    Rule("[Error Prevention] Relationship columns should be of the same data type", r_same_type),
    Rule("[Formatting] Relationship columns should be of integer data type", r_integer_keys),
    Rule("[Naming Conventions] Partition name should match table name for single partition tables", r_partition_name),
    Rule("[Maintenance] Calculation groups with no calculation items", r_empty_calc_group),
    Rule('[Formatting] Provide format string for "Date" columns', r_date_format),
    Rule("[Formatting] Mark primary keys", r_primary_keys),
    Rule("[Formatting] Month (as a string) must be sorted", r_month_sorted),
    Rule("[Formatting] Percentages should be formatted with thousands separators and 1 decimal", r_percent_format),
    Rule("[Formatting] Whole numbers should be formatted with thousands separators and no decimals", r_whole_number_format),
    Rule("[DAX Expressions] Use the DIVIDE function for division", r_divide),
    Rule("[DAX Expressions] Column references should be fully qualified", r_column_refs),
    Rule("[DAX Expressions] Measure references should be unqualified", r_measure_refs),
    Rule("[Performance] Remove auto-date table", r_auto_date),
    Rule("[Formatting] Hide fact table columns", r_hide_fact_columns),
    Rule("[DAX Expressions] No two measures should have the same definition", r_duplicate_measures),
    Rule("[DAX Expressions] Avoid using the IFERROR function", r_iferror),
    Rule("[Formatting] First letter of objects must be capitalized", r_capitalized),
    Rule("[Error Prevention] Expression-reliant objects must have an expression", r_expression_present),
    Rule("[Naming Conventions] Trim object names", r_trim_names),
]

# --------------------------------------------------------------------------------------
# Public API
# --------------------------------------------------------------------------------------


@dataclass
class LintResult:
    violations: list[Violation]
    rules_checked: int
    stats: dict[str, Any]

    @property
    def ok(self) -> bool:
        return not self.violations


def model_stats(model: Model) -> dict[str, Any]:
    calc_groups = [t for t in model.tables.values() if t.kids("calculationGroup")]
    return {
        "tmdl_files": len(model.files),
        "tables": len(model.tables),
        "calculation_group_tables": len(calc_groups),
        "columns": sum(len(t.kids("column")) for t in model.tables.values()),
        "measures": sum(len(t.kids("measure")) for t in model.tables.values()),
        "calculation_items": sum(len(cg.kids("calculationItem")) for t in calc_groups for cg in t.kids("calculationGroup")),
        "relationships": len(model.relationships),
        "inactive_relationships": sum(1 for r in model.relationships if r.props.get("isActive", "true").lower() == "false"),
        "roles": len(model.roles),
        "functions": len(model.functions),
        "expressions": len(model.expressions),
        "measures_by_table": {t.name: len(t.kids("measure")) for t in model.tables.values() if t.kids("measure")},
        "hierarchies": sum(len(t.kids("hierarchy")) for t in model.tables.values()),
    }


def lint(folder: Path | str) -> LintResult:
    model = load_model(Path(folder))
    violations = list(model.structure)
    if model.root.is_dir():
        violations.extend(structure_checks(model))
    for rule in RULES:
        violations.extend(rule.check(model))
    violations.sort(key=lambda v: (v.file, v.line, v.rule))
    return LintResult(violations, len(RULES), model_stats(model))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", help="TMDL definition folder")
    parser.add_argument("--json", dest="json_out", help="write a machine-readable report to this path")
    args = parser.parse_args(argv)
    result = lint(args.folder)
    for v in result.violations:
        print(v.format())
    s = result.stats
    print(f"\n{s['tables']} tables, {s['measures']} measures, {s['calculation_items']} calculation items, "
          f"{s['relationships']} relationships, {s['roles']} roles, {s['functions']} functions "
          f"in {s['tmdl_files']} TMDL files; {result.rules_checked} best-practice rules plus structure checks.")
    print(f"{len(result.violations)} violation(s).")
    if args.json_out:
        Path(args.json_out).write_text(json.dumps({
            "violations": [v.__dict__ for v in result.violations], "rules_checked": result.rules_checked, "stats": s,
        }, indent=2), encoding="utf-8")
    return 0 if result.ok else 1


if __name__ == "__main__":
    sys.exit(main())
