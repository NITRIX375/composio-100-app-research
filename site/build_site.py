"""Render data/*.json into one self-contained site/index.html.

No frameworks, no CDN, no external requests. Inline CSS and JS only, so the page works as a local
file:// document, as a GitHub Pages deploy, or piped through a proxy — and so a reviewer can read the
whole thing without a build step.

Colors come from the validated data-viz palette:
  - magnitude bars    -> single sequential hue (blue)
  - self-serve/gated  -> categorical slots 1 + 8, validated (worst adjacent CVD dE 96.7 light / 97.3 dark)
  - buildability      -> the fixed status palette, always paired with a text label (never color alone)

Usage:  python3 site/build_site.py
"""

import html
import json
import os
import sys
from typing import Any, Dict, List, Optional

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
SITE = os.path.join(ROOT, "site")

REPO_URL = "https://github.com/NITRIX375/composio-100-app-research"  # replaced at deploy time

VERDICT_COLOR = {"buildable_today": "var(--good)",
                 "buildable_with_friction": "var(--warning)",
                 "blocked": "var(--critical)"}
VERDICT_LABEL = {"buildable_today": "Buildable today",
                 "buildable_with_friction": "Buildable with friction",
                 "blocked": "Blocked"}
ACCESS_LABEL = {"self_serve_free": "Self-serve, free", "self_serve_trial": "Self-serve, trial only",
                "paid_plan": "Paid plan required", "admin_approval": "Admin approval",
                "partner_gated": "Partner / contact sales", "unclear": "Unclear"}
SHAPE_LABEL = {"hosted_api_toolkit": "Hosted API toolkit", "cli_or_oss_skill": "CLI / OSS skill",
               "mcp_server": "MCP server", "no_surface": "No surface"}

SELF_SERVE = ("self_serve_free", "self_serve_trial")


def load(name: str, required: bool = True) -> Optional[Any]:
    path = os.path.join(DATA, name)
    if not os.path.exists(path):
        if required:
            sys.exit("missing %s — run the pipeline first" % name)
        return None
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def esc(s: Any) -> str:
    return html.escape(str(s if s is not None else ""))


def pct(n: int, d: int) -> float:
    return round(100.0 * n / d, 1) if d else 0.0


# ---------------------------------------------------------------- chart fragments

def bar_rows(pairs: List[Any], total: int, label_map: Optional[Dict[str, str]] = None) -> str:
    """Horizontal magnitude bars, single sequential hue. Value label sits outside the bar."""
    if not pairs:
        return "<p class='muted'>No data.</p>"
    top = max(v for _, v in pairs) or 1
    out = []
    for key, val in pairs:
        label = (label_map or {}).get(key, key)
        out.append(
            "<div class='bar-row'><div class='bar-label'>%s</div>"
            "<div class='bar-track'><div class='bar-fill' style='width:%.1f%%'></div></div>"
            "<div class='bar-val'>%d<span class='muted'> &middot; %.0f%%</span></div></div>"
            % (esc(label), 100.0 * val / top, val, pct(val, total))
        )
    return "".join(out)


def stacked_access_by_category(by_cat: Dict[str, Any]) -> str:
    """Two-series stacked bar: self-serve vs gated. 2px surface gap between the fills."""
    out = []
    for cat, s in sorted(by_cat.items(), key=lambda kv: -kv[1]["self_serve_pct"]):
        ss, n = s["self_serve"], s["apps"]
        gated = n - ss
        out.append(
            "<div class='bar-row'><div class='bar-label'>%s</div>"
            "<div class='bar-track stack'>"
            "<div class='seg seg-a' style='width:%.1f%%' title='%d self-serve'></div>"
            "<div class='seg seg-b' style='width:%.1f%%' title='%d gated'></div>"
            "</div><div class='bar-val'>%d<span class='muted'>/%d self-serve</span></div></div>"
            % (esc(cat), 100.0 * ss / n, ss, 100.0 * gated / n, gated, ss, n)
        )
    return "".join(out)


def verdict_bar(dist: Dict[str, int], total: int) -> str:
    """Status-colored segments. Every segment carries a text label — never color alone."""
    order = ["buildable_today", "buildable_with_friction", "blocked"]
    segs, keys = [], []
    for v in order:
        n = dist.get(v, 0)
        if not n:
            continue
        segs.append("<div class='seg' style='width:%.2f%%;background:%s' title='%s: %d'></div>"
                    % (100.0 * n / total, VERDICT_COLOR[v], VERDICT_LABEL[v], n))
        keys.append("<span class='key'><i style='background:%s'></i>%s <b>%d</b> "
                    "<span class='muted'>%.0f%%</span></span>"
                    % (VERDICT_COLOR[v], VERDICT_LABEL[v], n, pct(n, total)))
    return ("<div class='bar-track stack tall'>%s</div><div class='keys'>%s</div>"
            % ("".join(segs), "".join(keys)))


def crosstab(auth_x_access: Dict[str, Dict[str, int]]) -> str:
    """auth x access heatmap, one-hue sequential ramp. Counts printed in every cell."""
    cols = ["self_serve_free", "self_serve_trial", "paid_plan", "admin_approval", "partner_gated", "unclear"]
    rows = [a for a in ["api_key", "oauth2", "bearer_token", "pat", "basic", "hmac_signature", "jwt", "none"]
            if a in auth_x_access]
    if not rows:
        return "<p class='muted'>No data.</p>"
    hi = max((v for r in rows for v in auth_x_access[r].values()), default=1) or 1

    head = "".join("<th>%s</th>" % esc(ACCESS_LABEL.get(c, c).replace(" required", "")) for c in cols)
    body = []
    for r in rows:
        cells = []
        for c in cols:
            n = auth_x_access[r].get(c, 0)
            alpha = 0.0 if not n else 0.12 + 0.88 * (n / hi)
            cls = " strong" if n and (n / hi) > 0.55 else ""
            cells.append("<td class='cell%s' style='--a:%.3f'>%s</td>"
                         % (cls, alpha, n if n else "<span class='muted'>&middot;</span>"))
        body.append("<tr><th class='rowh'>%s</th>%s</tr>" % (esc(r), "".join(cells)))
    return ("<table class='heat'><thead><tr><th></th>%s</tr></thead><tbody>%s</tbody></table>"
            % (head, "".join(body)))


