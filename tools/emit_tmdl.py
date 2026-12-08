"""Emit TMDL files for the G3 Dashboard semantic model.

Reads `model.py` (tables, columns, measures, relationships) and `m_code.py`
(Power Query expressions) and writes the `definition/` folder of a PBIP
semantic model.

Two packaging decisions worth knowing about:

* Helper queries that are not tables (RawSheets, CurrentFY, FundMap,
  ProgramMap, ExcludedDPC, SOF Base) are emitted as zero-argument M functions
  in `expressions.tmdl`. A named expression must hold a scalar or a function;
  a bare table value is not a legal model expression. Wrapping them in `() =>`
  keeps every reference legal and costs nothing but a call.
* Because each table partition carries its own copy of the M, tables never
  reference each other. Only the shared expressions are referenced.
"""

import os
import re
import uuid

import m_code
import model

NS = uuid.UUID("6b1c8f2e-0d4a-4f2b-9c3e-1a7d5b8e4c60")

BARE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# Helper queries that become functions in expressions.tmdl.
HELPER_EXPRS = {
    "RawSheets": "fnRawSheets",
    "CurrentFY": "fnCurrentFY",
    "FundMap": "fnFundMap",
    "ProgramMap": "fnProgramMap",
    "ExcludedDPC": "fnExcludedDPC",
    "SOF Base": "fnSOFBase",
}


def gid(*parts):
    return str(uuid.uuid5(NS, "|".join(parts)))


def q(name):
    """Quote an identifier the way TMDL expects."""
    if BARE.match(name):
        return name
    return "'" + name.replace("'", "''") + "'"


def indent_block(text, tabs):
    pad = "\t" * tabs
    out = []
    for line in text.splitlines():
        out.append(pad + line if line.strip() else "")
    return "\n".join(out)


def split_comment(body):
    """Pull leading // comment lines off an M body."""
    lines = body.splitlines()
    comments = []
    while lines and lines[0].strip().startswith("//"):
        comments.append(lines.pop(0).strip())
    return comments, "\n".join(lines).strip("\n")


def rewrite_refs(body):
    """Point references at the helper functions instead of the raw queries."""
    for query, fn in sorted(HELPER_EXPRS.items(), key=lambda kv: -len(kv[0])):
        body = re.sub(r"(?<![\w.])" + re.escape(query) + r"(?![\w])", fn + "()", body)
    return body


# --------------------------------------------------------------------------
# database.tmdl
# --------------------------------------------------------------------------
def database_tmdl(name):
    return (
        f"database {q(name)}\n"
        f"\tid: {gid('database', name)}\n"
        "\tcompatibilityLevel: 1702\n"
        "\tcompatibilityMode: powerBI\n"
        "\tlanguage: 1033\n"
    )


# --------------------------------------------------------------------------
# model.tmdl
# --------------------------------------------------------------------------
def model_tmdl(name, tables, query_order):
    lines = [
        f"model {q(name)}",
        "\tculture: en-US",
        "\tdefaultPowerBIDataSourceVersion: powerBI_V3",
        "\tdiscourageImplicitMeasures",
        "\tsourceQueryCulture: en-US",
        "\tdataAccessOptions",
        "\t\tlegacyRedirects",
        "\t\treturnErrorValuesAsNull",
        "",
    ]
    order = ", ".join('"' + n.replace('"', '""') + '"' for n in query_order)
    lines.append(f"annotation PBI_QueryOrder = [{order}]")
    lines.append("")
    lines.append("annotation __PBI_TimeIntelligenceEnabled = 0")
    lines.append("")
    for t in tables:
        lines.append(f"ref table {q(t)}")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# expressions.tmdl
