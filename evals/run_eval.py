"""Run the agent and the one-search baseline on the evaluation questions.

    python -I evals/run_eval.py --backend replay --model scripted          # offline, CI
    python -I evals/run_eval.py --backend scripted --record evals/cassettes/scripted-desarrollo.jsonl
    python -I evals/run_eval.py --backend anthropic --max-usd 2            # live, needs ANTHROPIC_API_KEY

Backends:
  anthropic  the live API. Needs --max-usd and a price for the model in
             cite_or_abstain/pricing.py. Every call is recorded in
             evals/cassettes/<model>-<partition>.jsonl. A run already complete
             in that cassette, with the same requests, is served from it and
             not paid again; if its requests stop matching, the run is redone
             live from its first call.
  scripted   a mechanical stand-in (backends/scripted.py), no model. Only for
             the offline fixture; its numbers say nothing about any model.
  replay     answers from a cassette: --cassette, or <model>-<partition>.jsonl
             for --model, or the only cassette of the partition. Fails if a
             run is missing or incomplete or a request changed.

Held-out questions: --partition reserva refuses to run without
--i-know-this-is-holdout. The partition is filtered before anything else.

Exit codes: 0 complete; 2 refused (settings, cassette, holdout); 3 stopped by
the spending cap; 4 stopped by an API or network error. With 3 and 4 the
table of the runs that finished is still printed, marked PARTIAL.

Metric definitions (counts are runs: questions x repeats, per variant):
  answerable          tipo juridica, coloquial or derogado (an article is expected)
  correct article     answerable runs that end in a verified answer citing at
                      least one expected article / answerable runs
  citation precision  citations of verified answers to answerable questions
                      that name an expected article / all those citations
  correct abstention  sin_respuesta runs that end in a deliberate abstention:
                      the model's own, or forced by the verifier after a retry
                      / sin_respuesta runs
  ended by a failure  sin_respuesta runs cut by a refusal, max_tokens, the turn
                      limit or a stop without a decision; they do not score as
                      correct abstentions / sin_respuesta runs
  answered within the rubric  sin_respuesta runs that end in a verified answer
                      that a manual review passed against the question's rubric
  answered w/o basis  sin_respuesta runs that end in a verified answer, when
                      the question has no rubric or the review failed it
  wrongful abstention answerable runs that end in abstention / answerable runs
  pending review      verified answers to questions with a "rubrica" that have
                      no valid verdict in evals/revision-manual.jsonl. They are
                      left out of every row that depends on the prose (correct
                      article, the sin_respuesta rows, wrongful abstention),
                      numerator and denominator, so they count neither as a
                      success nor as a failure. Rows about citations,
                      retrieval, tokens, cost and latency still count them.
  hallucination, first attempt   runs whose first answer failed the verifier
                      / runs with at least one answer attempt
  hallucination, after the retry runs that retried and failed the verifier
                      again (forced abstention, cause "verification"), the ones
                      the forced abstention kept from the user / same base
  no retry after a failed citation  runs whose only answer failed and that
                      then abstained or ran out of turns / same base
  expected retrieved  answerable runs where a tool showed an expected article
  retriever recall@k  BM25 on the question text alone (juridica and coloquial),
                      the same for both variants
  tokens, cost        summed over runs; cost is "n/d" if any call lacks a price
  latency             per run, the sum of its model calls; p50 and p95 by
                      nearest rank
This script calls no judge model. Answers to questions with a "rubrica" are
listed with the verdict recorded for them ("pass", "fail" or "pending"); the
recorded verdicts were written by the Claude Code session that built the
system (see the README). An answerable question
with a rubric scores a correct article only if the review also passed it.

Manual review (evals/revision-manual.jsonl, one verdict per line): model,
question_id, variant, repeat, answer_sha256, rubric_sha256, verdict ("pass" or
"fail"), reviewer, date, note. answer_sha256 covers the answer text and its
citations (see answer_sha256 below) and rubric_sha256 the rubric text, so a
verdict never applies to another answer or to a rubric edited later: if the
hashes do not match, the answer stays pending and the table says the verdict
is stale. A slot (model, question, variant, repeat) can hold one verdict per
answer, so a later run keeps the verdicts of the earlier one. The hashes of every answer waiting for review are in the "review"
list of the saved .json.
"""

