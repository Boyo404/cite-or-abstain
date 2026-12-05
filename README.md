# cite-or-abstain

Work in progress. An agent that answers questions about the Mexican VAT law (Ley del Impuesto al Valor Agregado) with a quoted, checked article, or abstains.

The corpus, the retriever, the agent, the citation verifier and the evaluation harness are in place. No live model run has been recorded yet, so there are no results to report.

## What is here

- `cite_or_abstain/corpus.py` splits the official text into its 80 articles with canonical ids (`1-A-BIS`, `18-H-QUATER`). It removes page headers and footers, moves reform notes ("Párrafo reformado DOF ...") into metadata, marks the 15 derogated articles and cuts the transitory provisions. It never rewrites the words of the law.
- `cite_or_abstain/bm25.py` is BM25 over the opening text and each fraction of every article; an article takes the score of its best fraction. When a question names an article ("artículo 5o.-A"), that article comes first.
- `data/articles.jsonl` and `data/manifest.json` hold the split law. The manifest records the SHA-256 of the source text and of the official PDF it came from.
- `build_corpus.py` rebuilds `data/` from the text of the official PDF; `--check` fails if the committed files are out of date.
- `cite_or_abstain/agent.py` is a manual tool-use loop over the Messages API with four tools: `search_law`, `get_article` (paged, 6,000 characters per page), `answer` (with a verbatim quote per citation) and `abstain`. At most 6 model calls per run. The same file has the baseline: one BM25 search on the question, the top 5 articles in the prompt, the same model and the same verifier.
- `cite_or_abstain/verify.py` checks every citation: the article exists, a tool showed it in this conversation, and the quote appears in its text (whitespace aside). A failed check gives the model one retry; a second failure ends the run as a forced abstention, with the cause recorded.
- `cite_or_abstain/backends/` has three backends: `anthropic` (the official SDK, imported only when used; the key is read only from `ANTHROPIC_API_KEY`), `scripted` (fixed responses for tests and the offline fixture) and `replay` (recorded calls in `evals/cassettes/`, no network).
- `evals/run_eval.py` runs both variants on the evaluation questions and prints a Markdown table: correct article, citation precision, correct and wrongful abstention, hallucinated citations before and after the retry, tokens, cost and latency p50/p95. The held-out partition refuses to run without `--i-know-this-is-holdout`. Prices live in `cite_or_abstain/pricing.py`, with their date.
- `scripts/check_leaks.py` scans the tree and the whole git history for personal data, local paths, keys, the wrong commit author and model trailers.

Standard library only. The tests and the replay need no network and no API key.

## Run

```
python -I -m unittest -v
python -I scripts/check_leaks.py
```

The offline evaluation replays a cassette. Today the only one is `evals/cassettes/scripted-desarrollo.jsonl`, recorded with the scripted stand-in; it tests the pipeline and its numbers say nothing about any model:

```
python -I evals/run_eval.py --backend replay --partition desarrollo --model scripted
```

The live run needs the `anthropic` package and `ANTHROPIC_API_KEY`, and refuses to start without a spending cap:

```
python -I evals/run_eval.py --backend anthropic --partition desarrollo --max-usd 2
```

The pre-push hook in `scripts/hooks/` runs the full leak scan, history included, and blocks the push if it finds anything. Enable it once per clone with `git config core.hooksPath scripts/hooks` and set `LEAK_TERMS_FILE` to a private term list kept outside the repo.

To check the corpus against the source text recorded in the manifest (same SHA-256), run:

```
python -I build_corpus.py --text liva.txt --pdf LIVA.pdf --check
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

## Limits

- The text is the one in force at the date in the manifest (last reform DOF 12-11-2021). It is not tax advice.
- Paragraphs that follow the last fraction of an article are indexed with that fraction.
- BM25 matches words, not meaning; colloquial questions are expected to be harder. The evaluation will measure it.

## License

MIT. The law itself is not protected by copyright in Mexico (Ley Federal del Derecho de Autor, art. 14, fracción VIII).