# --------------------------------------------------------------------------
def expression_block(name, code):
    """One `expression` declaration.

    TMDL decides nesting by indentation, so the body must sit deeper than the
    depth-1 properties. The signature stays on the `=` line and everything after
    it is indented by two tabs, which is also how the partition `source` blocks
    are written.
    """
    lines = code.lstrip().splitlines()
    head, rest = lines[0], lines[1:]
    block = f"expression {q(name)} = {head}"
    if any(line.strip() for line in rest):
        block += "\n" + indent_block("\n".join(rest), 2)
    return block


def expressions_tmdl():
    chunks = [
        # The folder parameter is single-line, so its properties sit at depth 1
        # rather than being part of an indented body.
        f'expression SourceFolder = '
        f'"{m_code.SOURCE_FOLDER.replace(chr(34), chr(34) * 2)}" meta '
        '[IsParameterQuery=true, Type="Text", IsParameterQueryRequired=true]\n'
        f"\tlineageTag: {gid('expr', 'SourceFolder')}\n"
        "\n"
        "\tannotation PBI_NavigationStepName = Navigation\n"
        "\n"
        "\tannotation PBI_ResultType = Text"
    ]

    # Shared helper functions (fnToken, fnAmount, ...).
    for name, body in m_code.HELPERS.items():
        _, code = split_comment(body)
        chunks.append(expression_block(name, rewrite_refs(code)))

    # Helper queries promoted to zero-argument functions.
    for query, fn in HELPER_EXPRS.items():
        _, code = split_comment(m_code.QUERIES[query])
        # A named expression must hold a scalar or a function; a bare table
        # value is not a legal model expression, so these get a lambda.
        chunks.append(expression_block(fn, "() =>\n" + rewrite_refs(code)))

    return "\n\n".join(chunks) + "\n"


# --------------------------------------------------------------------------
# relationships.tmdl
# --------------------------------------------------------------------------
def relationships_tmdl():
    chunks = []
    for from_table, from_col, to_table, to_col in model.RELATIONSHIPS:
        chunks.append(
            f"relationship {gid('rel', from_table, from_col, to_table, to_col)}\n"
            f"\tfromColumn: {q(from_table)}.{q(from_col)}\n"
            f"\ttoColumn: {q(to_table)}.{q(to_col)}"
        )
    return "\n\n".join(chunks) + "\n"


# --------------------------------------------------------------------------
# tables/<name>.tmdl
# --------------------------------------------------------------------------
def column_tmdl(table_name, c):
    lines = []
    if c["description"]:
        lines.append(f"\t/// {c['description']}")
    if c["expression"]:
        dax = c["expression"]
        if "\n" in dax:
            lines.append(f"\tcolumn {q(c['name'])} =")
            lines.append(indent_block(dax, 3))
        else:
            lines.append(f"\tcolumn {q(c['name'])} = {dax}")
        lines.append(f"\t\tdataType: {c['dataType']}")
        if c["isHidden"]:
            lines.append("\t\tisHidden")
        if c["formatString"]:
            lines.append(f"\t\tformatString: {c['formatString']}")
        lines.append(f"\t\tlineageTag: {gid('col', table_name, c['name'])}")
        lines.append(f"\t\tsummarizeBy: {c['summarizeBy']}")
        if c["sortByColumn"]:
            lines.append(f"\t\tsortByColumn: {q(c['sortByColumn'])}")
    else:
        lines.append(f"\tcolumn {q(c['name'])}")
        lines.append(f"\t\tdataType: {c['dataType']}")
        if c["isHidden"]:
            lines.append("\t\tisHidden")
        if c["formatString"]:
            lines.append(f"\t\tformatString: {c['formatString']}")
        lines.append(f"\t\tlineageTag: {gid('col', table_name, c['name'])}")
        lines.append(f"\t\tsummarizeBy: {c['summarizeBy']}")
        lines.append(f"\t\tsourceColumn: {c['sourceColumn']}")
        if c["sortByColumn"]:
            lines.append(f"\t\tsortByColumn: {q(c['sortByColumn'])}")
    return "\n".join(lines)


