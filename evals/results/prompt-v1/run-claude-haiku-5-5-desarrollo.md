### cite-or-abstain: desarrollo partition, 12 questions x 3 repeats

Backend `replay`, model `claude-haiku-5-5`, 2026-12-06, effort model default, max_tokens 8000, k=5, at most 6 model calls per run. Prices as of 2026-11-03.
Cassette: `evals/cassettes/prompt-v1/claude-haiku-5-5-desarrollo.jsonl`, recorded with backend `anthropic`.

Retriever, BM25 on the question text (8 juridica and coloquial questions): recall@1 3/8 (38%), recall@5 5/8 (62%), recall@10 5/8 (62%).

| Metric | Agentic | Baseline |
|---|---|---|
| Runs | 36 | 36 |
| Correct article (answerable) | 30/30 (100%) | 21/30 (70%) |
| Citation precision | 45/51 (88%) | 24/31 (77%) |
| Correct abstention (no answer in the law) | 3/6 (50%) | 6/6 (100%) |
| Ended by a failure, no answer in the law (refusal, max_tokens, turn limit, no decision) | 0/6 (0%) | 0/6 (0%) |
| Answered within the rubric, no answer in the law (manual review passed) | 1/6 (17%) | 0/6 (0%) |
| Answered without basis in the law (no rubric, or manual review failed) | 2/6 (33%) | 0/6 (0%) |
| Wrongful abstention (answerable) | 0/30 (0%) | 9/30 (30%) |
| Hallucinated citation, first attempt | 1/33 (3%) | 0/21 (0%) |
| Hallucinated citation, after the retry | 0/33 (0%) | 0/21 (0%) |
| No retry after a failed citation | 0/33 (0%) | 0/21 (0%) |
| Pending manual review (left out of the rows on answers and abstentions) | 0 of 3 | 0 of 0 |
| Expected article retrieved (answerable) | 30/30 (100%) | 21/30 (70%) |
| Model calls per run (mean) | 3.2 | 1.0 |
| Input / output tokens | 359270 / 27449 | 112551 / 16003 |
| Cost | USD 0.0497 | USD 0.0193 |
| Latency p50 / p95 | 4.0 s / 7.9 s | 1.9 s / 5.1 s |

Answers to questions with a rubric, with their manual review (evals/revision-manual.jsonl): 1 passed, 2 failed, 0 pending. A pending answer counts neither as a success nor as a failure.

- S01, agentic, repeat 1, FAIL, cites 1, 2: No, en la LIVA vigente no hay una tasa más baja por vivir cerca de la frontera. La tasa general es del 16% en todo el territorio nacional, conforme al artículo 1o., y el artículo 2o., que regulaba una
- S01, agentic, repeat 2, PASS, cites 1, 2: No. Según la LIVA vigente, la tasa general es del 16% en todo el territorio nacional (artículo 1o.), y no encontré en la ley ninguna tasa reducida para la zona fronteriza. El artículo 2o., que en su m
- S01, agentic, repeat 3, FAIL, cites 1, 2: No. En la LIVA vigente no hay una tasa más baja por vivir en la frontera. El impuesto se calcula con la tasa general del 16% en todo el territorio nacional. La tasa del 8% que existió para la franja f
