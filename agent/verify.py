"""The verification loop. Three subcommands, run in order.

    diff   Compare Pass A (docs-first) against Pass B (search-first), field by field.
           Writes data/disagreements.json — the worklist for the adjudicator agents.

    build  Assemble the final data/results.json:
             - fields where A and B agree      -> take the agreed value  (provenance: agreed)
             - fields where they disagree      -> take the adjudicator's ruling (provenance: adjudicated)
             - disagreements never adjudicated -> keep A, mark contested, downgrade confidence

    score  Measure accuracy against the human-verified gold set.

The distinction this file exists to enforce, and which most submissions blur:

    AGREEMENT  (A vs B, all 100 apps)  is a reliability signal. Two agents can agree and both be wrong.
    ACCURACY   (vs the human gold set) is the real number. It is the only thing that can be called accuracy.

We report both, separately, and we never call the first one the second.
"""

import argparse
import json
import os
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema import (COMPARED_FIELDS, HIGH_VALUE_FIELDS, get_path, set_path,  # noqa: E402
                    normalise_value)

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
RAW = os.path.join(DATA, "raw")
VERIF = os.path.join(ROOT, "verification")


def _load(path: str) -> Any:
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _dump(obj: Any, path: str) -> None:
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, indent=2, ensure_ascii=False)


