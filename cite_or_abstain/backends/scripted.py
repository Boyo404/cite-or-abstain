"""Fixed responses, for the tests and for the offline fixture. No model, no network.

    ScriptedBackend([respond(tool_use("search_law", {"query": "tasa"})), ...])
    ScriptedBackend(policy)   # policy(system, messages, tools) -> Response

A list is consumed in order, one response per call. Tool-use ids left as
None get "call_<n>", numbered per backend, so recordings are reproducible.

mechanical_policy() is the stand-in used to record the offline CI fixture.
It is not a model and never looks at the expected articles: it searches with
the question, reads the top hit and quotes the start of it. Its numbers only
exercise the loop, the verifier, the retry and the metrics. A hash of the
question picks two deterministic detours: a wrong first quote (to exercise
the retry) and an outright abstention.
"""

import hashlib
import json
import re

from .base import Response


def tool_use(name, payload, id_=None):
    return {"type": "tool_use", "id": id_, "name": name, "input": payload}


def respond(*blocks, stop_reason=None, usage=None, latency_ms=0.0):
    if stop_reason is None:
        stop_reason = "tool_use" if any(b["type"] == "tool_use" for b in blocks) else "end_turn"
    return Response(list(blocks), stop_reason, usage, latency_ms, model="scripted")


class ScriptExhausted(RuntimeError):
    pass


class ScriptedBackend:
    name = "scripted"

    def __init__(self, script, model="scripted"):
        self.model = model
        self._policy = script if callable(script) else None
        self._script = None if callable(script) else list(script)
        self._counter = 0
        self.requests = []

    def complete(self, system, messages, tools, key=None):
        self.requests.append({"system": system, "messages": list(messages), "tools": tools, "key": key})
        if self._policy is not None:
            response = self._policy(system, messages, tools)
        else:
            if not self._script:
                raise ScriptExhausted("the script has no response for call %d" % len(self.requests))
            response = self._script.pop(0)
        content = []
        for block in response.content:
            if block["type"] == "tool_use" and block.get("id") is None:
                self._counter += 1
                block = dict(block, id="call_%d" % self._counter)
            content.append(block)
        return Response(content, response.stop_reason, response.usage, response.latency_ms,
                        model=self.model, raw_content=response.raw_content)


# -- the offline fixture -----------------------------------------------------

_SIC = " (sic)"


def _quote_from(text, words=8):
    return " ".join(re.sub(r"\s+", " ", text).strip().split(" ")[:words])


def _outputs(content):
    """Parsed outputs of the tool_result blocks of one user message."""
    out = []
    if isinstance(content, list):
        for block in content:
            try:
                out.append(json.loads(block["content"]))
            except (TypeError, ValueError, KeyError):
                out.append({})
    return out


def _is_page(output):
    return "text" in output and "article_id" in output


def _answer_attempts(messages):
    return sum(
        1
        for m in messages
        if m["role"] == "assistant" and isinstance(m["content"], list)
        for b in m["content"]
        if isinstance(b, dict) and b.get("name") == "answer"
    )


def mechanical_policy(usage=None):
    def policy(system, messages, tools):
        first = messages[0]["content"]
        context = None
        question = first
        if "search_law" not in [t["name"] for t in tools]:
            open_tag, close_tag = "<retrieved_articles>", "</retrieved_articles>"
            context = json.loads(first[first.index(open_tag) + len(open_tag):first.index(close_tag)])
            question = first[len("Question: "):first.index("\n\n")]
        h = int(hashlib.sha256(question.encode("utf-8")).hexdigest()[:8], 16)
        if h % 5 == 4:
            return respond(tool_use("abstain", {"reason": "scripted abstention"}), usage=usage)
        wrong_first = h % 3 == 0 and _answer_attempts(messages) == 0

        def answer(art_id, text):
            quote = _quote_from(text) + (_SIC if wrong_first else "")
            return respond(tool_use("answer", {"answer": "Respuesta mecánica de prueba.",
                                               "citations": [{"article_id": art_id, "quote": quote}]}), usage=usage)

        def abstain(reason):
            return respond(tool_use("abstain", {"reason": reason}), usage=usage)

        if context is not None:
            return answer(context[0]["article_id"], context[0]["text"]) if context else abstain("nothing retrieved")
        if len(messages) == 1:
            return respond(tool_use("search_law", {"query": question}), usage=usage)
        last = _outputs(messages[-1]["content"])
        pages = [o for o in last if _is_page(o)]
        if pages:
            return answer(pages[-1]["article_id"], pages[-1]["text"])
        found = [o for o in last if "results" in o]
        if found:
            if not found[-1]["results"]:
                return abstain("no search results")
            return respond(tool_use("get_article", {"article_id": found[-1]["results"][0]["article_id"]}),
                           usage=usage)
        # The last answer was rejected: quote again from the last page read.
        for m in reversed(messages[:-1]):
            if m["role"] == "user":
                pages = [o for o in _outputs(m["content"]) if _is_page(o)]
                if pages:
                    return answer(pages[-1]["article_id"], pages[-1]["text"])
        return abstain("nothing to quote")

    return policy
