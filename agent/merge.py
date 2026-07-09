"""Merge per-batch agent output into one file per pass, and validate every row.

Each research agent wrote its own `data/raw/pass{A,B}_batch_NN.json`. This merges them, checks each
row against the controlled vocabularies in schema.py, and reports exactly what is missing or
malformed. Bad batches get re-run; they are never silently dropped.

Usage:
    python3 agent/merge.py            # merge both passes, print a report
    python3 agent/merge.py --strict   # exit non-zero if anything is missing or invalid
"""

import argparse
import json
import os
import re
import sys
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema import validate_row, coherence_warnings  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "data", "raw")
DATA = os.path.join(ROOT, "data")

_FENCE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.MULTILINE)


def load_json_lenient(path: str) -> Optional[Any]:
    """Load JSON, tolerating a markdown code fence around it (agents sometimes add one)."""
    with open(path, "r", encoding="utf-8") as fh:
        text = fh.read()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    stripped = _FENCE.sub("", text).strip()
    try:
        return json.loads(stripped)
    except json.JSONDecodeError:
        # Last resort: grab the outermost [...] block.
        start, end = stripped.find("["), stripped.rfind("]")
        if start != -1 and end > start:
            try:
                return json.loads(stripped[start:end + 1])
            except json.JSONDecodeError:
                return None
        return None


def merge_pass(pass_letter: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    prefix = "pass%s_batch_" % pass_letter
    files = sorted(f for f in os.listdir(RAW) if f.startswith(prefix) and f.endswith(".json"))

    rows_by_id: Dict[int, Dict[str, Any]] = {}
    report: Dict[str, Any] = {
        "pass": pass_letter,
        "batch_files_found": len(files),
        "unparseable_files": [],
        "invalid_rows": [],
        "coherence_warnings": [],
        "duplicate_ids": [],
    }

    for fname in files:
        path = os.path.join(RAW, fname)
        data = load_json_lenient(path)
        if not isinstance(data, list):
            report["unparseable_files"].append(fname)
            continue
        for row in data:
            if not isinstance(row, dict) or "id" not in row:
                report["unparseable_files"].append("%s (a row was not an object with an id)" % fname)
                continue
            rid = row["id"]
            if rid in rows_by_id:
                report["duplicate_ids"].append(rid)
                continue

            errs = validate_row(row)
            if errs:
                report["invalid_rows"].append({"id": rid, "name": row.get("name"), "errors": errs})
            warns = coherence_warnings(row)
            if warns:
                report["coherence_warnings"].append({"id": rid, "name": row.get("name"), "warnings": warns})

            row["_pass"] = pass_letter
            row["_batch_file"] = fname
            rows_by_id[rid] = row

    found = set(rows_by_id)
    report["rows"] = len(found)
    report["missing_ids"] = sorted(set(range(1, 101)) - found)
    report["clean_rows"] = report["rows"] - len(report["invalid_rows"])

    rows = [rows_by_id[i] for i in sorted(rows_by_id)]
    return rows, report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--strict", action="store_true",
                    help="exit non-zero if any row is missing or invalid")
    args = ap.parse_args()

    overall_ok = True
    for letter in ("A", "B"):
        rows, report = merge_pass(letter)
        out = os.path.join(DATA, "pass_%s.json" % letter.lower())
        with open(out, "w", encoding="utf-8") as fh:
            json.dump(rows, fh, indent=2, ensure_ascii=False)

        print("--- Pass %s ---" % letter)
        print("  batch files      : %d" % report["batch_files_found"])
        print("  rows merged      : %d/100" % report["rows"])
        print("  schema-clean rows: %d" % report["clean_rows"])
        if report["missing_ids"]:
            overall_ok = False
            print("  MISSING ids      : %s" % report["missing_ids"])
        if report["unparseable_files"]:
            overall_ok = False
            print("  UNPARSEABLE      : %s" % report["unparseable_files"])
        if report["duplicate_ids"]:
            print("  duplicate ids    : %s (first occurrence kept)" % sorted(set(report["duplicate_ids"])))
        if report["invalid_rows"]:
            overall_ok = False
            print("  INVALID rows     : %d" % len(report["invalid_rows"]))
            for bad in report["invalid_rows"][:10]:
                print("      id %-3s %-24s %s" % (bad["id"], bad["name"], "; ".join(bad["errors"][:3])))
        if report["coherence_warnings"]:
            print("  coherence warns  : %d rows contradict themselves (adjudicator will see these)"
                  % len(report["coherence_warnings"]))
            for w in report["coherence_warnings"][:5]:
                print("      id %-3s %-24s %s" % (w["id"], w["name"], "; ".join(w["warnings"])))
        print("  wrote %s" % os.path.relpath(out, ROOT))

        with open(os.path.join(DATA, "merge_report_%s.json" % letter.lower()), "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)

    if args.strict and not overall_ok:
        print("\nSTRICT: merge incomplete or invalid rows present.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
