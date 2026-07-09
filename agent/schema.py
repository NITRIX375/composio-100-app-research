"""Controlled vocabularies and row validation.

Every field the research agents fill is a closed enum. That is deliberate: free text cannot be
clustered, and "find the patterns" is the actual deliverable. A row that uses an off-enum value is
a defect, and we count those rather than silently coercing them.

Python 3.9 compatible (no `match`, no `X | None` annotations). Standard library only.
"""

from typing import Any, Dict, List, Optional

AUTH_METHODS = frozenset([
    "oauth2", "api_key", "basic", "bearer_token", "pat", "jwt",
    "hmac_signature", "aws_sigv4", "none", "other", "unclear",
])

ACCESS_TYPES = frozenset([
    "self_serve_free", "self_serve_trial", "paid_plan",
    "admin_approval", "partner_gated", "unclear",
])

API_TYPES = frozenset([
    "rest", "graphql", "rest+graphql", "soap", "grpc",
    "sdk_only", "none_public", "unclear",
])

BREADTHS = frozenset(["narrow", "moderate", "broad", "unclear"])

MCP_STATES = frozenset(["official", "community", "none", "unclear"])

INTEGRATION_SHAPES = frozenset([
    "hosted_api_toolkit", "cli_or_oss_skill", "mcp_server", "no_surface",
])

VERDICTS = frozenset(["buildable_today", "buildable_with_friction", "blocked"])

BLOCKERS = frozenset([
    "none", "partner_gated", "paid_plan_required", "admin_approval_required",
    "app_review_required", "no_public_api", "private_beta_waitlist",
    "enterprise_only", "restricted_scope", "unclear",
])

CONFIDENCES = frozenset(["high", "medium", "low"])

# The fields we compare across passes and score against the human gold set.
# Dotted paths resolve through nested dicts.
COMPARED_FIELDS = [
    "auth_methods",
    "access.type",
    "api_surface.type",
    "api_surface.breadth",
    "api_surface.existing_mcp",
    "integration_shape",
    "buildability.verdict",
    "buildability.blocker",
]

# Fields where a wrong answer materially changes a build decision. Used to prioritise
# adjudication if we run short on time.
HIGH_VALUE_FIELDS = ["access.type", "buildability.verdict", "integration_shape"]


def get_path(row: Dict[str, Any], path: str) -> Any:
    """Resolve a dotted path like 'access.type' through nested dicts. Returns None if absent."""
    cur: Any = row
    for part in path.split("."):
        if not isinstance(cur, dict) or part not in cur:
            return None
        cur = cur[part]
    return cur


def set_path(row: Dict[str, Any], path: str, value: Any) -> None:
    """Set a dotted path, creating intermediate dicts as needed."""
    parts = path.split(".")
    cur = row
    for part in parts[:-1]:
        if part not in cur or not isinstance(cur[part], dict):
            cur[part] = {}
        cur = cur[part]
    cur[parts[-1]] = value


def normalise_value(path: str, value: Any) -> Any:
    """Canonical form for comparison. auth_methods is a set (order must not count as disagreement)."""
    if value is None:
        return None
    if path == "auth_methods":
        if isinstance(value, str):
            value = [value]
        return frozenset(str(v).strip().lower() for v in value)
    if isinstance(value, str):
        return value.strip().lower()
    return value


def _is_url(value: Any) -> bool:
    return isinstance(value, str) and value.startswith(("http://", "https://"))


