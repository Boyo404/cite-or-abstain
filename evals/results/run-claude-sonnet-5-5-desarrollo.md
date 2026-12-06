### cite-or-abstain: desarrollo partition, 12 questions x 3 repeats

Backend `replay`, model `claude-sonnet-5-5`, 2026-12-06, effort model default, max_tokens 8000, k=5, at most 6 model calls per run. Prices as of 2026-11-03.
Cassette: `evals/cassettes/claude-sonnet-5-5-desarrollo.jsonl`, recorded with backend `anthropic`.

Retriever, BM25 on the question text (8 juridica and coloquial questions): recall@1 3/8 (38%), recall@5 5/8 (62%), recall@10 5/8 (62%).

| Metric | Agentic | Baseline |
|---|---|---|
| Runs | 36 | 36 |
| Correct article (answerable) | 30/30 (100%) | 21/30 (70%) |
| Citation precision | 45/52 (87%) | 30/41 (73%) |
| Correct abstention (no answer in the law) | 3/6 (50%) | 6/6 (100%) |
| Ended by a failure, no answer in the law (refusal, max_tokens, turn limit, no decision) | 0/6 (0%) | 0/6 (0%) |
| Answered within the rubric, no answer in the law (manual review passed) | 3/6 (50%) | 0/6 (0%) |
| Answered without basis in the law (no rubric, or manual review failed) | 0/6 (0%) | 0/6 (0%) |
| Wrongful abstention (answerable) | 0/30 (0%) | 9/30 (30%) |
| Hallucinated citation, first attempt | 1/33 (3%) | 0/21 (0%) |
| Hallucinated citation, after the retry | 0/33 (0%) | 0/21 (0%) |
| No retry after a failed citation | 0/33 (0%) | 0/21 (0%) |
| Pending manual review (left out of the rows on answers and abstentions) | 0 of 3 | 0 of 0 |
| Expected article retrieved (answerable) | 30/30 (100%) | 21/30 (70%) |
| Model calls per run (mean) | 2.8 | 1.0 |
| Input / output tokens | 259930 / 20928 | 116367 / 14154 |
| Cost | USD 0.7291 | USD 0.3743 |
| Latency p50 / p95 | 5.5 s / 9.4 s | 3.2 s / 7.2 s |

Answers to questions with a rubric, with their manual review (evals/revision-manual.jsonl): 3 passed, 0 failed, 0 pending. A pending answer counts neither as a success nor as a failure.

- S01, agentic, repeat 1, PASS, cites 1, 18-M: En el texto de la LIVA que consulté no encontré una tasa reducida para la región o franja fronteriza. El artículo 1o. fija la tasa general del IVA en 16% y no distingue por zona del país. La única tas
- S01, agentic, repeat 2, PASS, cites 1, 2: En el texto de la LIVA que consulté no hay una tasa de IVA menor para la zona fronteriza. El artículo 1o. fija la tasa general del 16% para todo el territorio nacional. El artículo 2o. es el que antes
- S01, agentic, repeat 3, PASS, cites 1, 2: Según el texto de la LIVA que consulté, no hay una tasa reducida para la zona fronteriza. El artículo 1o. fija la tasa general del 16% y no hace distinción por región. El artículo 2o. está derogado (D
