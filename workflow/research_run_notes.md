# Run notes — what actually executed

A log of the real run, including the parts that were cut for time. Written so a reviewer does not
have to take the case-study page's word for anything.

## Research pass (`workflow/research_workflow.js`)

| | |
|---|---|
| Agents dispatched | 40 (2 passes × 20 batches × 5 apps) |
| Agents completed | 40 |
| Agents failed | 0 |
| Rows written | 200 (100 per pass) |
| Real page fetches / searches | 1,164 tool calls |
| Wall clock | ~23 minutes at ~6 concurrent (cap is `min(16, cores−2)`; this machine has 8 cores) |
| Rows failing schema validation | 0 of 200 |
| Rows the agent self-flagged low-confidence | 5 (Pass A), 7 (Pass B) |

Pass A was given each app's documentation URL from the assignment brief. Pass B was given only the
app name and category and had to find the docs itself. Neither pass could see the other's output.

Each agent wrote its own batch file to `data/raw/` and returned only a small summary object. That
detail matters: returning 100 rich rows through the orchestrator's context window would not have fit
the budget. `agent/merge.py` then merged and validated them.

## What the agents reported back

The batch summaries surfaced genuine research problems rather than silent guesses. A representative
sample, quoted from the run:

- **DealCloud** — the dedicated MCP docs page (`api.docs.dealcloud.com/docs/mcp-getting-started`)
  returned 404, so `mcp_url` was left null even though the docs homepage confirms an official MCP
  server in client preview.
- **Attio** — a secondary blog claimed developer access needs manual approval; the official Help
  Center article contradicts it with in-app self-serve token generation. The agent trusted the
  primary source and said so.
- **Mailchimp** — official docs confirm free-plan API keys exist, but several third-party pricing
  sites claim Marketing API access requires a Standard/Premium plan. No authoritative page resolved
  it, so the row was marked medium confidence rather than picking a side.
- **Gumroad** — `gumroad.com/api` is JS-rendered and returned only the word "API" when fetched, so
  evidence fell back to the Help Center and the open-sourced docs mirror.
- **BigCommerce** — its own docs domain 404'd/redirected when fetched directly this session;
  evidence came from official-domain content surfaced via search instead. Marked medium confidence.
- **fanbasis** — no developer links on the marketing site; real docs live on separate domains
  (`apidocs.fan`, `dev-docs.fanbasis.com`). Live-mode approval gating was inferred from the Terms of
  Service, not a dedicated onboarding doc.

## A bug the pipeline caught in its own rules

`agent/schema.py` runs internal-coherence checks. It flagged **Sherlock** as self-contradictory:
`api_surface = none_public` alongside `verdict = buildable_today`.

That was a bug in the *rule*, not the row. Sherlock is an open-source OSINT CLI. It has no hosted
API and never will, and it is still perfectly buildable today — as a sandboxed command-execution
skill, which is exactly what `integration_shape = cli_or_oss_skill` records. The check now exempts
that shape. Had it not, the adjudicator would have been pushed to "fix" a row that was already right.

**Magento (Adobe Commerce)** was flagged by the same check and is a *real* contradiction
(`access = self_serve_free` alongside `blocker = paid_plan_required` — the open-source edition is
free, the cloud edition is not). It went to adjudication.

## Inter-pass agreement (`agent/verify.py diff`)

| | |
|---|---|
| Apps compared | 100 |
| Overall cell agreement | **79.6%** (800 field comparisons) |
| Apps with zero disagreements | 25 |
| Apps with ≥1 disagreement | 75 |

Least reliable fields, worst first:

| Field | Agreement |
|---|---|
| `auth_methods` | 52% |
| `buildability.blocker` | 76% |
| `access.type` | 78% |
| `api_surface.breadth` | 78% |
| `buildability.verdict` | 80% |
| `api_surface.existing_mcp` | 84% |
| `integration_shape` | 94% |
| `api_surface.type` | 95% |

`auth_methods` looks catastrophic and mostly isn't. Of its 48 disagreements, **33 are strict
subsets** — one pass simply enumerated more methods than the other (HubSpot:
`[api_key, bearer_token, oauth2]` vs `[bearer_token, oauth2]`). Only **3 are fully disjoint**, i.e.
genuine contradictions. Exact set equality is a harsh comparator for a list field, and that is worth
knowing before anyone reads 52% as "the agent is wrong half the time about auth."

## Link liveness (`agent/enrich.py`) — Pass A, before any correction

| | |
|---|---|
| Unique URLs cited | 412 |
| `ok` (2xx) | 356 |
| `blocked` (401/403/429 — exists, bot-walled) | 18 |
| `dead` (404/410) | 5 |
| `dns_error` (hostname does not resolve) | **0** |
| Fabrication suspects | 5 → **1.2%** of URLs, affecting 5 rows |

