### cite-or-abstain: desarrollo partition, 12 questions x 3 repeats

Backend `replay`, model `claude-sonnet-5-5`, 2026-12-06, effort model default, max_tokens 8000, k=5, at most 6 model calls per run. Prices as of 2026-11-03.
Cassette: `evals/cassettes/prompt-v1/claude-sonnet-5-5-desarrollo.jsonl`, recorded with backend `anthropic`.

Retriever, BM25 on the question text (8 juridica and coloquial questions): recall@1 3/8 (38%), recall@5 5/8 (62%), recall@10 5/8 (62%).

| Metric | Agentic | Baseline |
|---|---|---|
| Runs | 36 | 36 |
| Correct article (answerable) | 30/30 (100%) | 21/30 (70%) |
| Citation precision | 47/53 (89%) | 35/42 (83%) |
| Correct abstention (no answer in the law) | 3/6 (50%) | 6/6 (100%) |
| Ended by a failure, no answer in the law (refusal, max_tokens, turn limit, no decision) | 0/6 (0%) | 0/6 (0%) |
| Answered within the rubric, no answer in the law (manual review passed) | 3/6 (50%) | 0/6 (0%) |
| Answered without basis in the law (no rubric, or manual review failed) | 0/6 (0%) | 0/6 (0%) |
| Wrongful abstention (answerable) | 0/30 (0%) | 9/30 (30%) |
| Hallucinated citation, first attempt | 0/33 (0%) | 0/21 (0%) |
| Hallucinated citation, after the retry | 0/33 (0%) | 0/21 (0%) |
| No retry after a failed citation | 0/33 (0%) | 0/21 (0%) |
| Pending manual review (left out of the rows on answers and abstentions) | 0 of 3 | 0 of 0 |
| Expected article retrieved (answerable) | 30/30 (100%) | 21/30 (70%) |
| Model calls per run (mean) | 2.7 | 1.0 |
| Input / output tokens | 236874 / 18446 | 112551 / 11684 |
| Cost | USD 0.6582 | USD 0.3419 |
| Latency p50 / p95 | 5.5 s / 8.2 s | 2.9 s / 5.7 s |

Answers to questions with a rubric, with their manual review (evals/revision-manual.jsonl): 3 passed, 0 failed, 0 pending. A pending answer counts neither as a success nor as a failure.

- S01, agentic, repeat 1, PASS, cites 1: Según el texto de la ley que consulté, no. El artículo 1o. fija la tasa general del IVA en 16% para los actos y actividades gravados en territorio nacional. No encontré en la ley ninguna tasa reducida
- S01, agentic, repeat 2, PASS, cites 1: Según el texto de la LIVA que consulté, no. La ley fija una tasa general del 16% para los actos y actividades que grava. No encontré ninguna disposición que establezca una tasa menor, como el 8%, por 
- S01, agentic, repeat 3, PASS, cites 1, 2: Según el texto de la LIVA que consulté, no. La tasa general es del 16% y la ley no fija una tasa menor para quienes viven en la franja o región fronteriza. El artículo 2o. de la ley, que antes se ocup
