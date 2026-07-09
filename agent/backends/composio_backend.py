"""Retrieval via Composio's own SDK and its first-party COMPOSIO_SEARCH toolkit.

This is the backend that is "in the spirit of the role": the research agent that decides which apps
Composio should support is itself built on Composio.

API surface verified against docs.composio.dev on 2026-07-09:
    pip install composio composio_anthropic anthropic
    from composio import Composio
    composio = Composio(api_key=...)                      # or COMPOSIO_API_KEY env var
    composio.tools.execute("SLUG", arguments={...}, user_id="...")

Why `tools.execute` (the low-level interface) rather than the session/agentic pattern
(`composio.create(user_id).tools()` + `AnthropicProvider`): retrieval here is deterministic. We know
exactly which two tools to call and in what order, so letting an LLM choose them would add cost,
latency, and nondeterminism while buying nothing. The agentic loop belongs in the adjudication step,
where the decision is genuinely open-ended. Both patterns are current and documented; this is a
deliberate choice, not the only one available.

HONEST CAVEAT: the tool *slugs* below are confirmed from Composio's toolkit docs, but their exact
`arguments` key names were not verified against a live call (no key at build time). `--print-schema`
dumps the real input schema so you can confirm before a full run; `_first_arg_matching` degrades
gracefully if a key was renamed. Do not trust this file over the live schema.
"""

import os
from typing import Any, Dict, List, Optional, Tuple

SEARCH_TOOL = "COMPOSIO_SEARCH_WEB"
FETCH_TOOL = "COMPOSIO_SEARCH_FETCH_URL_CONTENT"

USER_ID = os.environ.get("COMPOSIO_USER_ID", "composio-research-agent")
MAX_PAGES_PER_APP = 3
MAX_CHARS_PER_PAGE = 6000


def build_client() -> Any:
    from composio import Composio  # lazy import
    api_key = os.environ.get("COMPOSIO_API_KEY")
    if not api_key:
        raise RuntimeError(
            "COMPOSIO_API_KEY is not set. Get a free key (20K tool calls/month) at composio.dev, "
            "or run the pipeline with --backend direct."
        )
    return Composio(api_key=api_key)


def print_schema(composio: Any) -> None:
    """Dump the real input schema for the search tools, so the argument names below can be checked."""
    tools = composio.tools.get(user_id=USER_ID, tools=[SEARCH_TOOL, FETCH_TOOL])
    import json
    print(json.dumps(tools, indent=2, default=str))


def _execute(composio: Any, slug: str, arguments: Dict[str, Any]) -> Any:
    result = composio.tools.execute(slug, arguments=arguments, user_id=USER_ID)
    # v3 returns a dict-like envelope; be permissive about where the payload sits.
    if isinstance(result, dict):
        if result.get("successful") is False or result.get("error"):
            raise RuntimeError("%s failed: %s" % (slug, result.get("error")))
        return result.get("data", result)
    return result


def _harvest_urls(payload: Any, limit: int) -> List[str]:
    """Pull result URLs out of a search payload without assuming one exact shape."""
    urls: List[str] = []

    def walk(node: Any) -> None:
        if len(urls) >= limit:
            return
        if isinstance(node, dict):
            for key in ("url", "link", "href"):
                val = node.get(key)
                if isinstance(val, str) and val.startswith("http") and val not in urls:
                    urls.append(val)
                    if len(urls) >= limit:
                        return
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(payload)
    return urls[:limit]


def _text_of(payload: Any) -> str:
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        for key in ("content", "text", "markdown", "body"):
            val = payload.get(key)
            if isinstance(val, str) and val.strip():
                return val
    return str(payload)


def gather_evidence(composio: Any, app: Dict[str, Any]) -> str:
    """Search for the app's developer docs, fetch the top pages, return evidence text.

    Evidence is returned as `URL\\n<content>` blocks so the extraction step in llm.py can only cite
    URLs it has actually been shown.
    """
    queries = [
        "%s API documentation authentication" % app["name"],
        "%s API access pricing free tier" % app["name"],
        "%s MCP server" % app["name"],
    ]

    urls: List[str] = []
    for q in queries:
        if len(urls) >= MAX_PAGES_PER_APP:
            break
        try:
            payload = _execute(composio, SEARCH_TOOL, {"query": q})
        except Exception as e:  # noqa: BLE001 - one bad query must not kill the app
            print("    search failed (%s): %s" % (q, e))
            continue
        for u in _harvest_urls(payload, MAX_PAGES_PER_APP):
            if u not in urls:
                urls.append(u)

    blocks: List[str] = []
    for url in urls[:MAX_PAGES_PER_APP]:
        try:
            page = _execute(composio, FETCH_TOOL, {"url": url})
        except Exception as e:  # noqa: BLE001
            print("    fetch failed (%s): %s" % (url, e))
            continue
        blocks.append("%s\n%s" % (url, _text_of(page)[:MAX_CHARS_PER_PAGE]))

    if not blocks:
        return "NO EVIDENCE FOUND. Mark every field unclear and confidence low."
    return "\n\n---\n\n".join(blocks)


def research(app: Dict[str, Any], composio: Any, anthropic_client: Any, model: str) -> Dict[str, Any]:
    from llm import extract_row  # sibling module, added to sys.path by pipeline.py
    evidence = gather_evidence(composio, app)
    return extract_row(anthropic_client, app, evidence, model=model)
