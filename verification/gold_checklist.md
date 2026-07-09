# Gold set — blind hand verification

**Do not look at `data/results.json` before finishing this.** The whole point is that these
answers are formed independently. If you anchor to the agent's answer, this measures
agreement, not accuracy, and the number on the case-study page becomes a lie.

For each app: open the docs URL, find the authentication page, the pricing / API-access page,
and the API reference index. Then fill in the matching entry in `verification/gold_set.json`.

Leave any field blank (delete the key) if the docs genuinely do not settle it — a blank is not
scored, and that is better than a guess.

## Field values

- `auth_methods` — oauth2 | api_key | basic | bearer_token | pat | jwt | hmac_signature | aws_sigv4 | none | other | unclear   (a LIST — all that the public API supports)
- `access.type` — self_serve_free | self_serve_trial | paid_plan | admin_approval | partner_gated | unclear
- `api_surface.type` — rest | graphql | rest+graphql | soap | grpc | sdk_only | none_public | unclear
- `api_surface.breadth` — narrow (<10 endpoints) | moderate (10-50) | broad (>50) | unclear
- `api_surface.existing_mcp` — official | community | none | unclear
- `integration_shape` — hosted_api_toolkit | cli_or_oss_skill | mcp_server | no_surface
- `buildability.verdict` — buildable_today | buildable_with_friction | blocked
- `buildability.blocker` — none | partner_gated | paid_plan_required | admin_approval_required | app_review_required | no_public_api | private_beta_waitlist | enterprise_only | restricted_scope | unclear

## The 15 apps

### 1. Salesforce  <span>(id 1)</span>

- Category: CRM and Sales
- Start here: <https://salesforce.com>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 2. Pipedrive  <span>(id 3)</span>

- Category: CRM and Sales
- Start here: <https://pipedrive.com>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 3. Pylon  <span>(id 15)</span>

- Category: Support and Helpdesk
- Start here: <https://usepylon.com>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 4. Slack  <span>(id 21)</span>

- Category: Communications and Messaging
- Start here: <https://slack.com>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 5. Lark (Larksuite)  <span>(id 24)</span>

- Category: Communications and Messaging
- Start here: <https://open.larksuite.com>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 6. GoHighLevel  <span>(id 34)</span>

- Category: Marketing, Ads, Email and Social
- Start here: <https://highlevel.stoplight.io>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 7. BigCommerce  <span>(id 43)</span>

- Category: Ecommerce
- Start here: <https://developer.bigcommerce.com>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 8. DataForSEO  <span>(id 51)</span>

- Category: Data, SEO and Scraping
- Start here: <https://docs.dataforseo.com>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 9. Ahrefs  <span>(id 53)</span>

- Category: Data, SEO and Scraping
- Start here: <https://ahrefs.com/api>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 10. GitHub  <span>(id 61)</span>

- Category: Developer, Infra and Data platforms
- Start here: <https://docs.github.com/rest>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 11. Supabase  <span>(id 65)</span>

- Category: Developer, Infra and Data platforms
- Start here: <https://supabase.com/docs>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 12. Coda  <span>(id 78)</span>

- Category: Productivity and Project Management
- Start here: <https://coda.io/developers>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 13. Paygent Connect  <span>(id 84)</span>

- Category: Finance and Fintech
- Start here: <https://paygent>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 14. NotebookLM  <span>(id 91)</span>

- Category: AI, Research and Media-native
- Start here: <https://cloud.google.com/gemini>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?

### 15. Otter AI  <span>(id 92)</span>

- Category: AI, Research and Media-native
- Start here: <https://help.otter.ai>
- Key question: can a developer get working API credentials **without** paying, without
  an admin approving, and without a sales call?
