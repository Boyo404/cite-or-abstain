"""What every backend returns, and the helpers the cassettes rely on.

A backend has a `name`, a `model` and one method:

    complete(system, messages, tools, key) -> Response

`key` names the run ("model|variant|question|repeat"); only the replay and
recording backends use it. A Response carries the content blocks normalized
to plain dicts (text and tool_use only; thinking blocks are left out), the
stop reason, the token usage and the latency of the call. `raw_content` is
what goes back into `messages` as the assistant turn: the live backend puts
the SDK blocks there unchanged, thinking included, as the API asks.
"""

import hashlib
import json

USAGE_FIELDS = (
    "input_tokens",
    "output_tokens",
    "cache_read_input_tokens",
    "cache_creation_input_tokens",
)


class Response:
    def __init__(self, content, stop_reason, usage=None, latency_ms=0.0, model=None, raw_content=None):
        self.content = content
        self.stop_reason = stop_reason
        self.usage = {f: int((usage or {}).get(f) or 0) for f in USAGE_FIELDS}
        self.latency_ms = float(latency_ms)
        self.model = model
        self.raw_content = raw_content

    def assistant_content(self):
        return self.content if self.raw_content is None else self.raw_content

    def to_record(self):
        return {
            "content": self.content,
            "stop_reason": self.stop_reason,
            "usage": self.usage,
            "latency_ms": round(self.latency_ms, 1),
            "model": self.model,
        }

    @classmethod
    def from_record(cls, record):
        return cls(record["content"], record["stop_reason"], record.get("usage"),
                   record.get("latency_ms", 0.0), record.get("model"))


def _get(block, name, default=None):
    if isinstance(block, dict):
        return block.get(name, default)
    return getattr(block, name, default)


def block_dict(block):
    """Plain dict for a text, tool_use or tool_result block; None for thinking."""
    kind = _get(block, "type")
    if kind == "text":
        return {"type": "text", "text": _get(block, "text")}
    if kind == "tool_use":
        return {"type": "tool_use", "id": _get(block, "id"), "name": _get(block, "name"),
                "input": _get(block, "input")}
    if kind == "tool_result":
        out = {"type": "tool_result", "tool_use_id": _get(block, "tool_use_id"), "content": _get(block, "content")}
        if _get(block, "is_error"):
            out["is_error"] = True
        return out
    if kind in ("thinking", "redacted_thinking"):
        return None
    raise ValueError("unexpected content block type %r" % (kind,))


def normalize_messages(messages):
    out = []
    for m in messages:
        content = m["content"]
        if not isinstance(content, str):
            content = [d for d in (block_dict(b) for b in content) if d is not None]
        out.append({"role": m["role"], "content": content})
    return out


def request_fingerprint(system, tools, messages):
    """SHA-256 of the request as the model sees it, thinking blocks aside."""
    payload = {"system": system, "tools": tools, "messages": normalize_messages(messages)}
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, allow_nan=False, separators=(",", ":"))
    return hashlib.sha256(text.encode("utf-8")).hexdigest()
