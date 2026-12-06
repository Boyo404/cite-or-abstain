"""The answer loop: a manual tool-use loop over the Messages API.

Two variants share the loop, the model, k and the verifier:

  agentic   tools search_law, get_article, answer, abstain. The model decides
            when to search, what to read and when to stop.
  baseline  one BM25 search on the question, done before the first call; the
            top k articles go in the first message and the tools are only
            answer and abstain.

Rules of the loop:
  - max_turns caps the model calls of a run, the retry included.
  - Every tool_use of a turn gets its tool_result in the next message.
  - The first answer or abstain of a turn decides; later ones get an error.
  - An answer goes through verify.verify_citations. If it fails, the model
    gets the list of problems and one more attempt. If that fails too, the
    run ends as a forced abstention with cause "verification".
  - Other forced abstentions, each with its own cause: "turn_limit",
    "no_decision" (the model stopped without answer or abstain),
    "max_tokens" (cut off without a decision) and "refusal".
  - No tool_choice and no sampling parameters are sent: forced tool choice
    is rejected by some current models, so the prompt asks for the decision.
"""

import json

from . import tools as tools_mod
from . import verify
from .corpus import normalize_id
from .backends.base import USAGE_FIELDS

DEFAULT_MAX_TURNS = 6
VARIANTS = ("agentic", "baseline")

_RULES = """Rules:
- Answer only from the text of the law returned in this conversation, never from memory.
- When the law answers the question, call answer with a short answer in Spanish and at least one citation: the article id and a quote copied word for word from the text of that article you received in this conversation (a search snippet, a page you read or the retrieved articles).
- Each quote has at least 5 words or 25 characters.
- If the article that answers is derogated ("(Se deroga)"), say so and cite it, quoting its whole text (for example "Artículo 13.- (Se deroga).").
- When the law does not answer the question, or the text you have does not support an answer, call abstain with the reason.
- When you say that the law does not contain something (a rate, a rule, an exception), say it as a limit of the text you consulted, not as a fact about all Mexican law, and warn that it could be in another rule this system does not review: a decree, a regulation, a resolution or another law. This applies to the text of answer and to the reason of abstain.
- End with exactly one call to answer or abstain. Citations are checked; a failed check gives you one more attempt."""

SYSTEM_AGENTIC = (
    "You answer questions about the Mexican VAT law (Ley del Impuesto al Valor Agregado, LIVA). "
    "Use search_law to find candidate articles and get_article to read them; rephrase and search "
    "again if the results do not fit.\n\n" + _RULES
)

SYSTEM_BASELINE = (
    "You answer questions about the Mexican VAT law (Ley del Impuesto al Valor Agregado, LIVA). "
    "The first message has the question and the articles that one keyword search returned; "
    "there is no other search.\n\n" + _RULES
)

BASELINE_OPEN = "<retrieved_articles>"
BASELINE_CLOSE = "</retrieved_articles>"


def baseline_message(question, context):
    return "Question: %s\n\n%s\n%s\n%s" % (
        question, BASELINE_OPEN, json.dumps(context, ensure_ascii=False, indent=1, allow_nan=False), BASELINE_CLOSE)


class Agent:
    def __init__(self, backend, articles_by_id, index, variant="agentic", k=tools_mod.DEFAULT_K,
                 max_turns=DEFAULT_MAX_TURNS, max_chars=tools_mod.DEFAULT_MAX_CHARS):
        if variant not in VARIANTS:
            raise ValueError("unknown variant %r" % (variant,))
        self.backend = backend
        self.articles = articles_by_id
        self.index = index
        self.variant = variant
        self.k = k
        self.max_turns = max_turns
        self.max_chars = max_chars

    def run(self, question, key=None):
        box = tools_mod.ToolBox(self.articles, self.index, k=self.k, max_chars=self.max_chars)
        if self.variant == "agentic":
            system, tool_specs = SYSTEM_AGENTIC, tools_mod.AGENT_TOOLS
            messages = [{"role": "user", "content": question}]
        else:
            system, tool_specs = SYSTEM_BASELINE, tools_mod.BASELINE_TOOLS
            messages = [{"role": "user", "content": baseline_message(question, box.baseline_context(question))}]
        allowed = {t["name"] for t in tool_specs}

        state = {
            "variant": self.variant,
            "outcome": None,
            "forced": False,
            "cause": None,
            "answer": None,
            "citations": [],
            "abstain_reason": None,
            "attempts": [],
            "turns": 0,
            "usage": {f: 0 for f in USAGE_FIELDS},
            "call_usage": [],
            "latency_ms": [],
            "tool_calls": [],
        }

        def finish(outcome, forced=False, cause=None):
            state["outcome"], state["forced"], state["cause"] = outcome, forced, cause
            state["retrieved"] = list(box.retrieved)
            return state

        while True:
            if state["turns"] >= self.max_turns:
                return finish("abstain", True, "turn_limit")
            response = self.backend.complete(system, messages, tool_specs, key)
            state["turns"] += 1
            for f in USAGE_FIELDS:
                state["usage"][f] += response.usage[f]
            state["call_usage"].append(dict(response.usage))
            state["latency_ms"].append(response.latency_ms)
            if response.stop_reason == "refusal":
                return finish("abstain", True, "refusal")
            uses = [b for b in response.content if b["type"] == "tool_use"]
            if response.stop_reason != "tool_use" or not uses:
                # Tools run only on a tool_use stop: any other stop can cut a call off.
                return finish("abstain", True, "max_tokens" if response.stop_reason == "max_tokens" else "no_decision")
            messages.append({"role": "assistant", "content": response.assistant_content()})

            results = []
            decided = None
            # What the model had received when it wrote this turn: tools called in
            # the same turn run after it wrote, so their output does not count.
            received = box.seen_text()
            for use in uses:
                name, payload = use["name"], use["input"]
                state["tool_calls"].append({"name": name, "input": payload})
                if name not in allowed:
                    text, is_error = "Error: tool %r is not available here." % name, True
                elif decided is not None and name in tools_mod.DECISIONS:
                    text, is_error = "Error: a decision was already made in this turn; ignored.", True
                elif name == "abstain":
                    reason = payload.get("reason") if isinstance(payload, dict) else None
                    state["abstain_reason"] = reason if isinstance(reason, str) else ""
                    decided = ("abstain", False, None)
                    text, is_error = "Abstention recorded.", False
                elif name == "answer":
                    payload = payload if isinstance(payload, dict) else {}
                    verdict = verify.verify_citations(payload.get("citations"), self.articles, received)
                    state["attempts"].append({"ok": verdict.ok, "problems": verdict.problems})
                    if verdict.ok:
                        state["answer"] = payload.get("answer") if isinstance(payload.get("answer"), str) else ""
                        state["citations"] = [
                            {"article_id": normalize_id(c["article_id"]), "quote": c["quote"]}
                            for c in payload["citations"]
                        ]
                        decided = ("answer", False, None)
                        text, is_error = "Answer accepted.", False
                    else:
                        text, is_error = verify.feedback(verdict), True
                        if len(state["attempts"]) >= 2:
                            decided = ("abstain", True, "verification")
                        else:
                            text += "\nYou have one more attempt: fix the citations, or abstain."
                else:
                    text, is_error = box.call(name, payload)
                results.append({"type": "tool_result", "tool_use_id": use["id"], "content": text,
                                "is_error": is_error})
            if decided is not None:
                return finish(*decided)
            messages.append({"role": "user", "content": results})
