# 100 apps, one agent, and an honest accuracy number

Research across 100 SaaS apps for Composio's AI Product Ops take-home: for each app, what auth it
uses, whether a developer can self-serve credentials or it is partner-gated, how broad the public API
is, whether an MCP server already exists, what the correct integration primitive is, and whether a
toolkit could be built today — with an evidence URL behind every claim.

**Live case study → https://nitrix375.github.io/composio-100-app-research/**

The deliverable is not the 100 rows. It is three things the rows make possible:

1. **The coverage gap.** Composio already ships a toolkit for some of these apps. The interesting set
   is the rest, and this ranks them.
2. **A recommendation.** A scored, ranked "build these next" list, plus a "send these to BD" list for
   the partner-gated ones. The scoring function is arithmetic you can disagree with and recompute.
3. **An accuracy number that was measured.** Not asserted, not confused with agreement.

---

## The one thing worth understanding

> **Inter-agent agreement is not accuracy.** Two agents can agree and both be wrong.

So this repo reports two different numbers, under two different names, and never conflates them:

- **Agreement** — Pass A (docs-first) vs Pass B (search-first), across all 100 apps, field by field.
  A *reliability* signal.
- **Accuracy** — scored only against a gold set of apps verified **by a human**, reading the docs,
  filling in a blind checklist that never showed them the agent's answer.

Both numbers on the page are scored against that same frozen human gold set: Pass A raw, versus the
final post-loop dataset.

**And the result is not the one I wanted.** Accuracy went **75.0% → 66.7%** — the verification loops
did not improve the dataset on this sample, and demonstrably broke one app. The drop is two cells out
of 24 (8 apps × 3 decision-critical fields), both from BigCommerce, where the adjudicator overturned a
*correct* Pass A answer in favour of Pass B.

Three of the eight remaining misses turn out not to be agent errors at all, but a hole in the schema:
`access.type` never specifies **whose tenant**. For Slack you can create your own workspace and hold a
token in a minute (`self_serve_free`); installing into a customer's workspace needs their admin
(`admin_approval`). Both are defensible. Pylon and Plaid hinge on the same ambiguity. That is the
first thing I would fix before running this over 1,000 apps.

Two more (GoHighLevel, BigCommerce) are genuine factual disputes about whether an *official* MCP
server exists. One of us is wrong, and the dataset says so rather than picking a winner.

This is what the gold set is *for*. It would have been trivial to report the 79.6% inter-pass
agreement as though it were accuracy, show a green arrow, and never learn any of this.

---

## How it works

```
apps.json ─┬─ PASS A  docs-first    (given the docs URL)  ─┐
           └─ PASS B  search-first  (URL withheld)        ─┴─ diff
                                                              │
                     two different methods → errors decorrelate
                                                              ▼
                                    agree → keep    disagree → adjudicator
                                                                (3rd agent, stronger model)
                                                              │
             ┌── MECHANICAL LOOPS (deterministic, no LLM) ────┤
             │  HTTP every cited URL · cross-ref Composio's   │
             │  catalog · reject off-enum values              │
             └───────────────────────────────────────────────┬┘
                                                             ▼
                                                     results.json
                                            ┌────────────────┴───────────────┐
                                     analyze.py                        verify.py
                                   patterns.json                  verification.json
                                            └────────────┬───────────────────┘
                                                         ▼
                                              site/index.html
```

Three loops, each catching what the others cannot:

| Loop | Catches | Cost |
|---|---|---|
| Double-pass + adjudication | Errors one method makes and the other doesn't | 2× research, agent-graded |
| Link liveness (HTTP) | Fabricated citations — the #1 LLM research failure | Free, deterministic |
| Blind human gold set | Everything both agents got confidently wrong | ~20 min of a human |

The link check distinguishes carefully: a `404` or a DNS failure is a fabrication suspect; a `401`
or `403` bot-wall **is not** — the page exists. Counting Cloudflare as a hallucination would have
improved our own numbers and been dishonest.

