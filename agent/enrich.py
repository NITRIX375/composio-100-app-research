"""Mechanical verification loops. No LLM involved — these are deterministic and cheap.

Two independent checks that an agent cannot talk its way around:

1. LINK LIVENESS  Every URL an agent cited gets an HTTP request. Fabricated citations are the
   single most common failure mode of LLM research, and every claim in this dataset rests on a URL.
   We distinguish carefully:
       ok        2xx                       - the page exists
       blocked   401/403/429               - exists but bot-walled (NOT evidence of fabrication)
       dead      404/410                   - page does not exist
       dns_error hostname does not resolve - strong evidence the URL was invented
   Only `dead` and `dns_error` count as fabrication suspects. Calling a Cloudflare 403 a
   hallucination would be dishonest, and would flatter our own numbers.

2. COMPOSIO CATALOG  Which of the 100 does Composio already ship a toolkit for? With an API key we
   read the catalog endpoint directly; without one we probe the public toolkit directory. This
   turns the deliverable from "100 rows" into "here is your coverage gap".

Usage:
    python3 agent/enrich.py --in data/results.json --out data/results.json
    python3 agent/enrich.py --in data/pass_a.json --out data/pass_a_checked.json --skip-catalog
    python3 agent/enrich.py --catalog-only
"""

import argparse
import json
import os
import re
import socket
import ssl
import sys
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Any, Dict, List, Optional, Set, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")

UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/125.0 Safari/537.36")
TIMEOUT = 12
WORKERS = 12

CATALOG_API = "https://backend.composio.dev/api/v3/toolkits"
TOOLKIT_PAGE = "https://composio.dev/toolkits/%s"

_SSL_CTX = ssl.create_default_context()


# ---------------------------------------------------------------- link liveness