# ---------------------------------------------------------------- table

def matrix_rows(rows: List[Dict[str, Any]]) -> str:
    out = []
    for r in rows:
        a = r.get("access", {})
        api = r.get("api_surface", {})
        b = r.get("buildability", {})
        comp = r.get("composio") or {}
        mcp = api.get("existing_mcp", "unclear")
        src = (r.get("sources") or [None])[0]
        covered = comp.get("toolkit_exists")

        out.append(
            "<tr data-cat='%s' data-verdict='%s' data-access='%s' data-shape='%s' "
            "data-covered='%s' data-name='%s'>"
            "<td class='num'>%d</td>"
            "<td><b>%s</b><div class='muted one-liner'>%s</div></td>"
            "<td class='nowrap'>%s</td>"
            "<td>%s</td>"
            "<td>%s</td>"
            "<td class='nowrap'>%s <span class='muted'>%s</span></td>"
            "<td>%s</td>"
            "<td><span class='pill v-%s'>%s</span>%s</td>"
            "<td class='nowrap'>%s</td>"
            "<td class='conf c-%s'>%s</td>"
            "<td>%s</td></tr>"
            % (
                esc(r["category"]), esc(b.get("verdict")), esc(a.get("type")),
                esc(r.get("integration_shape")), "yes" if covered else "no", esc(r["name"].lower()),
                r["id"], esc(r["name"]), esc(r.get("one_liner", "")),
                esc(r["category"]),
                ", ".join(esc(x) for x in (r.get("auth_methods") or [])),
                esc(ACCESS_LABEL.get(a.get("type"), a.get("type"))),
                esc(api.get("type")), esc(api.get("breadth")),
                ("<span class='mcp mcp-%s'>%s</span>" % (esc(mcp), esc(mcp))),
                esc(b.get("verdict")), esc(VERDICT_LABEL.get(b.get("verdict"), "?")),
                ("<div class='muted blocker'>%s</div>" % esc(b.get("blocker"))
                 if b.get("blocker") not in (None, "none") else ""),
                ("<span class='yes'>in catalog</span>" if covered else "<span class='muted'>not yet</span>"),
                esc(r.get("confidence")), esc(r.get("confidence")),
                ("<a href='%s' target='_blank' rel='noopener'>docs</a>" % esc(src)) if src else "<span class='muted'>—</span>",
            )
        )
    return "".join(out)


# ---------------------------------------------------------------- page

