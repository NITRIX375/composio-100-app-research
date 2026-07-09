// Composio take-home — double-pass research orchestration.
//
// Runs 40 subagents (2 independent passes x 20 batches x 5 apps) over the 100-app research set.
//
//   Pass A ("docs-first")   : agent is GIVEN the app's docs URL and navigates from it.
//   Pass B ("search-first") : agent is given ONLY the app name + category and must find the
//                             docs itself via web search.
//
// The two passes use deliberately different methodologies so their errors decorrelate. Where they
// agree, we have a real signal. Where they disagree, a third (stronger-model) agent adjudicates.
// This is what lets us report an honest "accuracy before / after" number rather than a vibe.
//
// Each agent WRITES ITS OWN BATCH FILE to data/raw/ and returns only a small summary object.
// That keeps 100 rich rows out of the orchestrator's context window, which is the difference
// between this fitting in the time budget and not.
//
// Run:  Workflow({ scriptPath: "workflow/research_workflow.js" })

export const meta = {
  name: 'composio-100-app-research',
  description: 'Double-pass independent research over 100 apps: docs-first vs search-first, for accuracy cross-checking',
  phases: [
    { title: 'Pass A - docs-first', detail: '20 batches x 5 apps, starting from the supplied hint URL', model: 'sonnet' },
    { title: 'Pass B - search-first', detail: '20 batches x 5 apps, hint URL withheld, discovered via search', model: 'sonnet' },
  ],
}

const OUT = '/Users/ajaykumar/claude code /Composio assignment/data/raw'