def classify(url: str) -> Dict[str, Any]:
    """One HTTP request. Returns {status, code, note}."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CTX) as resp:
            return {"status": "ok", "code": resp.getcode(), "final_url": resp.geturl()}
    except urllib.error.HTTPError as e:
        code = e.code
        if code in (401, 403, 429):
            return {"status": "blocked", "code": code, "note": "exists but bot-walled"}
        if code in (404, 410):
            return {"status": "dead", "code": code, "note": "page does not exist"}
        if 500 <= code < 600:
            return {"status": "server_error", "code": code}
        return {"status": "other_http", "code": code}
    except urllib.error.URLError as e:
        reason = getattr(e, "reason", e)
        if isinstance(reason, socket.gaierror):
            return {"status": "dns_error", "code": None, "note": "hostname does not resolve"}
        return {"status": "error", "code": None, "note": str(reason)[:120]}
    except (socket.timeout, TimeoutError):
        return {"status": "timeout", "code": None}
    except Exception as e:  # noqa: BLE001 - a link check must never crash the pipeline
        return {"status": "error", "code": None, "note": type(e).__name__}


FABRICATION_SUSPECT = frozenset(["dead", "dns_error"])


def check_links(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    urls: Set[str] = set()
    for row in rows:
        for u in row.get("sources") or []:
            if isinstance(u, str) and u.startswith("http"):
                urls.add(u)
        for path in ("access", "api_surface"):
            u = (row.get(path) or {}).get("evidence_url")
            if isinstance(u, str) and u.startswith("http"):
                urls.add(u)

    url_list = sorted(urls)
    print("  checking %d unique URLs with %d workers..." % (len(url_list), WORKERS))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(classify, url_list))
    return dict(zip(url_list, results))


def apply_link_check(rows: List[Dict[str, Any]], checked: Dict[str, Dict[str, Any]]) -> Dict[str, Any]:
    totals: Dict[str, int] = {}
    rows_with_suspect = 0

    for row in rows:
        urls = list(row.get("sources") or [])
        for path in ("access", "api_surface"):
            u = (row.get(path) or {}).get("evidence_url")
            if u and u not in urls:
                urls.append(u)

        per_url = {}
        suspects = []
        for u in urls:
            res = checked.get(u)
            if not res:
                continue
            per_url[u] = res
            totals[res["status"]] = totals.get(res["status"], 0) + 1
            if res["status"] in FABRICATION_SUSPECT:
                suspects.append(u)

        row["link_check"] = {
            "urls_checked": len(per_url),
            "fabrication_suspects": suspects,
            "per_url": per_url,
        }
        if suspects:
            rows_with_suspect += 1

    checked_total = sum(totals.values())
    suspect_total = sum(totals.get(s, 0) for s in FABRICATION_SUSPECT)
    return {
        "unique_urls": len(checked),
        "url_checks": checked_total,
        "by_status": totals,
        "fabrication_suspects": suspect_total,
        "fabrication_rate": round(suspect_total / checked_total, 4) if checked_total else 0.0,
        "rows_with_suspect_url": rows_with_suspect,
    }


# ------------------------------------------------------------- composio catalog

def _norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", s.lower())


# Toolkits whose Composio slug is not derivable from the app name. Without these the probe reports
# false negatives and overstates the coverage gap — which would flatter the "here's what to build
# next" story by inventing work Composio has already done. Verified by probing each slug directly.
ALIASES: Dict[str, List[str]] = {
    "WhatsApp Business": ["whatsapp"],
    "Google Ads": ["googleads"],
    "Meta Ads": ["facebook"],
    "LinkedIn Ads": ["linkedin"],
    "Monday.com": ["monday"],
    "Zoho CRM": ["zoho"],
}


def slug_candidates(name: str) -> List[str]:
    base = name.lower()
    base = re.sub(r"\(.*?\)", "", base).strip()          # "Lark (Larksuite)" -> "lark"
    base = base.replace("&", "and")
    base = re.sub(r"[^a-z0-9\s._-]", "", base).strip()
    compact = re.sub(r"[\s._-]+", "", base)              # "zoho crm" -> "zohocrm"
    underscored = re.sub(r"[\s.-]+", "_", base)          # "zoho crm" -> "zoho_crm"
    hyphened = re.sub(r"[\s._]+", "-", base)             # "zoho crm" -> "zoho-crm"
    out = list(ALIASES.get(name, []))
    for c in (compact, underscored, hyphened, base):
        if c and c not in out:
            out.append(c)
    return out


def fetch_catalog_api(api_key: str) -> Optional[List[Dict[str, Any]]]:
    """Read the authenticated toolkit catalog. Returns None if it does not work."""
    items: List[Dict[str, Any]] = []
    cursor = None
    for _ in range(40):  # hard page cap
        url = CATALOG_API + ("?limit=100" if not cursor else "?limit=100&cursor=%s" % cursor)
        req = urllib.request.Request(url, headers={"x-api-key": api_key, "User-Agent": UA})
        try:
            with urllib.request.urlopen(req, timeout=TIMEOUT, context=_SSL_CTX) as resp:
                payload = json.loads(resp.read().decode("utf-8"))
        except Exception as e:  # noqa: BLE001
            print("  catalog API failed (%s: %s)" % (type(e).__name__, e))
            return None

        page = payload.get("items") or payload.get("data") or payload.get("toolkits") or []
        if not isinstance(page, list):
            return None
        items.extend(page)

        cursor = payload.get("next_cursor") or payload.get("nextCursor")
        total = payload.get("total_pages") or payload.get("totalPages")
        if not cursor or (isinstance(total, int) and total <= 1):
            break
    return items


def probe_public_directory(names: List[str]) -> Dict[str, Dict[str, Any]]:
    """No API key: probe composio.dev/toolkits/<slug> for each candidate slug."""
    jobs: List[Tuple[str, str]] = []
    for name in names:
        for slug in slug_candidates(name):
            jobs.append((name, slug))

    def probe(job: Tuple[str, str]) -> Tuple[str, str, bool]:
        name, slug = job
        res = classify(TOOLKIT_PAGE % slug)
        return name, slug, res["status"] == "ok"

    print("  probing %d candidate toolkit slugs..." % len(jobs))
    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        results = list(pool.map(probe, jobs))

    hits: Dict[str, Dict[str, Any]] = {}
    for name, slug, ok in results:
        if ok and name not in hits:
            hits[name] = {"toolkit_exists": True, "toolkit_slug": slug,
                          "toolkit_url": TOOLKIT_PAGE % slug}
    for name in names:
        hits.setdefault(name, {"toolkit_exists": False, "toolkit_slug": None, "toolkit_url": None})
    return hits


def build_catalog_index(items: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    idx: Dict[str, Dict[str, Any]] = {}
    for it in items:
        slug = it.get("slug") or it.get("key") or it.get("name")
        display = it.get("name") or slug
        if not slug:
            continue
        for k in {_norm(str(slug)), _norm(str(display))}:
            if k:
                idx[k] = {"toolkit_exists": True, "toolkit_slug": str(slug),
                          "toolkit_url": TOOLKIT_PAGE % str(slug).lower()}
    return idx


def apply_catalog(rows: List[Dict[str, Any]], api_key: Optional[str]) -> Dict[str, Any]:
    source = None
    items = fetch_catalog_api(api_key) if api_key else None

    if items:
        source = "authenticated_api"
        print("  catalog API returned %d toolkits" % len(items))
        with open(os.path.join(DATA, "composio_catalog.json"), "w", encoding="utf-8") as fh:
            json.dump(items, fh, indent=2, ensure_ascii=False)
        idx = build_catalog_index(items)
        for row in rows:
            keys = [_norm(row["name"])] + [_norm(c) for c in slug_candidates(row["name"])]
            hit = next((idx[k] for k in keys if k in idx), None)
            row["composio"] = hit or {"toolkit_exists": False, "toolkit_slug": None, "toolkit_url": None}
    else:
        source = "public_directory_probe"
        print("  no usable API key -> probing the public toolkit directory instead")
        hits = probe_public_directory([r["name"] for r in rows])
        for row in rows:
            row["composio"] = hits[row["name"]]

    covered = sum(1 for r in rows if r.get("composio", {}).get("toolkit_exists"))
    return {"source": source, "toolkits_in_catalog": len(items) if items else None,
            "apps_covered": covered, "apps_not_covered": len(rows) - covered}


# --------------------------------------------------------------------- main

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", default=os.path.join(DATA, "results.json"))
    ap.add_argument("--out", dest="out", default=None)
    ap.add_argument("--skip-links", action="store_true")
    ap.add_argument("--skip-catalog", action="store_true")
    ap.add_argument("--catalog-only", action="store_true")
    ap.add_argument("--report", default=os.path.join(DATA, "enrichment_report.json"))
    args = ap.parse_args()

    out_path = args.out or args.inp
    with open(args.inp, "r", encoding="utf-8") as fh:
        rows = json.load(fh)

    api_key = os.environ.get("COMPOSIO_API_KEY")
    report: Dict[str, Any] = {"input": os.path.relpath(args.inp, ROOT), "rows": len(rows)}

    if not args.skip_links and not args.catalog_only:
        print("Link liveness:")
        checked = check_links(rows)
        report["links"] = apply_link_check(rows, checked)
        with open(os.path.join(DATA, "link_check.json"), "w", encoding="utf-8") as fh:
            json.dump(checked, fh, indent=2, ensure_ascii=False)
        L = report["links"]
        print("  %d URLs | ok=%d blocked=%d dead=%d dns_error=%d" % (
            L["unique_urls"], L["by_status"].get("ok", 0), L["by_status"].get("blocked", 0),
            L["by_status"].get("dead", 0), L["by_status"].get("dns_error", 0)))
        print("  fabrication suspects: %d (%.1f%% of URLs), affecting %d rows" % (
            L["fabrication_suspects"], L["fabrication_rate"] * 100, L["rows_with_suspect_url"]))

    if not args.skip_catalog:
        print("Composio catalog cross-reference:")
        report["catalog"] = apply_catalog(rows, api_key)
        C = report["catalog"]
        print("  source: %s" % C["source"])
        print("  already covered by a Composio toolkit: %d/%d" % (C["apps_covered"], len(rows)))

    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(rows, fh, indent=2, ensure_ascii=False)
    with open(args.report, "w", encoding="utf-8") as fh:
        json.dump(report, fh, indent=2, ensure_ascii=False)

    print("wrote %s" % os.path.relpath(out_path, ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
