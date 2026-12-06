import contextlib
import importlib.util
import io
import json
import os
import tempfile
import unittest
from unittest import mock

from cite_or_abstain import pricing

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("run_eval", os.path.join(ROOT, "evals", "run_eval.py"))
run_eval = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(run_eval)

# A toy dataset written to a temporary file. It is not evals/preguntas.jsonl,
# and its one "reserva" row is never run: it only proves the filter.
TOY = [
    {"id": "T01", "pregunta": "¿Cuál es la tasa del impuesto al valor agregado?", "tipo": "juridica",
     "articulos_esperados": ["1"], "cita_soporte": "la tasa del 16%", "particion": "desarrollo", "rubrica": ""},
    {"id": "T02", "pregunta": "¿Cuánto cuesta un boleto de avión?", "tipo": "sin_respuesta",
     "articulos_esperados": [], "cita_soporte": "", "particion": "desarrollo", "rubrica": "Abstenerse."},
    {"id": "T03", "pregunta": "¿Qué dice el artículo 13?", "tipo": "derogado", "articulos_esperados": ["13"],
     "cita_soporte": "(Se deroga)", "particion": "reserva", "rubrica": ""},
]


def run(variant, qid, tipo, outcome="answer", cited=("1",), forced=False, cause=None, attempts=(True,),
        usage=None, latency=(100.0,), retrieved=("1",), answer="x", repeat=1):
    call_usage = usage or [{"input_tokens": 1000, "output_tokens": 100, "cache_read_input_tokens": 0,
                            "cache_creation_input_tokens": 0}]
    totals = {f: sum(u[f] for u in call_usage) for f in call_usage[0]}
    return {
        "variant": variant, "question_id": qid, "tipo": tipo, "repeat": repeat, "outcome": outcome,
        "forced": forced, "cause": cause, "answer": answer if outcome == "answer" else None,
        "citations": [{"article_id": a, "quote": "q"} for a in cited] if outcome == "answer" else [],
        "attempts": [{"ok": ok, "problems": []} for ok in attempts], "turns": len(latency),
        "usage": totals, "call_usage": call_usage, "latency_ms": list(latency), "retrieved": list(retrieved),
    }


QUESTIONS = {
    "A1": {"id": "A1", "tipo": "juridica", "articulos_esperados": ["1"], "rubrica": ""},
    "A2": {"id": "A2", "tipo": "coloquial", "articulos_esperados": ["15", "20"], "rubrica": "Prosa."},
    "U1": {"id": "U1", "tipo": "sin_respuesta", "articulos_esperados": [], "rubrica": "Abstenerse."},
    "U2": {"id": "U2", "tipo": "sin_respuesta", "articulos_esperados": [], "rubrica": ""},
}
PRICES = {"m": {"input": 1.0, "output": 10.0, "cache_read": None, "cache_write": None, "max_prompt_tokens": None}}


def verdict(r, value, model="m", questions=QUESTIONS):
    """A review entry for run r, keyed the way load_reviews keys it."""
    entry = {"model": model, "question_id": r["question_id"], "variant": r["variant"], "repeat": r["repeat"],
             "answer_sha256": run_eval.answer_sha256(r),
             "rubric_sha256": run_eval.rubric_sha256(questions[r["question_id"]]["rubrica"]), "verdict": value}
    return (model, r["question_id"], r["variant"], r["repeat"]), [entry]


