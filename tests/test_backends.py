import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

from cite_or_abstain import agent, bm25, corpus, pricing
from cite_or_abstain.backends import anthropic_api, replay, scripted
from cite_or_abstain.backends.base import Response, request_fingerprint
from cite_or_abstain.backends.scripted import respond, tool_use

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ARTICLES = corpus.load_articles()
BY_ID = {a["id"]: a for a in ARTICLES}
INDEX = bm25.BM25Index(ARTICLES)
GOOD = {"answer": "16%.", "citations": [{"article_id": "1", "quote": "aplicando a los valores que señala esta Ley"}]}
HEADER = {"model": "scripted", "partition": "desarrollo", "k": 5, "max_turns": 6, "max_chars": 6000}
FAKE_KEY = "fake-key-for-tests"


def script():
    return [
        respond(tool_use("search_law", {"query": "artículo 1"}), usage={"input_tokens": 50, "output_tokens": 5},
                latency_ms=120.0),
        respond(tool_use("get_article", {"article_id": "1"})),
        respond(tool_use("answer", GOOD)),
    ]


def run_agent(backend, key="scripted|agentic|X01|1"):
    return agent.Agent(backend, BY_ID, INDEX).run("¿Cuál es la tasa?", key=key)


class CassetteTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "c.jsonl")

    def tearDown(self):
        self.tmp.cleanup()

    KEY = "scripted|agentic|X01|1"

    def record(self, finish=True, cache=None, live=None):
        writer = replay.CassetteWriter(self.path, HEADER)
        live = live or scripted.ScriptedBackend(script())
        backend = replay.RecordingBackend(live, writer, cache=cache)
        result = run_agent(backend)
        if finish:
            backend.finish_run(self.KEY)
        writer.close()
        return result

    def test_incomplete_run_is_not_replayed(self):
        self.record(finish=False)
        with self.assertRaises(replay.CassetteMiss):
            run_agent(replay.ReplayBackend(self.path))

    def test_live_cache_reruns_an_incomplete_run_from_scratch(self):
        self.record(finish=False)
        live = scripted.ScriptedBackend(script())
        self.record(cache=replay.load_cassette(self.path)[1], live=live)
        self.assertEqual(len(live.requests), 3)
        self.assertEqual(run_agent(replay.ReplayBackend(self.path))["outcome"], "answer")

    def test_divergence_restarts_the_run_live(self):
        self.record()
        cache = replay.load_cassette(self.path)[1]
        cache[(self.KEY, 1)] = ("0" * 64, cache[(self.KEY, 1)][1])  # as if the tool output had changed
        writer = replay.CassetteWriter(self.path, HEADER)
        live = scripted.ScriptedBackend(script())
        backend = replay.RecordingBackend(live, writer, cache=cache)
        with self.assertRaises(replay.CacheDiverged):
            run_agent(backend)
        self.assertEqual(live.requests, [])  # nothing live was mixed into a cached history
        backend.restart(self.KEY)
        result = run_agent(backend)
        backend.finish_run(self.KEY)
        writer.close()
        self.assertEqual(len(live.requests), 3)
        self.assertEqual(run_agent(replay.ReplayBackend(self.path)), result)
        with open(self.path, encoding="utf-8") as fh:
            takes = {json.loads(l).get("take") for l in fh} - {None}
        self.assertEqual(takes, {1, 2})

    def test_replay_reproduces_the_run(self):
        recorded = self.record()
        replayed = run_agent(replay.ReplayBackend(self.path))
        self.assertEqual(replayed, recorded)
        self.assertEqual(replayed["latency_ms"][0], 120.0)

    def test_cassette_is_strict_json_without_paths_or_thinking(self):
        self.record()
        with open(self.path, encoding="utf-8") as fh:
            lines = fh.read().splitlines()
        def no_constants(name):
            raise ValueError(name)
        rows = [json.loads(l, parse_constant=no_constants) for l in lines]
        self.assertEqual(rows[0]["type"], "header")
        self.assertEqual(rows[0]["model"], "scripted")
        self.assertEqual([r["type"] for r in rows], ["header", "call", "call", "call", "run"])
        self.assertNotIn(self.tmp.name, "\n".join(lines))

    def test_writer_refuses_infinity(self):
        writer = replay.CassetteWriter(self.path, HEADER)
        bad = Response([{"type": "text", "text": "x"}], "end_turn")
        bad.latency_ms = float("inf")
        with self.assertRaises(ValueError):
            writer.write_call("k", 1, 0, "0" * 64, bad)
        writer.close()

    def test_changed_request_is_an_error_not_a_network_call(self):
        self.record()
        backend = replay.ReplayBackend(self.path)
        with self.assertRaises(replay.CassetteMismatch):
            agent.Agent(backend, BY_ID, INDEX).run("otra pregunta", key="scripted|agentic|X01|1")

    def test_missing_entry(self):
        self.record()
        with self.assertRaises(replay.CassetteMiss):
            run_agent(replay.ReplayBackend(self.path), key="scripted|agentic|X02|1")

    def test_missing_file(self):
        with self.assertRaises(FileNotFoundError):
            replay.ReplayBackend(os.path.join(self.tmp.name, "none.jsonl"))

    def test_header_must_match_when_appending(self):
        replay.CassetteWriter(self.path, HEADER).close()
        with self.assertRaises(replay.CassetteMismatch):
            replay.CassetteWriter(self.path, dict(HEADER, k=10))

    def test_effort_and_max_tokens_must_match_when_appending(self):
        recorded = dict(HEADER, effort="medium", max_tokens=8000)
        replay.CassetteWriter(self.path, recorded).close()
        for change in ({"effort": "high"}, {"effort": None}, {"max_tokens": 4000}):
            with self.subTest(change=change):
                with self.assertRaises(replay.CassetteMismatch):
                    replay.CassetteWriter(self.path, dict(recorded, **change))

    def test_recording_serves_cached_calls(self):
        self.record()
        writer = replay.CassetteWriter(self.path, HEADER)
        live = scripted.ScriptedBackend([])  # would raise if called
        cache = replay.load_cassette(self.path)[1]
        result = run_agent(replay.RecordingBackend(live, writer, cache=cache))
        writer.close()
        self.assertEqual(result["outcome"], "answer")
        self.assertEqual(live.requests, [])


