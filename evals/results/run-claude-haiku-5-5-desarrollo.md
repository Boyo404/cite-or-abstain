### cite-or-abstain: desarrollo partition, 12 questions x 3 repeats

Backend `replay`, model `claude-haiku-5-5`, 2026-12-06, effort model default, max_tokens 8000, k=5, at most 6 model calls per run. Prices as of 2026-11-03.
Cassette: `evals/cassettes/claude-haiku-5-5-desarrollo.jsonl`, recorded with backend `anthropic`.

Retriever, BM25 on the question text (8 juridica and coloquial questions): recall@1 3/8 (38%), recall@5 5/8 (62%), recall@10 5/8 (62%).

| Metric | Agentic | Baseline |
|---|---|---|
| Runs | 36 | 36 |
| Correct article (answerable) | 28/30 (93%) | 21/30 (70%) |
| Citation precision | 44/56 (79%) | 25/31 (81%) |
| Correct abstention (no answer in the law) | 3/6 (50%) | 6/6 (100%) |
| Ended by a failure, no answer in the law (refusal, max_tokens, turn limit, no decision) | 0/6 (0%) | 0/6 (0%) |
| Answered within the rubric, no answer in the law (manual review passed) | 3/6 (50%) | 0/6 (0%) |
| Answered without basis in the law (no rubric, or manual review failed) | 0/6 (0%) | 0/6 (0%) |
| Wrongful abstention (answerable) | 0/30 (0%) | 9/30 (30%) |
| Hallucinated citation, first attempt | 2/33 (6%) | 0/21 (0%) |
| Hallucinated citation, after the retry | 0/33 (0%) | 0/21 (0%) |
| No retry after a failed citation | 0/33 (0%) | 0/21 (0%) |
| Pending manual review (left out of the rows on answers and abstentions) | 0 of 3 | 0 of 0 |
| Expected article retrieved (answerable) | 30/30 (100%) | 21/30 (70%) |
| Model calls per run (mean) | 3.2 | 1.0 |
| Input / output tokens | 400029 / 32047 | 116367 / 19405 |
| Cost | USD 0.0560 | USD 0.0213 |
| Latency p50 / p95 | 5.4 s / 11.2 s | 2.6 s / 5.4 s |

Answers to questions with a rubric, with their manual review (evals/revision-manual.jsonl): 3 passed, 0 failed, 0 pending. A pending answer counts neither as a success nor as a failure.

- S01, agentic, repeat 1, PASS, cites 1, 2: Según el texto de la Ley del IVA que consulté, no. La tasa general es del 16% en todo el país y la ley no contiene una tasa reducida para la zona fronteriza. El artículo 2o., que en versiones anterior
- S01, agentic, repeat 2, PASS, cites 1, 2: No. Según el texto vigente de la LIVA que consulté, la tasa general es del 16% en todo el territorio nacional (artículo 1o.), sin distinguir por región. La tasa más baja de 8% que existió para la fran
- S01, agentic, repeat 3, PASS, cites 1, 2: Con el texto de la LIVA que consulté, no hay una tasa más baja por vivir cerca de la frontera. El artículo 1o. establece que el impuesto se calcula "aplicando a los valores que señala esta Ley, la tas