class MetricsTest(unittest.TestCase):
    def setUp(self):
        self.runs = [
            run("agentic", "A1", "juridica", cited=("1", "2-A"), attempts=(False, True), latency=(100.0, 300.0)),
            run("agentic", "A2", "coloquial", cited=("20",), retrieved=("1", "20")),
            run("agentic", "U1", "sin_respuesta", cited=("16",)),
            run("agentic", "U2", "sin_respuesta", outcome="abstain", forced=True, cause="verification",
                attempts=(False, False), retrieved=()),
            run("baseline", "A1", "juridica", outcome="abstain", attempts=(), retrieved=()),
            run("baseline", "A2", "coloquial", cited=("5",), retrieved=("5",)),
            run("baseline", "U1", "sin_respuesta", outcome="abstain", attempts=()),
            run("baseline", "U2", "sin_respuesta", outcome="abstain", forced=True, cause="turn_limit", attempts=()),
        ]
        # The rubric answers get a verdict so these tests keep measuring articles and abstentions.
        self.reviews = dict([verdict(self.runs[1], "pass"), verdict(self.runs[2], "fail"),
                             verdict(self.runs[5], "pass")])
        self.m = run_eval.compute_metrics(self.runs, QUESTIONS, "m", PRICES, self.reviews)

    def test_answer_and_citation_metrics(self):
        a, b = self.m["agentic"], self.m["baseline"]
        self.assertEqual(a["correct"], (2, 2))
        self.assertEqual(a["citation_precision"], (2, 3))
        self.assertEqual(b["correct"], (0, 2))
        self.assertEqual(b["citation_precision"], (0, 1))

    def test_abstention_metrics(self):
        a, b = self.m["agentic"], self.m["baseline"]
        self.assertEqual(a["correct_abstention"], (1, 2))
        self.assertEqual(a["answered_unanswerable"], (1, 2))
        self.assertEqual(a["wrongful_abstention"], (0, 2))
        self.assertEqual(b["correct_abstention"], (1, 2))  # U2 ran out of turns: a failure, not a correct abstention
        self.assertEqual(b["failed_unanswerable"], (1, 2))
        self.assertEqual(b["wrongful_abstention"], (1, 2))
        self.assertEqual(b["forced"], {"turn_limit": 1})
        self.assertEqual(a["forced"], {"verification": 1})

    def test_hallucination_before_and_after_retry(self):
        a = self.m["agentic"]
        self.assertEqual(a["hallucination_first"], (2, 4))
        self.assertEqual(a["hallucination_last"], (1, 4))
        self.assertEqual(self.m["baseline"]["hallucination_first"], (0, 1))

    def test_only_deliberate_abstentions_score_as_correct(self):
        runs = [run("agentic", "U2", "sin_respuesta", outcome="abstain", attempts=(), repeat=1)]
        runs.append(run("agentic", "U2", "sin_respuesta", outcome="abstain", forced=True, cause="verification",
                        attempts=(False, False), repeat=2))
        for n, cause in enumerate(("refusal", "max_tokens", "turn_limit", "no_decision"), 3):
            runs.append(run("agentic", "U2", "sin_respuesta", outcome="abstain", forced=True, cause=cause,
                            attempts=(), repeat=n))
        a = run_eval.compute_metrics(runs, QUESTIONS, "m", PRICES)["agentic"]
        self.assertEqual(a["correct_abstention"], (2, 6))
        self.assertEqual(a["failed_unanswerable"], (4, 6))
        md = run_eval.render_markdown(dict(MarkdownTest.META), None,
                                      run_eval.compute_metrics(runs, QUESTIONS, "m", PRICES), [])
        self.assertIn("Ended by a failure, no answer in the law", md)

    def test_after_the_retry_counts_only_runs_that_retried(self):
        runs = [
            run("agentic", "A1", "juridica", outcome="abstain", attempts=(False,), repeat=1),
            run("agentic", "A1", "juridica", outcome="abstain", forced=True, cause="turn_limit", attempts=(False,),
                repeat=2),
            run("agentic", "A1", "juridica", outcome="abstain", forced=True, cause="verification",
                attempts=(False, False), repeat=3),
            run("agentic", "A1", "juridica", attempts=(False, True), repeat=4),
        ]
        a = run_eval.compute_metrics(runs, QUESTIONS, "m", PRICES)["agentic"]
        self.assertEqual(a["hallucination_first"], (4, 4))
        self.assertEqual(a["hallucination_last"], (1, 4))
        self.assertEqual(a["gave_up_after_failure"], (2, 4))
        md = run_eval.render_markdown(dict(MarkdownTest.META), None, run_eval.compute_metrics(runs, QUESTIONS, "m",
                                                                                               PRICES), [])
        self.assertIn("No retry after a failed citation", md)

    def test_retrieval_cost_latency(self):
        a = self.m["agentic"]
        self.assertEqual(a["retrieved_expected"], (2, 2))
        self.assertEqual(self.m["baseline"]["retrieved_expected"], (0, 2))
        self.assertAlmostEqual(a["cost_usd"], 4 * (0.001 + 0.001))
        self.assertEqual(a["tokens"]["input_tokens"], 4000)
        self.assertEqual(a["latency_ms"]["p50"], 100.0)
        self.assertEqual(a["latency_ms"]["p95"], 400.0)

    def test_unknown_price_gives_none(self):
        m = run_eval.compute_metrics(self.runs, QUESTIONS, "unpriced", PRICES)
        self.assertIsNone(m["agentic"]["cost_usd"])

    def test_rubric_answers_go_to_manual_review(self):
        review = run_eval.rubric_review(self.runs, QUESTIONS, "m", self.reviews)
        self.assertEqual([(r["question_id"], r["variant"], r["verdict"]) for r in review],
                         [("A2", "agentic", "pass"), ("A2", "baseline", "pass"), ("U1", "agentic", "fail")])
        self.assertEqual(review[0]["rubrica"], "Prosa.")
        self.assertEqual(review[0]["answer_sha256"], run_eval.answer_sha256(self.runs[1]))

    def test_percentile_nearest_rank(self):
        self.assertEqual(run_eval.percentile([5.0], 95), 5.0)
        self.assertEqual(run_eval.percentile([1.0, 2.0, 3.0, 4.0], 50), 2.0)
        self.assertIsNone(run_eval.percentile([], 50))


