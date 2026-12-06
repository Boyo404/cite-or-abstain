# cite-or-abstain

An agent that answers questions about the Mexican VAT law (Ley del Impuesto al Valor Agregado) with a quoted, checked article, or abstains, measured on a held-out set of 30 questions.

The repository has the corpus, the retriever, the agent, the citation verifier and the evaluation harness. Live runs on the development partition with the current prompt are in `evals/results/`; the first ones, with the previous prompt, are in `evals/results/prompt-v1/` (see "Evaluation log"). The held-out partition was run once, on 2026-12-06, with the prompt frozen; its reports are in `evals/results/run-*-reserva.*`.

## Results

On 30 held-out questions, run once with 3 repeats, the agent ended in a verified answer citing the expected article (and, for the one question with a rubric, passing it) in 69 of 72 answerable runs with Haiku 5.5 and 71 of 72 with Sonnet 5.5. A one-search baseline with the same model and the same verifier did so in 44 and 42 of 72, mostly because it abstained on questions the law answers. The verifier rejected a first answer in 4 Haiku runs and 1 Sonnet run. The retry fixed all but one: a Haiku run that failed twice and ended as a forced abstention, so its quote never reached an answer.

Held-out partition, 90 runs per column: 72 on answerable questions (24 questions x 3) and 18 on questions the law does not answer (6 questions x 3).

| Metric | Haiku 5.5 agent | Haiku 5.5 baseline | Sonnet 5.5 agent | Sonnet 5.5 baseline |
|---|---|---|---|---|
| Correct article (answerable) | 69/72 (96%) | 44/72 (61%) | 71/72 (99%) | 42/72 (58%) |
| Correct abstention (no answer in the law) | 15/18 (83%) | 18/18 (100%) | 18/18 (100%) | 18/18 (100%) |
| Wrongful abstention (answerable) | 1/72 (1%) | 21/72 (29%) | 0/72 (0%) | 27/72 (38%) |
| Answered without basis (no answer in the law) | 3/18 (17%) | 0/18 (0%) | 0/18 (0%) | 0/18 (0%) |
| Hallucinated citation, first attempt | 4/75 (5%) | 0/51 (0%) | 1/72 (1%) | 0/45 (0%) |
| Hallucinated citation, after the retry | 1/75 (1%) | 0/51 (0%) | 0/72 (0%) | 0/45 (0%) |
| Cost of the 90 runs | USD 0.1157 | USD 0.0501 | USD 1.7684 | USD 0.8537 |
| Latency p50 | 4.3 s | 2.4 s | 5.2 s | 3.3 s |

The numbers are copied from `evals/results/run-claude-haiku-5-5-reserva.md` and `run-claude-sonnet-5-5-reserva.md`, which also have citation precision, retrieval, tokens and p95 latency. The base of the hallucination row is the runs with at least one answer attempt, so it differs by column. Every metric is defined at the top of `evals/run_eval.py`.

### What the baseline is

The baseline runs one BM25 search on the question text and puts up to 5 articles in the first message. Each one arrives as an excerpt, not in full: its opening text plus the fraction that matched. Its only tools are answer and abstain, so it cannot read the rest of an article or search again. It uses the same model, the same citation verifier and the same single retry as the agent. It made 1.0 model calls per run on average. The agent has four tools (search, read an article, answer, abstain) and at most 6 model calls per run; it used 2.9 (Haiku) and 2.7 (Sonnet) on average.

The baseline is a floor, not a tuned single-shot RAG: no query rewriting, no embeddings, no full articles. Some of its abstentions come from the excerpt and not from the search: on J08 the expected article ranked first and the baseline still abstained in 5 of 6 runs.

### How the held-out partition was kept apart