const APPS = [
  { id: 1, name: 'Salesforce', category: 'CRM and Sales', hint_url: 'salesforce.com' },
  { id: 2, name: 'HubSpot', category: 'CRM and Sales', hint_url: 'hubspot.com' },
  { id: 3, name: 'Pipedrive', category: 'CRM and Sales', hint_url: 'pipedrive.com' },
  { id: 4, name: 'Attio', category: 'CRM and Sales', hint_url: 'attio.com' },
  { id: 5, name: 'Twenty', category: 'CRM and Sales', hint_url: 'twenty.com (open-source CRM)' },
  { id: 6, name: 'Podio', category: 'CRM and Sales', hint_url: 'podio.com' },
  { id: 7, name: 'Zoho CRM', category: 'CRM and Sales', hint_url: 'zoho.com/crm' },
  { id: 8, name: 'Close', category: 'CRM and Sales', hint_url: 'close.com' },
  { id: 9, name: 'Copper', category: 'CRM and Sales', hint_url: 'copper.com' },
  { id: 10, name: 'DealCloud', category: 'CRM and Sales', hint_url: 'api.docs.dealcloud.com' },
  { id: 11, name: 'Zendesk', category: 'Support and Helpdesk', hint_url: 'zendesk.com' },
  { id: 12, name: 'Intercom', category: 'Support and Helpdesk', hint_url: 'intercom.com' },
  { id: 13, name: 'Freshdesk', category: 'Support and Helpdesk', hint_url: 'freshdesk.com' },
  { id: 14, name: 'Front', category: 'Support and Helpdesk', hint_url: 'front.com' },
  { id: 15, name: 'Pylon', category: 'Support and Helpdesk', hint_url: 'usepylon.com' },
  { id: 16, name: 'LiveAgent', category: 'Support and Helpdesk', hint_url: 'liveagent.com' },
  { id: 17, name: 'Plain', category: 'Support and Helpdesk', hint_url: 'plain.com' },
  { id: 18, name: 'Help Scout', category: 'Support and Helpdesk', hint_url: 'helpscout.com' },
  { id: 19, name: 'Gorgias', category: 'Support and Helpdesk', hint_url: 'gorgias.com' },
  { id: 20, name: 'Gladly', category: 'Support and Helpdesk', hint_url: 'gladly.com' },
  { id: 21, name: 'Slack', category: 'Communications and Messaging', hint_url: 'slack.com' },
  { id: 22, name: 'Twilio', category: 'Communications and Messaging', hint_url: 'twilio.com' },
  { id: 23, name: 'Zoho Cliq', category: 'Communications and Messaging', hint_url: 'zoho.com/cliq' },
  { id: 24, name: 'Lark (Larksuite)', category: 'Communications and Messaging', hint_url: 'open.larksuite.com' },
  { id: 25, name: 'Pumble', category: 'Communications and Messaging', hint_url: 'pumble.com' },
  { id: 26, name: 'Discord', category: 'Communications and Messaging', hint_url: 'discord.com' },
  { id: 27, name: 'Telegram', category: 'Communications and Messaging', hint_url: 'core.telegram.org' },
  { id: 28, name: 'WhatsApp Business', category: 'Communications and Messaging', hint_url: 'developers.facebook.com/docs/whatsapp' },
  { id: 29, name: 'Aircall', category: 'Communications and Messaging', hint_url: 'aircall.io' },
  { id: 30, name: 'Vonage', category: 'Communications and Messaging', hint_url: 'developer.vonage.com' },
  { id: 31, name: 'Google Ads', category: 'Marketing, Ads, Email and Social', hint_url: 'developers.google.com/google-ads' },
  { id: 32, name: 'Meta Ads', category: 'Marketing, Ads, Email and Social', hint_url: 'developers.facebook.com/docs/marketing-apis' },
  { id: 33, name: 'LinkedIn Ads', category: 'Marketing, Ads, Email and Social', hint_url: 'learn.microsoft.com/linkedin/marketing' },
  { id: 34, name: 'GoHighLevel', category: 'Marketing, Ads, Email and Social', hint_url: 'highlevel.stoplight.io' },
  { id: 35, name: 'Mailchimp', category: 'Marketing, Ads, Email and Social', hint_url: 'mailchimp.com/developer' },
  { id: 36, name: 'Klaviyo', category: 'Marketing, Ads, Email and Social', hint_url: 'developers.klaviyo.com' },
  { id: 37, name: 'systeme.io', category: 'Marketing, Ads, Email and Social', hint_url: 'systeme.io (funnel builder)' },
  { id: 38, name: 'Pinterest', category: 'Marketing, Ads, Email and Social', hint_url: 'developers.pinterest.com' },
  { id: 39, name: 'Threads (Meta)', category: 'Marketing, Ads, Email and Social', hint_url: 'developers.facebook.com/docs/threads' },
  { id: 40, name: 'SendGrid', category: 'Marketing, Ads, Email and Social', hint_url: 'sendgrid.com' },
  { id: 41, name: 'Shopify', category: 'Ecommerce', hint_url: 'shopify.dev' },
  { id: 42, name: 'WooCommerce', category: 'Ecommerce', hint_url: 'woocommerce.com/document/woocommerce-rest-api' },
  { id: 43, name: 'BigCommerce', category: 'Ecommerce', hint_url: 'developer.bigcommerce.com' },
  { id: 44, name: 'Salesforce Commerce Cloud', category: 'Ecommerce', hint_url: 'developer.salesforce.com/docs/commerce' },
  { id: 45, name: 'Magento (Adobe Commerce)', category: 'Ecommerce', hint_url: 'developer.adobe.com/commerce' },
  { id: 46, name: 'Squarespace', category: 'Ecommerce', hint_url: 'developers.squarespace.com' },
  { id: 47, name: 'Ecwid', category: 'Ecommerce', hint_url: 'api-docs.ecwid.com' },
  { id: 48, name: 'Gumroad', category: 'Ecommerce', hint_url: 'gumroad.com/api' },
  { id: 49, name: 'Amazon Selling Partner', category: 'Ecommerce', hint_url: 'developer-docs.amazon.com/sp-api' },
  { id: 50, name: 'fanbasis', category: 'Ecommerce', hint_url: 'fanbasis.com' },
  { id: 51, name: 'DataForSEO', category: 'Data, SEO and Scraping', hint_url: 'docs.dataforseo.com' },
  { id: 52, name: 'SE Ranking', category: 'Data, SEO and Scraping', hint_url: 'seranking.com/api' },
  { id: 53, name: 'Ahrefs', category: 'Data, SEO and Scraping', hint_url: 'ahrefs.com/api' },
  { id: 54, name: 'MrScraper', category: 'Data, SEO and Scraping', hint_url: 'docs.mrscraper.com' },
  { id: 55, name: 'Apify', category: 'Data, SEO and Scraping', hint_url: 'docs.apify.com' },
  { id: 56, name: 'Firecrawl', category: 'Data, SEO and Scraping', hint_url: 'firecrawl.dev' },
  { id: 57, name: 'Bright Data', category: 'Data, SEO and Scraping', hint_url: 'brightdata.com' },
  { id: 58, name: 'Sherlock', category: 'Data, SEO and Scraping', hint_url: 'github.com/sherlock-project/sherlock' },
  { id: 59, name: 'Waterfall.io', category: 'Data, SEO and Scraping', hint_url: 'waterfall.io (contact/company intel)' },
  { id: 60, name: 'Clay', category: 'Data, SEO and Scraping', hint_url: 'clay.com' },
  { id: 61, name: 'GitHub', category: 'Developer, Infra and Data platforms', hint_url: 'docs.github.com/rest' },
  { id: 62, name: 'Vercel', category: 'Developer, Infra and Data platforms', hint_url: 'vercel.com/docs/rest-api' },
  { id: 63, name: 'Netlify', category: 'Developer, Infra and Data platforms', hint_url: 'docs.netlify.com/api' },
  { id: 64, name: 'Cloudflare', category: 'Developer, Infra and Data platforms', hint_url: 'developers.cloudflare.com/api' },
  { id: 65, name: 'Supabase', category: 'Developer, Infra and Data platforms', hint_url: 'supabase.com/docs' },
  { id: 66, name: 'Neo4j', category: 'Developer, Infra and Data platforms', hint_url: 'neo4j.com/docs/api' },
  { id: 67, name: 'Snowflake', category: 'Developer, Infra and Data platforms', hint_url: 'docs.snowflake.com' },
  { id: 68, name: 'MongoDB Atlas', category: 'Developer, Infra and Data platforms', hint_url: 'mongodb.com/docs/atlas/api' },
  { id: 69, name: 'Datadog', category: 'Developer, Infra and Data platforms', hint_url: 'docs.datadoghq.com/api' },
  { id: 70, name: 'Sentry', category: 'Developer, Infra and Data platforms', hint_url: 'docs.sentry.io/api' },
  { id: 71, name: 'Notion', category: 'Productivity and Project Management', hint_url: 'developers.notion.com' },
  { id: 72, name: 'Airtable', category: 'Productivity and Project Management', hint_url: 'airtable.com/developers' },
  { id: 73, name: 'Linear', category: 'Productivity and Project Management', hint_url: 'developers.linear.app' },
  { id: 74, name: 'Jira', category: 'Productivity and Project Management', hint_url: 'developer.atlassian.com' },
  { id: 75, name: 'Asana', category: 'Productivity and Project Management', hint_url: 'developers.asana.com' },
  { id: 76, name: 'Monday.com', category: 'Productivity and Project Management', hint_url: 'developer.monday.com' },
  { id: 77, name: 'ClickUp', category: 'Productivity and Project Management', hint_url: 'clickup.com/api' },
  { id: 78, name: 'Coda', category: 'Productivity and Project Management', hint_url: 'coda.io/developers' },
  { id: 79, name: 'Smartsheet', category: 'Productivity and Project Management', hint_url: 'smartsheet.com/developers' },
  { id: 80, name: 'Harvest', category: 'Productivity and Project Management', hint_url: 'harvestapp.com (help.getharvest.com/api-v2)' },
  { id: 81, name: 'Stripe', category: 'Finance and Fintech', hint_url: 'stripe.com/docs/api' },
  { id: 82, name: 'Plaid', category: 'Finance and Fintech', hint_url: 'plaid.com/docs' },
  { id: 83, name: 'Binance', category: 'Finance and Fintech', hint_url: 'binance-docs.github.io' },
  { id: 84, name: 'Paygent Connect', category: 'Finance and Fintech', hint_url: 'paygent (NMI-powered)' },
  { id: 85, name: 'iPayX', category: 'Finance and Fintech', hint_url: 'ipayx.ai/docs' },
  { id: 86, name: 'QuickBooks', category: 'Finance and Fintech', hint_url: 'developer.intuit.com' },
  { id: 87, name: 'Xero', category: 'Finance and Fintech', hint_url: 'developer.xero.com' },
  { id: 88, name: 'Brex', category: 'Finance and Fintech', hint_url: 'developer.brex.com' },
  { id: 89, name: 'Ramp', category: 'Finance and Fintech', hint_url: 'docs.ramp.com' },
  { id: 90, name: 'PitchBook', category: 'Finance and Fintech', hint_url: 'pitchbook.com (research API)' },
  { id: 91, name: 'NotebookLM', category: 'AI, Research and Media-native', hint_url: 'cloud.google.com/gemini (Enterprise API)' },
  { id: 92, name: 'Otter AI', category: 'AI, Research and Media-native', hint_url: 'help.otter.ai (MCP server)' },
  { id: 93, name: 'Fathom', category: 'AI, Research and Media-native', hint_url: 'fathom.video' },
  { id: 94, name: 'Consensus', category: 'AI, Research and Media-native', hint_url: 'consensus.app (OAuth requested)' },
  { id: 95, name: 'Reducto', category: 'AI, Research and Media-native', hint_url: 'reducto.ai (document parsing)' },
  { id: 96, name: 'Devin', category: 'AI, Research and Media-native', hint_url: 'docs.devin.ai (MCP)' },
  { id: 97, name: 'higgsfield', category: 'AI, Research and Media-native', hint_url: 'higgsfield.ai/cli (content suite)' },
  { id: 98, name: 'Mermaid CLI', category: 'AI, Research and Media-native', hint_url: 'github.com/mermaid-js/mermaid-cli' },
  { id: 99, name: 'YouTube Transcript', category: 'AI, Research and Media-native', hint_url: 'transcriptapi.com' },
  { id: 100, name: 'Grain', category: 'AI, Research and Media-native', hint_url: 'grain.com (meeting notes)' },
]

