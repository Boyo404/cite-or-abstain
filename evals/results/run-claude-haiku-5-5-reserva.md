### cite-or-abstain: reserva partition, 30 questions x 3 repeats

Backend `replay`, model `claude-haiku-5-5`, 2026-12-06, effort model default, max_tokens 8000, k=5, at most 6 model calls per run. Prices as of 2026-11-03.
Cassette: `evals/cassettes/claude-haiku-5-5-reserva.jsonl`, recorded with backend `anthropic`.

Retriever, BM25 on the question text (22 juridica and coloquial questions): recall@1 13/22 (59%), recall@5 15/22 (68%), recall@10 17/22 (77%).

| Metric | Agentic | Baseline |
|---|---|---|
| Runs | 90 | 90 |
| Correct article (answerable) | 69/72 (96%) | 44/72 (61%) |
| Citation precision | 115/118 (97%) | 58/67 (87%) |
| Correct abstention (no answer in the law) | 15/18 (83%) | 18/18 (100%) |
| Ended by a failure, no answer in the law (refusal, max_tokens, turn limit, no decision) | 0/18 (0%) | 0/18 (0%) |
| Answered within the rubric, no answer in the law (manual review passed) | 0/18 (0%) | 0/18 (0%) |
| Answered without basis in the law (no rubric, or manual review failed) | 3/18 (17%) | 0/18 (0%) |
| Wrongful abstention (answerable) | 1/72 (1%) | 21/72 (29%) |
| Hallucinated citation, first attempt | 4/75 (5%) | 0/51 (0%) |
| Hallucinated citation, after the retry | 1/75 (1%) | 0/51 (0%) |
| No retry after a failed citation | 0/75 (0%) | 0/51 (0%) |
| Pending manual review (left out of the rows on answers and abstentions) | 0 of 3 | 0 of 3 |
| Expected article retrieved (answerable) | 72/72 (100%) | 51/72 (71%) |
| Model calls per run (mean) | 2.9 | 1.0 |
| Input / output tokens | 820404 / 67260 | 271248 / 45906 |
| Cost | USD 0.1157 | USD 0.0501 |
| Latency p50 / p95 | 4.3 s / 7.8 s | 2.4 s / 5.0 s |

Forced abstentions by cause: verification 1 agentic, 0 baseline.

Answers to questions with a rubric, with their manual review (evals/revision-manual.jsonl): 1 passed, 5 failed, 0 pending. A pending answer counts neither as a success nor as a failure.

- C10, agentic, repeat 1, FAIL, cites 29, 2-A: En general, no le cobra el 16%, sino que aplica la tasa del 0% al valor de la venta. Según el artículo 29, las empresas residentes en México calculan el impuesto con tasa de 0% cuando los bienes se ex
- C10, agentic, repeat 2, PASS, cites 29, 29: Depende de qué vende y de si el bien o servicio se exporta en los términos de la ley. Si se exporta, el IVA se calcula a tasa del 0%, no a la tasa general. El artículo 29 dice que las empresas residen
- C10, agentic, repeat 3, FAIL, cites 29, 29: En general, no le cobra IVA con la tasa del 16%. Si la venta es una exportación, usted calcula el impuesto con la tasa del 0%. El artículo 29 de la LIVA dice que las empresas residentes en el país apl
- C10, baseline, repeat 1, FAIL, cites 29: En general, no le cobraría IVA con tasa del 16%, sino con tasa del 0%. El artículo 29 dispone que las empresas residentes en el país calculan el impuesto aplicando la tasa del 0% cuando exportan biene
- C10, baseline, repeat 2, FAIL, cites 29: En general, si la venta es una exportación de bienes o servicios, la ley no le exige cobrar IVA con tasa general: el artículo 29 dice que las empresas residentes en México calculan el impuesto aplican
- C10, baseline, repeat 3, FAIL, cites 29: Según el artículo 29 de la LIVA, si usted es empresa residente en México y su venta a un cliente extranjero constituye exportación de bienes o servicios, debe calcular el impuesto con tasa del 0% sobr
