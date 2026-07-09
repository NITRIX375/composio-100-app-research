"""Cluster the 100 rows and compute the patterns. Plain arithmetic — no LLM.

The brief's actual ask is "insight over raw table". So this file's job is to turn 100 rows into a
small number of statements a reviewer can act on, and to rank what Composio should build next.

Everything here is deterministic and re-derivable from data/results.json, which means every number
on the final page can be traced back to a row, and every row back to a URL.

Usage:  python3 agent/analyze.py
"""

import json
import os
import sys
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from schema import get_path  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

SELF_SERVE = frozenset(["self_serve_free", "self_serve_trial"])
GATED = frozenset(["paid_plan", "admin_approval", "partner_gated"])

BREADTH_POINTS = {"broad": 3, "moderate": 2, "narrow": 1, "unclear": 0}
VERDICT_POINTS = {"buildable_today": 4, "buildable_with_friction": 2, "blocked": 0}
ACCESS_POINTS = {"self_serve_free": 3, "self_serve_trial": 2, "paid_plan": 1,
                 "admin_approval": 1, "partner_gated": 0, "unclear": 0}


def pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


def covered(row: Dict[str, Any]) -> bool:
    return bool((row.get("composio") or {}).get("toolkit_exists"))


def toolkit_score(row: Dict[str, Any]) -> int:
    """How attractive is this as the next toolkit to build? Explainable on purpose."""
    return (VERDICT_POINTS.get(get_path(row, "buildability.verdict"), 0)
            + ACCESS_POINTS.get(get_path(row, "access.type"), 0)
            + BREADTH_POINTS.get(get_path(row, "api_surface.breadth"), 0)
            + (1 if row.get("confidence") == "high" else 0))