def _by_id(rows: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
    return {r["id"]: r for r in rows}


def _fmt(value: Any) -> Any:
    """JSON-safe rendering of a normalised value (frozenset -> sorted list)."""
    if isinstance(value, frozenset):
        return sorted(value)
    return value


# ------------------------------------------------------------------ diff

def cmd_diff(_args: argparse.Namespace) -> int:
    a = _by_id(_load(os.path.join(DATA, "pass_a.json")))
    b = _by_id(_load(os.path.join(DATA, "pass_b.json")))
    common = sorted(set(a) & set(b))

    field_agree: Counter = Counter()
    field_total: Counter = Counter()
    disagreements: List[Dict[str, Any]] = []

    for rid in common:
        ra, rb = a[rid], b[rid]
        conflicts = []
        for field in COMPARED_FIELDS:
            va, vb = normalise_value(field, get_path(ra, field)), normalise_value(field, get_path(rb, field))
            field_total[field] += 1
            if va == vb:
                field_agree[field] += 1
            else:
                conflicts.append({
                    "field": field,
                    "pass_a": _fmt(va),
                    "pass_b": _fmt(vb),
                    "high_value": field in HIGH_VALUE_FIELDS,
                })
        if conflicts:
            disagreements.append({
                "id": rid,
                "name": ra.get("name"),
                "category": ra.get("category"),
                "conflicts": conflicts,
                "pass_a_sources": (ra.get("sources") or [])[:4],
                "pass_b_sources": (rb.get("sources") or [])[:4],
                "pass_a_confidence": ra.get("confidence"),
                "pass_b_confidence": rb.get("confidence"),
            })

    per_field = {}
    for f in COMPARED_FIELDS:
        t = field_total[f]
        per_field[f] = {
            "agree": field_agree[f],
            "total": t,
            "agreement_rate": round(field_agree[f] / t, 4) if t else None,
        }

    total_cells = sum(field_total.values())
    agreed_cells = sum(field_agree.values())
    summary = {
        "apps_compared": len(common),
        "fields_per_app": len(COMPARED_FIELDS),
        "cells_compared": total_cells,
        "cells_agreed": agreed_cells,
        "overall_agreement_rate": round(agreed_cells / total_cells, 4) if total_cells else None,
        "apps_fully_agreed": len(common) - len(disagreements),
        "apps_with_any_disagreement": len(disagreements),
        "per_field": per_field,
    }

    _dump({"summary": summary, "disagreements": disagreements},
          os.path.join(DATA, "disagreements.json"))

    print("Inter-pass agreement (A docs-first vs B search-first)")
    print("  apps compared            : %d" % summary["apps_compared"])
    print("  overall cell agreement   : %.1f%%" % (summary["overall_agreement_rate"] * 100))
    print("  apps with 0 disagreements: %d" % summary["apps_fully_agreed"])
    print("  apps needing adjudication: %d" % summary["apps_with_any_disagreement"])
    print("\n  least reliable fields:")
    for f, s in sorted(per_field.items(), key=lambda kv: kv[1]["agreement_rate"] or 0):
        print("    %-28s %5.1f%%  (%d/%d)" % (f, (s["agreement_rate"] or 0) * 100, s["agree"], s["total"]))
    print("\n  NOTE: agreement is a reliability signal, not accuracy. Accuracy comes from `score`.")
    return 0


# ----------------------------------------------------------------- build

def load_adjudications() -> Dict[Tuple[int, str], Dict[str, Any]]:
    """Read data/raw/adjudicated_*.json -> {(app_id, field): ruling}."""
    out: Dict[Tuple[int, str], Dict[str, Any]] = {}
    if not os.path.isdir(RAW):
        return out
    for fname in sorted(os.listdir(RAW)):
        if not (fname.startswith("adjudicated_") and fname.endswith(".json")):
            continue
        try:
            data = _load(os.path.join(RAW, fname))
        except Exception:  # noqa: BLE001
            print("  WARNING: could not parse %s" % fname)
            continue
        for entry in data if isinstance(data, list) else []:
            rid = entry.get("id")
            for ruling in entry.get("rulings", []):
                field = ruling.get("field")
                if rid is not None and field:
                    out[(rid, field)] = ruling
    return out


def cmd_build(_args: argparse.Namespace) -> int:
    a = _by_id(_load(os.path.join(DATA, "pass_a.json")))
    b = _by_id(_load(os.path.join(DATA, "pass_b.json")))
    rulings = load_adjudications()
    print("  loaded %d adjudicated field rulings" % len(rulings))

    results: List[Dict[str, Any]] = []
    stats = Counter()

    for rid in sorted(a):
        ra = json.loads(json.dumps(a[rid]))  # deep copy
        rb = b.get(rid)
        provenance: Dict[str, str] = {}
        contested: List[str] = []

        for field in COMPARED_FIELDS:
            va = normalise_value(field, get_path(ra, field))
            vb = normalise_value(field, get_path(rb, field)) if rb else None

            if rb is None:
                provenance[field] = "single_pass_only"
                stats["single_pass_only"] += 1
            elif va == vb:
                provenance[field] = "agreed"
                stats["agreed"] += 1
            else:
                ruling = rulings.get((rid, field))
                if ruling and "correct_value" in ruling:
                    set_path(ra, field, ruling["correct_value"])
                    provenance[field] = "adjudicated:%s" % ruling.get("winner", "?")
                    stats["adjudicated"] += 1
                else:
                    provenance[field] = "unresolved_kept_A"
                    contested.append(field)
                    stats["unresolved"] += 1

        # Union the evidence from both passes: more citations, all of them link-checked later.
        sources = list(dict.fromkeys((ra.get("sources") or []) + ((rb or {}).get("sources") or [])))
        ra["sources"] = sources

        if contested:
            ra["confidence"] = "low" if ra.get("confidence") == "high" else ra.get("confidence")

        note_bits = [n for n in [ra.get("notes"), (rb or {}).get("notes")] if n and n.strip() and n.strip().lower() != "null"]
        if note_bits:
            ra["notes"] = " | ".join(dict.fromkeys(note_bits))

        ra["provenance"] = {
            "fields": provenance,
            "contested_unresolved": contested,
            "pass_a_confidence": a[rid].get("confidence"),
            "pass_b_confidence": (rb or {}).get("confidence"),
        }
        ra.pop("_pass", None)
        ra.pop("_batch_file", None)
        results.append(ra)

    _dump(results, os.path.join(DATA, "results.json"))
    print("Built data/results.json with %d rows" % len(results))
    print("  agreed fields      : %d" % stats["agreed"])
    print("  adjudicated fields : %d" % stats["adjudicated"])
    print("  unresolved (kept A): %d" % stats["unresolved"])
    if stats["single_pass_only"]:
        print("  single-pass only   : %d  (pass B missing for some apps)" % stats["single_pass_only"])
    return 0


# ----------------------------------------------------------------- score

def score_against_gold(rows: Dict[int, Dict[str, Any]], gold: List[Dict[str, Any]],
                       label: str) -> Dict[str, Any]:
    per_field_hits: Counter = Counter()
    per_field_total: Counter = Counter()
    misses: List[Dict[str, Any]] = []

    for g in gold:
        rid = g["id"]
        row = rows.get(rid)
        if not row:
            continue
        for field in COMPARED_FIELDS:
            if field not in g:
                continue  # human left it blank -> not scored
            expected = normalise_value(field, g[field])
            actual = normalise_value(field, get_path(row, field))
            per_field_total[field] += 1
            if expected == actual:
                per_field_hits[field] += 1
            else:
                misses.append({
                    "id": rid, "name": g.get("name") or row.get("name"), "field": field,
                    "expected_human": _fmt(expected), "got_%s" % label: _fmt(actual),
                })

    total = sum(per_field_total.values())
    hits = sum(per_field_hits.values())
    return {
        "label": label,
        "gold_apps": len({g["id"] for g in gold if g["id"] in rows}),
        "cells_scored": total,
        "cells_correct": hits,
        "accuracy": round(hits / total, 4) if total else None,
        "per_field": {
            f: {"correct": per_field_hits[f], "total": per_field_total[f],
                "accuracy": round(per_field_hits[f] / per_field_total[f], 4) if per_field_total[f] else None}
            for f in COMPARED_FIELDS if per_field_total[f]
        },
        "misses": misses,
    }


def cmd_score(_args: argparse.Namespace) -> int:
    gold_path = os.path.join(VERIF, "gold_set.json")
    if not os.path.exists(gold_path):
        print("No gold set at %s — run the human verification first." % os.path.relpath(gold_path, ROOT),
              file=sys.stderr)
        return 1

    gold = _load(gold_path)
    gold = [g for g in gold if g.get("id") and any(f in g for f in COMPARED_FIELDS)]
    if not gold:
        print("Gold set is empty (no fields filled in).", file=sys.stderr)
        return 1

    pass_a = _by_id(_load(os.path.join(DATA, "pass_a.json")))
    final = _by_id(_load(os.path.join(DATA, "results.json")))

    before = score_against_gold(pass_a, gold, "pass_a")
    after = score_against_gold(final, gold, "final")

    disagree = _load(os.path.join(DATA, "disagreements.json"))["summary"]
    enrich_path = os.path.join(DATA, "enrichment_report.json")
    enrichment = _load(enrich_path) if os.path.exists(enrich_path) else {}

    delta = None
    if before["accuracy"] is not None and after["accuracy"] is not None:
        delta = round(after["accuracy"] - before["accuracy"], 4)

    report = {
        "method": {
            "agreement": "Pass A (docs-first) vs Pass B (search-first) across all 100 apps. "
                         "A reliability signal, NOT accuracy: two agents can agree and both be wrong.",
            "accuracy": "Measured only against the human-verified gold set. This is the real number.",
            "gold_set_is_blind": "The human filled the checklist without seeing any agent answer.",
        },
        "inter_pass_agreement": disagree,
        "accuracy_before_loops": before,
        "accuracy_after_loops": after,
        "accuracy_delta": delta,
        "mechanical_checks": {
            "link_liveness": enrichment.get("links"),
            "composio_catalog": enrichment.get("catalog"),
        },
    }
    _dump(report, os.path.join(DATA, "verification.json"))

    print("Accuracy against the human gold set (%d apps)" % before["gold_apps"])
    print("  before verification loops (Pass A raw): %.1f%%  (%d/%d cells)"
          % ((before["accuracy"] or 0) * 100, before["cells_correct"], before["cells_scored"]))
    print("  after  verification loops (final)     : %.1f%%  (%d/%d cells)"
          % ((after["accuracy"] or 0) * 100, after["cells_correct"], after["cells_scored"]))
    if delta is not None:
        arrow = "+" if delta >= 0 else ""
        print("  delta                                : %s%.1f pts" % (arrow, delta * 100))
        if delta < 0:
            print("  NOTE: accuracy went DOWN. Report this honestly; do not hide it.")
    print("\n  remaining misses after loops: %d" % len(after["misses"]))
    for m in after["misses"][:12]:
        print("    id %-3s %-24s %-26s human=%-18s agent=%s"
              % (m["id"], str(m["name"])[:24], m["field"], m["expected_human"], m.get("got_final")))
    print("\nwrote data/verification.json")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("diff", help="compare pass A vs pass B, emit adjudication worklist")
    sub.add_parser("build", help="assemble final results.json from both passes + adjudications")
    sub.add_parser("score", help="score before/after accuracy against the human gold set")
    args = ap.parse_args()
    return {"diff": cmd_diff, "build": cmd_build, "score": cmd_score}[args.cmd](args)


if __name__ == "__main__":
    sys.exit(main())
