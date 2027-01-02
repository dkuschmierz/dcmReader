"""Command line tools for DCM files."""

import argparse
import csv
import json
import re
import sys
from pathlib import Path

import numpy as np

from . import DcmError, Distribution, load


def export(doc, path):
    if path.suffix == ".xlsx":
        import pandas as pd

        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            if not doc:
                pd.DataFrame().to_excel(writer, sheet_name="Empty")
            for i, e in enumerate(doc):
                frame = e.to_dataframe() if not isinstance(e, Distribution) else pd.DataFrame({e.name: e.x})
                sheet = re.sub(r"[\\/*?:\[\]]", "_", f"{i}_{e.name}")[:31]
                frame.to_excel(writer, sheet_name=sheet)
    else:
        with path.open("w", encoding="utf-8", newline="") as stream:
            out = csv.writer(stream)
            out.writerow(["name", "y", "x", "value", "unit"])
            for e in doc:
                if isinstance(e, Distribution):
                    for x in e.x:
                        out.writerow([e.name, None, x, None, e.unit_x])
                    continue
                e._checked()
                for idx, v in np.ndenumerate(e.values):
                    y, x = (None, None) if not idx else (None, idx[0]) if len(idx) == 1 else idx
                    if e.coords:
                        x = e.x[x]
                        if y is not None:
                            y = e.y[y]
                    out.writerow([e.name, y, x, v, e.unit])


def main(argv=None):
    args = list(sys.argv[1:] if argv is None else argv)
    if args and args[0].lower().endswith(".dcm"):
        args.insert(0, "info")
    parser = argparse.ArgumentParser(prog="dcmreader")
    commands = parser.add_subparsers(dest="command", required=True)
    groups = ["parameter", "block", "map", "curve", "distribution", "function"]
    for cmd in ("info", "validate", "list", "show", "diff", "sort", "export"):
        sub = commands.add_parser(cmd)
        sub.add_argument("file", type=Path)
        sub.add_argument("--json", action="store_true")
        sub.add_argument("--encoding", default="utf-8")
        checks = sub.add_mutually_exclusive_group()
        checks.add_argument("--strict", action="store_true")
        checks.add_argument("--spec", dest="strict", action="store_const", const="spec")
        if cmd == "list":
            sub.add_argument("--type", choices=groups)
        if cmd == "show":
            sub.add_argument("name")
        if cmd == "diff":
            sub.add_argument("other")
        if cmd in ("sort", "export"):
            sub.add_argument("-o", "--output", type=Path, required=cmd == "sort")
        if cmd == "export":
            sub.add_argument("--format", choices=["csv", "xlsx"], default="csv")
    a = parser.parse_args(args)
    code = 0
    try:
        doc = load(a.file, strict=a.strict, encoding=a.encoding)
        if a.command == "info":
            result = {g: len(getattr(doc, g + "s")) for g in groups}
        elif a.command == "validate":
            issues = doc.validate()
            result = [str(i) for i in issues] or ["Valid"]
            code = int(bool(issues))
        elif a.command == "list":
            result = [e.name for e in (getattr(doc, a.type + "s") if a.type else doc)]
        elif a.command == "show":
            result = [str(doc[a.name])]
        elif a.command == "diff":
            diff = doc.compare(load(a.other, strict=a.strict, encoding=a.encoding))
            code = int(bool(diff.modified or diff.added or diff.removed))
            if a.json:
                result = {
                    "added": list(diff.added),
                    "removed": list(diff.removed),
                    "modified": {name: sorted(fields) for name, fields in diff.modified.items()},
                    "unchanged": list(diff.unchanged),
                    "details": diff.details,
                }
            else:
                result = diff.summary().splitlines()
        else:
            path = a.output or a.file.with_suffix("." + a.format)
            if a.command == "sort":
                doc.write(path, mode="canonical", encoding=a.encoding)
            else:
                if path.resolve() == a.file.resolve():
                    raise ValueError("Export would overwrite the source")
                export(doc, path)
            result = [str(path)]
        if a.json:
            print(json.dumps(result))
        elif isinstance(result, dict):
            for k, v in result.items():
                print(f"{k}: {v}")
        else:
            print("\n".join(result))
        return code
    except (OSError, ValueError, KeyError, ImportError) as err:
        print(json.dumps({"error": str(err)}) if a.json else str(err), file=sys.stderr)
        return 1 if isinstance(err, DcmError) and a.command == "validate" else 2


if __name__ == "__main__":
    sys.exit(main())
