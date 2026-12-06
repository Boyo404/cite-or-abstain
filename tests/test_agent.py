import json
import unittest

from cite_or_abstain import agent, bm25, corpus
from cite_or_abstain.backends import scripted
from cite_or_abstain.backends.scripted import respond, tool_use

ARTICLES = corpus.load_articles()
BY_ID = {a["id"]: a for a in ARTICLES}
INDEX = bm25.BM25Index(ARTICLES)
Q = "¿Cuál es la tasa general del IVA?"
GOOD = {"answer": "La tasa es del 16%.",
        "citations": [{"article_id": "1o.", "quote": "aplicando a los valores que señala esta Ley, la tasa del 16%"}]}
BAD = {"answer": "La tasa es del 15%.",
       "citations": [{"article_id": "1", "quote": "aplicando a los valores que señala esta Ley, la tasa del 15%"}]}


def search(query="tasa del impuesto", id_=None):
    return tool_use("search_law", {"query": query}, id_)


def get(art_id="1", id_=None):
    return tool_use("get_article", {"article_id": art_id}, id_)


def run(script, variant="agentic", question=Q, **kw):
    backend = scripted.ScriptedBackend(script)
    a = agent.Agent(backend, BY_ID, INDEX, variant=variant, **kw)
    return a.run(question, key="test"), backend


def last_results(backend, call_index):
    """tool_result blocks the agent sent in request number call_index."""
    messages = backend.requests[call_index]["messages"]
    return messages[-1]["content"]


