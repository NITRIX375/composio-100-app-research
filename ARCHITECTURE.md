# Architecture

How the 100-app research set was produced, and why the design looks the way it does.

The brief's own priority order is: **insight > agent > verified accuracy > presentation.** But it
also says, in bold, *"Accuracy is what matters most."* Those two statements only reconcile one way:
insight is worthless if the rows under it are wrong. So accuracy is the load-bearing part of this
architecture, and everything else is downstream of it.

---

## 1. The problem with the obvious design

The obvious design is: run an agent over 100 apps, put the rows in a table, sample 20 of them, check
those by hand, report the sample accuracy. That design has three holes.

**It doesn't improve the dataset.** Checking 20 rows and fixing 20 rows leaves 80 rows exactly as
accurate as the first pass left them. The brief explicitly asks to show "how accuracy moved from a
lower first pass to a higher one because of those loops." Sampling measures; it doesn't move.

**It has no defence against fabricated citations.** Every claim in this deliverable is backed by an
evidence URL, and inventing plausible URLs is the single most characteristic failure mode of an LLM
doing research. An architecture that never issues an HTTP request to its own citations is
structurally unable to detect its most likely error.

**It confuses agreement with accuracy.** Two agents agreeing is a reliability signal. It is not
truth. Two agents can read the same wrong blog post. Reporting inter-agent agreement as "accuracy"
is the most common way a submission like this overstates itself.

---

## 2. The design

```
data/apps.json ─┬─▶ PASS A  docs-first     (agent is GIVEN the docs URL)  ──┐
   (the 100)    │                                                          ├──▶ diff
                └─▶ PASS B  search-first   (URL withheld; must find it)  ──┘     │
                                                                                 │
                        two different methodologies, so errors decorrelate        │
                                                                                 ▼
                                                              agree ──▶ take the value
                                                           disagree ──▶ ADJUDICATOR (3rd agent,
                                                                        stronger model, fresh lookup)
                                                                                 │
                                                                                 ▼
        ┌────────────── MECHANICAL LOOPS (deterministic, no LLM) ───────────────┤
        │  1. link liveness   HTTP every cited URL                              │
        │  2. catalog x-ref   which apps Composio already ships                 │
        │  3. schema validate any off-enum value is a defect                    │
        └───────────────────────────────────────────────────────────────────────┤
                                                                                 ▼
                                                                        data/results.json
                                                                                 │
                        ┌────────────────────────────────────────────────────────┤
                        ▼                                                        ▼
              analyze.py → patterns.json                        verify.py → verification.json
              (clusters, coverage gap,                          (scored against a HUMAN gold set:
               ranked next toolkits)                             accuracy before vs after)
                        └────────────────────────┬───────────────────────────────┘
                                                 ▼
                                    site/build_site.py → site/index.html
```

### Why two passes with *different* methods

Running the same agent twice gets you the same mistake twice — errors correlate, and agreement means
nothing. So the two passes are deliberately given different starting conditions:

- **Pass A (docs-first)** is handed the documentation URL from the assignment and navigates from it.
- **Pass B (search-first)** is given only the app name and category, and must find the docs itself.

Where they agree, the agreement carries information, because they got there by different routes.
Where they disagree, we have found a genuinely hard question — and only those get the expensive
treatment.

### Why the adjudicator is a different model

The two broad passes run on a fast model, because searching and reading docs is mostly mechanical.
Adjudication — reading two conflicting answers and their evidence and deciding which is right — is a
judgment task, so it runs on the stronger model. Cheap wide search, expensive narrow judgment. This
also means the model that produced an error is not the model that grades it.

### Why mechanical loops matter more than they look

They are deterministic, they cost nothing, and they catch the failures an LLM cannot self-report:

**Link liveness** issues a real HTTP request to every cited URL. It distinguishes carefully:

| Status | Meaning | Fabrication evidence? |
|---|---|---|
| `ok` (2xx) | page exists | no |
| `blocked` (401/403/429) | exists, bot-walled | **no** |
| `dead` (404/410) | page does not exist | **yes** |
| `dns_error` | hostname does not resolve | **yes** |

Counting a Cloudflare 403 as a hallucination would inflate our own error rate and be dishonest in the
other direction. Only `dead` and `dns_error` are treated as fabrication suspects.

**Catalog cross-reference** asks which of the 100 Composio already ships a toolkit for. With an API
key this reads `backend.composio.dev/api/v3/toolkits` directly; without one it probes the public
`composio.dev/toolkits/<slug>` directory (verified working — `github`, `stripe`, `notion`,
`salesforce` resolve; `fanbasis` and `mermaid-cli` 404). This is what turns the deliverable from a
research dump into a coverage-gap analysis.

**Schema validation** is enforced twice: the controlled vocabularies in `agent/schema.py` reject
off-enum values after the fact, and `agent/llm.py` constrains the model with
`output_config.format` so it cannot emit one in the first place. Free text cannot be clustered, and
clustering is the deliverable.