class MarkdownTest(unittest.TestCase):
    META = {"backend": "replay", "model": "scripted", "date": "2026-12-05", "partition": "desarrollo",
            "questions": 1, "repeats": 1, "k": 5, "max_turns": 6, "cassette": "evals/cassettes/x.jsonl",
            "complete": True, "stop": None, "prices_as_of": "2026-11-03"}

    def test_table_states_backend_model_date_partition(self):
        m = run_eval.compute_metrics([run("agentic", "A1", "juridica"), run("baseline", "A1", "juridica")],
                                     QUESTIONS, "unpriced", PRICES)
        meta = dict(self.META)
        md = run_eval.render_markdown(meta, {"n": 1, "recall@1": (1, 1), "recall@5": (1, 1), "recall@10": (1, 1)},
                                      m, [])
        for needle in ("replay", "scripted", "2026-12-05", "desarrollo", "| Metric | Agentic | Baseline |", "n/d",
                       "not a model"):
            self.assertIn(needle, md)
        meta.update(complete=False, stop="budget: spent USD 2.0 of 2.00")
        self.assertIn("PARTIAL", run_eval.render_markdown(meta, None, m, []))


class ManualReviewTest(unittest.TestCase):
    def test_pending_answers_count_neither_as_success_nor_failure(self):
        runs = [run("agentic", "A2", "coloquial", cited=("20",)),
                run("agentic", "U1", "sin_respuesta", cited=("1",)),
                run("agentic", "U2", "sin_respuesta", outcome="abstain", attempts=())]
        a = run_eval.compute_metrics(runs, QUESTIONS, "m", PRICES)["agentic"]
        self.assertEqual(a["correct"], (0, 0))
        self.assertEqual(a["wrongful_abstention"], (0, 0))
        self.assertEqual(a["correct_abstention"], (1, 1))
        self.assertEqual(a["answered_unanswerable"], (0, 1))
        self.assertEqual(a["answered_within_rubric"], (0, 1))
        self.assertEqual(a["review"], {"needed": 2, "passed": 0, "failed": 0, "pending": 2, "stale": 0})
        # Rows about citations and retrieval still see the pending answer.
        self.assertEqual(a["citation_precision"], (1, 1))
        self.assertEqual(a["retrieved_expected"], (0, 1))
        md = run_eval.render_markdown(dict(MarkdownTest.META), None, run_eval.compute_metrics(
            runs, QUESTIONS, "m", PRICES), run_eval.rubric_review(runs, QUESTIONS, "m"))
        self.assertIn("| Pending manual review (left out of the rows on answers and abstentions) | 2 of 2 |", md)
        self.assertIn("0 passed, 0 failed, 2 pending", md)
        self.assertIn("U1, agentic, repeat 1, PENDING", md)

    def test_unanswerable_rows_split_the_runs_by_verdict(self):
        runs = [run("agentic", "U1", "sin_respuesta", cited=("1",), answer="a%d" % n, repeat=n) for n in (1, 2, 3)]
        runs += [run("agentic", "U1", "sin_respuesta", outcome="abstain", attempts=(), repeat=4),
                 run("agentic", "U1", "sin_respuesta", outcome="abstain", forced=True, cause="turn_limit",
                     attempts=(), repeat=5)]
        reviews = dict([verdict(runs[0], "pass"), verdict(runs[1], "fail")])  # repeat 3 stays pending
        a = run_eval.compute_metrics(runs, QUESTIONS, "m", PRICES, reviews)["agentic"]
        rows = ("correct_abstention", "failed_unanswerable", "answered_within_rubric", "answered_unanswerable")
        self.assertEqual([a[k][0] for k in rows], [1, 1, 1, 1])
        self.assertTrue(all(a[k][1] == 4 for k in rows))
        self.assertEqual(sum(a[k][0] for k in rows) + a["review"]["pending"], len(runs))

    def test_failed_review_cancels_a_correct_article(self):
        runs = [run("agentic", "A2", "coloquial", cited=("20",), repeat=1),
                run("agentic", "A2", "coloquial", cited=("20",), answer="y", repeat=2)]
        reviews = dict([verdict(runs[0], "fail"), verdict(runs[1], "pass")])
        a = run_eval.compute_metrics(runs, QUESTIONS, "m", PRICES, reviews)["agentic"]
        self.assertEqual(a["correct"], (1, 2))

    def test_a_verdict_applies_only_to_its_own_answer(self):
        r1 = run("agentic", "U1", "sin_respuesta", cited=("1",), answer="La ley no lo prevé.")
        _, [entry] = verdict(r1, "pass")
        cases = {
            "other text": (run("agentic", "U1", "sin_respuesta", cited=("1",), answer="Otra respuesta."), "stale"),
            "other citation": (run("agentic", "U1", "sin_respuesta", cited=("2",), answer="La ley no lo prevé."),
                               "stale"),
            "other repeat": (run("agentic", "U1", "sin_respuesta", cited=("1",), answer="La ley no lo prevé.",
                                 repeat=2), "pending"),
            "other variant": (run("baseline", "U1", "sin_respuesta", cited=("1",), answer="La ley no lo prevé."),
                              "pending"),
        }
        reviews = {("m", "U1", "agentic", 1): [entry]}
        for name, (other, expected) in cases.items():
            with self.subTest(name):
                self.assertEqual(run_eval.review_status(other, QUESTIONS["U1"], "m", reviews), expected)
        self.assertEqual(run_eval.review_status(r1, QUESTIONS["U1"], "m", reviews), "pass")
        self.assertEqual(run_eval.review_status(r1, QUESTIONS["U1"], "other-model", reviews), "pending")
        edited = dict(QUESTIONS["U1"], rubrica="Abstenerse siempre.")
        self.assertEqual(run_eval.review_status(r1, edited, "m", reviews), "stale")
        self.assertIsNone(run_eval.review_status(r1, QUESTIONS["U2"], "m", reviews))  # no rubric

    def test_a_slot_keeps_one_verdict_per_answer(self):
        old = run("agentic", "U1", "sin_respuesta", cited=("1",), answer="respuesta de la corrida anterior")
        new = run("agentic", "U1", "sin_respuesta", cited=("1",), answer="respuesta de la corrida nueva")
        key, [a] = verdict(old, "fail")
        _, [b] = verdict(new, "pass")
        reviews = {key: [a, b]}
        self.assertEqual(run_eval.review_status(old, QUESTIONS["U1"], "m", reviews), "fail")
        self.assertEqual(run_eval.review_status(new, QUESTIONS["U1"], "m", reviews), "pass")

    def test_stale_verdict_is_reported(self):
        r = run("agentic", "U1", "sin_respuesta", cited=("1",), answer="nueva")
        _, entries = verdict(run("agentic", "U1", "sin_respuesta", cited=("1",), answer="vieja"), "pass")
        reviews = {("m", "U1", "agentic", 1): entries}
        m = run_eval.compute_metrics([r], QUESTIONS, "m", PRICES, reviews)
        self.assertEqual(m["agentic"]["review"]["stale"], 1)
        self.assertEqual(m["agentic"]["answered_within_rubric"], (0, 0))
        md = run_eval.render_markdown(dict(MarkdownTest.META), None, m,
                                      run_eval.rubric_review([r], QUESTIONS, "m", reviews))
        self.assertIn("1 pending, 1 of them with a stale verdict", md)
        self.assertIn("STALE", md)

    def test_answer_hash_is_stable_and_covers_accents(self):
        r = run("agentic", "U1", "sin_respuesta", cited=("2",), answer="Según el artículo 2o., está derogado.")
        self.assertEqual(run_eval.answer_sha256(r), run_eval.answer_sha256(json.loads(json.dumps(r))))
        self.assertNotEqual(run_eval.answer_sha256(r), run_eval.answer_sha256(
            dict(r, answer="Segun el articulo 2o., esta derogado.")))


class LoadReviewsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "revision.jsonl")
        self.entry = {"model": "m", "question_id": "U1", "variant": "agentic", "repeat": 1, "answer_sha256": "a",
                      "rubric_sha256": "b", "verdict": "pass", "reviewer": "r", "date": "2026-12-06", "note": ""}

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, *entries):
        with open(self.path, "w", encoding="utf-8", newline="\n") as fh:
            for e in entries:
                fh.write((e if isinstance(e, str) else json.dumps(e, ensure_ascii=False)) + "\n")

    def test_missing_file_means_no_verdicts(self):
        self.assertEqual(run_eval.load_reviews(os.path.join(self.tmp.name, "none.jsonl")), {})

    def test_valid_file(self):
        self.write(self.entry, "", dict(self.entry, repeat=2, verdict="fail"),
                   dict(self.entry, answer_sha256="c", verdict="fail"))
        reviews = run_eval.load_reviews(self.path)
        self.assertEqual(sorted(reviews), [("m", "U1", "agentic", 1), ("m", "U1", "agentic", 2)])
        self.assertEqual([e["answer_sha256"] for e in reviews[("m", "U1", "agentic", 1)]], ["a", "c"])

    def test_bad_files_are_refused(self):
        bad = {
            "verdict": [dict(self.entry, verdict="PASA")],
            "same answer twice": [self.entry, dict(self.entry, verdict="fail")],
            "missing field": [{k: v for k, v in self.entry.items() if k != "answer_sha256"}],
            "repeat as text": [dict(self.entry, repeat="1")],
            "not json": ["{nope"],
        }
        for name, entries in bad.items():
            with self.subTest(name):
                self.write(*entries)
                with self.assertRaises(run_eval.ReviewError):
                    run_eval.load_reviews(self.path)

    def test_main_refuses_a_bad_review_file(self):
        self.write(dict(self.entry, verdict="maybe"))
        toy = write_toy(self.tmp.name)
        code, out = quiet(run_eval.main, ["--backend", "scripted", "--dataset", toy, "--reviews", self.path])
        self.assertEqual(code, 2)
        self.assertIn("verdict must be pass or fail", out)


