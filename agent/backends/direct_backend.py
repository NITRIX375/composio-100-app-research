"""Retrieval via Anthropic's server-side web_search / web_fetch tools.

The fallback backend: needs only ANTHROPIC_API_KEY, no Composio account. It exists so a reviewer can
reproduce the dataset with one key, and so the pipeline still runs if Composio is unreachable.

Same two-phase shape as composio_backend — gather evidence, then extract against the schema — so the
only thing that differs between backends is *how the bytes were fetched*.

`web_search_20260209` / `web_fetch_20260209` are server-side: they execute on Anthropic's
infrastructure and return results as content blocks. `pause_turn` means the server-side loop hit its
iteration cap; re-send the assistant turn to resume (it is not an error).
"""

import os
from typing import Any, Dict, List

MAX_SEARCHES = 4
MAX_FETCHES = 4
MAX_RESUMES = 3

GATHER_MODEL = os.environ.get("ANTHROPIC_GATHER_MODEL", "claude-sonnet-5")

GATHER_PROMPT = """Find the official developer documentation for this app and gather evidence.

App: {name}
Category: {category}

Search for its API docs, then fetch the authentication page, the pricing / API-access page, and the
API reference index. Also check whether an MCP server exists for it.

Then output your raw findings as plain text. For every claim, put the URL on its own line followed by
the relevant excerpt. Do not analyse or conclude — just lay out what the pages actually say, with
their URLs. If you cannot find official documentation, say so explicitly and stop."""


def build_client() -> Any:
    from llm import build_client as _bc
    return _bc()


def gather_evidence(client: Any, app: Dict[str, Any]) -> str:
    tools = [
        {"type": "web_search_20260209", "name": "web_search", "max_uses": MAX_SEARCHES},
        {"type": "web_fetch_20260209", "name": "web_fetch", "max_uses": MAX_FETCHES},
    ]
    messages: List[Dict[str, Any]] = [{
        "role": "user",
        "content": GATHER_PROMPT.format(name=app["name"], category=app["category"]),
    }]

    for _ in range(MAX_RESUMES + 1):
        response = client.messages.create(
            model=GATHER_MODEL,
            max_tokens=8000,
            tools=tools,
            messages=messages,
        )
        if response.stop_reason == "refusal":
            return "MODEL REFUSED. Mark every field unclear and confidence low."
        if response.stop_reason != "pause_turn":
            break
        # Server-side tool loop hit its cap — append the assistant turn and resume.
        messages.append({"role": "assistant", "content": response.content})
    else:
        return "EVIDENCE GATHERING DID NOT CONVERGE. Mark every field unclear and confidence low."

    text = "\n".join(b.text for b in response.content if b.type == "text")
    return text.strip() or "NO EVIDENCE FOUND. Mark every field unclear and confidence low."


def research(app: Dict[str, Any], client: Any, anthropic_client: Any, model: str) -> Dict[str, Any]:
    from llm import extract_row
    evidence = gather_evidence(anthropic_client, app)
    return extract_row(anthropic_client, app, evidence, model=model)