def build() -> int:
    rows: List[Dict[str, Any]] = load("results.json")
    patterns: Dict[str, Any] = load("patterns.json")
    verification: Optional[Dict[str, Any]] = load("verification.json", required=False)
    enrichment: Optional[Dict[str, Any]] = load("enrichment_report.json", required=False)

    n = len(rows)
    T = patterns["totals"]
    D = patterns["distributions"]
    rec = patterns["recommendations"]

    covered = T["already_in_composio_catalog"]
    gap = T["not_in_catalog"]

    # ---- headline stat tiles
    tiles = [
        (str(covered) + "<span class='of'>/%d</span>" % n, "already in Composio's catalog",
         "the other %d are the question" % gap),
        ("%.0f%%" % T["self_serve_pct"], "let a developer self-serve credentials",
         "%d of %d apps" % (T["self_serve"], n)),
        (str(T["with_any_mcp"]), "already ship an MCP server",
         "official or credible community"),
        (str(len(patterns["not_an_api"])), "are not hosted SaaS APIs at all",
         "an OAuth toolkit is the wrong primitive"),
    ]
    tiles_html = "".join(
        "<div class='tile'><div class='tile-n'>%s</div><div class='tile-l'>%s</div>"
        "<div class='tile-s'>%s</div></div>" % (a, esc(b), esc(c)) for a, b, c in tiles
    )

    headlines_html = "".join("<li>%s</li>" % esc(h) for h in patterns["headlines"])

    # ---- recommendations
    next_html = "".join(
        "<tr><td class='num'>%d</td><td><b>%s</b></td><td class='muted'>%s</td>"
        "<td>%s</td><td>%s</td><td>%s</td><td class='num'><b>%d</b></td>"
        "<td>%s</td></tr>"
        % (i + 1, esc(t["name"]), esc(t["category"]), ", ".join(esc(x) for x in (t["auth"] or [])),
           esc(ACCESS_LABEL.get(t["access"], t["access"])), esc(t["breadth"]), t["score"],
           ("<a href='%s' target='_blank' rel='noopener'>evidence</a>" % esc(t["evidence"]))
           if t.get("evidence") else "—")
        for i, t in enumerate(rec["next_10_toolkits"])
    )

    outreach_html = "".join(
        "<tr><td><b>%s</b></td><td class='muted'>%s</td><td>%s</td><td class='muted'>%s</td>"
        "<td>%s</td></tr>"
        % (esc(o["name"]), esc(o["category"]), esc(o["blocker"]), esc(o.get("gate_reason") or ""),
           ("<a href='%s' target='_blank' rel='noopener'>evidence</a>" % esc(o["evidence"]))
           if o.get("evidence") else "—")
        for o in rec["needs_bd_outreach"]
    ) or "<tr><td colspan='5' class='muted'>None found.</td></tr>"

    non_api_html = "".join(
        "<li><b>%s</b> — <span class='pill shape'>%s</span> %s</li>"
        % (esc(x["name"]), esc(SHAPE_LABEL.get(x["shape"], x["shape"])), esc(x.get("why") or ""))
        for x in patterns["not_an_api"]
    ) or "<li class='muted'>None.</li>"

    # ---- charts
    auth_html = bar_rows(list(D["auth_methods"].items()), n)
    shape_html = bar_rows(list(D["integration_shape"].items()), n, SHAPE_LABEL)
    blocker_html = bar_rows(list(D["blocker_among_not_buildable"].items()),
                            n - T["buildable_today"])
    mcp_html = bar_rows(list(D["existing_mcp"].items()), n)
    access_cat_html = stacked_access_by_category(patterns["by_category"])
    verdict_html = verdict_bar(D["verdict"], n)
    crosstab_html = crosstab(patterns["auth_x_access"])

    ag = patterns["auth_gatekeeping"]
    cat_sorted = sorted(patterns["by_category"].items(), key=lambda kv: -kv[1]["self_serve_pct"])

    # ---- verification
    if verification:
        before = verification["accuracy_before_loops"]
        after = verification["accuracy_after_loops"]
        agree = verification["inter_pass_agreement"]
        delta = verification.get("accuracy_delta")
        links = (verification.get("mechanical_checks") or {}).get("link_liveness") or {}

        misses_html = "".join(
            "<tr><td>%s</td><td><code>%s</code></td><td class='bad'>%s</td><td class='good-t'>%s</td></tr>"
            % (esc(m["name"]), esc(m["field"]), esc(m.get("got_final")), esc(m["expected_human"]))
            for m in after["misses"]
        ) or "<tr><td colspan='4' class='muted'>No misses on the gold set.</td></tr>"

        field_rows = "".join(
            "<tr><td><code>%s</code></td><td class='num'>%.0f%%</td><td class='num'>%.0f%%</td></tr>"
            % (esc(f), (before["per_field"].get(f, {}).get("accuracy") or 0) * 100,
               (s.get("accuracy") or 0) * 100)
            for f, s in after["per_field"].items()
        )

        delta_txt = ("+%.1f points" % (delta * 100)) if (delta or 0) >= 0 else ("%.1f points" % (delta * 100))
        cells = after["cells_scored"]
        one_cell = 100.0 / cells if cells else 0

        if (delta or 0) < 0:
            delta_block = """
      <div class="regress">
        <h4>The loops did not improve accuracy. Here is what happened instead.</h4>
        <p>This is the result the whole exercise was built to be able to detect, and it went against
        the story I wanted to tell. The honest version:</p>
        <p><b>The drop is two cells, from a single app.</b> The gold set is %d apps &times; 3
        decision-critical fields = <b>%d cells</b>, so one cell is worth %.1f points. On
        <b>BigCommerce</b>, the adjudicator overturned a <em>correct</em> Pass&nbsp;A answer
        (<code>self_serve_free</code> &rarr; <code>self_serve_trial</code>, and the verdict with it)
        in favour of Pass&nbsp;B. The third agent was wrong, and the human caught it. Every other
        miss was already present in Pass&nbsp;A and simply never got adjudicated, because those apps
        did not disagree on a high-value field.</p>
        <p><b>Three of the eight remaining misses are not factual errors — they are a hole in my own
        rubric.</b> <code>access.type</code> never says <em>whose tenant</em>. For Slack you can spin
        up your own workspace and hold a token in about a minute (the agent's
        <code>self_serve_free</code>); installing into a customer's workspace needs their admin (the
        human's <code>admin_approval</code>). Both readings are defensible and the schema does not
        adjudicate between them. Pylon and Plaid (sandbox keys instantly, production access on
        approval) turn on exactly the same ambiguity. That is a finding about the schema, not about
        the agent, and it is the single change I would make before running this over 1,000 apps.</p>
        <p><b>Two are genuine factual disputes</b> worth re-checking: on GoHighLevel and BigCommerce
        the agent claims an <em>official</em> MCP server and the human found none. One of us is
        wrong; the dataset should not pretend otherwise until someone looks again.</p>
        <p class="muted">A larger gold set would tighten this considerably — at 24 cells, a
        single app moves the number by 8 points. The sample is small enough that the honest
        summary is <em>"the loops did not measurably help on this sample, and demonstrably hurt one
        app"</em>, not <em>"the loops made things worse."</em></p>
      </div>""" % (before["gold_apps"], cells, one_cell)
        else:
            delta_block = ""

        verification_html = delta_block + """
      <div class="acc-row">
        <div class="acc"><div class="acc-n">%.1f%%</div><div class="acc-l">Pass A, before any loop</div></div>
        <div class="acc-arrow">&rarr;</div>
        <div class="acc"><div class="acc-n">%.1f%%</div><div class="acc-l">after the verification loops</div></div>
        <div class="acc-d %s">%s</div>
      </div>
      <p class="note">Both numbers are scored against the same frozen human gold set of
      <b>%d apps</b>, filled in by hand from the docs <b>without seeing any agent answer</b>.
      That blindness is what makes it a measurement rather than a rubber stamp — and it is why the
      number is allowed to come out unflattering.</p>

      <div class="two">
        <div>
          <h4>Agreement is not accuracy</h4>
          <p>Pass A (docs-first) and Pass B (search-first) agreed on
          <b>%.0f%%</b> of the %d field comparisons across all %d apps, and fully agreed on
          <b>%d</b> apps. That is a <em>reliability</em> signal — two agents can agree and both be
          wrong. Accuracy is only the number above, measured against a human.</p>
          <p class="muted">%d apps had at least one disagreement and went to an adjudicator.</p>
        </div>
        <div>
          <h4>Fabricated citations</h4>
          <p>Every cited URL got a real HTTP request: <b>%d</b> unique URLs checked,
          <b>%d</b> dead or non-resolving (<b>%.1f%%</b>).</p>
          <p class="muted">A 401/403 from a bot-wall is <em>not</em> counted as a hallucination —
          the page exists. Only 404/410 and DNS failures count. Grading ourselves the other way
          would have looked better and been wrong.</p>
        </div>
      </div>

      <div class="two">
        <div>
          <h4>Per-field accuracy</h4>
          <table class="mini"><thead><tr><th>Field</th><th>Before</th><th>After</th></tr></thead>
          <tbody>%s</tbody></table>
        </div>
        <div>
          <h4>Where the agent was still wrong</h4>
          <table class="mini"><thead><tr><th>App</th><th>Field</th><th>Agent said</th><th>Human found</th></tr></thead>
          <tbody>%s</tbody></table>
        </div>
      </div>""" % (
            (before["accuracy"] or 0) * 100, (after["accuracy"] or 0) * 100,
            ("bad" if (delta or 0) < 0 else "good-t"), esc(delta_txt),
            before["gold_apps"],
            (agree["overall_agreement_rate"] or 0) * 100, agree["cells_compared"],
            agree["apps_compared"], agree["apps_fully_agreed"], agree["apps_with_any_disagreement"],
            links.get("unique_urls", 0), links.get("fabrication_suspects", 0),
            (links.get("fabrication_rate", 0) or 0) * 100,
            field_rows, misses_html,
        )
    else:
        L = (enrichment or {}).get("links") or {}
        verification_html = (
            "<p class='note warn'>The human gold set had not been completed when this page was "
            "built, so no accuracy number is claimed here. Reporting agreement as accuracy would be "
            "exactly the overstatement this project is built to avoid.</p>"
            + ("<p>Mechanical check ran: <b>%d</b> unique cited URLs, <b>%d</b> dead or "
               "non-resolving (%.1f%%).</p>" % (L.get("unique_urls", 0), L.get("fabrication_suspects", 0),
                                                (L.get("fabrication_rate", 0) or 0) * 100) if L else "")
        )

    low_conf = patterns["honesty"]["low_confidence_apps"]
    contested = patterns["honesty"]["unresolved_contested_fields"]
    defeated_html = "".join(
        "<li><b>%s</b> — %s</li>" % (esc(x["name"]), esc(x.get("notes") or "no authoritative docs found"))
        for x in low_conf
    ) or "<li class='muted'>None — every app resolved to at least medium confidence.</li>"
    contested_html = "".join(
        "<li><b>%s</b> — unresolved on <code>%s</code></li>"
        % (esc(x["name"]), esc(", ".join(x["fields"])))
        for x in contested
    ) or "<li class='muted'>None — every disagreement was adjudicated.</li>"

    cat_opts = "".join("<option value='%s'>%s</option>" % (esc(c), esc(c))
                       for c in sorted({r["category"] for r in rows}))

    dataset_json = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
    catalog_src = ((enrichment or {}).get("catalog") or {}).get("source", "public_directory_probe")

    page = TEMPLATE
    for token, value in [
        ("{{TILES}}", tiles_html), ("{{HEADLINES}}", headlines_html),
        ("{{NEXT}}", next_html), ("{{OUTREACH}}", outreach_html), ("{{NONAPI}}", non_api_html),
        ("{{AUTH}}", auth_html), ("{{SHAPE}}", shape_html), ("{{BLOCKER}}", blocker_html),
        ("{{MCP}}", mcp_html), ("{{ACCESS_CAT}}", access_cat_html), ("{{VERDICT}}", verdict_html),
        ("{{CROSSTAB}}", crosstab_html), ("{{MATRIX}}", matrix_rows(rows)),
        ("{{VERIFICATION}}", verification_html), ("{{DEFEATED}}", defeated_html),
        ("{{CONTESTED}}", contested_html), ("{{CATOPTS}}", cat_opts),
        ("{{DATASET}}", dataset_json), ("{{REPO}}", REPO_URL),
        ("{{N}}", str(n)), ("{{COVERED}}", str(covered)), ("{{GAP}}", str(gap)),
        ("{{EASYWINS}}", str(rec["easy_wins_count"])),
        ("{{APIKEY_SS}}", "%.0f" % ag["api_key_only_self_serve_pct"]),
        ("{{OAUTH_SS}}", "%.0f" % ag["oauth2_self_serve_pct"]),
        ("{{BEST_CAT}}", esc(cat_sorted[0][0])), ("{{BEST_SS}}", "%.0f" % cat_sorted[0][1]["self_serve_pct"]),
        ("{{WORST_CAT}}", esc(cat_sorted[-1][0])), ("{{WORST_SS}}", "%.0f" % cat_sorted[-1][1]["self_serve_pct"]),
        ("{{CATALOG_SRC}}", "authenticated Composio API" if catalog_src == "authenticated_api"
         else "public composio.dev/toolkits directory"),
    ]:
        page = page.replace(token, value)

    out = os.path.join(SITE, "index.html")
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(page)

    # Copy the raw data next to the page so the links resolve on GitHub Pages.
    for f in ("results.json", "patterns.json", "verification.json", "apps.json", "schema.json"):
        src = os.path.join(DATA, f)
        if os.path.exists(src):
            with open(src, "r", encoding="utf-8") as a, open(os.path.join(SITE, f), "w", encoding="utf-8") as b:
                b.write(a.read())

    # GitHub Pages ("deploy from a branch") only serves the repo root or /docs, so mirror there.
    # Generated, never hand-edited — a stale docs/ copy is how a deployed page silently disagrees
    # with the data it claims to be built from.
    docs = os.path.join(ROOT, "docs")
    if not os.path.isdir(docs):
        os.makedirs(docs)
    open(os.path.join(docs, ".nojekyll"), "w").close()
    for f in os.listdir(SITE):
        if f.endswith((".html", ".json")):
            with open(os.path.join(SITE, f), "r", encoding="utf-8") as a, \
                 open(os.path.join(docs, f), "w", encoding="utf-8") as b:
                b.write(a.read())

    print("wrote site/index.html  (%.0f KB, %d apps)" % (os.path.getsize(out) / 1024, n))
    print("mirrored to docs/ for GitHub Pages")
    return 0