class AgentTest(unittest.TestCase):
    def test_happy_path(self):
        result, backend = run([respond(search()), respond(get("1")), respond(tool_use("answer", GOOD))])
        self.assertEqual(result["outcome"], "answer")
        self.assertFalse(result["forced"])
        self.assertIsNone(result["cause"])
        self.assertEqual(result["turns"], 3)
        self.assertEqual([a["ok"] for a in result["attempts"]], [True])
        self.assertEqual(result["citations"][0]["article_id"], "1")
        self.assertIn("1", result["retrieved"])
        self.assertEqual(len(backend.requests), 3)
        self.assertEqual([t["name"] for t in backend.requests[0]["tools"]],
                         ["search_law", "get_article", "answer", "abstain"])

    def test_retry_then_pass(self):
        result, backend = run([respond(get("1")), respond(tool_use("answer", BAD)), respond(tool_use("answer", GOOD))])
        self.assertEqual(result["outcome"], "answer")
        self.assertEqual([a["ok"] for a in result["attempts"]], [False, True])
        self.assertEqual(result["attempts"][0]["problems"][0]["problem"], "quote_not_found")
        rejected = last_results(backend, 2)
        self.assertTrue(rejected[0]["is_error"])
        self.assertIn("quote_not_found", rejected[0]["content"])

    def test_second_failure_forces_abstention(self):
        result, _ = run([respond(get("1")), respond(tool_use("answer", BAD)), respond(tool_use("answer", BAD))])
        self.assertEqual(result["outcome"], "abstain")
        self.assertTrue(result["forced"])
        self.assertEqual(result["cause"], "verification")
        self.assertEqual([a["ok"] for a in result["attempts"]], [False, False])
        self.assertIsNone(result["answer"])

    def test_quote_from_a_part_the_model_never_received(self):
        # Only the first page of article 5 was read; the quote is from its fraction VI, further on.
        later = {"answer": "x", "citations": [{"article_id": "5", "quote": "VI. Tratándose de gastos e inversiones en periodos preoperativos"}]}
        result, _ = run([respond(get("5")), respond(tool_use("answer", later)), respond(tool_use("answer", later))])
        self.assertEqual(result["cause"], "verification")
        self.assertEqual(result["attempts"][0]["problems"][0]["problem"], "quote_not_in_seen_text")

    def test_citation_of_an_article_the_tools_never_showed(self):
        result, _ = run([respond(tool_use("answer", GOOD)), respond(tool_use("answer", GOOD))])
        self.assertEqual(result["cause"], "verification")
        self.assertEqual(result["attempts"][0]["problems"][0]["problem"], "not_retrieved")

    def test_voluntary_abstention(self):
        result, _ = run([respond(search()), respond(tool_use("abstain", {"reason": "no está en la ley"}))])
        self.assertEqual(result["outcome"], "abstain")
        self.assertFalse(result["forced"])
        self.assertEqual(result["abstain_reason"], "no está en la ley")

    def test_turn_limit_counts_every_model_call(self):
        result, backend = run([respond(search("q%d" % i)) for i in range(10)], max_turns=6)
        self.assertEqual(result["cause"], "turn_limit")
        self.assertTrue(result["forced"])
        self.assertEqual(result["turns"], 6)
        self.assertEqual(len(backend.requests), 6)

    def test_retry_counts_inside_the_turn_limit(self):
        script = [respond(get("1"))] * 4 + [respond(tool_use("answer", BAD)), respond(tool_use("answer", GOOD))]
        result, _ = run(script, max_turns=5)
        self.assertEqual(result["cause"], "turn_limit")
        self.assertEqual([a["ok"] for a in result["attempts"]], [False])

    def test_closing_without_a_decision(self):
        cases = [("end_turn", "no_decision"), ("max_tokens", "max_tokens"), ("refusal", "refusal")]
        for stop, cause in cases:
            with self.subTest(stop=stop):
                result, _ = run([respond({"type": "text", "text": "La tasa es 16%."}, stop_reason=stop)])
                self.assertEqual((result["outcome"], result["forced"], result["cause"]), ("abstain", True, cause))

    def test_refusal_wins_over_tool_calls(self):
        result, _ = run([respond(tool_use("answer", GOOD), stop_reason="refusal")])
        self.assertEqual(result["cause"], "refusal")

    def test_tools_run_only_on_a_tool_use_stop(self):
        # A call cut by max_tokens can carry a truncated tool call: never run it.
        cut = {"answer": "La tasa", "citations": [{"article_id": "1", "quote": "la ta"}]}
        result, _ = run([respond(get("1")), respond(tool_use("answer", cut), stop_reason="max_tokens")])
        self.assertEqual((result["outcome"], result["forced"], result["cause"]), ("abstain", True, "max_tokens"))
        self.assertEqual(result["attempts"], [])
        self.assertEqual(result["tool_calls"], [{"name": "get_article", "input": {"article_id": "1"}}])

    def test_every_tool_use_gets_a_result(self):
        script = [
            respond(search(id_="a"), tool_use("answer", BAD, "b"), get("1", "c")),
            respond(tool_use("answer", GOOD)),
        ]
        result, backend = run(script)
        self.assertEqual(result["outcome"], "answer")
        results = last_results(backend, 1)
        self.assertEqual([r["tool_use_id"] for r in results], ["a", "b", "c"])
        self.assertEqual([r["is_error"] for r in results], [False, True, False])

    def test_tools_of_the_same_turn_do_not_count_as_received(self):
        # The model asks for the article and answers in the same turn: it had not read it yet.
        result, _ = run([respond(get("1"), tool_use("answer", GOOD)), respond(tool_use("answer", GOOD))])
        self.assertEqual(result["attempts"][0]["problems"][0]["problem"], "not_retrieved")
        self.assertEqual(result["outcome"], "answer")  # the retry, a turn later, has the page
        # An article seen only as a snippet: a page read in the same turn does not count yet.
        later = {"answer": "x", "citations": [{"article_id": "5",
                                                "quote": "VI. Tratándose de gastos e inversiones en periodos preoperativos"}]}
        result, _ = run([respond(tool_use("search_law", {"query": "artículo 5o."})),
                         respond(tool_use("get_article", {"article_id": "5", "offset": 6000}), tool_use("answer", later)),
                         respond(tool_use("abstain", {"reason": "x"}))])
        self.assertEqual(result["attempts"][0]["problems"][0]["problem"], "quote_not_in_seen_text")

    def test_only_the_first_decision_counts(self):
        script = [respond(get("1")), respond(tool_use("answer", GOOD), tool_use("abstain", {"reason": "x"}))]
        result, _ = run(script)
        self.assertEqual(result["outcome"], "answer")

    def test_too_short_quote_is_a_failed_attempt_with_a_retry(self):
        short = {"answer": "16%.", "citations": [{"article_id": "1", "quote": "la tasa del 16%"}]}
        result, backend = run([respond(get("1")), respond(tool_use("answer", short)), respond(tool_use("answer", GOOD))])
        self.assertEqual(result["attempts"][0]["problems"][0]["problem"], "quote_too_short")
        self.assertIn("quote_too_short", last_results(backend, 2)[0]["content"])
        self.assertEqual(result["outcome"], "answer")

    def test_malformed_answer_is_a_failed_attempt(self):
        result, _ = run([respond(get("1")), respond(tool_use("answer", {"answer": "16%"})),
                         respond(tool_use("answer", GOOD))])
        self.assertEqual(result["attempts"][0]["problems"][0]["problem"], "no_citations")
        self.assertEqual(result["outcome"], "answer")

    def test_unknown_tool_is_an_error_result(self):
        result, backend = run([respond(tool_use("run_shell", {"cmd": "x"}, "z")), respond(get("1")),
                               respond(tool_use("answer", GOOD))])
        self.assertEqual(result["outcome"], "answer")
        self.assertTrue(last_results(backend, 1)[0]["is_error"])

    def test_assistant_content_goes_back_unchanged(self):
        raw = object()
        first = respond(get("1"))
        first.raw_content = raw
        _, backend = run([first, respond(tool_use("answer", GOOD))])
        self.assertIs(backend.requests[1]["messages"][1]["content"], raw)

    def test_usage_and_latency_add_up(self):
        usage = {"input_tokens": 100, "output_tokens": 10}
        script = [respond(get("1"), usage=usage, latency_ms=200.0),
                  respond(tool_use("answer", GOOD), usage=usage, latency_ms=300.0)]
        result, _ = run(script)
        self.assertEqual(result["usage"]["input_tokens"], 200)
        self.assertEqual(result["usage"]["output_tokens"], 20)
        self.assertEqual(result["usage"]["cache_read_input_tokens"], 0)
        self.assertEqual(result["latency_ms"], [200.0, 300.0])
        json.dumps(result, allow_nan=False)


