# cite-or-abstain

Work in progress. An agent that answers questions about the Mexican VAT law (Ley del Impuesto al Valor Agregado) with a quoted, checked article, or abstains.

This first stage has the corpus and the retriever. The agent, the citation verifier and the evaluation come next.

## What is here

- `cite_or_abstain/corpus.py` splits the official text into its 80 articles with canonical ids (`1-A-BIS`, `18-H-QUATER`). It removes page headers and footers, moves reform notes ("Párrafo reformado DOF ...") into metadata, marks the 15 derogated articles and cuts the transitory provisions. It never rewrites the words of the law.
- `cite_or_abstain/bm25.py` is BM25 over the opening text and each fraction of every article; an article takes the score of its best fraction. When a question names an article ("artículo 5o.-A"), that article comes first.
- `data/articles.jsonl` and `data/manifest.json` hold the split law. The manifest records the SHA-256 of the source text and of the official PDF it came from.
- `build_corpus.py` rebuilds `data/` from the text of the official PDF; `--check` fails if the committed files are out of date.
- `scripts/check_leaks.py` scans the tree and the whole git history for personal data, local paths, keys, the wrong commit author and model trailers.

Standard library only. No network and no API key.

## Run

```
python -I -m unittest -v
python -I scripts/check_leaks.py
```

The pre-push hook in `scripts/hooks/` runs the full leak scan, history included, and blocks the push if it finds anything. Enable it once per clone with `git config core.hooksPath scripts/hooks` and set `LEAK_TERMS_FILE` to a private term list kept outside the repo.

To check the corpus against the source text recorded in the manifest (same SHA-256), run:

```
python -I build_corpus.py --text liva.txt --pdf LIVA.pdf --check
```

A fresh extraction of the official PDF with `pdftotext -layout -enc UTF-8` (Xpdf 4.06) gives the same 80 articles with the same words, but typographic quotes and some spacing differ from the source text, so its hashes differ and `--check` reports the files as out of date.

## Limits

- The text is the one in force at the date in the manifest (last reform DOF 12-11-2021). It is not tax advice.
- Paragraphs that follow the last fraction of an article are indexed with that fraction.
- BM25 matches words, not meaning; colloquial questions are expected to be harder. The evaluation will measure it.

## License

MIT. The law itself is not protected by copyright in Mexico (Ley Federal del Derecho de Autor, art. 14, fracción VIII).