TEMPLATE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>100 apps, one agent, and an honest accuracy number — Composio research</title>
<meta name="description" content="Agent-driven research across 100 apps: auth, self-serve vs gated, API surface, MCP, buildability — with a verified accuracy number and Composio's coverage gap.">
<style>
:root{
  --surface-1:#fcfcfb; --plane:#f9f9f7;
  --text-primary:#0b0b0b; --text-secondary:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --border:rgba(11,11,11,.10);
  --seq:#2a78d6; --seq-soft:#cde2fb;
  --series-1:#2a78d6; --series-8:#eb6834;
  --good:#0ca30c; --warning:#fab219; --serious:#ec835a; --critical:#d03b3b;
  --good-text:#006300;
}
@media (prefers-color-scheme: dark){
  :root{
    --surface-1:#1a1a19; --plane:#0d0d0d;
    --text-primary:#fff; --text-secondary:#c3c2b7; --muted:#898781;
    --grid:#2c2c2a; --axis:#383835; --border:rgba(255,255,255,.10);
    --seq:#3987e5; --seq-soft:#184f95;
    --series-1:#3987e5; --series-8:#d95926;
    --good-text:#0ca30c;
  }
}
:root[data-theme="dark"]{
  --surface-1:#1a1a19; --plane:#0d0d0d;
  --text-primary:#fff; --text-secondary:#c3c2b7; --muted:#898781;
  --grid:#2c2c2a; --axis:#383835; --border:rgba(255,255,255,.10);
  --seq:#3987e5; --seq-soft:#184f95;
  --series-1:#3987e5; --series-8:#d95926;
  --good-text:#0ca30c;
}
:root[data-theme="light"]{
  --surface-1:#fcfcfb; --plane:#f9f9f7;
  --text-primary:#0b0b0b; --text-secondary:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --border:rgba(11,11,11,.10);
  --seq:#2a78d6; --seq-soft:#cde2fb;
  --series-1:#2a78d6; --series-8:#eb6834;
  --good-text:#006300;
}
*{box-sizing:border-box}
body{margin:0;background:var(--plane);color:var(--text-primary);
  font:16px/1.6 ui-sans-serif,system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;
  -webkit-font-smoothing:antialiased}