function chunk(arr, n) {
  const out = []
  for (let i = 0; i < arr.length; i += n) out.push(arr.slice(i, i + n))
  return out
}
const batches = chunk(APPS, 5)

const CONTRACT = [
  'OUTPUT CONTRACT - write a JSON array, one object per app, exactly these fields:',
  '',
  '{',
  '  "id": <int, as given>,',
  '  "name": "<as given>",',
  '  "category": "<as given>",',
  '  "one_liner": "<what it does, one sentence, no marketing words>",',
  '  "auth_methods": [<one or more of: "oauth2","api_key","basic","bearer_token","pat","jwt","hmac_signature","aws_sigv4","none","other","unclear">],',
  '  "access": {',
  '     "type": <one of: "self_serve_free","self_serve_trial","paid_plan","admin_approval","partner_gated","unclear">,',
  '     "gate_reason": "<short phrase, or null if self_serve_free>",',
  '     "evidence_url": "<url you actually opened that proves this>"',
  '  },',
  '  "api_surface": {',
  '     "type": <one of: "rest","graphql","rest+graphql","soap","grpc","sdk_only","none_public","unclear">,',
  '     "breadth": <"narrow" (<10 endpoints) | "moderate" (10-50) | "broad" (>50) | "unclear">,',
  '     "existing_mcp": <"official" (vendor ships/hosts an MCP server) | "community" (credible 3rd-party MCP server) | "none" (you searched, found nothing) | "unclear">,',
  '     "mcp_url": "<url or null>",',
  '     "evidence_url": "<url you actually opened>"',
  '  },',
  '  "integration_shape": <"hosted_api_toolkit" | "cli_or_oss_skill" | "mcp_server" | "no_surface">,',
  '  "buildability": {',
  '     "verdict": <"buildable_today" | "buildable_with_friction" | "blocked">,',
  '     "blocker": <"none","partner_gated","paid_plan_required","admin_approval_required","app_review_required","no_public_api","private_beta_waitlist","enterprise_only","restricted_scope","unclear">,',
  '     "blocker_detail": "<one sentence or null>"',
  '  },',
  '  "confidence": <"high" (read it in official docs) | "medium" (inferred from official docs + secondary source) | "low" (no authoritative docs found; best guess)>,',
  '  "notes": "<anything surprising, contradictory, or that defeated you. null if nothing.>",',
  '  "sources": ["<every url you actually opened>", ...]',
  '}',
  '',
  'DEFINITIONS THAT MATTER - read carefully:',
  '- access.type is about whether a DEVELOPER can obtain WORKING API CREDENTIALS by themselves:',
  '    self_serve_free  = free tier / free developer account, no credit card, no sales call.',
  '    self_serve_trial = only a time-limited trial gives credentials.',
  '    paid_plan        = must be on a paid plan to get API access at all.',
  '    admin_approval   = credentials exist but a workspace/org admin must enable or approve.',
  '    partner_gated    = requires a partnership, application review, or contact-sales.',
  '  A free consumer account that does NOT grant API access is NOT self_serve_free.',
  '- verdict: buildable_today = self-serve creds + public API, ship a toolkit now.',
  '           buildable_with_friction = possible but needs payment, app review, or admin approval.',
  '           blocked = partnership required, no public API, or closed beta.',
  '- integration_shape: the correct integration PRIMITIVE, and it is not always an API toolkit.',
  '    hosted_api_toolkit = normal hosted SaaS API you wrap as a toolkit.',
  '    cli_or_oss_skill   = an open-source library or CLI with NO hosted API. The right primitive is a',
  '                         sandboxed command-execution skill, not an OAuth toolkit. (Think: a pip-installable',
  '                         OSINT tool, or an npm CLI that renders diagrams.)',
  '    mcp_server         = the vendor primary agent surface is an MCP server they ship.',
  '    no_surface         = no programmatic surface exists at all for this product.',
  '',
  'HONESTY AND ANTI-HALLUCINATION RULES - these are the point of the exercise:',
  '1. NEVER invent a URL. Only put a URL in sources[] or evidence_url if you ACTUALLY opened it with',
  '   WebFetch, or it appeared verbatim in a WebSearch result. A fabricated citation is the worst',
  '   possible failure here and it WILL be caught: every URL gets HTTP-checked afterwards.',
  '2. If you cannot find authoritative docs after ~2 searches, STOP. Set confidence to "low", set the',
  '   unknown fields to "unclear", and explain in notes what you could not find. Do NOT guess.',
  '   "We could not determine this" is a correct and expected answer for obscure apps.',
  '3. Some apps in this list are deliberately not hosted SaaS APIs. Do not force them into',
  '   hosted_api_toolkit. Look at what the thing actually is.',
  '4. Budget roughly 2-4 page fetches per app. Prefer the official auth page, the pricing/access page,',
  '   and the API reference index.',
  '',
  'Return your answer by WRITING THE FILE. Then reply with the summary object only.',
].join('\n')

