"""Build the G3 Dashboard PBIP from source.

    python3 tools/build.py            # generate everything
    python3 tools/build.py --check    # generate, then validate

The repo is the source of truth: model.py, m_code.py and emit_pbir.py describe
the model and the report. Everything under the .Report and .SemanticModel
folders is generated, so edit the Python and rebuild rather than hand-editing
TMDL or JSON.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import emit_pbir
import emit_tmdl
import theme

NAME = "G3 Dashboard"
REPORT_DIR = f"{NAME}.Report"
MODEL_DIR = f"{NAME}.SemanticModel"

NS = uuid.UUID("2c7d5b40-91e6-4a33-b8f2-6d0e1c94ab57")


def gid(*parts):
    return str(uuid.uuid5(NS, "|".join(parts)))


def write(path, text):
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def dump(path, data):
    write(path, json.dumps(data, indent=2) + "\n")


def scaffold():
    """Root .pbip and the .platform identity files."""
    dump(
        os.path.join(ROOT, f"{NAME}.pbip"),
        {
            "version": "1.0",
            "artifacts": [{"report": {"path": REPORT_DIR}}],
            "settings": {"enableAutoRecovery": True},
        },
    )
    dump(
        os.path.join(ROOT, REPORT_DIR, ".platform"),
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": "Report", "displayName": NAME},
            "config": {"version": "2.0", "logicalId": gid("report")},
        },
    )
    dump(
        os.path.join(ROOT, MODEL_DIR, ".platform"),
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/gitIntegration/platformProperties/2.0.0/schema.json",
            "metadata": {"type": "SemanticModel", "displayName": NAME},
            "config": {"version": "2.0", "logicalId": gid("model")},
        },
    )
    dump(
        os.path.join(ROOT, MODEL_DIR, "definition.pbism"),
        {
            "$schema": "https://developer.microsoft.com/json-schemas/fabric/item/semanticModel/definitionProperties/1.0.0/schema.json",
            "version": "4.0",
            "settings": {},
        },
    )


# --------------------------------------------------------------------------
# Vendor just the schemas the report actually uses, plus their references.
# --------------------------------------------------------------------------
ROOTS = [
    "report/3.3.0/schema.json",
    "pagesMetadata/1.1.0/schema.json",
    "page/2.1.0/schema.json",
    "visualContainer/2.13.0/schema.json",
    "versionMetadata/1.0.0/schema.json",
]

REF = re.compile(r'"\$ref"\s*:\s*"([^"#]+)')


def vendor_schemas(source="/home/ubuntu/pbir-schemas", target=None):
    target = target or os.path.join(ROOT, "schemas")
    if not os.path.isdir(source):
        print(f"  schemas: source {source} not found, skipping")
        return 0
    copied = set()
    queue = [os.path.join(source, r) for r in ROOTS]
    while queue:
        path = os.path.normpath(queue.pop())
        if path in copied or not os.path.isfile(path):
            continue
        copied.add(path)
        rel = os.path.relpath(path, source)
        dest = os.path.join(target, rel)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(path, dest)
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
        for ref in REF.findall(text):
            if ref.startswith("http"):
                continue
            queue.append(os.path.join(os.path.dirname(path), ref))
    print(f"  schemas: vendored {len(copied)} files into {os.path.relpath(target, ROOT)}")
    return len(copied)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="run the validator afterwards")
    args = ap.parse_args()

    os.chdir(ROOT)
    print(f"building {NAME}")

    scaffold()
    print("  scaffold: .pbip and .platform written")

    n_tmdl = len(emit_tmdl.emit(MODEL_DIR, NAME))
    print(f"  model: {n_tmdl} TMDL files")

    n_pages, n_visuals = emit_pbir.emit(REPORT_DIR, f"../{MODEL_DIR}")
    print(f"  report: {n_pages} pages, {n_visuals} visuals")

    theme.write(os.path.join(REPORT_DIR, "StaticResources", "RegisteredResources", "G3.json"))
    print("  theme: G3.json")

    vendor_schemas()

    if args.check:
        print()
        venv = os.path.join(ROOT, ".venv", "bin", "python")
        py = venv if os.path.exists(venv) else sys.executable
        rc = subprocess.call([py, os.path.join(HERE, "validate.py")])
        return rc
    return 0


if __name__ == "__main__":
    sys.exit(main())
