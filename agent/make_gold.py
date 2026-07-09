"""Generate the blind gold-set checklist for a human to fill in by hand.

Blind means: the checklist shows the app, its category, and the documentation URL from the
assignment brief. It shows NO agent answer. If the human sees what the agent said, they anchor to
it, and the resulting "verification" measures agreement with the agent rather than truth.

Selection is stratified across categories and biased toward rows the agent itself flagged as
low-confidence — using agent confidence to *choose* what to check leaks nothing, because the answers
stay hidden.

Usage:
    python3 agent/make_gold.py --n 15
Then fill in verification/gold_set.json by hand, and run:
    python3 agent/verify.py score
"""

import argparse
import json
import os
import sys
from typing import Any, Dict, List

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DATA = os.path.join(ROOT, "data")
VERIF = os.path.join(ROOT, "verification")

CONF_RANK = {"low": 0, "medium": 1, "high": 2}

FIELD_HELP = [
    ("auth_methods", "oauth2 | api_key | basic | bearer_token | pat | jwt | hmac_signature | aws_sigv4 | none | other | unclear   (a LIST — all that the public API supports)"),
    ("access.type", "self_serve_free | self_serve_trial | paid_plan | admin_approval | partner_gated | unclear"),
    ("api_surface.type", "rest | graphql | rest+graphql | soap | grpc | sdk_only | none_public | unclear"),
    ("api_surface.breadth", "narrow (<10 endpoints) | moderate (10-50) | broad (>50) | unclear"),
    ("api_surface.existing_mcp", "official | community | none | unclear"),
    ("integration_shape", "hosted_api_toolkit | cli_or_oss_skill | mcp_server | no_surface"),
    ("buildability.verdict", "buildable_today | buildable_with_friction | blocked"),
    ("buildability.blocker", "none | partner_gated | paid_plan_required | admin_approval_required | app_review_required | no_public_api | private_beta_waitlist | enterprise_only | restricted_scope | unclear"),
]


def pick(rows: List[Dict[str, Any]], n: int) -> List[Dict[str, Any]]:
    by_cat: Dict[str, List[Dict[str, Any]]] = {}
    for r in rows:
        by_cat.setdefault(r["category"], []).append(r)

    chosen: List[Dict[str, Any]] = []

    # One per category: the row the agent was least sure about. This is where errors live.
    for cat in sorted(by_cat):
        pool = sorted(by_cat[cat], key=lambda r: (CONF_RANK.get(r.get("confidence"), 3), r["id"]))
        chosen.append(pool[0])

    # Then fill the remainder with rows the agent was MOST sure about. Without these the gold set
    # is all hard cases, and the measured accuracy describes the tail rather than the dataset —
    # a conservative number, but the wrong one. The mix keeps it a real estimate.
    # Round-robin across categories so the easy half is spread, not clustered in whichever
    # category happens to sort first.
    picked = {r["id"] for r in chosen}
    cats = sorted(by_cat)
    ci = 0
    while len(chosen) < n and ci < len(cats) * 4:
        cat = cats[ci % len(cats)]
        pool = [r for r in sorted(by_cat[cat],
                                  key=lambda r: (-CONF_RANK.get(r.get("confidence"), 0), r["id"]))
                if r["id"] not in picked]
        if pool:
            chosen.append(pool[0])
            picked.add(pool[0]["id"])
        ci += 1

    return sorted(chosen[:n], key=lambda r: r["id"])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=15)
    ap.add_argument("--source", default=os.path.join(DATA, "results.json"))
    args = ap.parse_args()

    with open(args.source, "r", encoding="utf-8") as fh:
        rows = json.load(fh)
    with open(os.path.join(DATA, "apps.json"), "r", encoding="utf-8") as fh:
        hints = {a["id"]: a["hint_url"] for a in json.load(fh)}

    gold = pick(rows, args.n)

    # --- human-facing checklist (NO agent answers)
    md = [
        "# Gold set — blind hand verification",
        "",
        "**Do not look at `data/results.json` before finishing this.** The whole point is that these",
        "answers are formed independently. If you anchor to the agent's answer, this measures",
        "agreement, not accuracy, and the number on the case-study page becomes a lie.",
        "",
        "For each app: open the docs URL, find the authentication page, the pricing / API-access page,",
        "and the API reference index. Then fill in the matching entry in `verification/gold_set.json`.",
        "",
        "Leave any field blank (delete the key) if the docs genuinely do not settle it — a blank is not",
        "scored, and that is better than a guess.",
        "",
        "## Field values",
        "",
    ]
    for field, help_text in FIELD_HELP:
        md.append("- `%s` — %s" % (field, help_text))
    md += ["", "## The %d apps" % len(gold), ""]

    for i, r in enumerate(gold, 1):
        md += [
            "### %d. %s  <span>(id %d)</span>" % (i, r["name"], r["id"]),
            "",
            "- Category: %s" % r["category"],
            "- Start here: <https://%s>" % str(hints.get(r["id"], "")).split(" ")[0],
            "- Key question: can a developer get working API credentials **without** paying, without",
            "  an admin approving, and without a sales call?",
            "",
        ]

    with open(os.path.join(VERIF, "gold_checklist.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(md))

    # --- template the human fills in (ids + names only)
    template = [{"id": r["id"], "name": r["name"], "_comment": "fill fields below; delete any you cannot determine"}
                for r in gold]
    path = os.path.join(VERIF, "gold_set.json")
    if os.path.exists(path):
        print("gold_set.json already exists — not overwriting.")
    else:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(template, fh, indent=2, ensure_ascii=False)

    print("Gold set: %d apps, stratified across %d categories"
          % (len(gold), len({r["category"] for r in gold})))
    for r in gold:
        print("  id %-3d %-26s %-34s (agent confidence: %s)"
              % (r["id"], r["name"], r["category"], r.get("confidence")))
    print("\nwrote verification/gold_checklist.md and verification/gold_set.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