def measure_tmdl(table_name, m):
    lines = []
    if m["description"]:
        lines.append(f"\t/// {m['description']}")
    dax = m["expression"].strip()
    if "\n" in dax:
        lines.append(f"\tmeasure {q(m['name'])} =")
        lines.append(indent_block(dax, 3))
    else:
        lines.append(f"\tmeasure {q(m['name'])} = {dax}")
    if m["formatString"]:
        lines.append(f"\t\tformatString: {m['formatString']}")
    if m["displayFolder"]:
        lines.append(f"\t\tdisplayFolder: {m['displayFolder']}")
    lines.append(f"\t\tlineageTag: {gid('measure', table_name, m['name'])}")
    return "\n".join(lines)


def table_tmdl(t):
    name = t["name"]
    lines = []
    if t["description"]:
        lines.append(f"/// {t['description']}")
    lines.append(f"table {q(name)}")
    if t["hidden"]:
        lines.append("\tisHidden")
    lines.append(f"\tlineageTag: {gid('table', name)}")
    lines.append("")

    for m in t["measures"]:
        lines.append(measure_tmdl(name, m))
        lines.append("")

    for c in t["columns"]:
        lines.append(column_tmdl(name, c))
        lines.append("")

    if t["partition"]:
        kind, value = t["partition"]
        if kind == "m":
            comments, code = split_comment(m_code.QUERIES[value])
            code = rewrite_refs(code)
            lines.append(f"\tpartition {q(name)} = m")
            lines.append("\t\tmode: import")
            lines.append("\t\tsource =")
            lines.append(indent_block(code, 4))
            lines.append("")
            lines.append("\tannotation PBI_ResultType = Table")
        else:
            lines.append(f"\tpartition {q(name)} = calculated")
            lines.append("\t\tsource = ```")
            lines.append(value.strip())
            lines.append("\t\t\t```")
            lines.append("")
            lines.append("\tannotation PBI_ResultType = Table")
        lines.append("")

    return "\n".join(lines).rstrip() + "\n"


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------
def query_order():
    """Power Query display order: helpers, then the tables in model order."""
    order = ["SourceFolder"]
    order += list(m_code.HELPERS)
    order += [HELPER_EXPRS[k] for k in HELPER_EXPRS]
    for t in model.TABLES:
        if t["partition"] and t["partition"][0] == "m":
            order.append(t["name"])
    return order


def emit(root, model_name="G3 Dashboard"):
    definition = os.path.join(root, "definition")
    tables_dir = os.path.join(definition, "tables")
    os.makedirs(tables_dir, exist_ok=True)

    table_names = [t["name"] for t in model.TABLES if t["partition"]]

    written = []

    def sanitize(text):
        """TMDL has no // comment line type; only /// descriptions."""
        kept = []
        for line in text.splitlines():
            stripped = line.strip()
            if stripped.startswith("//") and not stripped.startswith("///"):
                continue
            kept.append(line)
        return "\n".join(kept).rstrip() + "\n"

    def put(rel_path, text):
        text = sanitize(text)
        path = os.path.join(definition, rel_path)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)
        written.append(path)

    put("database.tmdl", database_tmdl(model_name))
    put("model.tmdl", model_tmdl(model_name, table_names, query_order()))
    put("expressions.tmdl", expressions_tmdl())
    put("relationships.tmdl", relationships_tmdl())

    # Clear stale table files so removed tables do not linger.
    for existing in os.listdir(tables_dir):
        if existing.endswith(".tmdl"):
            os.remove(os.path.join(tables_dir, existing))

    for t in model.TABLES:
        put(os.path.join("tables", t["name"] + ".tmdl"), table_tmdl(t))

    return written


if __name__ == "__main__":
    import sys

    root = sys.argv[1] if len(sys.argv) > 1 else "G3 Dashboard.SemanticModel"
    files = emit(root)
    print(f"wrote {len(files)} TMDL files into {root}/definition")