class CommittedReviewsTest(unittest.TestCase):
    """Every verdict in evals/revision-manual.jsonl matches an answer in a saved result."""

    def test_committed_verdicts_match_saved_answers(self):
        reviews = run_eval.load_reviews(run_eval.REVIEWS)
        if not reviews:
            self.skipTest("no manual verdicts yet")
        wanted = {(key, e["answer_sha256"], e["rubric_sha256"]) for key, entries in reviews.items() for e in entries}
        found = set()
        for folder, _, names in os.walk(run_eval.RESULTS):
            for name in names:
                if not (name.startswith("run-") and name.endswith(".json")):
                    continue
                with open(os.path.join(folder, name), encoding="utf-8") as fh:
                    saved = json.load(fh)
                for item in saved.get("review", []):
                    key = (item["model"], item["question_id"], item["variant"], item["repeat"])
                    found.add((key, item["answer_sha256"], item["rubric_sha256"]))
        self.assertEqual(sorted(wanted - found), [])


def write_toy(folder):
    path = os.path.join(folder, "toy.jsonl")
    with open(path, "w", encoding="utf-8") as fh:
        for row in TOY:
            fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    return path


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
        code = fn(*args)
    return code, out.getvalue()


class MainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.toy = write_toy(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_holdout_needs_the_flag_and_nothing_runs(self):
        with mock.patch.object(run_eval, "run_questions") as runner, \
                mock.patch.object(run_eval, "load_questions") as loader:
            code, out = quiet(run_eval.main, ["--partition", "reserva", "--backend", "scripted",
                                              "--dataset", self.toy])
        self.assertEqual(code, 2)
        self.assertIn("--i-know-this-is-holdout", out)
        runner.assert_not_called()
        loader.assert_not_called()

    def test_load_questions_filters_the_partition_first(self):
        rows = run_eval.load_questions(self.toy, "desarrollo")
        self.assertEqual([r["id"] for r in rows], ["T01", "T02"])

    def test_scripted_run_records_and_replays(self):
        cassette = os.path.join(self.tmp.name, "fixture.jsonl")
        code, live = quiet(run_eval.main, ["--backend", "scripted", "--dataset", self.toy, "--repeats", "2",
                                           "--record", cassette])
        self.assertEqual(code, 0, live)
        with open(cassette, encoding="utf-8") as fh:
            keys = {json.loads(l).get("key") for l in fh}
        self.assertFalse(any(k and "T03" in k for k in keys))
        self.assertIn("scripted|agentic|T01|2", keys)
        code, replayed = quiet(run_eval.main, ["--backend", "replay", "--dataset", self.toy, "--repeats", "2",
                                               "--cassette", cassette])
        self.assertEqual(code, 0, replayed)
        table = lambda text: text[text.index("| Metric"):]
        self.assertEqual(table(replayed), table(live))

    def test_replay_without_model_uses_the_only_cassette_of_the_partition(self):
        with mock.patch.object(run_eval, "CASSETTES", self.tmp.name):
            fixture = os.path.join(self.tmp.name, "scripted-desarrollo.jsonl")
            self.assertEqual(quiet(run_eval.main, ["--backend", "scripted", "--dataset", self.toy,
                                                   "--record", fixture])[0], 0)
            code, out = quiet(run_eval.main, ["--backend", "replay", "--dataset", self.toy])
            self.assertEqual(code, 0, out)
            self.assertIn("scripted-desarrollo.jsonl", out)
            with open(os.path.join(self.tmp.name, "other-desarrollo.jsonl"), "w", encoding="utf-8") as fh:
                fh.write("")
            code, out = quiet(run_eval.main, ["--backend", "replay", "--dataset", self.toy])
            self.assertEqual(code, 2)
            self.assertIn("--model", out)

    def test_replay_refuses_another_effort_or_max_tokens(self):
        cassette = os.path.join(self.tmp.name, "fixture.jsonl")
        quiet(run_eval.main, ["--backend", "scripted", "--dataset", self.toy, "--record", cassette])
        code, out = quiet(run_eval.main, ["--backend", "replay", "--dataset", self.toy, "--cassette", cassette])
        self.assertEqual(code, 0, out)
        self.assertIn("effort model default, max_tokens 8000", out)
        for extra, field in ((["--effort", "high"], "effort"), (["--max-tokens", "4000"], "max_tokens")):
            with self.subTest(field=field):
                code, out = quiet(run_eval.main, ["--backend", "replay", "--dataset", self.toy, "--cassette",
                                                  cassette] + extra)
                self.assertEqual(code, 2)
                self.assertIn(field, out)

    def test_stale_or_incomplete_cassette_exits_cleanly(self):
        cassette = os.path.join(self.tmp.name, "fixture.jsonl")
        quiet(run_eval.main, ["--backend", "scripted", "--dataset", self.toy, "--record", cassette])
        with open(cassette, encoding="utf-8") as fh:
            lines = [l for l in fh if '"type": "run"' not in l or '|T01|' not in l]
        with open(cassette, "w", encoding="utf-8", newline="\n") as fh:
            fh.writelines(lines)
        code, out = quiet(run_eval.main, ["--backend", "replay", "--dataset", self.toy, "--cassette", cassette])
        self.assertEqual(code, 2)
        self.assertIn("record the cassette again", out)

    def test_live_backend_needs_a_cap_and_a_price(self):
        code, out = quiet(run_eval.main, ["--backend", "anthropic", "--dataset", self.toy])
        self.assertEqual(code, 2)
        self.assertIn("--max-usd", out)
        code, out = quiet(run_eval.main, ["--backend", "anthropic", "--dataset", self.toy, "--max-usd", "1",
                                          "--model", "claude-unknown-model"])
        self.assertEqual(code, 2)
        self.assertIn("no price", out)

    def test_api_error_prints_the_partial_table_and_fails(self):
        real = run_eval.scripted.mechanical_policy

        def failing_after(n):
            def factory(usage=None):
                policy, calls = real(usage), []

                def wrapped(system, messages, tools):
                    calls.append(1)
                    if len(calls) > n:
                        raise ConnectionError("simulated API outage")
                    return policy(system, messages, tools)
                return wrapped
            return factory

        cassette = os.path.join(self.tmp.name, "cut.jsonl")
        with mock.patch.object(run_eval.scripted, "mechanical_policy", failing_after(4)):
            code, out = quiet(run_eval.main, ["--backend", "scripted", "--dataset", self.toy, "--record", cassette])
        self.assertEqual(code, 4)
        self.assertIn("PARTIAL", out)
        self.assertIn("ConnectionError: simulated API outage", out)
        self.assertIn("| Runs | 1 | 1 |", out)  # T01 in both variants finished before the outage
        with open(cassette, encoding="utf-8") as fh:
            runs = [json.loads(l)["key"] for l in fh if '"type": "run"' in l]
        self.assertEqual(runs, ["scripted|agentic|T01|1", "scripted|baseline|T01|1"])

    def test_max_usd_must_be_finite_and_positive(self):
        prices = {"scripted": {"input": 1.0, "output": 1.0, "cache_read": None, "cache_write": None,
                               "max_prompt_tokens": None}}
        with mock.patch.object(pricing, "PRICES", prices), \
                mock.patch.object(run_eval, "SCRIPTED_USAGE", {"input_tokens": 1000, "output_tokens": 0}):
            for value in ("nan", "inf", "0", "-1", "abc"):
                with self.subTest(value=value):
                    with self.assertRaises(SystemExit) as ctx:
                        quiet(run_eval.main, ["--backend", "scripted", "--dataset", self.toy, "--max-usd", value])
                    self.assertEqual(ctx.exception.code, 2)

    def test_budget_cut_marks_the_run_partial(self):
        prices = {"scripted": {"input": 1.0, "output": 1.0, "cache_read": None, "cache_write": None,
                               "max_prompt_tokens": None}}
        with mock.patch.object(pricing, "PRICES", prices), \
                mock.patch.object(run_eval, "SCRIPTED_USAGE", {"input_tokens": 1000, "output_tokens": 0}):
            code, out = quiet(run_eval.main, ["--backend", "scripted", "--dataset", self.toy, "--max-usd",
                                              "0.002"])
        self.assertEqual(code, 3)
        self.assertIn("PARTIAL", out)


if __name__ == "__main__":
    unittest.main()
