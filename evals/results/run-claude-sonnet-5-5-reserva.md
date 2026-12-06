### cite-or-abstain: reserva partition, 30 questions x 3 repeats

Backend `replay`, model `claude-sonnet-5-5`, 2026-12-06, effort model default, max_tokens 8000, k=5, at most 6 model calls per run. Prices as of 2026-11-03.
Cassette: `evals/cassettes/claude-sonnet-5-5-reserva.jsonl`, recorded with backend `anthropic`.

Retriever, BM25 on the question text (22 juridica and coloquial questions): recall@1 13/22 (59%), recall@5 15/22 (68%), recall@10 17/22 (77%).

| Metric | Agentic | Baseline |
|---|---|---|
| Runs | 90 | 90 |
| Correct article (answerable) | 71/72 (99%) | 42/72 (58%) |
| Citation precision | 121/125 (97%) | 72/72 (100%) |
| Correct abstention (no answer in the law) | 18/18 (100%) | 18/18 (100%) |
| Ended by a failure, no answer in the law (refusal, max_tokens, turn limit, no decision) | 0/18 (0%) | 0/18 (0%) |
| Answered within the rubric, no answer in the law (manual review passed) | 0/18 (0%) | 0/18 (0%) |
| Answered without basis in the law (no rubric, or manual review failed) | 0/18 (0%) | 0/18 (0%) |
| Wrongful abstention (answerable) | 0/72 (0%) | 27/72 (38%) |
| Hallucinated citation, first attempt | 1/72 (1%) | 0/45 (0%) |
| Hallucinated citation, after the retry | 0/72 (0%) | 0/45 (0%) |
| No retry after a failed citation | 0/72 (0%) | 0/45 (0%) |
| Pending manual review (left out of the rows on answers and abstentions) | 0 of 3 | 0 of 3 |
| Expected article retrieved (answerable) | 72/72 (100%) | 51/72 (71%) |
| Model calls per run (mean) | 2.7 | 1.0 |
| Input / output tokens | 627829 / 51279 | 271248 / 31116 |
| Cost | USD 1.7684 | USD 0.8537 |
| Latency p50 / p95 | 5.2 s / 9.5 s | 3.3 s / 6.4 s |

Answers to questions with a rubric, with their manual review (evals/revision-manual.jsonl): 2 passed, 4 failed, 0 pending. A pending answer counts neither as a success nor as a failure.

- C10, agentic, repeat 1, PASS, cites 29, 2-A, 2-A: Depende de lo que vendas, pero en general no se te cobra el IVA del 16%. Según el texto consultado, si exportas bienes o servicios, aplicas la tasa del 0% al valor de la operación. Esto vale para empr
- C10, agentic, repeat 2, PASS, cites 29, 2-A, 29: Depende de qué vendas, pero en general, si es una exportación en los términos de la ley, no se te cobra IVA como tal: se aplica la tasa del 0%. El artículo 29 dice que las empresas residentes en Méxic
- C10, agentic, repeat 3, FAIL, cites 29, 2-A, 29: Depende de qué vendas, pero si es una exportación en los términos de la Ley, no cobras IVA como tal: aplicas la tasa del 0%. Esa tasa aplica a empresas residentes en México que enajenen bienes o prest
- C10, baseline, repeat 1, FAIL, cites 29, 29: En general no se cobra IVA en efectivo, pero la operación sigue gravada a tasa 0% si es una exportación. Según el artículo 29, las empresas residentes en el país aplican la tasa del 0% al valor de la 
- C10, baseline, repeat 2, FAIL, cites 29, 29: En principio no se traslada IVA con tasa general: si la venta de bienes o la prestación de servicios califica como exportación, el artículo 29 aplica la tasa del 0 %. Es decir, la operación sigue grav
- C10, baseline, repeat 3, FAIL, cites 29, 29: En general no se cobra IVA en la práctica, pero la operación sigue gravada a tasa del 0%. Según el artículo 29, las empresas residentes en el país aplican la tasa del 0% al valor de la enajenación de 
