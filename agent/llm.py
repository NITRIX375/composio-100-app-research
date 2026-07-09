"""Shared extraction layer: turn gathered evidence into one validated row.

Both backends gather evidence differently (Composio's COMPOSIO_SEARCH toolkit vs Anthropic's
server-side web tools) but extract identically, through this module. That is the whole point of the
two-backend design: swap retrieval, keep the contract.

Structured output (`output_config.format`) is used rather than "please reply with JSON", so the model
physically cannot emit an off-enum value. Schema violations become impossible instead of unlikely —
which is the same argument as the controlled vocabularies in schema.py, enforced one layer earlier.

API details verified against Anthropic docs on 2026-07-09:
  - `output_config={"format": {"type": "json_schema", "schema": ...}}` (NOT the deprecated `output_format`)
  - `temperature` / `top_p` / `top_k` are rejected (400) on claude-opus-4-8 and claude-sonnet-5
  - adaptive thinking: `thinking={"type": "adaptive"}`
"""

import json
import os
from typing import Any, Dict, List, Optional

DEFAULT_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-opus-4-8")

# The row contract, as a JSON Schema the model is *constrained* to satisfy.
# Deliberately a trimmed version of data/schema.json: the mechanical fields
# (composio, link_check, provenance) are filled in by code, never by the model.
ROW_JSON_SCHEMA: Dict[str, Any] = {
    "type": "object",
    "additionalProperties": False,
    "required": ["one_liner", "auth_methods", "access", "api_surface",
                 "integration_shape", "buildability", "confidence", "sources"],
    "properties": {
        "one_liner": {"type": "string"},
        "auth_methods": {
            "type": "array",
            "minItems": 1,
            "items": {"enum": ["oauth2", "api_key", "basic", "bearer_token", "pat", "jwt",
                               "hmac_signature", "aws_sigv4", "none", "other", "unclear"]},
        },
        "access": {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "gate_reason", "evidence_url"],
            "properties": {
                "type": {"enum": ["self_serve_free", "self_serve_trial", "paid_plan",
                                  "admin_approval", "partner_gated", "unclear"]},
                "gate_reason": {"type": ["string", "null"]},
                "evidence_url": {"type": "string"},
            },
        },
        "api_surface": {
            "type": "object",
            "additionalProperties": False,
            "required": ["type", "breadth", "existing_mcp", "mcp_url", "evidence_url"],
            "properties": {
                "type": {"enum": ["rest", "graphql", "rest+graphql", "soap", "grpc",
                                  "sdk_only", "none_public", "unclear"]},
                "breadth": {"enum": ["narrow", "moderate", "broad", "unclear"]},
                "existing_mcp": {"enum": ["official", "community", "none", "unclear"]},
                "mcp_url": {"type": ["string", "null"]},
                "evidence_url": {"type": "string"},
            },
        },
        "integration_shape": {
            "enum": ["hosted_api_toolkit", "cli_or_oss_skill", "mcp_server", "no_surface"]
        },
        "buildability": {
            "type": "object",
            "additionalProperties": False,
            "required": ["verdict", "blocker", "blocker_detail"],
            "properties": {
                "verdict": {"enum": ["buildable_today", "buildable_with_friction", "blocked"]},
                "blocker": {"enum": ["none", "partner_gated", "paid_plan_required",
                                     "admin_approval_required", "app_review_required",
                                     "no_public_api", "private_beta_waitlist",
                                     "enterprise_only", "restricted_scope", "unclear"]},
                "blocker_detail": {"type": ["string", "null"]},
            },
        },
        "confidence": {"enum": ["high", "medium", "low"]},
        "notes": {"type": ["string", "null"]},
        "sources": {"type": "array", "minItems": 1, "items": {"type": "string"}},
    },
}

SYSTEM = """You research apps for Composio, which turns apps into tools that AI agents can call.

For each app you determine: what auth it uses, whether a developer can self-serve API credentials or
it is partner-gated, how broad the public API is, whether an MCP server already exists, and what the
correct integration primitive is.

Rules that matter more than coverage:

1. NEVER invent a URL. Every URL you emit must appear in the evidence you were given. Fabricated
   citations are checked afterwards with real HTTP requests and will be caught.
2. If the evidence does not settle a field, mark it "unclear" and set confidence "low". Say what you
   could not determine in `notes`. "We could not determine this" is a correct answer.
3. access.type is about whether a DEVELOPER can obtain WORKING API CREDENTIALS unaided. A free
   consumer account that does not grant API access is NOT self_serve_free.
4. Not every app is a hosted SaaS API. An open-source CLI has no OAuth to wrap — the right primitive
   is a sandboxed command-execution skill (`cli_or_oss_skill`), not a toolkit.
5. breadth: narrow = under 10 endpoints, moderate = 10-50, broad = over 50."""


def build_client():
    """Anthropic client. Reads ANTHROPIC_API_KEY (or an `ant auth login` profile) from the env."""
    import anthropic  # imported lazily so `--help` works without the dep installed
    return anthropic.Anthropic()


def extract_row(client: Any, app: Dict[str, Any], evidence: str,
                model: str = DEFAULT_MODEL) -> Dict[str, Any]:
    """Constrain the model to ROW_JSON_SCHEMA and return the parsed row for one app."""
    prompt = (
        "App: %s\nCategory: %s\n\n"
        "Evidence gathered from the web (URL followed by page content):\n\n%s\n\n"
        "Fill in the schema for this app. Cite only URLs that appear above."
        % (app["name"], app["category"], evidence)
    )

    response = client.messages.create(
        model=model,
        max_tokens=4096,
        system=SYSTEM,
        thinking={"type": "adaptive"},
        output_config={"format": {"type": "json_schema", "schema": ROW_JSON_SCHEMA}},
        messages=[{"role": "user", "content": prompt}],
    )

    if response.stop_reason == "refusal":
        raise RuntimeError("model refused: %s" % (response.stop_details,))

    text = next(b.text for b in response.content if b.type == "text")
    row = json.loads(text)
    row["id"] = app["id"]
    row["name"] = app["name"]
    row["category"] = app["category"]
    return row