Zero non-resolving hostnames is the number that matters most: the agent did not invent domains.

The five dead links deserve a closer look, because the naive reading ("the agent hallucinated five
URLs") is wrong:

| URL | Whose fault |
|---|---|
| `binance-docs.github.io` | **the assignment's own hint URL** — it 404s today |
| `neo4j.com/docs/api` | **the assignment's own hint URL** — it 404s today |
| `developer.zendesk.com/documentation/ticketing/getting-started/getting-your-api-token/` | agent-chosen; page moved |
| `cloud.higgsfield.ai/api-keys` | agent-chosen; page moved |
| `mcp.pipedream.com/app/squarespace` | agent-chosen; page moved |

So **two of the five** are the brief's own stale hints, faithfully cited by an agent that was told to
start there. The agent's own fabrication-suspect rate is 3 of 412 URLs — **0.7%**. This is exactly the
distinction the mechanical loop exists to make, and it only shows up because we issued real HTTP
requests instead of trusting the citations.

18 URLs returned 401/403. Counting those as hallucinations would have tripled the apparent error
rate and been wrong: the pages exist, they just refuse bots.

## Adjudication — and what was cut

**32 of the 75 disagreeing apps were adjudicated.** Those are the apps that disagree on a field which
changes a build decision: `access.type`, `buildability.verdict`, `integration_shape`.

The remaining **43 apps disagree only on secondary fields** (`auth_methods`, `api_surface.breadth`,
`api_surface.existing_mcp`, and two on `buildability.blocker`). Those rows keep Pass A's answer, are
marked `contested_unresolved` in their `provenance`, and have their confidence downgraded. They are
**not** silently resolved, and the count is stated on the case-study page.

This was a time-budget decision under a fixed deadline, taken deliberately and by the documented
fallback ladder in the plan — cut adjudication scope before cutting the 100-row evidence-linked core.
With more time the correct move is to adjudicate all 75.

Each adjudicator agent saw both answers **unlabelled** (it was not told which came from the
docs-first pass), plus both sets of evidence URLs, and was instructed to do its own fresh lookup and
rule — including ruling for a third value neither pass proposed.

## Gold set and the accuracy result

8 apps, hand-verified by a human reading the docs blind (the checklist shows the app and its docs URL
and **never shows the agent's answer**). Scored on the three decision-critical fields:
`access.type`, `buildability.verdict`, `api_surface.existing_mcp` — 24 cells.

The checklist was generated for 15 apps; 8 were completed inside the deadline, and one
(Paygent Connect) was swapped for Plaid because the brief's own hint URL for it is unusable. The
sample is small and the page says so: at 24 cells, one cell is worth 4.2 points.

| | |
|---|---|
| Pass A accuracy vs gold | **75.0%** (18/24) |
| Final post-loop accuracy vs gold | **66.7%** (16/24) |
| Delta | **−8.3 points** |

**Accuracy went down.** Reported as-is. The breakdown:

- **The entire drop is one app.** On BigCommerce the adjudicator overturned a correct Pass A answer
  (`self_serve_free` → `self_serve_trial`, dragging the verdict with it) in favour of Pass B. The
  third agent was wrong. Every other miss was already in Pass A and never reached adjudication,
  because those apps did not disagree on a high-value field.
- **Three of eight misses are a schema bug, not an agent error.** `access.type` never says *whose
  tenant*. Slack: you can create your own workspace and hold a token in a minute
  (`self_serve_free`); installing into a customer's workspace needs their admin (`admin_approval`).
  Pylon and Plaid (instant sandbox keys, approval for production) turn on the same distinction.
  Both readings are defensible; the schema does not adjudicate between them. **This is the single
  change to make before scaling this to 1,000 apps.**
- **Two are real factual disputes.** GoHighLevel and BigCommerce: the agent claims an official MCP
  server, the human found none. Unresolved, and left visible rather than quietly settled.

The loops still bought something the accuracy number doesn't capture — zero invented domains across
676 URLs, and 6 fields where the adjudicator overturned *both* passes. But on the one thing that can
be checked against ground truth, they did not help on this sample. Reporting the inter-pass agreement
(79.6%) as "accuracy" would have produced a green arrow and taught us nothing.

Composition of the checklist was deliberate: the least-confident row in each of the 10 categories,
plus rows the agent was most confident about, spread across categories. An all-hard gold set measures
the tail rather than the dataset; an all-easy one flatters it.

## Reproducing this

The parallel fan-out above is one execution strategy. `agent/pipeline.py` is the other: same schema,
same prompts, same validation, single process, driven by `COMPOSIO_API_KEY` + `ANTHROPIC_API_KEY`.
Neither is a mock.

```bash
python3 agent/pipeline.py --backend composio --limit 5
```