function promptA(batch, n) {
  const list = batch.map(function (a) {
    return '- id ' + a.id + ' | ' + a.name + ' | category: ' + a.category + ' | start here: ' + a.hint_url
  }).join('\n')
  return [
    'You are a research agent for Composio, which turns apps into tools that AI agents can call.',
    'Before Composio builds a toolkit for an app, it researches: what auth it uses, whether a developer',
    'can self-serve credentials or it is partner-gated, how broad the API is, and whether an MCP server exists.',
    '',
    'METHODOLOGY FOR THIS PASS (Pass A, "docs-first"): For each app you are GIVEN a starting URL.',
    'Go there first (prepend https:// if needed). From the official site, navigate to the developer /',
    'API documentation. Read the authentication page, the pricing or API-access page, and the API',
    'reference index. Prefer primary sources (the vendor own docs) over blog posts.',
    '',
    'APPS IN THIS BATCH:',
    list,
    '',
    CONTRACT,
    '',
    'WRITE the JSON array (all ' + batch.length + ' apps) to exactly this path using the Write tool:',
    OUT + '/passA_batch_' + n + '.json',
    '',
    'Then return a summary object: batch_id=' + parseInt(n, 10) + ', pass="A", rows_written=<int>,',
    'uncertain_count=<how many rows you marked confidence low>, path=<the path you wrote>,',
    'notes=<one line on anything that defeated you, or "">.',
  ].join('\n')
}