.wrap{max-width:1120px;margin:0 auto;padding:0 20px}
header{padding:56px 0 28px;border-bottom:1px solid var(--border)}
h1{font-size:clamp(28px,4vw,44px);line-height:1.15;letter-spacing:-.02em;margin:0 0 14px}
h1 .sub{display:block;color:var(--text-secondary);font-weight:400;font-size:clamp(16px,2vw,20px);margin-top:10px;letter-spacing:0}
h2{font-size:26px;letter-spacing:-.01em;margin:0 0 6px}
h3{font-size:19px;margin:28px 0 10px}
h4{font-size:15px;margin:0 0 8px;color:var(--text-secondary);text-transform:uppercase;letter-spacing:.06em}
section{padding:44px 0;border-bottom:1px solid var(--border)}
.lede{color:var(--text-secondary);max-width:70ch;margin:0 0 22px}
.muted{color:var(--muted)}
.good-t{color:var(--good-text)}
.bad{color:var(--critical)}
code{font:13px/1.4 ui-monospace,SFMono-Regular,Menlo,monospace;background:var(--surface-1);
  border:1px solid var(--border);border-radius:4px;padding:1px 5px}
a{color:var(--seq)}
.eyebrow{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin-bottom:10px}

/* stat tiles */
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:14px;margin:26px 0 8px}
.tile{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:18px}
.tile-n{font-size:40px;font-weight:650;letter-spacing:-.03em;line-height:1}
.tile-n .of{font-size:20px;color:var(--muted);font-weight:400}
.tile-l{margin-top:8px;font-size:14px}
.tile-s{margin-top:4px;font-size:13px;color:var(--muted)}

ul.findings{margin:22px 0 0;padding:0;list-style:none}
ul.findings li{position:relative;padding:12px 0 12px 26px;border-top:1px solid var(--border);max-width:80ch}
ul.findings li:before{content:"";position:absolute;left:0;top:20px;width:8px;height:8px;border-radius:2px;background:var(--seq)}

/* charts */
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:34px}
.two{display:grid;grid-template-columns:1fr 1fr;gap:28px;margin-top:24px}
@media(max-width:820px){.grid2,.two{grid-template-columns:1fr}}
.card{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:18px 18px 12px}
.bar-row{display:grid;grid-template-columns:160px 1fr 96px;align-items:center;gap:12px;margin:7px 0}
.bar-label{font-size:13px;color:var(--text-secondary);text-align:right;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bar-track{background:var(--grid);border-radius:4px;height:14px;overflow:hidden}
.bar-track.stack{display:flex;gap:2px;background:transparent}
.bar-track.tall{height:26px;border-radius:5px}
.bar-fill{height:100%;background:var(--seq);border-radius:0 4px 4px 0}
.seg{height:100%;border-radius:3px}
.seg-a{background:var(--series-1)} .seg-b{background:var(--series-8)}
.bar-val{font-size:13px;font-variant-numeric:tabular-nums}
.keys{display:flex;gap:18px;flex-wrap:wrap;margin-top:14px;font-size:13px}
.key i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:middle}
.legend{display:flex;gap:16px;font-size:13px;color:var(--text-secondary);margin-bottom:12px}
.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px}