class FakeBlock:
    def __init__(self, **kw):
        self.__dict__.update(kw)


class FakeMessages:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        return self.reply


def fake_sdk(reply):
    module = types.ModuleType("anthropic")
    holder = {}

    class Anthropic:
        def __init__(self, **kwargs):
            holder["kwargs"] = kwargs
            self.messages = FakeMessages(reply)
            holder["client"] = self

    module.Anthropic = Anthropic
    return module, holder


REPLY = FakeBlock(
    content=[
        FakeBlock(type="thinking", thinking="", signature="sig"),
        FakeBlock(type="text", text="Busco."),
        FakeBlock(type="tool_use", id="toolu_1", name="search_law", input={"query": "tasa"}),
    ],
    stop_reason="tool_use",
    model="claude-haiku-5-5",
    usage=FakeBlock(input_tokens=1000, output_tokens=200, cache_read_input_tokens=None,
                    cache_creation_input_tokens=0),
)


class AnthropicBackendTest(unittest.TestCase):
    def test_importing_the_backends_does_not_import_the_sdk(self):
        code = ("import sys; sys.path.insert(0, %r); "
                "import cite_or_abstain.backends.anthropic_api, cite_or_abstain.backends.replay, "
                "cite_or_abstain.agent; print('anthropic' in sys.modules)" % ROOT)
        out = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.strip(), "False")

    def test_key_only_from_the_environment_variable(self):
        module, _ = fake_sdk(REPLY)
        env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
        env["ANTHROPIC_AUTH_TOKEN"] = "other-credential"
        with mock.patch.dict(os.environ, env, clear=True), mock.patch.dict(sys.modules, {"anthropic": module}):
            with self.assertRaises(anthropic_api.MissingApiKey) as ctx:
                anthropic_api.AnthropicBackend()
        self.assertIn("ANTHROPIC_API_KEY", str(ctx.exception))

    def test_request_shape_and_normalized_response(self):
        module, holder = fake_sdk(REPLY)
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}), \
                mock.patch.dict(sys.modules, {"anthropic": module}):
            backend = anthropic_api.AnthropicBackend()
            response = backend.complete("sys", [{"role": "user", "content": "q"}], [{"name": "t"}], key="k")
        self.assertEqual(holder["kwargs"], {"api_key": FAKE_KEY})
        sent = holder["client"].messages.calls[0]
        self.assertEqual(set(sent), {"model", "max_tokens", "system", "tools", "messages"})
        self.assertEqual(sent["model"], "claude-haiku-5-5")
        self.assertEqual(response.content, [
            {"type": "text", "text": "Busco."},
            {"type": "tool_use", "id": "toolu_1", "name": "search_law", "input": {"query": "tasa"}},
        ])
        self.assertIs(response.raw_content[0], REPLY.content[0])  # thinking goes back unchanged
        self.assertEqual(response.usage["input_tokens"], 1000)
        self.assertEqual(response.usage["cache_read_input_tokens"], 0)
        self.assertNotIn(FAKE_KEY, repr(backend))
        self.assertNotIn(FAKE_KEY, json.dumps(response.to_record()))

    def test_model_and_effort_can_be_changed(self):
        module, holder = fake_sdk(REPLY)
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": FAKE_KEY}), \
                mock.patch.dict(sys.modules, {"anthropic": module}):
            anthropic_api.AnthropicBackend(model="claude-sonnet-5-5", effort="low").complete("s", [], [])
        sent = holder["client"].messages.calls[0]
        self.assertEqual(sent["model"], "claude-sonnet-5-5")
        self.assertEqual(sent["output_config"], {"effort": "low"})