function promptB(batch, n) {
  const list = batch.map(function (a) {
    return '- id ' + a.id + ' | ' + a.name + ' | category: ' + a.category
  }).join('\n')
  return [
    'You are a research agent for Composio, which turns apps into tools that AI agents can call.',
    'Before Composio builds a toolkit for an app, it researches: what auth it uses, whether a developer',
    'can self-serve credentials or it is partner-gated, how broad the API is, and whether an MCP server exists.',
    '',
    'METHODOLOGY FOR THIS PASS (Pass B, "search-first"): You are given ONLY the app name and category.',
    'You are deliberately NOT given a URL. Do not assume you know the docs URL. Start with WebSearch',
    '(e.g. "<app name> API documentation authentication", "<app name> API access pricing",',
    '"<app name> MCP server"). Find the official developer documentation yourself, then read the',
    'authentication page, the pricing or API-access page, and the API reference index.',
    '',
    'This pass exists to be an INDEPENDENT check on a different agent that started from a supplied URL.',
    'Do not try to guess what that other agent found. Report what the evidence actually shows.',
    'If an app name is ambiguous, disambiguate using the category.',
    '',
    'APPS IN THIS BATCH:',
    list,
    '',
    CONTRACT,
    '',
    'WRITE the JSON array (all ' + batch.length + ' apps) to exactly this path using the Write tool:',
    OUT + '/passB_batch_' + n + '.json',
    '',
    'Then return a summary object: batch_id=' + parseInt(n, 10) + ', pass="B", rows_written=<int>,',
    'uncertain_count=<how many rows you marked confidence low>, path=<the path you wrote>,',
    'notes=<one line on anything that defeated you, or "">.',
  ].join('\n')
}