class PromptTest(unittest.TestCase):
    def test_both_variants_frame_absence_as_a_limit_of_the_text(self):
        for name, system in (("agentic", agent.SYSTEM_AGENTIC), ("baseline", agent.SYSTEM_BASELINE)):
            with self.subTest(name):
                for needle in ("limit of the text you consulted", "decree", "regulation", "resolution",
                               "reason of abstain"):
                    self.assertIn(needle, system)

    def test_the_rule_is_generic(self):
        # The rule was written after seeing the dev results; it must not name a question or its topic.
        text = (agent.SYSTEM_AGENTIC + agent.SYSTEM_BASELINE).lower()
        for word in ("frontera", "fronteriz", "border", "s01", "8%", "18-m", "regional"):
            self.assertNotIn(word, text)


class BaselineTest(unittest.TestCase):
    QUESTION = "tasa del 0% a medicinas de patente y alimentos"

    def test_one_search_and_answer_tools_only(self):
        quote = {"answer": "Tasa 0%.", "citations": [{"article_id": "2-A",
                                                  "quote": "Medicinas de patente y productos destinados a la alimentación"}]}
        result, backend = run([respond(tool_use("answer", quote))], variant="baseline",
                              question=self.QUESTION, k=5)
        self.assertEqual(result["outcome"], "answer")
        self.assertEqual([t["name"] for t in backend.requests[0]["tools"]], ["answer", "abstain"])
        first_message = backend.requests[0]["messages"][0]["content"]
        self.assertIn(self.QUESTION, first_message)
        self.assertEqual(len(result["retrieved"]), 5)
        self.assertEqual(result["retrieved"], [h.article_id for h in INDEX.search(self.QUESTION, k=5)])

    def test_baseline_cannot_search(self):
        result, backend = run([respond(search()), respond(tool_use("abstain", {"reason": "x"}))],
                              variant="baseline", question=self.QUESTION)
        self.assertTrue(last_results(backend, 1)[0]["is_error"])
        self.assertEqual(result["outcome"], "abstain")

    def test_baseline_has_the_same_verifier_and_retry(self):
        bad = {"answer": "x", "citations": [{"article_id": "2-A", "quote": "texto inventado por el modelo"}]}
        result, _ = run([respond(tool_use("answer", bad)), respond(tool_use("answer", bad))],
                        variant="baseline", question=self.QUESTION)
        self.assertEqual(result["cause"], "verification")

    def test_unknown_variant(self):
        with self.assertRaises(ValueError):
            agent.Agent(scripted.ScriptedBackend([]), BY_ID, INDEX, variant="other")


if __name__ == "__main__":
    unittest.main()