class PricingTest(unittest.TestCase):
    PRICES = {"m": {"input": 1.0, "output": 10.0, "cache_read": None, "cache_write": None,
                    "max_prompt_tokens": 1000}}

    def usage(self, **kw):
        base = {"input_tokens": 0, "output_tokens": 0, "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}
        base.update(kw)
        return base

    def test_cost(self):
        self.assertAlmostEqual(pricing.call_cost("m", self.usage(input_tokens=500, output_tokens=100), self.PRICES),
                               0.0005 + 0.001)

    def test_unknown_price_is_none(self):
        self.assertIsNone(pricing.call_cost("other", self.usage(input_tokens=1), self.PRICES))
        self.assertIsNone(pricing.call_cost("m", self.usage(cache_read_input_tokens=5), self.PRICES))
        self.assertIsNone(pricing.call_cost("m", self.usage(input_tokens=1001), self.PRICES))

    def test_table_has_a_date_and_the_plan_prices(self):
        self.assertRegex(pricing.PRICES_AS_OF, r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual(pricing.PRICES["claude-haiku-5-5"]["input"], 0.10)
        self.assertIsNone(pricing.PRICES["claude-haiku-5-5"]["cache_read"])
        self.assertEqual(pricing.PRICES["claude-sonnet-5-5"]["cache_read"], 0.10)

    def test_budget_stops_before_the_next_call(self):
        inner = scripted.ScriptedBackend([respond(tool_use("search_law", {"query": "x"}),
                                                  usage={"input_tokens": 600, "output_tokens": 0})] * 3)
        guard = pricing.BudgetBackend(inner, model="m", max_usd=0.001, prices=self.PRICES)
        guard.complete("s", [], [])
        guard.complete("s", [], [])
        with self.assertRaises(pricing.BudgetExceeded):
            guard.complete("s", [], [])
        self.assertEqual(len(inner.requests), 2)
        self.assertAlmostEqual(guard.spent, 0.0012)

    def test_unpriced_call_is_kept_and_the_next_one_stops(self):
        inner = scripted.ScriptedBackend([respond(tool_use("search_law", {"query": "x"}),
                                                  usage={"cache_read_input_tokens": 10})] * 2)
        guard = pricing.BudgetBackend(inner, model="m", max_usd=1, prices=self.PRICES)
        self.assertEqual(guard.complete("s", [], []).usage["cache_read_input_tokens"], 10)
        with self.assertRaises(pricing.PriceUnknown):
            guard.complete("s", [], [])
        self.assertEqual(len(inner.requests), 1)

    def test_budget_cap_must_be_finite_and_positive(self):
        for cap in (float("nan"), float("inf"), 0, -1):
            with self.subTest(cap=cap):
                with self.assertRaises(ValueError):
                    pricing.BudgetBackend(scripted.ScriptedBackend([]), model="m", max_usd=cap, prices=self.PRICES)

    def test_budget_needs_a_price(self):
        with self.assertRaises(pricing.PriceUnknown):
            pricing.BudgetBackend(scripted.ScriptedBackend([]), model="other", max_usd=1, prices=self.PRICES)


if __name__ == "__main__":
    unittest.main()