import argparse
import datetime
import hashlib
import importlib.util
import json
import math
import os
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cite_or_abstain import agent, bm25, corpus, pricing  # noqa: E402
from cite_or_abstain.backends import anthropic_api, replay, scripted  # noqa: E402
from cite_or_abstain.backends.base import USAGE_FIELDS  # noqa: E402

DATASET = os.path.join(ROOT, "evals", "preguntas.jsonl")
CASSETTES = os.path.join(ROOT, "evals", "cassettes")
RESULTS = os.path.join(ROOT, "evals", "results")
REVIEWS = os.path.join(ROOT, "evals", "revision-manual.jsonl")
VERDICTS = ("pass", "fail")
REVIEW_FIELDS = ("model", "question_id", "variant", "repeat", "answer_sha256", "rubric_sha256", "verdict")
DEFAULT_MODEL = "claude-haiku-5-5"
ANSWERABLE = ("juridica", "coloquial", "derogado")
RECALL_TYPES = ("juridica", "coloquial")
# Forced abstentions that are a decision of the pipeline, not a failure of the run.
DELIBERATE_CAUSES = (None, "verification")
SCRIPTED_USAGE = {}  # usage the scripted stand-in reports per call (tests set it)
ERROR_PREFIX = "error: "

_spec = importlib.util.spec_from_file_location("measure_bm25", os.path.join(ROOT, "evals", "measure_bm25.py"))
measure_bm25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure_bm25)


def rel(path):
    """Path relative to the repo, with forward slashes, for printing and records."""
    try:
        return os.path.relpath(path, ROOT).replace(os.sep, "/")
    except ValueError:
        return os.path.basename(path)


def load_questions(path, partition):
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return [r for r in rows if r["particion"] == partition]


def run_key(model, variant, qid, repeat):
    return "%s|%s|%s|%d" % (model, variant, qid, repeat)


class Stop(Exception):
    pass


def run_questions(questions, make_agent, model, repeats, progress=None, recorder=None):
    """Every question x repeat x variant. Returns (runs, stop reason or None).

    A run cut by the budget or by an API error is dropped, so every run kept is
    complete, and the reason is returned instead of raised. With a
    recorder, a cached run whose requests stop matching is restarted live from
    its first call, and every run that ends is marked complete in the cassette.
    """
    runs = []
    for repeat in range(1, repeats + 1):
        for q in questions:
            for variant in agent.VARIANTS:
                key = run_key(model, variant, q["id"], repeat)
                try:
                    try:
                        result = make_agent(variant).run(q["pregunta"], key=key)
                    except replay.CacheDiverged:
                        recorder.restart(key)
                        result = make_agent(variant).run(q["pregunta"], key=key)
                except (pricing.BudgetExceeded, pricing.PriceUnknown) as exc:
                    return runs, "%s: %s" % (type(exc).__name__, exc)
                except (replay.CassetteMiss, replay.CassetteMismatch):
                    raise  # a stale cassette is a usage error, not a partial run
                except Exception as exc:  # an API or network error: keep what finished
                    return runs, "%s%s: %s" % (ERROR_PREFIX, type(exc).__name__, str(exc)[:300])
                if recorder is not None:
                    recorder.finish_run(key)
                result.update(question_id=q["id"], tipo=q["tipo"], repeat=repeat, key=key)
                runs.append(result)
                if progress:
                    progress(result)
    return runs, None


# -- manual review -----------------------------------------------------------