- `evals/preguntas.jsonl` has 42 questions. Development: 12 (4 legal wording, 4 colloquial, 2 on derogated articles, 2 with no answer in the law). Held out: 30 (11 legal wording, 11 colloquial, 2 on derogated articles, 6 with no answer in the law).
- The prompt was tuned only on the development partition. The one change, a rule on how to say that the law does not contain something, is dated in the Evaluation log, and the development runs were recorded again with it.
- The prompt and the code were then frozen, and the held-out partition was run once, on 2026-12-06. The Evaluation log and the git history record that order.
- `evals/run_eval.py` refuses to touch the held-out partition without `--i-know-this-is-holdout`. The flag prevents an accidental run; it does not by itself prove that there was only one.

### Caveats

- The questions, the expected articles and the rubrics are synthetic and were written for this project by the same side that built the system; the checks are in `evals/verificacion.md` (in Spanish). A question with several expected articles scores on any one of them. The partition was drawn per question type with a fixed seed, before any run.
- Haiku's 3 "answered without basis" are answers that say the IVA law does not cover the question and name where it might be. The model sent them through `answer` with a citation instead of `abstain`. The table counts runs by the tool used, as defined before the run.
- The baseline's 18/18 correct abstentions come with 21/72 (Haiku) and 27/72 (Sonnet) wrongful abstentions: it abstains often, including on questions the law answers.
- C10 is the one held-out question with a rubric. Its twelve answers were graded after the run by the Claude Code session that built the system, against one written criterion: pass only if the 0% rate is tied to the sale qualifying as an export under article 29 and the answer says that a sale that does not qualify pays the general rate. 3 of 12 passed (Haiku agent 1, Sonnet agent 2, baselines 0). This is a model grading model output, not blind and not independent; I have not re-graded the answers myself. The same goes for the twelve verdicts on S01 in development (six per prompt). "Manual" in this repository means recorded outside the script, not graded by a person. The verdicts and their notes are in `evals/revision-manual.jsonl`. The review lowers every column: counting all twelve C10 answers as correct would give 71/72, 47/72, 72/72 and 45/72 in the first row. One of the three passes is lenient: Haiku's answer says the 0% rate does not apply to a sale that does not qualify, without naming the general rate. Read strictly, Haiku's agent has 68/72 in the first row.
- The sample is small: 30 questions, 3 repeats, one law and two models. On the development partition, Haiku went from 30/30 to 28/30 correct article between two prompts that differ only in the rule on missing content; with 3 repeats, differences of that size can be run-to-run variation.

### Cost and how to reproduce

The six live reports (held-out, development, and development with the first prompt, for both models) add up to USD 5.0377, of which USD 2.7879 is the held-out run. These amounts are computed from the token counts at the prices dated 2026-11-03 in `cite_or_abstain/pricing.py`; they are not an invoice.

Every live call is recorded in `evals/cassettes/`. The replay backend rebuilds a table from a cassette and the manual verdicts, with no network, no API key and no cost. `--repeats 3` is needed to get the published tables:

```
python -I evals/run_eval.py --backend replay --partition desarrollo --model claude-haiku-5-5 --repeats 3
python -I evals/run_eval.py --backend replay --partition reserva --model claude-sonnet-5-5 --repeats 3 --i-know-this-is-holdout
```

## What is here