const SUMMARY_SCHEMA = {
  type: 'object',
  required: ['batch_id', 'pass', 'rows_written', 'path'],
  properties: {
    batch_id: { type: 'integer' },
    pass: { type: 'string', enum: ['A', 'B'] },
    rows_written: { type: 'integer' },
    uncertain_count: { type: 'integer' },
    path: { type: 'string' },
    notes: { type: 'string' },
  },
}

log('Dispatching ' + (batches.length * 2) + ' research agents over ' + APPS.length + ' apps (concurrency cap ~6)')

const thunks = []
batches.forEach(function (b, i) {
  const n = String(i + 1).padStart(2, '0')
  thunks.push(function () {
    return agent(promptA(b, n), {
      label: 'A' + n + ' ids ' + b[0].id + '-' + b[b.length - 1].id,
      phase: 'Pass A - docs-first',
      schema: SUMMARY_SCHEMA,
      agentType: 'general-purpose',
      model: 'sonnet',
    })
  })
  thunks.push(function () {
    return agent(promptB(b, n), {
      label: 'B' + n + ' ids ' + b[0].id + '-' + b[b.length - 1].id,
      phase: 'Pass B - search-first',
      schema: SUMMARY_SCHEMA,
      agentType: 'general-purpose',
      model: 'sonnet',
    })
  })
})

const results = await parallel(thunks)
const ok = results.filter(Boolean)
const failed = results.length - ok.length

const passA = ok.filter(function (r) { return r.pass === 'A' })
const passB = ok.filter(function (r) { return r.pass === 'B' })
const rowsA = passA.reduce(function (s, r) { return s + (r.rows_written || 0) }, 0)
const rowsB = passB.reduce(function (s, r) { return s + (r.rows_written || 0) }, 0)

log('Pass A: ' + passA.length + '/' + batches.length + ' batches, ' + rowsA + ' rows')
log('Pass B: ' + passB.length + '/' + batches.length + ' batches, ' + rowsB + ' rows')
if (failed) log('WARNING: ' + failed + ' agents returned null (died or were skipped)')

return {
  batches: batches.length,
  agents_dispatched: results.length,
  agents_ok: ok.length,
  agents_failed: failed,
  passA_batches: passA.length,
  passB_batches: passB.length,
  rowsA: rowsA,
  rowsB: rowsB,
  uncertain_A: passA.reduce(function (s, r) { return s + (r.uncertain_count || 0) }, 0),
  uncertain_B: passB.reduce(function (s, r) { return s + (r.uncertain_count || 0) }, 0),
  notes: ok.filter(function (r) { return r.notes && r.notes.length > 2 })
           .map(function (r) { return r.pass + r.batch_id + ': ' + r.notes }),
}