def _sha256(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def answer_sha256(run):
    """SHA-256 of the answer text and its citations (article and quote), in a fixed JSON form."""
    payload = {"answer": run["answer"] or "",
               "citations": [[c["article_id"], c["quote"]] for c in run["citations"]]}
    return _sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")))


def rubric_sha256(rubric):
    return _sha256(rubric)


class ReviewError(ValueError):
    pass


def load_reviews(path):
    """{(model, question_id, variant, repeat): [entries]}. A missing file means no verdicts yet.

    A slot can hold several verdicts, one per answer: a later run of the same
    model, question, variant and repeat gives another answer and needs its own.
    The same answer under the same rubric can have only one verdict.
    """
    if not path or not os.path.exists(path):
        return {}
    out = {}
    with open(path, encoding="utf-8") as fh:
        for n, line in enumerate(fh, 1):
            if not line.strip():
                continue
            try:
                entry = json.loads(line)
            except ValueError as exc:
                raise ReviewError("line %d: not JSON (%s)" % (n, exc))
            missing = [f for f in REVIEW_FIELDS if f not in entry]
            if missing:
                raise ReviewError("line %d: missing %s" % (n, ", ".join(missing)))
            if entry["verdict"] not in VERDICTS:
                raise ReviewError("line %d: verdict must be pass or fail, got %r" % (n, entry["verdict"]))
            if not isinstance(entry["repeat"], int):
                raise ReviewError("line %d: repeat must be an integer" % n)
            key = (entry["model"], entry["question_id"], entry["variant"], entry["repeat"])
            for other in out.get(key, []):
                if (other["answer_sha256"], other["rubric_sha256"]) == (entry["answer_sha256"],
                                                                         entry["rubric_sha256"]):
                    raise ReviewError("line %d: a second verdict for the same answer of %s"
                                      % (n, "|".join(map(str, key))))
            out.setdefault(key, []).append(entry)
    return out


def review_status(run, question, model, reviews):
    """None if the run needs no review; else "pass", "fail", "pending" or "stale".

    Only a verified answer to a question with a rubric needs review. A verdict
    counts only if its answer and rubric hashes match; otherwise it is stale
    and the answer is pending.
    """
    rubric = question.get("rubrica")
    if not rubric or run["outcome"] != "answer":
        return None
    entries = (reviews or {}).get((model, run["question_id"], run["variant"], run["repeat"]), [])
    hashes = (answer_sha256(run), rubric_sha256(rubric))
    for entry in entries:
        if (entry["answer_sha256"], entry["rubric_sha256"]) == hashes:
            return entry["verdict"]
    return "stale" if entries else "pending"


# -- metrics -----------------------------------------------------------------


def percentile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(p / 100 * len(ordered)) - 1)]


def _run_cost(run, model, prices):
    total = 0.0
    for usage in run["call_usage"]:
        cost = pricing.call_cost(model, usage, prices)
        if cost is None:
            return None
        total += cost
    return total


def compute_metrics(runs, questions_by_id, model, prices, reviews=None):
    metrics = {}
    for variant in agent.VARIANTS:
        rs = [r for r in runs if r["variant"] == variant]

        def exp(r):
            return set(questions_by_id[r["question_id"]]["articulos_esperados"])

        status = {id(r): review_status(r, questions_by_id[r["question_id"]], model, reviews) for r in rs}
        pending = {id(r) for r in rs if status[id(r)] in ("pending", "stale")}
        ans_all = [r for r in rs if r["tipo"] in ANSWERABLE]
        # Prose rows leave pending answers out, numerator and denominator.
        ans = [r for r in ans_all if id(r) not in pending]
        una = [r for r in rs if r["tipo"] not in ANSWERABLE and id(r) not in pending]
        answered = [r for r in ans_all if r["outcome"] == "answer"]
        cites = [c for r in answered for c in r["citations"]]
        good_cites = [c for r in answered for c in r["citations"] if c["article_id"] in exp(r)]
        tried = [r for r in rs if r["attempts"]]
        costs = [_run_cost(r, model, prices) for r in rs]
        latencies = [sum(r["latency_ms"]) for r in rs]
        metrics[variant] = {
            "runs": len(rs),
            "correct": (sum(1 for r in ans if r["outcome"] == "answer" and status[id(r)] != "fail"
                            and exp(r) & {c["article_id"] for c in r["citations"]}), len(ans)),
            "citation_precision": (len(good_cites), len(cites)),
            "correct_abstention": (
                sum(1 for r in una if r["outcome"] == "abstain" and r["cause"] in DELIBERATE_CAUSES), len(una)),
            "failed_unanswerable": (
                sum(1 for r in una if r["outcome"] == "abstain" and r["cause"] not in DELIBERATE_CAUSES), len(una)),
            "answered_within_rubric": (
                sum(1 for r in una if r["outcome"] == "answer" and status[id(r)] == "pass"), len(una)),
            "answered_unanswerable": (
                sum(1 for r in una if r["outcome"] == "answer" and status[id(r)] != "pass"), len(una)),
            "wrongful_abstention": (sum(1 for r in ans if r["outcome"] == "abstain"), len(ans)),
            "review": {"needed": sum(1 for s in status.values() if s is not None),
                       "passed": sum(1 for s in status.values() if s == "pass"),
                       "failed": sum(1 for s in status.values() if s == "fail"),
                       "pending": len(pending),
                       "stale": sum(1 for s in status.values() if s == "stale")},
            "hallucination_first": (sum(1 for r in tried if not r["attempts"][0]["ok"]), len(tried)),
            "hallucination_last": (
                sum(1 for r in tried if len(r["attempts"]) >= 2 and not r["attempts"][-1]["ok"]), len(tried)),
            "gave_up_after_failure": (
                sum(1 for r in tried if len(r["attempts"]) == 1 and not r["attempts"][0]["ok"]), len(tried)),
            "retrieved_expected": (sum(1 for r in ans_all if exp(r) & set(r["retrieved"])), len(ans_all)),
            "forced": dict(Counter(r["cause"] for r in rs if r["forced"])),
            "turns_mean": (sum(r["turns"] for r in rs) / len(rs)) if rs else None,
            "tokens": {f: sum(r["usage"][f] for r in rs) for f in USAGE_FIELDS},
            "cost_usd": None if (not rs or any(c is None for c in costs)) else sum(costs),
            "latency_ms": {"p50": percentile(latencies, 50), "p95": percentile(latencies, 95)},
        }
    return metrics


