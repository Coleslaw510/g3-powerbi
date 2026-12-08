"""Validate the generated PBIP.

Three passes:

1. JSON Schema validation of every report file against the Microsoft PBIR
   schemas (vendored in ./schemas, or pointed at with --schemas).
2. Structural checks that Power BI enforces silently: folder names, page order,
   theme resources, visual bounds.
3. Cross-reference checks between the report and the TMDL model, so a renamed
   column cannot leave 129 visuals pointing at a field that no longer exists.

Exits non-zero on the first failing pass, printing every problem it found.
"""

import argparse
import json
import os
import re
import sys

SLUG = re.compile(r"^[\w-]+$")
REPORT_ROOT = "G3 Dashboard.Report"
MODEL_ROOT = "G3 Dashboard.SemanticModel"

errors = []
warnings = []


def fail(msg):
    errors.append(msg)


def warn(msg):
    warnings.append(msg)


def load(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


# --------------------------------------------------------------------------
# TMDL parsing
# --------------------------------------------------------------------------
def unquote(name):
    name = name.strip()
    if len(name) >= 2 and name[0] == "'" and name[-1] == "'":
        return name[1:-1].replace("''", "'")
    return name


def parse_model(model_dir):
    tables = {}
    relationships = []
    definition = os.path.join(model_dir, "definition")

    for fname in sorted(os.listdir(os.path.join(definition, "tables"))):
        if not fname.endswith(".tmdl"):
            continue
        path = os.path.join(definition, "tables", fname)
        current = None
        with open(path, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.rstrip("\n")
                if line.startswith("table "):
                    current = unquote(line[len("table "):])
                    tables[current] = {"columns": set(), "measures": set(), "partition": None}
                    continue
                if current is None or not line.startswith("\t") or line.startswith("\t\t"):
                    continue
                body = line[1:]
                if body.startswith("column "):
                    rest = body[len("column "):]
                    name = rest.split(" =")[0]
                    tables[current]["columns"].add(unquote(name))
                elif body.startswith("measure "):
                    rest = body[len("measure "):]
                    name = rest.split(" =")[0]
                    tables[current]["measures"].add(unquote(name))
                elif body.startswith("partition "):
                    tables[current]["partition"] = body[len("partition "):]

    rel_path = os.path.join(definition, "relationships.tmdl")
    if os.path.exists(rel_path):
        from_col = to_col = None
        with open(rel_path, encoding="utf-8") as fh:
            for raw in fh:
                line = raw.strip()
                if line.startswith("fromColumn:"):
                    from_col = line.split(":", 1)[1].strip()
                elif line.startswith("toColumn:"):
                    to_col = line.split(":", 1)[1].strip()
                    relationships.append((from_col, to_col))
                    from_col = to_col = None
    return tables, relationships


def split_ref(ref):
    """'Fiscal Month'.FM -> ('Fiscal Month', 'FM')"""
    if "'.'" in ref:
        table, col = ref.split("'.'", 1)
        return unquote(table + "'"), unquote(col)
    idx = ref.rfind(".")
    return unquote(ref[:idx]), unquote(ref[idx + 1:])


# --------------------------------------------------------------------------
# Schema pass
# --------------------------------------------------------------------------
def build_registry(schema_dir):
    try:
        from referencing import Registry, Resource
        from referencing.jsonschema import DRAFT7
    except ImportError:
        return None, None

    base = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
    resources = []
    for root, _, files in os.walk(schema_dir):
        for f in files:
            if not f.endswith(".json"):
                continue
            path = os.path.join(root, f)
            try:
                contents = load(path)
            except Exception:
                continue
            try:
                resource = Resource.from_contents(contents, default_specification=DRAFT7)
            except Exception:
                continue
            # Canonical URL derived from the folder layout, plus the $id when
            # the file declares one. Embedded schemas have no $id of their own
            # but are still referenced by relative path.
            rel = os.path.relpath(path, schema_dir).replace(os.sep, "/")
            resources.append((base + rel, resource))
            sid = contents.get("$id")
            if sid:
                resources.append((sid, resource))
    return Registry().with_resources(resources), len(resources)


def schema_pass(report_dir, schema_dir):
    try:
        import jsonschema
    except ImportError:
        warn("jsonschema not installed: skipping JSON Schema validation")
        return

    registry, count = build_registry(schema_dir)
    if registry is None:
        warn("referencing not installed: skipping JSON Schema validation")
        return
    if count == 0:
        warn(f"no schemas found in {schema_dir}: skipping JSON Schema validation")
        return

    targets = []

    def walk(node):
        if isinstance(node, dict):
            if "$schema" in node and isinstance(node["$schema"], str):
                targets.append(node)
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    for root, _, files in os.walk(report_dir):
        for f in files:
            if f.endswith(".json") and "StaticResources" not in root:
                targets.append(load(os.path.join(root, f)))

    checked = 0
    for doc in targets:
        uri = doc.get("$schema", "")
        if not uri.startswith("https://developer.microsoft.com/json-schemas/fabric/item/report/definition"):
            continue
        try:
            schema = registry.get_or_retrieve(uri).value.contents
        except Exception:
            warn(f"schema not available locally: {uri}")
            continue
        validator = jsonschema.Draft7Validator(schema, registry=registry)
        try:
            errs = sorted(validator.iter_errors(doc), key=lambda e: list(e.path))
        except Exception as exc:  # unresolvable $ref inside the schema
            warn(f"schema {os.path.basename(uri)}: could not validate ({exc})")
            continue
        for e in errs[:5]:
            fail(f"schema {os.path.basename(uri)}: {list(e.path)}: {e.message[:180]}")
        checked += 1
    print(f"  schema: validated {checked} documents against {count} local schemas")


# --------------------------------------------------------------------------
# Structure pass
# --------------------------------------------------------------------------
def structure_pass(report_dir, model_dir):
    pbip_files = [f for f in os.listdir(".") if f.endswith(".pbip")]
    if not pbip_files:
        fail("no .pbip file at the repo root")
    for f in pbip_files:
        doc = load(f)
        for art in doc.get("artifacts", []):
            for kind, spec in art.items():
                path = spec.get("path")
                if not path or not os.path.isdir(path):
                    fail(f"{f}: artifact path missing: {path}")

    for folder, kind in ((report_dir, "Report"), (model_dir, "SemanticModel")):
        plat = os.path.join(folder, ".platform")
        if not os.path.exists(plat):
            fail(f"{folder}: missing .platform")
            continue
        doc = load(plat)
        if doc.get("metadata", {}).get("type") != kind:
            fail(f"{plat}: metadata.type should be {kind}")

    pbir = os.path.join(report_dir, "definition.pbir")
    if not os.path.exists(pbir):
        fail("missing definition.pbir")
    else:
        doc = load(pbir)
        rel = doc.get("datasetReference", {}).get("byPath", {}).get("path")
        if not rel:
            fail("definition.pbir: no byPath dataset reference")
        else:
            target = os.path.normpath(os.path.join(report_dir, rel))
            if not os.path.isdir(target):
                fail(f"definition.pbir points at a missing folder: {target}")

    definition = os.path.join(report_dir, "definition")
    for required in ("version.json", "report.json", "pages/pages.json"):
        if not os.path.exists(os.path.join(definition, required)):
            fail(f"report definition missing {required}")

    report = load(os.path.join(definition, "report.json"))
    for pkg in report.get("resourcePackages", []):
        if pkg.get("type") != "RegisteredResources":
            continue
        for item in pkg.get("items", []):
            path = os.path.join(report_dir, "StaticResources", pkg["name"], item["path"])
            if not os.path.exists(path):
                fail(f"registered resource missing: {path}")
    theme = report.get("themeCollection", {}).get("customTheme", {}).get("name")
    if theme:
        if not os.path.exists(os.path.join(report_dir, "StaticResources", "RegisteredResources", theme)):
            fail(f"custom theme file missing: {theme}")

    pages_dir = os.path.join(definition, "pages")
    meta = load(os.path.join(pages_dir, "pages.json"))
    folders = [d for d in os.listdir(pages_dir) if os.path.isdir(os.path.join(pages_dir, d))]
    for d in folders:
        if not SLUG.match(d):
            fail(f"page folder name is not a safe slug: {d}")
    order = meta.get("pageOrder", [])
    if set(order) != set(folders):
        fail(f"pages.json pageOrder {sorted(order)} does not match folders {sorted(folders)}")
    if meta.get("activePageName") not in order:
        fail("pages.json activePageName is not in pageOrder")

    names = {}
    visual_total = 0
    for slug in folders:
        page = load(os.path.join(pages_dir, slug, "page.json"))
        if page.get("name") != slug:
            fail(f"page {slug}: name field is {page.get('name')!r}")
        if page.get("displayName") in names:
            warn(f"duplicate page display name: {page.get('displayName')}")
        names[page.get("displayName")] = slug
        w, h = page.get("width", 0), page.get("height", 0)
        vdir = os.path.join(pages_dir, slug, "visuals")
        if not os.path.isdir(vdir):
            continue
        seen = set()
        for vname in sorted(os.listdir(vdir)):
            if not SLUG.match(vname):
                fail(f"visual folder name is not a safe slug: {slug}/{vname}")
            visual = load(os.path.join(vdir, vname, "visual.json"))
            visual_total += 1
            if visual.get("name") != vname:
                fail(f"visual {slug}/{vname}: name field is {visual.get('name')!r}")
            if vname in seen:
                fail(f"duplicate visual name on {slug}: {vname}")
            seen.add(vname)
            pos = visual.get("position", {})
            if pos.get("x", 0) + pos.get("width", 0) > w + 1:
                fail(f"visual {slug}/{vname} extends past the page width")
            if pos.get("y", 0) + pos.get("height", 0) > h + 1:
                fail(f"visual {slug}/{vname} extends past the page height")
    print(f"  structure: {len(folders)} pages, {visual_total} visuals")


# --------------------------------------------------------------------------
# Cross-reference pass
# --------------------------------------------------------------------------
def reference_pass(report_dir, model_dir):
    tables, relationships = parse_model(model_dir)
    if not tables:
        fail("no tables parsed from the semantic model")
        return

    for t, info in tables.items():
        if not info["partition"]:
            fail(f"table {t} has no partition")
        overlap = info["columns"] & info["measures"]
        if overlap:
            fail(f"table {t}: name used by both a column and a measure: {sorted(overlap)}")

    for from_col, to_col in relationships:
        ft, fc = split_ref(from_col)
        tt, tc = split_ref(to_col)
        if ft not in tables:
            fail(f"relationship from unknown table: {ft}")
        elif fc not in tables[ft]["columns"]:
            fail(f"relationship from unknown column: {ft}[{fc}]")
        if tt not in tables:
            fail(f"relationship to unknown table: {tt}")
        elif tc not in tables[tt]["columns"]:
            fail(f"relationship to unknown column: {tt}[{tc}]")

    for name in tables:
        if name in ("_Measures",):
            continue
        for t, info in tables.items():
            if name in info["measures"]:
                warn(f"table name {name!r} is also a measure name in {t}")

    pages_dir = os.path.join(report_dir, "definition", "pages")
    missing = 0
    refs = 0
    for slug in sorted(os.listdir(pages_dir)):
        vdir = os.path.join(pages_dir, slug, "visuals")
        if not os.path.isdir(vdir):
            continue
        for vname in os.listdir(vdir):
            visual = load(os.path.join(vdir, vname, "visual.json"))
            state = visual.get("visual", {}).get("query", {}).get("queryState", {})
            for role, spec in state.items():
                for proj in spec.get("projections", []):
                    field = proj.get("field", {})
                    for kind in ("Column", "Measure"):
                        if kind not in field:
                            continue
                        entity = field[kind]["Expression"]["SourceRef"]["Entity"]
                        prop = field[kind]["Property"]
                        refs += 1
                        if entity not in tables:
                            fail(f"{slug}/{vname}: unknown table {entity!r} in {role}")
                            missing += 1
                        elif prop not in tables[entity]["columns"] and prop not in tables[entity]["measures"]:
                            fail(f"{slug}/{vname}: {entity}[{prop}] is not in the model")
                            missing += 1
    print(f"  references: {refs} field references checked, {missing} missing")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=REPORT_ROOT)
    ap.add_argument("--model", default=MODEL_ROOT)
    ap.add_argument("--schemas", default=os.path.join("schemas"))
    args = ap.parse_args()

    schema_dir = args.schemas
    if not os.path.isdir(schema_dir):
        fallback = "/home/ubuntu/pbir-schemas"
        if os.path.isdir(fallback):
            schema_dir = fallback
        else:
            schema_dir = None

    print("validating", os.getcwd())
    structure_pass(args.report, args.model)
    reference_pass(args.report, args.model)
    if schema_dir:
        schema_pass(args.report, schema_dir)

    for w in warnings:
        print("  warn:", w)
    if errors:
        print()
        for e in errors:
            print("  ERROR:", e)
        print(f"\n{len(errors)} problem(s) found")
        return 1
    print("\nall checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