def validate_row(row: Dict[str, Any]) -> List[str]:
    """Return a list of human-readable defects. Empty list means the row is clean."""
    errs: List[str] = []

    def req(cond: bool, msg: str) -> None:
        if not cond:
            errs.append(msg)

    req(isinstance(row.get("id"), int) and 1 <= row["id"] <= 100, "id must be int 1..100")
    req(bool(row.get("name")), "name missing")
    req(bool(row.get("category")), "category missing")
    req(bool(row.get("one_liner")), "one_liner missing")

    auth = row.get("auth_methods")
    if not isinstance(auth, list) or not auth:
        errs.append("auth_methods must be a non-empty list")
    else:
        for a in auth:
            if a not in AUTH_METHODS:
                errs.append("auth_methods has off-enum value: %r" % (a,))

    access = row.get("access")
    if not isinstance(access, dict):
        errs.append("access missing")
    else:
        if access.get("type") not in ACCESS_TYPES:
            errs.append("access.type off-enum: %r" % (access.get("type"),))
        if not _is_url(access.get("evidence_url")):
            errs.append("access.evidence_url is not a URL: %r" % (access.get("evidence_url"),))

    api = row.get("api_surface")
    if not isinstance(api, dict):
        errs.append("api_surface missing")
    else:
        if api.get("type") not in API_TYPES:
            errs.append("api_surface.type off-enum: %r" % (api.get("type"),))
        if api.get("breadth") not in BREADTHS:
            errs.append("api_surface.breadth off-enum: %r" % (api.get("breadth"),))
        if api.get("existing_mcp") not in MCP_STATES:
            errs.append("api_surface.existing_mcp off-enum: %r" % (api.get("existing_mcp"),))
        if not _is_url(api.get("evidence_url")):
            errs.append("api_surface.evidence_url is not a URL: %r" % (api.get("evidence_url"),))

    if row.get("integration_shape") not in INTEGRATION_SHAPES:
        errs.append("integration_shape off-enum: %r" % (row.get("integration_shape"),))

    build = row.get("buildability")
    if not isinstance(build, dict):
        errs.append("buildability missing")
    else:
        if build.get("verdict") not in VERDICTS:
            errs.append("buildability.verdict off-enum: %r" % (build.get("verdict"),))
        if build.get("blocker") not in BLOCKERS:
            errs.append("buildability.blocker off-enum: %r" % (build.get("blocker"),))

    if row.get("confidence") not in CONFIDENCES:
        errs.append("confidence off-enum: %r" % (row.get("confidence"),))

    sources = row.get("sources")
    if not isinstance(sources, list) or not sources:
        errs.append("sources must be a non-empty list (no URL, no claim)")
    else:
        for s in sources:
            if not _is_url(s):
                errs.append("sources contains a non-URL: %r" % (s,))

    return errs


def coherence_warnings(row: Dict[str, Any]) -> List[str]:
    """Internal-consistency checks. These catch a row that validates but contradicts itself.

    They are warnings, not errors: a human (or the adjudicator) decides. They exist because an LLM
    will happily write `access: self_serve_free` next to `blocker: paid_plan_required`.
    """
    warns: List[str] = []
    access = get_path(row, "access.type")
    verdict = get_path(row, "buildability.verdict")
    blocker = get_path(row, "buildability.blocker")
    api_type = get_path(row, "api_surface.type")
    shape = row.get("integration_shape")

    if verdict == "buildable_today" and blocker not in (None, "none"):
        warns.append("verdict=buildable_today but blocker=%s" % blocker)
    if verdict != "buildable_today" and blocker == "none":
        warns.append("verdict=%s but blocker=none" % verdict)
    if access == "self_serve_free" and blocker in ("paid_plan_required", "partner_gated"):
        warns.append("access=self_serve_free but blocker=%s" % blocker)
    if access == "partner_gated" and verdict == "buildable_today":
        warns.append("access=partner_gated but verdict=buildable_today")
    if shape == "cli_or_oss_skill" and api_type not in ("none_public", "sdk_only", "unclear"):
        warns.append("integration_shape=cli_or_oss_skill but api_surface.type=%s" % api_type)

    # An open-source CLI legitimately has no public API and no blocker: you pip-install it and wrap it
    # in a sandboxed command-execution skill today. Flagging that as a contradiction would push the
    # adjudicator to "fix" a row that is already right. The no-public-API checks below therefore only
    # apply to things that are supposed to be hosted APIs.
    if shape != "cli_or_oss_skill":
        if api_type == "none_public" and verdict == "buildable_today":
            warns.append("api_surface=none_public but verdict=buildable_today")
        if api_type == "none_public" and blocker == "none":
            warns.append("api_surface=none_public but blocker=none")

    return warns