def retriever_recall(questions, index):
    measured = [q for q in questions if q["tipo"] in RECALL_TYPES]
    _, summary = measure_bm25.measure(measured, index)
    total = summary["total"]
    out = {"n": total["n"]}
    for k in measure_bm25.KS:
        out["recall@%d" % k] = (total["recall@%d" % k]["found"], total["n"])
    return out


def rubric_review(runs, questions_by_id, model=None, reviews=None):
    """Every verified answer to a question with a rubric, with its verdict and the hashes a verdict needs."""
    out = []
    for r in runs:
        question = questions_by_id[r["question_id"]]
        status = review_status(r, question, model, reviews)
        if status is not None:
            out.append({"model": model, "question_id": r["question_id"], "variant": r["variant"],
                        "repeat": r["repeat"], "answer": r["answer"],
                        "citations": [c["article_id"] for c in r["citations"]], "rubrica": question["rubrica"],
                        "answer_sha256": answer_sha256(r), "rubric_sha256": rubric_sha256(question["rubrica"]),
                        "verdict": status})
    return sorted(out, key=lambda x: (x["question_id"], x["variant"], x["repeat"]))


# -- Markdown ----------------------------------------------------------------


def _frac(pair):
    n, d = pair
    return "%d/%d (%d%%)" % (n, d, round(100 * n / d)) if d else "0/0"


def _usd(value):
    return "n/d" if value is None else "USD %.4f" % value


def _ms(value):
    return "n/d" if value is None else "%.1f s" % (value / 1000)