/* heatmap */
.heat{border-collapse:separate;border-spacing:2px;font-size:12px;width:100%}
.heat th{font-weight:500;color:var(--muted);font-size:11px;text-align:center;padding:4px}
.heat th.rowh{text-align:right;color:var(--text-secondary);white-space:nowrap;font-family:ui-monospace,monospace}
.heat td.cell{text-align:center;padding:9px 4px;border-radius:4px;font-variant-numeric:tabular-nums;
  background:color-mix(in srgb, var(--seq) calc(var(--a)*100%), var(--surface-1))}
.heat td.cell.strong{color:#fff}

/* tables */
.scroll{overflow-x:auto;border:1px solid var(--border);border-radius:10px;background:var(--surface-1)}
table.data{border-collapse:collapse;width:100%;font-size:13px;min-width:1000px}
table.data th{position:sticky;top:0;background:var(--surface-1);text-align:left;font-size:11px;
  letter-spacing:.06em;text-transform:uppercase;color:var(--muted);padding:11px 10px;border-bottom:1px solid var(--axis);z-index:1}
table.data td{padding:11px 10px;border-bottom:1px solid var(--grid);vertical-align:top}
table.data tr:hover td{background:color-mix(in srgb, var(--seq) 6%, transparent)}
.num{font-variant-numeric:tabular-nums;color:var(--muted)}
.nowrap{white-space:nowrap}
.one-liner{font-size:12px;max-width:34ch;line-height:1.4;margin-top:2px}
.blocker{font-size:11px;margin-top:3px;font-family:ui-monospace,monospace}
.pill{display:inline-block;font-size:11px;padding:2px 7px;border-radius:999px;white-space:nowrap;border:1px solid var(--border)}
.pill.v-buildable_today{background:color-mix(in srgb,var(--good) 16%,transparent);color:var(--good-text)}
.pill.v-buildable_with_friction{background:color-mix(in srgb,var(--warning) 22%,transparent)}
.pill.v-blocked{background:color-mix(in srgb,var(--critical) 16%,transparent);color:var(--critical)}
.pill.shape{background:color-mix(in srgb,var(--seq) 12%,transparent)}
.mcp{font-size:11px}
.mcp-official{color:var(--good-text);font-weight:600}
.mcp-community{color:var(--seq)}
.mcp-none,.mcp-unclear{color:var(--muted)}
.conf{font-size:11px;text-transform:uppercase;letter-spacing:.04em}
.c-high{color:var(--good-text)} .c-medium{color:var(--text-secondary)} .c-low{color:var(--critical)}
.yes{color:var(--good-text);font-size:12px}
table.mini{border-collapse:collapse;width:100%;font-size:13px}
table.mini th{text-align:left;font-size:11px;text-transform:uppercase;letter-spacing:.05em;color:var(--muted);
  padding:6px 8px;border-bottom:1px solid var(--axis)}
table.mini td{padding:6px 8px;border-bottom:1px solid var(--grid)}

/* filters */
.filters{display:flex;gap:10px;flex-wrap:wrap;margin:0 0 14px;align-items:center}
.filters select,.filters input{font:13px/1 inherit;padding:8px 10px;border-radius:7px;
  border:1px solid var(--axis);background:var(--surface-1);color:var(--text-primary)}
.filters input{min-width:190px}
.count{font-size:13px;color:var(--muted);margin-left:auto}

/* accuracy */
.acc-row{display:flex;align-items:center;gap:22px;flex-wrap:wrap;margin:20px 0 6px}
.acc{background:var(--surface-1);border:1px solid var(--border);border-radius:10px;padding:16px 22px;min-width:190px}
.acc-n{font-size:38px;font-weight:650;letter-spacing:-.03em;line-height:1}
.acc-l{font-size:13px;color:var(--text-secondary);margin-top:6px}
.acc-arrow{font-size:24px;color:var(--muted)}
.acc-d{font-size:15px;font-weight:600;color:var(--good-text)}
.note{max-width:78ch;color:var(--text-secondary);font-size:14px}
.note.warn{border-left:3px solid var(--warning);padding-left:12px}
.acc-d.bad{color:var(--critical)}
.regress{background:var(--surface-1);border:1px solid var(--border);border-left:3px solid var(--warning);
  border-radius:10px;padding:18px 20px;margin:0 0 26px}
.regress h4{color:var(--text-primary);text-transform:none;letter-spacing:0;font-size:17px;margin-bottom:10px}
.regress p{max-width:82ch;font-size:14.5px;color:var(--text-secondary)}
.regress b{color:var(--text-primary)}

/* pipeline diagram */
.pipe{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0}
.step{flex:1 1 170px;background:var(--surface-1);border:1px solid var(--border);border-radius:9px;padding:14px}
.step b{display:block;font-size:13px;margin-bottom:4px}
.step span{font-size:12px;color:var(--muted)}
.arrow{align-self:center;color:var(--muted)}

footer{padding:40px 0 70px;color:var(--muted);font-size:13px}
.toggle{position:fixed;top:14px;right:14px;z-index:10;border:1px solid var(--axis);background:var(--surface-1);
  color:var(--text-secondary);border-radius:999px;padding:7px 13px;font:12px/1 inherit;cursor:pointer}
</style>
</head>
<body>
<button class="toggle" id="themeBtn" aria-label="Toggle colour theme">light / dark</button>

<header><div class="wrap">
  <div class="eyebrow">Composio &middot; AI Product Ops take-home</div>
  <h1>You already cover {{COVERED}} of these {{N}} apps.<br>Here is what the other {{GAP}} are worth.
    <span class="sub">An agent researched 100 apps for auth, gating, API surface and MCP support.
    Then a second agent, using a different method, checked its work — and a human checked them both.
    Everything below is one page, and every claim links to the doc it came from.</span></h1>
</div></header>

<main class="wrap">

<section id="patterns">
  <h2>The findings</h2>
  <p class="lede">Ordered by what changes a decision, not by what was easiest to count.</p>
  <div class="tiles">{{TILES}}</div>
  <ul class="findings">{{HEADLINES}}</ul>
</section>

<section id="recommend">
  <h2>So build these next</h2>
  <p class="lede">Scored on <code>verdict + access + API breadth + confidence</code>, restricted to apps
  Composio does not already ship and whose correct primitive is a hosted API toolkit. The scoring
  function is ten lines of arithmetic in <code>agent/analyze.py</code> — no model judgement, so you can
  disagree with the weights and recompute.</p>
  <div class="scroll">
    <table class="data"><thead><tr>
      <th>#</th><th>App</th><th>Category</th><th>Auth</th><th>Access</th><th>Breadth</th><th>Score</th><th>Evidence</th>
    </tr></thead><tbody>{{NEXT}}</tbody></table>
  </div>

  <h3>And send these to BD, not to engineering</h3>
  <p class="lede">Partner-gated or enterprise-only. No amount of engineering gets a toolkit shipped
  here — someone has to have a conversation. Saying so with evidence is the correct finding.</p>
  <div class="scroll">
    <table class="data"><thead><tr>
      <th>App</th><th>Category</th><th>Blocker</th><th>Gate</th><th>Evidence</th>
    </tr></thead><tbody>{{OUTREACH}}</tbody></table>
  </div>

  <h3>And these are not APIs at all</h3>
  <p class="lede">The brief asks whether each app "can be an MCP server or agent-callable skills."
  For these, the honest answer is neither-as-a-toolkit: there is no hosted API and no OAuth to wrap.
  The right primitive is a sandboxed command-execution skill. Forcing them into a toolkit shape is
  how a catalog ends up with entries that cannot work.</p>
  <ul class="findings">{{NONAPI}}</ul>
</section>

<section id="charts">
  <h2>The patterns underneath</h2>
  <div class="grid2">
    <div>
      <h4>Buildability across all {{N}}</h4>
      <div class="card">{{VERDICT}}</div>

      <h4 style="margin-top:30px">Auth methods in use</h4>
      <div class="card">{{AUTH}}</div>

      <h4 style="margin-top:30px">Most common blocker</h4>
      <p class="muted" style="font-size:13px;margin:0 0 8px">Among apps that are not buildable today.</p>
      <div class="card">{{BLOCKER}}</div>
    </div>
    <div>
      <h4>Self-serve vs gated, by category</h4>
      <div class="card">
        <div class="legend">
          <span><i style="background:var(--series-1)"></i>Self-serve</span>
          <span><i style="background:var(--series-8)"></i>Gated</span>
        </div>
        {{ACCESS_CAT}}
      </div>

      <h4 style="margin-top:30px">Existing MCP servers</h4>
      <div class="card">{{MCP}}</div>

      <h4 style="margin-top:30px">Correct integration primitive</h4>
      <div class="card">{{SHAPE}}</div>
    </div>
  </div>

  <h3>Auth method against access model</h3>
  <p class="lede">I expected this cross-tab to show that OAuth2 is where the gatekeeping lives. It
  doesn't. <b>{{APIKEY_SS}}%</b> of API-key-only apps are self-serve, against <b>{{OAUTH_SS}}%</b> of
  OAuth2 apps — a gap too small to mean anything at this sample size. The hypothesis is reported as
  falsified rather than quietly reworded, because the alternative is the kind of finding that sounds
  insightful and isn't.</p>
  <p class="lede">What <em>does</em> predict gating is the category: <b>{{BEST_CAT}}</b> is
  {{BEST_SS}}% self-serve, <b>{{WORST_CAT}}</b> is {{WORST_SS}}%. Where an app sits in someone's org
  chart tells you more about its gate than its auth flow does.</p>
  <div class="card">{{CROSSTAB}}</div>
</section>

<section id="matrix">
  <h2>All {{N}} apps</h2>
  <p class="lede">Every row links to the documentation it was derived from. Filter, or search by name.</p>
  <div class="filters">
    <select id="fCat"><option value="">All categories</option>{{CATOPTS}}</select>
    <select id="fVerdict"><option value="">Any verdict</option>
      <option value="buildable_today">Buildable today</option>
      <option value="buildable_with_friction">Buildable with friction</option>
      <option value="blocked">Blocked</option></select>
    <select id="fAccess"><option value="">Any access</option>
      <option value="self_serve_free">Self-serve, free</option>
      <option value="self_serve_trial">Self-serve, trial</option>
      <option value="paid_plan">Paid plan</option>
      <option value="admin_approval">Admin approval</option>
      <option value="partner_gated">Partner gated</option></select>
    <select id="fCovered"><option value="">In catalog or not</option>
      <option value="no">Not in catalog</option><option value="yes">Already in catalog</option></select>
    <input id="fName" type="search" placeholder="Search app name&hellip;" aria-label="Search app name">
    <span class="count" id="count"></span>
  </div>
  <div class="scroll">
    <table class="data" id="matrix"><thead><tr>
      <th>#</th><th>App</th><th>Category</th><th>Auth</th><th>Access</th><th>API</th>
      <th>MCP</th><th>Buildability</th><th>Composio</th><th>Conf.</th><th>Docs</th>
    </tr></thead><tbody>{{MATRIX}}</tbody></table>
  </div>
</section>

<section id="agent">
  <h2>What the agent is, and where a human was needed</h2>
  <p class="lede">The obvious build is: run an agent, print a table, spot-check twenty rows. That has
  three holes — it never improves the other eighty, it never checks whether its own citations exist,
  and it reports agreement as though it were truth. The design below closes all three.</p>

  <div class="pipe">
    <div class="step"><b>Pass A &middot; docs-first</b><span>Agent is given the docs URL and navigates from it.</span></div>
    <div class="arrow">&rarr;</div>
    <div class="step"><b>Pass B &middot; search-first</b><span>URL withheld. Agent must find the docs itself. Different method &rArr; decorrelated errors.</span></div>
    <div class="arrow">&rarr;</div>
    <div class="step"><b>Diff &amp; adjudicate</b><span>Agree &rarr; keep. Disagree &rarr; a third agent on a stronger model rules, with a fresh lookup.</span></div>
    <div class="arrow">&rarr;</div>
    <div class="step"><b>Mechanical loops</b><span>HTTP every cited URL. Cross-reference Composio's catalog. Reject off-enum values.</span></div>
    <div class="arrow">&rarr;</div>
    <div class="step"><b>Human gold set</b><span>Blind hand-verification. The only thing here that can be called accuracy.</span></div>
  </div>

  <div class="two">
    <div>
      <h4>What it automates</h4>
      <p>Two independent research passes over {{N}} apps (~40 concurrent subagents), field-by-field
      diffing, adjudication of every disagreement, HTTP liveness on every citation, catalog
      cross-reference, and the whole cluster analysis. Extraction is schema-constrained, so an
      off-enum value is not unlikely — it is impossible.</p>
      <p>Cheap wide search on a fast model; expensive narrow judgement on the strong one. The model
      that made an error is not the model that grades it.</p>
    </div>
    <div>
      <h4>Where a human was needed</h4>
      <p><b>The gold set.</b> No agent can bootstrap its own ground truth. A human read the docs and
      filled a blind checklist.</p>
      <p><b>Verifying Composio's SDK.</b> The exact argument names could not be confirmed without a
      live call, so the backend ships <code>--print-schema</code> and a comment saying so, rather
      than confidently hallucinating an API into a submission addressed to Composio.</p>
      <p><b>Deciding what counts as a lie.</b> Calling a bot-wall 403 a "hallucinated URL" would have
      improved our own numbers. A human ruled it out.</p>
    </div>
  </div>
</section>

<section id="verification">
  <h2>How trustworthy is this, actually</h2>
  <p class="lede">Accuracy is the thing the brief says matters most, so it is measured against a
  human, not asserted. Measuring it honestly means it is allowed to come out badly — and here it did.</p>
  {{VERIFICATION}}

  <div class="two">
    <div>
      <h4>Apps that defeated the agent</h4>
      <p class="muted" style="font-size:13px">Marked low confidence and reported rather than guessed.
      For a gated or obscure app, "we could not determine this" is the correct finding.</p>
      <ul class="findings">{{DEFEATED}}</ul>
    </div>
    <div>
      <h4>Disagreements left unresolved</h4>
      <p class="muted" style="font-size:13px">Where the two passes disagreed and adjudication did not settle it,
      the row keeps Pass A's answer, is flagged contested, and its confidence is downgraded.</p>
      <ul class="findings">{{CONTESTED}}</ul>
    </div>
  </div>
</section>

<section id="proof">
  <h2>The proof</h2>
  <p class="lede">The catalog cross-reference on this page was resolved via the {{CATALOG_SRC}}.</p>
  <div class="two">
    <div>
      <h4>Run it yourself</h4>
      <p>Source, README and the full pipeline: <a href="{{REPO}}">{{REPO}}</a></p>
      <p><code>python3 agent/pipeline.py --backend composio --limit 5</code> reproduces the research on
      five apps using Composio's own SDK and its <code>COMPOSIO_SEARCH</code> toolkit.
      <code>--backend direct</code> runs it with only an Anthropic key.</p>
      <p>A <code>workflow_dispatch</code> GitHub Action runs the same command in CI and uploads the
      result as an artifact — a runnable trigger, not a screenshot.</p>
    </div>
    <div>
      <h4>Machine-readable</h4>
      <p>The full dataset is embedded in this page as JSON (<code>#dataset</code>), and served beside
      it as <a href="results.json">results.json</a>, <a href="patterns.json">patterns.json</a> and
      <a href="schema.json">schema.json</a>. An agent can consume this page without scraping the HTML.</p>
      <p>Row contract, controlled vocabularies and thresholds are in <code>data/schema.json</code>.
      Every row carries <code>sources[]</code>. No URL, no claim.</p>
    </div>
  </div>
</section>

</main>

<footer class="wrap">
  <p>Researched, cross-checked and rendered by an agent pipeline; the accuracy number is human.
  Built for Composio's AI Product Ops take-home.</p>
</footer>

<script type="application/json" id="dataset">{{DATASET}}</script>
<script>
(function(){
  var root=document.documentElement, btn=document.getElementById('themeBtn');
  btn.addEventListener('click',function(){
    var cur=root.getAttribute('data-theme');
    if(!cur){cur=window.matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light';}
    root.setAttribute('data-theme', cur==='dark'?'light':'dark');
  });

  var rows=[].slice.call(document.querySelectorAll('#matrix tbody tr'));
  var f={cat:'',verdict:'',access:'',covered:'',name:''};
  var count=document.getElementById('count');
  function apply(){
    var shown=0;
    rows.forEach(function(r){
      var ok = (!f.cat     || r.dataset.cat===f.cat)
            && (!f.verdict || r.dataset.verdict===f.verdict)
            && (!f.access  || r.dataset.access===f.access)
            && (!f.covered || r.dataset.covered===f.covered)
            && (!f.name    || r.dataset.name.indexOf(f.name)>-1);
      r.style.display = ok?'':'none';
      if(ok) shown++;
    });
    count.textContent = shown+' of '+rows.length+' apps';
  }
  function bind(id,key,lower){
    document.getElementById(id).addEventListener('input',function(e){
      f[key]= lower ? e.target.value.toLowerCase().trim() : e.target.value;
      apply();
    });
  }
  bind('fCat','cat'); bind('fVerdict','verdict'); bind('fAccess','access');
  bind('fCovered','covered'); bind('fName','name',true);
  apply();
})();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    sys.exit(build())
