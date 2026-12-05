"""Live backend: the official Anthropic Python SDK (package `anthropic`).

The SDK is imported when the backend is created, never when this module is
imported, so the tests and the replay run without it. The key is read only
from the ANTHROPIC_API_KEY environment variable and passed explicitly, so no
other credential source (auth token, CLI profile) is used. The key is not
stored on the backend, printed or recorded.

Interface used, as documented in Anthropic's claude-api skill (checked
2026-12-05, not against an installed SDK; pin the version in F4 [confirmar]):
  anthropic.Anthropic(api_key=...).messages.create(model, max_tokens, system,
  tools, messages[, output_config={"effort": ...}]); tools as dicts with name,
  description and input_schema; response.content blocks with .type (text,
  tool_use with .id .name .input, thinking); response.stop_reason;
  response.usage.input_tokens, output_tokens, cache_read_input_tokens,
  cache_creation_input_tokens.

Not sent on purpose: tool_choice (forced choice is rejected by some current
models) and temperature (non-default sampling values are rejected by Haiku
5.5). Thinking is left at the model default; its tokens are billed as output.
"""

import os
import time

from .base import USAGE_FIELDS, Response, block_dict

DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_MAX_TOKENS = 8000


class MissingApiKey(RuntimeError):
    pass


class AnthropicBackend:
    name = "anthropic"

    def __init__(self, model=DEFAULT_MODEL, max_tokens=DEFAULT_MAX_TOKENS, effort=None):
        key = os.environ.get("ANTHROPIC_API_KEY")
        if not key:
            raise MissingApiKey("ANTHROPIC_API_KEY is not set; the live backend reads the key only from it")
        import anthropic  # lazy: only the live backend needs the SDK

        self._client = anthropic.Anthropic(api_key=key)
        self.model = model
        self.max_tokens = max_tokens
        self.effort = effort

    def __repr__(self):
        return "AnthropicBackend(model=%r, max_tokens=%r, effort=%r)" % (self.model, self.max_tokens, self.effort)

    def complete(self, system, messages, tools, key=None):
        kwargs = {"model": self.model, "max_tokens": self.max_tokens, "system": system, "tools": tools,
                  "messages": messages}
        if self.effort:
            kwargs["output_config"] = {"effort": self.effort}
        start = time.perf_counter()
        reply = self._client.messages.create(**kwargs)
        latency_ms = (time.perf_counter() - start) * 1000
        content = []
        for block in reply.content:
            try:
                d = block_dict(block)
            except ValueError:
                d = None  # block types this loop does not use
            if d is not None:
                if d["type"] == "tool_use":
                    d["input"] = dict(d["input"] or {})
                content.append(d)
        usage = {f: getattr(reply.usage, f, 0) or 0 for f in USAGE_FIELDS}
        return Response(content, reply.stop_reason, usage, latency_ms,
                        model=getattr(reply, "model", None) or self.model, raw_content=list(reply.content))