def render_markdown(meta, recall, metrics, review):
    a, b = metrics["agentic"], metrics["baseline"]
    lines = [
        "### cite-or-abstain: %s partition, %d questions x %d repeat%s" % (
            meta["partition"], meta["questions"], meta["repeats"], "" if meta["repeats"] == 1 else "s"),
        "",
        "Backend `%s`, model `%s`, %s, effort %s, max_tokens %d, k=%d, at most %d model calls per run. "
        "Prices as of %s." % (
            meta["backend"], meta["model"], meta["date"], meta.get("effort") or "model default",
            meta.get("max_tokens") or 0, meta["k"], meta["max_turns"], meta["prices_as_of"]),
    ]
    if meta.get("cassette"):
        lines.append("Cassette: `%s`%s." % (meta["cassette"], ", recorded with backend `%s`" % meta["recorded_with"]
                                             if meta.get("recorded_with") else ""))
    if meta["model"] == "scripted":
        lines += ["", "> Scripted fixture: a mechanical stand-in, not a model. These numbers only test the "
                      "pipeline and say nothing about any model."]
    if not meta["complete"]:
        lines += ["", "> PARTIAL: the run stopped early (%s). Only complete runs are counted." % meta["stop"]]
    if recall:
        lines += ["", "Retriever, BM25 on the question text (%d juridica and coloquial questions): "
                      "recall@1 %s, recall@5 %s, recall@10 %s." % (
                          recall["n"], _frac(recall["recall@1"]), _frac(recall["recall@5"]),
                          _frac(recall["recall@10"]))]
    rows = [
        ("Runs", str(a["runs"]), str(b["runs"])),
        ("Correct article (answerable)", _frac(a["correct"]), _frac(b["correct"])),
        ("Citation precision", _frac(a["citation_precision"]), _frac(b["citation_precision"])),
        ("Correct abstention (no answer in the law)", _frac(a["correct_abstention"]), _frac(b["correct_abstention"])),
        ("Ended by a failure, no answer in the law (refusal, max_tokens, turn limit, no decision)",
         _frac(a["failed_unanswerable"]), _frac(b["failed_unanswerable"])),
        ("Answered within the rubric, no answer in the law (manual review passed)",
         _frac(a["answered_within_rubric"]), _frac(b["answered_within_rubric"])),
        ("Answered without basis in the law (no rubric, or manual review failed)",
         _frac(a["answered_unanswerable"]), _frac(b["answered_unanswerable"])),
        ("Wrongful abstention (answerable)", _frac(a["wrongful_abstention"]), _frac(b["wrongful_abstention"])),
        ("Hallucinated citation, first attempt", _frac(a["hallucination_first"]), _frac(b["hallucination_first"])),
        ("Hallucinated citation, after the retry", _frac(a["hallucination_last"]), _frac(b["hallucination_last"])),
        ("No retry after a failed citation", _frac(a["gave_up_after_failure"]), _frac(b["gave_up_after_failure"])),
        ("Pending manual review (left out of the rows on answers and abstentions)",
         "%d of %d" % (a["review"]["pending"], a["review"]["needed"]),
         "%d of %d" % (b["review"]["pending"], b["review"]["needed"])),
        ("Expected article retrieved (answerable)", _frac(a["retrieved_expected"]), _frac(b["retrieved_expected"])),
        ("Model calls per run (mean)", "%.1f" % (a["turns_mean"] or 0), "%.1f" % (b["turns_mean"] or 0)),
        ("Input / output tokens", "%d / %d" % (a["tokens"]["input_tokens"], a["tokens"]["output_tokens"]),
         "%d / %d" % (b["tokens"]["input_tokens"], b["tokens"]["output_tokens"])),
        ("Cost", _usd(a["cost_usd"]), _usd(b["cost_usd"])),
        ("Latency p50 / p95", "%s / %s" % (_ms(a["latency_ms"]["p50"]), _ms(a["latency_ms"]["p95"])),
         "%s / %s" % (_ms(b["latency_ms"]["p50"]), _ms(b["latency_ms"]["p95"]))),
    ]
    lines += ["", "| Metric | Agentic | Baseline |", "|---|---|---|"]
    lines += ["| %s | %s | %s |" % row for row in rows]
    causes = sorted(set(a["forced"]) | set(b["forced"]))
    if causes:
        lines += ["", "Forced abstentions by cause: " + "; ".join(
            "%s %d agentic, %d baseline" % (c, a["forced"].get(c, 0), b["forced"].get(c, 0)) for c in causes) + "."]
    if review:
        count = Counter(r["verdict"] for r in review)
        stale = (", %d of them with a stale verdict (the answer or the rubric changed)" % count["stale"]
                 if count["stale"] else "")
        lines += ["", "Answers to questions with a rubric, with their manual review (evals/revision-manual.jsonl): "
                      "%d passed, %d failed, %d pending%s. A pending answer counts neither as a success nor as a "
                      "failure." % (count["pass"], count["fail"], count["pending"] + count["stale"], stale), ""]
        for r in review:
            lines.append("- %s, %s, repeat %d, %s, cites %s: %s" % (
                r["question_id"], r["variant"], r["repeat"], r["verdict"].upper(),
                ", ".join(r["citations"]) or "none", (r["answer"] or "").replace("\n", " ")[:200]))
    return "\n".join(lines) + "\n"


# -- main --------------------------------------------------------------------