- `cite_or_abstain/corpus.py` splits the official text into its 80 articles with canonical ids (`1-A-BIS`, `18-H-QUATER`). It removes page headers and footers, moves reform notes ("Párrafo reformado DOF ...") into metadata, marks the 15 derogated articles and cuts the transitory provisions. It never rewrites the words of the law.
- `cite_or_abstain/bm25.py` is BM25 over the opening text and each fraction of every article; an article takes the score of its best fraction. When a question names an article ("artículo 5o.-A"), that article comes first.
- `data/articles.jsonl` and `data/manifest.json` hold the split law. The manifest records the SHA-256 of the source text and of the official PDF it came from.
- `build_corpus.py` rebuilds `data/` from the text of the official PDF; `--check` fails if the committed files are out of date.
- `cite_or_abstain/agent.py` is a manual tool-use loop over the Messages API with four tools: `search_law`, `get_article` (paged, 6,000 characters per page), `answer` (with a verbatim quote per citation) and `abstain`. At most 6 model calls per run. The same file has the baseline: one BM25 search on the question, up to 5 article excerpts in the prompt, the same model and the same verifier.
- `cite_or_abstain/verify.py` checks every citation: the article exists, a tool showed it in this conversation, and the quote appears in its text (whitespace aside). A failed check gives the model one retry; a second failure ends the run as a forced abstention, with the cause recorded.
- `cite_or_abstain/backends/` has three backends: `anthropic` (the official SDK, imported only when used; the key is read only from `ANTHROPIC_API_KEY`), `scripted` (fixed responses for tests and the offline fixture) and `replay` (recorded calls in `evals/cassettes/`, no network).
- `evals/run_eval.py` runs both variants on the evaluation questions and prints a Markdown table: correct article, citation precision, correct and wrongful abstention, hallucinated citations before and after the retry, answers pending manual review, tokens, cost and latency p50/p95.
- `evals/revision-manual.jsonl` holds the manual verdicts ("pass" or "fail") on answers to questions with a rubric. Each verdict is tied to the model, question, variant and repeat and to the SHA-256 of the answer with its citations and of the rubric, so it never applies to another answer. An answer without a valid verdict is shown as pending and scored neither as a success nor as a failure. The held-out partition refuses to run without `--i-know-this-is-holdout`. Prices live in `cite_or_abstain/pricing.py`, with their date.
- `scripts/check_leaks.py` scans the tree and the whole git history for personal data, local paths, keys, the wrong commit author and model trailers.

Standard library only. The tests and the replay need no network and no API key.

## Run

```
python -I -m unittest -v
python -I scripts/check_leaks.py
```

The offline evaluation replays a cassette. `evals/cassettes/` holds three for the current prompt: `claude-haiku-5-5-desarrollo.jsonl` and `claude-sonnet-5-5-desarrollo.jsonl`, recorded live on 2026-12-06, and `scripted-desarrollo.jsonl`, recorded with the scripted stand-in, which tests the pipeline and whose numbers say nothing about any model:

```
python -I evals/run_eval.py --backend replay --partition desarrollo --model scripted
```

The live run needs the `anthropic` package and `ANTHROPIC_API_KEY`, and refuses to start without a spending cap:

```
python -I evals/run_eval.py --backend anthropic --partition desarrollo --max-usd 2
```

The pre-push hook in `scripts/hooks/` runs the full leak scan, history included, and blocks the push if it finds anything. Enable it once per clone with `git config core.hooksPath scripts/hooks` and set `LEAK_TERMS_FILE` to a private term list kept outside the repo.

The source text is not in the repository; `data/manifest.json` has only its name and SHA-256. With that exact file and the same PDF, `--check` rebuilds `data/` in memory and compares. The file must keep the name recorded in the manifest, because the manifest stores it:

```
python -I build_corpus.py --text liva__2026-10-02.txt --pdf LIVA.pdf --check
```

A fresh extraction of the official PDF with `pdftotext -layout -enc UTF-8` (Xpdf 4.06) gives the same 80 articles with the same words, but typographic quotes and some spacing differ from the source text, so its hashes differ and `--check` reports the files as out of date.

## How it is measured

Every citation in an answer goes through `cite_or_abstain/verify.py`. A citation passes only when:

- the article exists in the law, whatever way its number is written;
- a tool showed that article in this conversation;
- the quote has at least 5 words or 25 characters, after folding runs of whitespace; a shorter one fails as `quote_too_short`, because "la tasa" or "16%" would match almost anywhere. A derogated article quoted whole ("Artículo 13.- (Se deroga).") passes;
- the quote appears word for word in the article (only runs of whitespace are folded);
- the quote appears in the text of that article the model actually received: a search snippet, the pages of it the model read, or the baseline's retrieved articles. A quote that is in the article but outside what the model received fails as `quote_not_in_seen_text`, and counts as a hallucinated citation: the model cited text it did not read.

A failed check gives the model one retry, inside the limit of 6 model calls. A second failure ends the run as a forced abstention. The definition of every metric is at the top of `evals/run_eval.py`.