Full reasoning, including why the adjudicator runs on a different model than the two search passes:
**[ARCHITECTURE.md](ARCHITECTURE.md)**.

---

## Run it

```bash
pip install composio composio_anthropic anthropic

export COMPOSIO_API_KEY=...     # free tier, 20K tool calls/month — composio.dev
export ANTHROPIC_API_KEY=...    # console.anthropic.com

# Research with Composio's own SDK + its first-party COMPOSIO_SEARCH toolkit
python3 agent/pipeline.py --backend composio --limit 5

# Or with only an Anthropic key (server-side web_search / web_fetch)
python3 agent/pipeline.py --backend direct --limit 5
```

Then the loops and the page:

```bash
python3 agent/merge.py                  # merge per-batch output, validate every row
python3 agent/verify.py diff            # Pass A vs Pass B → adjudication worklist
python3 agent/verify.py build           # assemble results.json
python3 agent/enrich.py                 # HTTP-check citations, cross-ref Composio's catalog
python3 agent/analyze.py                # patterns.json + ranked recommendations
python3 agent/verify.py score           # accuracy before/after vs the human gold set
python3 site/build_site.py              # → site/index.html (self-contained)
```

Every script is standard-library-only except the two that call an API. Python 3.9+.

**Runnable trigger:** `.github/workflows/research.yml` is a `workflow_dispatch` Action. Add the two
secrets, hit "Run workflow", and it researches a slice of the 100, link-checks the citations, and
uploads the result as an artifact.

**Inspecting Composio's real tool schemas:** `python3 agent/pipeline.py --backend composio --print-schema`.

---

## Repo

```
data/apps.json           the 100, transcribed from the brief
data/schema.json         the row contract — controlled vocabularies, stated thresholds
data/results.json        THE DATASET
data/patterns.json       clusters, coverage gap, ranked next toolkits
data/verification.json   accuracy before/after, agreement, link liveness
data/disagreements.json  where the two passes diverged

agent/schema.py          vocabularies, row validation, self-contradiction checks
agent/llm.py             schema-constrained extraction (structured outputs)
agent/backends/          composio_backend.py · direct_backend.py
agent/pipeline.py        CLI entrypoint
agent/merge.py           merge + validate per-batch output
agent/enrich.py          link liveness + catalog cross-reference (no LLM)
agent/verify.py          diff | build | score
agent/analyze.py         pattern computation + next-toolkit scoring

workflow/research_workflow.js    the parallel fan-out that produced the dataset
verification/gold_checklist.md   the blind human checklist
site/build_site.py               renders the single self-contained page
llms.txt                         machine-readable orientation
```

---

## What actually ran, and what didn't

The submitted `data/results.json` was produced by `workflow/research_workflow.js` — a parallel
fan-out of ~40 subagents (2 passes × 20 batches × 5 apps), each writing its own batch file. That was
a time decision: 100 apps × 2 passes × several page fetches each does not fit a single-threaded run
inside the assignment window.

`agent/pipeline.py` is the same pipeline, single-process, driven by API keys. Same schema, same
prompts, same validation, same output contract. It is what a reviewer runs to reproduce the work.
Neither is a mock; they are two execution strategies over one contract, and
`workflow/research_run_notes.md` logs which batches ran, and which had to be re-run.

**Known limitations, stated because the brief asks:**

- The Composio SDK **tool slugs** in `composio_backend.py` are confirmed from Composio's docs, but
  their exact `arguments` key names were not verified against a live call. The code says so in a
  comment, degrades gracefully, and ships `--print-schema` to check. Shipping confidently
  hallucinated SDK calls in a submission *to Composio* seemed like the worst possible failure mode.
- The catalog cross-reference falls back to probing the public `composio.dev/toolkits/<slug>`
  directory when no API key is present. Verified working (`github`, `stripe`, `notion`, `salesforce`
  resolve; `fanbasis`, `mermaid-cli` 404), but an authenticated pull is cleaner.
- Apps that defeated the agent are marked `confidence: low`, listed on the page by name, and not
  guessed at. For a gated or obscure app, "we could not determine this" is the correct finding.