def main() -> int:
    with open(os.path.join(DATA, "results.json"), "r", encoding="utf-8") as fh:
        rows: List[Dict[str, Any]] = json.load(fh)

    n = len(rows)
    cats = sorted({r["category"] for r in rows})

    # ---- distributions
    auth_counter: Counter = Counter()
    for r in rows:
        for a in r.get("auth_methods") or []:
            auth_counter[a] += 1
    # An app supporting both oauth2 and api_key counts once in each; also track apps-with-oauth.
    apps_with_oauth = sum(1 for r in rows if "oauth2" in (r.get("auth_methods") or []))
    apps_with_apikey = sum(1 for r in rows if "api_key" in (r.get("auth_methods") or []))
    apps_oauth_only = sum(1 for r in rows if (r.get("auth_methods") or []) == ["oauth2"])

    access_counter = Counter(get_path(r, "access.type") for r in rows)
    verdict_counter = Counter(get_path(r, "buildability.verdict") for r in rows)
    blocker_counter = Counter(get_path(r, "buildability.blocker") for r in rows
                              if get_path(r, "buildability.verdict") != "buildable_today")
    mcp_counter = Counter(get_path(r, "api_surface.existing_mcp") for r in rows)
    shape_counter = Counter(r.get("integration_shape") for r in rows)
    api_type_counter = Counter(get_path(r, "api_surface.type") for r in rows)
    breadth_counter = Counter(get_path(r, "api_surface.breadth") for r in rows)
    confidence_counter = Counter(r.get("confidence") for r in rows)

    self_serve_n = sum(1 for r in rows if get_path(r, "access.type") in SELF_SERVE)
    gated_n = sum(1 for r in rows if get_path(r, "access.type") in GATED)

    # ---- by category
    by_category = {}
    for c in cats:
        sub = [r for r in rows if r["category"] == c]
        ss = sum(1 for r in sub if get_path(r, "access.type") in SELF_SERVE)
        bt = sum(1 for r in sub if get_path(r, "buildability.verdict") == "buildable_today")
        auth_c: Counter = Counter()
        for r in sub:
            for a in r.get("auth_methods") or []:
                auth_c[a] += 1
        mcp_any = sum(1 for r in sub if get_path(r, "api_surface.existing_mcp") in ("official", "community"))
        by_category[c] = {
            "apps": len(sub),
            "self_serve": ss,
            "self_serve_pct": pct(ss, len(sub)),
            "buildable_today": bt,
            "buildable_today_pct": pct(bt, len(sub)),
            "dominant_auth": auth_c.most_common(1)[0][0] if auth_c else None,
            "auth_mix": dict(auth_c),
            "with_mcp": mcp_any,
            "already_in_composio": sum(1 for r in sub if covered(r)),
        }

    # ---- auth x access cross-tab (the interesting correlation)
    cross: Dict[str, Dict[str, int]] = defaultdict(lambda: defaultdict(int))
    for r in rows:
        acc = get_path(r, "access.type")
        for a in r.get("auth_methods") or []:
            cross[a][acc] += 1
    auth_x_access = {a: dict(v) for a, v in cross.items()}

    # For the headline: among apps whose ONLY auth is api_key, how many are self-serve?
    apikey_only = [r for r in rows if (r.get("auth_methods") or []) == ["api_key"]]
    apikey_only_self_serve = sum(1 for r in apikey_only if get_path(r, "access.type") in SELF_SERVE)
    oauth_apps = [r for r in rows if "oauth2" in (r.get("auth_methods") or [])]
    oauth_self_serve = sum(1 for r in oauth_apps if get_path(r, "access.type") in SELF_SERVE)

    # ---- Composio coverage
    covered_n = sum(1 for r in rows if covered(r))
    not_covered = [r for r in rows if not covered(r)]

    # ---- rankings
    candidates = [r for r in not_covered if r.get("integration_shape") == "hosted_api_toolkit"]
    ranked = sorted(candidates, key=lambda r: (-toolkit_score(r), r["name"]))
    next_toolkits = [{
        "id": r["id"], "name": r["name"], "category": r["category"], "score": toolkit_score(r),
        "auth": r.get("auth_methods"), "access": get_path(r, "access.type"),
        "breadth": get_path(r, "api_surface.breadth"),
        "api": get_path(r, "api_surface.type"),
        "verdict": get_path(r, "buildability.verdict"),
        "existing_mcp": get_path(r, "api_surface.existing_mcp"),
        "confidence": r.get("confidence"),
        "evidence": (r.get("sources") or [None])[0],
    } for r in ranked[:10]]

    outreach = [r for r in not_covered
                if get_path(r, "access.type") == "partner_gated"
                or get_path(r, "buildability.blocker") in ("partner_gated", "enterprise_only")]
    needs_outreach = [{
        "id": r["id"], "name": r["name"], "category": r["category"],
        "blocker": get_path(r, "buildability.blocker"),
        "gate_reason": get_path(r, "access.gate_reason"),
        "evidence": (r.get("sources") or [None])[0],
    } for r in sorted(outreach, key=lambda r: r["name"])]

    easy_wins = [r for r in not_covered
                 if get_path(r, "buildability.verdict") == "buildable_today"
                 and get_path(r, "access.type") == "self_serve_free"]

    # ---- the apps that are not APIs at all
    non_api = [{"id": r["id"], "name": r["name"], "shape": r["integration_shape"],
                "why": get_path(r, "buildability.blocker_detail") or r.get("notes")}
               for r in rows if r.get("integration_shape") in ("cli_or_oss_skill", "no_surface")]

    # ---- honesty: where the agent struggled
    low_conf = [{"id": r["id"], "name": r["name"], "notes": r.get("notes")}
                for r in rows if r.get("confidence") == "low"]
    contested = [{"id": r["id"], "name": r["name"],
                  "fields": (r.get("provenance") or {}).get("contested_unresolved", [])}
                 for r in rows if (r.get("provenance") or {}).get("contested_unresolved")]

    mcp_any_n = mcp_counter.get("official", 0) + mcp_counter.get("community", 0)
    top_blocker = blocker_counter.most_common(1)[0] if blocker_counter else (None, 0)

    # ---- headline sentences, DERIVED from the numbers.
    # Every claim below is generated from the computed distributions, and the comparative claims are
    # gated on whether the gap is actually large enough to mean anything. A hypothesis that the data
    # does not support gets reported as unsupported, not quietly reworded into something that sounds
    # true. (The original hypothesis here was "OAuth2 is where the gatekeeping lives." It isn't.)
    ak_ss = pct(apikey_only_self_serve, len(apikey_only))
    oa_ss = pct(oauth_self_serve, len(oauth_apps))
    auth_gap = abs(ak_ss - oa_ss)

    cat_sorted = sorted(by_category.items(), key=lambda kv: -kv[1]["self_serve_pct"])
    best_cat, best_s = cat_sorted[0]
    worst_cat, worst_s = cat_sorted[-1]
    cat_gap = best_s["self_serve_pct"] - worst_s["self_serve_pct"]

    mcp_by_cat = [s["with_mcp"] for s in by_category.values()]
    mcp_min, mcp_max = min(mcp_by_cat), max(mcp_by_cat)
    mcp_official = mcp_counter.get("official", 0)

    if auth_gap >= 15:
        auth_line = ("%.0f%% of API-key-only apps are self-serve versus %.0f%% of OAuth2 apps — a "
                     "%.0f-point gap. OAuth2 is where the gatekeeping lives." % (ak_ss, oa_ss, auth_gap))
    else:
        auth_line = (
            "Auth method barely predicts gating. %.0f%% of API-key-only apps are self-serve against "
            "%.0f%% of OAuth2 apps — a %.0f-point gap, which is noise at n=%d. What predicts gating is "
            "the category: %s is %.0f%% self-serve, %s is %.0f%%, a %.0f-point spread. Where an app sits "
            "in someone's org chart tells you more about its gate than its auth flow does."
            % (ak_ss, oa_ss, auth_gap, len(apikey_only), best_cat, best_s["self_serve_pct"],
               worst_cat, worst_s["self_serve_pct"], cat_gap))

    if mcp_min >= 6:
        mcp_line = (
            "MCP is not the future here, it is the present: %d of 100 apps already have an MCP server "
            "(%d of them vendor-official), and it is flat across every category — no category has fewer "
            "than %d of 10. The scarce thing is no longer an agent interface; it is credentials."
            % (mcp_any_n, mcp_official, mcp_min))
    else:
        mcp_line = ("%d of 100 already have an MCP server (%d official). Coverage ranges from %d to %d "
                    "of 10 across categories." % (mcp_any_n, mcp_official, mcp_min, mcp_max))

    headlines = [
        "Composio already ships a toolkit for %d of these 100 apps. The other %d are the actual question."
        % (covered_n, n - covered_n),

        "%d of 100 apps (%.0f%%) let a developer self-serve credentials; %d (%.0f%%) are gated behind "
        "payment, an admin, or a sales conversation. Only %d are buildable today with no friction at all."
        % (self_serve_n, pct(self_serve_n, n), gated_n, pct(gated_n, n),
           verdict_counter.get("buildable_today", 0)),

        auth_line,

        "The most common blocker is '%s' (%d of the %d apps that are not buildable today) — a billing "
        "problem, not an engineering one."
        % (top_blocker[0], top_blocker[1], n - verdict_counter.get("buildable_today", 0)),

        mcp_line,

        "%d of the 100 are not hosted SaaS APIs at all, and %d more are MCP-server-first. Wrapping those "
        "in an OAuth toolkit is the wrong primitive: they need a sandboxed command-execution skill, or "
        "a passthrough to the MCP server that already exists."
        % (len(non_api), shape_counter.get("mcp_server", 0)),

        "%d apps are buildable today, self-serve, and not yet in the catalog. Those are the easy wins."
        % len(easy_wins),
    ]

    patterns = {
        "totals": {
            "apps": n,
            "categories": len(cats),
            "already_in_composio_catalog": covered_n,
            "not_in_catalog": n - covered_n,
            "self_serve": self_serve_n,
            "self_serve_pct": pct(self_serve_n, n),
            "gated": gated_n,
            "gated_pct": pct(gated_n, n),
            "buildable_today": verdict_counter.get("buildable_today", 0),
            "buildable_with_friction": verdict_counter.get("buildable_with_friction", 0),
            "blocked": verdict_counter.get("blocked", 0),
            "with_any_mcp": mcp_any_n,
            "apps_with_oauth2": apps_with_oauth,
            "apps_with_api_key": apps_with_apikey,
            "apps_oauth2_only": apps_oauth_only,
        },
        "headlines": headlines,
        "distributions": {
            "auth_methods": dict(auth_counter.most_common()),
            "access_type": dict(access_counter.most_common()),
            "verdict": dict(verdict_counter.most_common()),
            "blocker_among_not_buildable": dict(blocker_counter.most_common()),
            "existing_mcp": dict(mcp_counter.most_common()),
            "integration_shape": dict(shape_counter.most_common()),
            "api_surface_type": dict(api_type_counter.most_common()),
            "api_breadth": dict(breadth_counter.most_common()),
            "confidence": dict(confidence_counter.most_common()),
        },
        "by_category": by_category,
        "auth_x_access": auth_x_access,
        "auth_gatekeeping": {
            "api_key_only_apps": len(apikey_only),
            "api_key_only_self_serve": apikey_only_self_serve,
            "api_key_only_self_serve_pct": pct(apikey_only_self_serve, len(apikey_only)),
            "oauth2_apps": len(oauth_apps),
            "oauth2_self_serve": oauth_self_serve,
            "oauth2_self_serve_pct": pct(oauth_self_serve, len(oauth_apps)),
        },
        "recommendations": {
            "scoring_function": "verdict(0-4) + access(0-3) + breadth(0-3) + confidence_high(0-1); "
                                "only apps not already in the Composio catalog whose integration_shape "
                                "is hosted_api_toolkit are eligible",
            "next_10_toolkits": next_toolkits,
            "needs_bd_outreach": needs_outreach,
            "easy_wins_count": len(easy_wins),
            "easy_wins": [{"id": r["id"], "name": r["name"], "category": r["category"]} for r in easy_wins],
        },
        "not_an_api": non_api,
        "honesty": {
            "low_confidence_apps": low_conf,
            "unresolved_contested_fields": contested,
        },
    }

    with open(os.path.join(DATA, "patterns.json"), "w", encoding="utf-8") as fh:
        json.dump(patterns, fh, indent=2, ensure_ascii=False)

    print("Patterns computed over %d apps\n" % n)
    for h in headlines:
        print("  * %s" % h)
    print("\nTop next toolkits to build:")
    for t in next_toolkits:
        print("  %2d  %-26s %-34s score=%d" % (t["id"], t["name"], t["category"], t["score"]))
    print("\nNeeds BD outreach: %d apps" % len(needs_outreach))
    print("wrote data/patterns.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