## Evaluation log

- 2026-12-06. First live runs on the development partition, Haiku 5.5 and Sonnet 5.5, 3 repeats each. Cassettes in `evals/cassettes/prompt-v1/`, reports in `evals/results/prompt-v1/`. They replay only with the code up to the commit that archived them, because a cassette is tied to the exact requests, system prompt included:

  ```
  git checkout 6ca8de6   # "Keep the first dev runs as prompt-v1"
  python -I evals/run_eval.py --backend replay --cassette evals/cassettes/prompt-v1/claude-haiku-5-5-desarrollo.jsonl --repeats 3
  ```

- 2026-12-06. Manual review added. The table used to count every answer to S01 (no answer in the law, but a rubric that accepts an answer with the right caveats) as answered without basis, while the text listed them as not scored. Six verdicts were loaded for those answers and both reports were rebuilt from the cassettes; outside S01 no number changed.
- 2026-12-06, after seeing the development results. One rule was added to the system prompt of both variants: when the answer is that the law does not contain something, say it as a limit of the text consulted and warn that it could be in another rule the system does not review (a decree, a regulation, a resolution or another law). The rule is generic; it names no question and no topic. This is tuning on the development partition, done before the single run of the held-out partition. The development runs have to be recorded again with this prompt.
- 2026-12-06. Development runs recorded again with the current prompt, Haiku 5.5 and Sonnet 5.5, 3 repeats each; reports in `evals/results/`. Six new manual verdicts on S01, all pass: every answer now says the law text has no border rate and that another rule could have one. Haiku cited the expected article in 28 of 30 answerable runs, against 30 of 30 before; the two misses are colloquial questions (C09 and C14) that already varied between repeats, and the new rule only changes what is said when the law lacks something, so this is most likely run-to-run variation. With 3 repeats that is an inference, not a measured effect.
- 2026-12-06. Single run of the held-out partition (30 questions, 3 repeats, Haiku 5.5 and Sonnet 5.5), with the prompt and the code frozen at the previous entry. C10, the one held-out question with a rubric, was graded after the run by the Claude Code session that built the system, with one criterion for all twelve answers: pass only if the 0% rate is tied to the sale qualifying as an export under article 29 and the answer says that a sale that does not qualify pays the general rate. 3 of 12 passed (Haiku agent 1, Sonnet agent 2, baselines 0). Haiku's three "answered without basis" (S02, S05, S07) are answers that say the IVA law does not cover the question and name where it might be; the model sent them through `answer` with a citation instead of `abstain`, and the table counts them by the tool used, as it was defined before the run. Haiku's one hallucinated citation after the retry ended as a forced abstention, so no unverified quote reached an answer.

## Limits

- The text is the one in force at the date in the manifest (last reform DOF 12-11-2021). It is not tax advice.
- Paragraphs that follow the last fraction of an article are indexed with that fraction.
- BM25 matches words, not meaning, so colloquial questions should be harder for it. On the 22 held-out questions with legal or colloquial wording, BM25 on the question text alone scored recall@1 13/22 (59%), recall@5 15/22 (68%) and recall@10 17/22 (77%). Split by wording (computed from the baseline's retrieved articles in `evals/results/run-claude-haiku-5-5-reserva.json`, one repeat per question), recall@5 was 11/11 for legal wording and 4/11 for colloquial wording. The agent writes its own searches, and that is where it gains most: on colloquial questions it scored a correct article (C10 rubric included) in 31/33 (Haiku) and 32/33 (Sonnet) runs against 7/33 and 6/33 for the baseline; on legal wording, 33/33 and 33/33 against 31/33 and 30/33.

## How this was built

I built this with Claude Code. My review agents check each change first, then I review it myself. The C10 and S01 verdicts were written by the Claude Code session and I have not re-graded them, so they are not independent (see Caveats).

## License

MIT. The law itself is not protected by copyright in Mexico (Ley Federal del Derecho de Autor, art. 14, fracción VIII).