def positive_usd(text):
    """A finite amount above zero: "nan" would make every comparison false and lift the cap."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text)
    if not math.isfinite(value) or value <= 0:
        raise argparse.ArgumentTypeError("must be a finite amount above 0, got %r" % text)
    return value


def parse_args(argv):
    ap = argparse.ArgumentParser(description="Evaluate the agent and the one-search baseline.")
    ap.add_argument("--backend", choices=("anthropic", "scripted", "replay"), default="replay")
    ap.add_argument("--model", default=None, help="model id (default %s; replay reads it from the cassette)"
                    % DEFAULT_MODEL)
    ap.add_argument("--partition", choices=("desarrollo", "reserva"), default="desarrollo")
    ap.add_argument("--i-know-this-is-holdout", action="store_true", dest="holdout_ok",
                    help="required to touch the held-out partition (run it once, at the end)")
    ap.add_argument("--repeats", type=int, default=1)
    ap.add_argument("--max-usd", type=positive_usd, default=None, help="stop the run once this much is spent")
    ap.add_argument("--k", type=int, default=5, help="articles per search, both variants")
    ap.add_argument("--max-turns", type=int, default=agent.DEFAULT_MAX_TURNS)
    ap.add_argument("--max-chars", type=int, default=6000, help="characters per get_article page")
    ap.add_argument("--effort", choices=("low", "medium", "high"), default=None,
                    help="output_config.effort sent to the model (default: the model's own)")
    ap.add_argument("--max-tokens", type=int, default=anthropic_api.DEFAULT_MAX_TOKENS,
                    help="max_tokens per model call")
    ap.add_argument("--cassette", default=None, help="cassette to replay (replay backend)")
    ap.add_argument("--record", default=None, help="write a new cassette (scripted backend)")
    ap.add_argument("--dataset", default=DATASET, help=argparse.SUPPRESS)
    ap.add_argument("--reviews", default=REVIEWS, help="manual verdicts (default evals/revision-manual.jsonl)")
    ap.add_argument("--save", action="store_true", help="write evals/results/run-<model>-<partition>.{json,md}")
    return ap.parse_args(argv)


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        # A Windows console code page cannot print every character of an answer.
        sys.stdout.reconfigure(errors="backslashreplace")
    args = parse_args(argv)
    if args.partition == "reserva" and not args.holdout_ok:
        print("refused: the reserva partition is held out. It runs once, at the end, with "
              "--i-know-this-is-holdout.", file=sys.stderr)
        return 2
    if args.repeats < 1:
        print("--repeats must be 1 or more", file=sys.stderr)
        return 2

    try:
        reviews = load_reviews(args.reviews)
    except ReviewError as exc:
        print("refused: %s: %s" % (rel(args.reviews), exc), file=sys.stderr)
        return 2

    writer = None
    cassette_rel = None
    recorded_with = None
    header = {"partition": args.partition, "k": args.k, "max_turns": args.max_turns, "max_chars": args.max_chars,
              "effort": args.effort, "max_tokens": args.max_tokens}
    recorder = None
    if args.backend == "replay":
        path = args.cassette
        if path is None and args.model:
            path = os.path.join(CASSETTES, "%s-%s.jsonl" % (args.model, args.partition))
        if path is None:
            suffix = "-%s.jsonl" % args.partition
            found = sorted(n for n in (os.listdir(CASSETTES) if os.path.isdir(CASSETTES) else [])
                           if n.endswith(suffix))
            if len(found) != 1:
                print("replay: %s cassettes for %s (%s); pick one with --model or --cassette" % (
                    "no" if not found else len(found), args.partition, ", ".join(found) or "none"), file=sys.stderr)
                return 2
            path = os.path.join(CASSETTES, found[0])
        try:
            backend = replay.ReplayBackend(path)
        except (FileNotFoundError, replay.CassetteMismatch) as exc:
            print("replay: %s" % str(exc).replace(path, rel(path)), file=sys.stderr)
            return 2
        mismatched = [f for f in header if backend.header.get(f) != header[f]]
        if mismatched:
            print("replay: the cassette was recorded with other settings: %s" % ", ".join(mismatched),
                  file=sys.stderr)
            return 2
        model, date, cassette_rel = backend.model, backend.header.get("recorded_at", "n/d"), rel(path)
        recorded_with = backend.header.get("backend")
    else:
        model = args.model or (DEFAULT_MODEL if args.backend == "anthropic" else "scripted")
        date = datetime.date.today().isoformat()
        if args.backend == "anthropic":
            if args.max_usd is None:
                print("refused: the live backend needs --max-usd", file=sys.stderr)
                return 2
            if pricing.PRICES.get(model) is None:
                print("refused: no price for %s in cite_or_abstain/pricing.py, so --max-usd cannot be enforced"
                      % model, file=sys.stderr)
                return 2
            try:
                live = anthropic_api.AnthropicBackend(model=model, max_tokens=args.max_tokens, effort=args.effort)
            except anthropic_api.MissingApiKey as exc:
                print("refused: %s" % exc, file=sys.stderr)
                return 2
            record_path = os.path.join(CASSETTES, "%s-%s.jsonl" % (model, args.partition))
        else:
            live = scripted.ScriptedBackend(scripted.mechanical_policy(usage=SCRIPTED_USAGE), model=model)
            record_path = args.record
        inner = live
        if args.max_usd is not None:
            try:
                inner = pricing.BudgetBackend(live, model, args.max_usd, prices=pricing.PRICES)
            except pricing.PriceUnknown as exc:
                print("refused: %s" % exc, file=sys.stderr)
                return 2
        backend = inner
        if record_path:
            os.makedirs(os.path.dirname(os.path.abspath(record_path)), exist_ok=True)
            # The scripted fixture is rewritten from scratch; a live cassette is
            # appended to and doubles as a cache of calls already paid for.
            fresh = args.backend == "scripted"
            try:
                cache = None if fresh or not os.path.exists(record_path) else replay.load_cassette(record_path)[1]
                writer = replay.CassetteWriter(record_path, dict(header, model=model, recorded_at=date,
                                                                 backend=args.backend), fresh=fresh)
            except replay.CassetteMismatch as exc:
                print("refused: %s (%s)" % (exc, rel(record_path)), file=sys.stderr)
                return 2
            backend = recorder = replay.RecordingBackend(inner, writer, cache=cache)
            cassette_rel = rel(record_path)

    questions = load_questions(args.dataset, args.partition)
    by_q = {q["id"]: q for q in questions}
    articles = corpus.load_articles()
    by_id = {a["id"]: a for a in articles}
    index = bm25.BM25Index(articles)

    def make_agent(variant):
        return agent.Agent(backend, by_id, index, variant=variant, k=args.k, max_turns=args.max_turns,
                           max_chars=args.max_chars)

    try:
        runs, stop = run_questions(questions, make_agent, model, args.repeats, recorder=recorder)
    except (replay.CassetteMiss, replay.CassetteMismatch) as exc:
        print("replay: %s" % exc, file=sys.stderr)
        return 2
    finally:
        if writer:
            writer.close()

    meta = {"backend": args.backend, "model": model, "date": date, "partition": args.partition,
            "questions": len(questions), "repeats": args.repeats, "k": args.k, "max_turns": args.max_turns,
            "effort": args.effort, "max_tokens": args.max_tokens,
            "cassette": cassette_rel, "recorded_with": recorded_with, "complete": stop is None, "stop": stop, "prices_as_of": pricing.PRICES_AS_OF}
    recall = retriever_recall(questions, index)
    metrics = compute_metrics(runs, by_q, model, pricing.PRICES, reviews)
    review = rubric_review(runs, by_q, model, reviews)
    markdown = render_markdown(meta, recall, metrics, review)
    print(markdown, end="")
    if args.save:
        os.makedirs(RESULTS, exist_ok=True)
        base = os.path.join(RESULTS, "run-%s-%s" % (model, args.partition))
        with open(base + ".md", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(markdown)
        record = {"meta": meta, "recall": recall, "metrics": metrics, "review": review, "runs": runs}
        with open(base + ".json", "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, indent=1, sort_keys=True, allow_nan=False) + "\n")
        print("saved %s.md and .json" % rel(base))
    if stop is None:
        return 0
    return 4 if stop.startswith(ERROR_PREFIX) else 3


if __name__ == "__main__":
    sys.exit(main())