### Agreement is not accuracy

Stated plainly because most submissions blur it:

- **Agreement** — Pass A vs Pass B, across all 100 apps. A reliability signal. Two agents can agree
  and both be wrong.
- **Accuracy** — measured *only* against a gold set of apps verified by hand, by a human, working
  from the docs, without seeing any agent answer first (blind, so no anchoring).

`agent/verify.py` reports both, under different names, and never calls the first one the second.
The before/after numbers are Pass A raw vs the final post-loop dataset, both scored against the same
frozen human gold set.

### Where a human was needed

Named explicitly, because the brief asks:

1. **The gold set.** A human opened the docs for a stratified sample and filled in a blind checklist.
   No agent can bootstrap its own ground truth.
2. **Composio SDK verification.** The SDK's argument names could not be confirmed without a live
   call, so `composio_backend.py` says so in a comment and ships `--print-schema` rather than
   pretending. A hallucinated SDK call would have been the most embarrassing possible failure in a
   submission *to Composio*.
3. **Judging the honest framing** of the link-check taxonomy above — deciding that a 403 is not a
   hallucination is a human call about what would be self-flattering.

---

## 3. Controlled vocabularies

Every field is a closed enum. Thresholds are stated, not vibed.

| Field | Values |
|---|---|
| `auth_methods[]` | `oauth2` `api_key` `basic` `bearer_token` `pat` `jwt` `hmac_signature` `aws_sigv4` `none` `other` `unclear` |
| `access.type` | `self_serve_free` `self_serve_trial` `paid_plan` `admin_approval` `partner_gated` `unclear` |
| `api_surface.type` | `rest` `graphql` `rest+graphql` `soap` `grpc` `sdk_only` `none_public` `unclear` |
| `api_surface.breadth` | `narrow` (<10 endpoints) `moderate` (10–50) `broad` (>50) `unclear` |
| `api_surface.existing_mcp` | `official` `community` `none` `unclear` |
| `integration_shape` | `hosted_api_toolkit` `cli_or_oss_skill` `mcp_server` `no_surface` |
| `buildability.verdict` | `buildable_today` `buildable_with_friction` `blocked` |
| `buildability.blocker` | `none` `partner_gated` `paid_plan_required` `admin_approval_required` `app_review_required` `no_public_api` `private_beta_waitlist` `enterprise_only` `restricted_scope` `unclear` |
| `confidence` | `high` `medium` `low` |

**`integration_shape` is the field the brief hands you and most people drop.** The brief's own context
paragraph asks "whether it can be an MCP server or agent-callable skills." Several of the 100 are not
hosted SaaS APIs at all — an OSS OSINT CLI, a diagram-rendering npm CLI. Wrapping those in an OAuth
toolkit is the wrong primitive; they want a sandboxed command-execution skill. Naming that is a
finding, not a failure.

**Every row carries `sources[]`. No URL, no claim.**

---

## 4. Repo layout

```
data/apps.json          the 100, transcribed from the brief
data/schema.json        machine-readable row contract
data/pass_a.json        docs-first pass, merged + validated
data/pass_b.json        search-first pass, merged + validated
data/disagreements.json the adjudication worklist + agreement stats
data/results.json       THE DATASET (post-adjudication, post-enrichment)
data/patterns.json      clusters, coverage gap, ranked recommendations
data/verification.json  accuracy before/after vs the human gold set

agent/schema.py         controlled vocabularies + row validation + coherence checks
agent/llm.py            schema-constrained extraction (structured outputs)
agent/backends/         composio_backend.py (Composio SDK + COMPOSIO_SEARCH)
                        direct_backend.py   (Anthropic server-side web tools)
agent/pipeline.py       CLI: --backend {composio,direct} --limit N
agent/merge.py          merge per-batch output, validate, report defects
agent/enrich.py         link liveness + Composio catalog cross-reference
agent/verify.py         diff | build | score
agent/analyze.py        pattern computation + next-toolkit ranking

workflow/research_workflow.js    the parallel fan-out that produced the dataset
verification/gold_checklist.md   the blind human checklist
site/build_site.py               renders the single self-contained page
```

## 5. How the dataset was actually produced

Honestly, because the brief asks:

The submitted `data/results.json` was produced by `workflow/research_workflow.js` — a parallel
fan-out of ~40 subagents (2 passes × 20 batches × 5 apps), each writing its own batch file. This was
a time decision: 100 apps × 2 passes × several page-fetches each does not fit a single-threaded run
inside the assignment's window.

`agent/pipeline.py` is the same pipeline, single-process, driven by API keys, and it is what a
reviewer runs to reproduce the work. Same schema, same prompts, same validation. Neither is a mock;
they are two execution strategies over one contract. `workflow/research_run_notes.md` logs what
actually ran, including batches that had to be re-run.
