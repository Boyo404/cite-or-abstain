"""Deterministic check of the citations in an answer.

A citation is {"article_id": ..., "quote": ...}. It passes when:
  1. the id, normalized with corpus.normalize_id, is an article of the law;
  2. that article came out of the tools in this conversation (search results,
     get_article, or the baseline context);
  3. the quote has at least MIN_QUOTE_WORDS words or MIN_QUOTE_CHARS
     characters once whitespace is folded ("quote_too_short" otherwise), and
     appears in the article text, comparing with
     runs of whitespace folded to one space. Case, accents and punctuation
     must match: the quote is the law's words, not a paraphrase;
  4. the quote appears in the text of that article the model actually
     received (a snippet, the pages it read, the baseline context). A quote
     that is in the article but not in what the model received is
     "quote_not_in_seen_text": the model cited what it did not read.

An answer passes when it has at least one citation and every citation passes.
"""

import re
from collections import namedtuple

from .corpus import article_text, normalize_id

Verdict = namedtuple("Verdict", "ok problems")

# A quote must carry enough of the law to be checked: "la tasa" or "16%"
# would match almost anywhere. Every derogated article quoted whole
# ("Artículo 13.- (Se deroga).", 26 characters) still passes.
MIN_QUOTE_WORDS = 5
MIN_QUOTE_CHARS = 25

PROBLEMS = (
    "no_citations",
    "malformed",
    "unknown_article",
    "not_retrieved",
    "empty_quote",
    "quote_too_short",
    "quote_not_found",
    "quote_not_in_seen_text",
)


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def verify_citations(citations, articles_by_id, seen_text):
    """Verdict(ok, problems); each problem is {"article_id", "problem"}.

    seen_text maps each article id the tools showed to the list of texts of
    it that the model received (ToolBox.seen_text()).
    """
    problems = []
    if not isinstance(citations, list) or not citations:
        return Verdict(False, [{"article_id": None, "problem": "no_citations"}])
    for cit in citations:
        if (
            not isinstance(cit, dict)
            or not isinstance(cit.get("article_id"), str)
            or not isinstance(cit.get("quote"), str)
        ):
            raw = cit.get("article_id") if isinstance(cit, dict) else None
            problems.append({"article_id": raw if isinstance(raw, str) else None, "problem": "malformed"})
            continue
        raw = cit["article_id"]
        art_id = normalize_id(raw)
        if art_id is None or art_id not in articles_by_id:
            problems.append({"article_id": raw, "problem": "unknown_article"})
            continue
        if art_id not in seen_text:
            problems.append({"article_id": art_id, "problem": "not_retrieved"})
            continue
        quote = squash(cit["quote"])
        if not quote:
            problems.append({"article_id": art_id, "problem": "empty_quote"})
            continue
        if len(quote.split(" ")) < MIN_QUOTE_WORDS and len(quote) < MIN_QUOTE_CHARS:
            problems.append({"article_id": art_id, "problem": "quote_too_short"})
            continue
        if quote not in squash(article_text(articles_by_id[art_id])):
            problems.append({"article_id": art_id, "problem": "quote_not_found"})
        elif not any(quote in squash(piece) for piece in seen_text[art_id]):
            problems.append({"article_id": art_id, "problem": "quote_not_in_seen_text"})
    return Verdict(not problems, problems)


_EXPLAIN = {
    "no_citations": "the answer has no citation",
    "malformed": "each citation needs a string article_id and a string quote",
    "unknown_article": "this article id does not exist in the law",
    "not_retrieved": "this article was not returned by a tool in this conversation",
    "empty_quote": "the quote is empty",
    "quote_too_short": "the quote needs at least %d words or %d characters" % (MIN_QUOTE_WORDS, MIN_QUOTE_CHARS),
    "quote_not_found": "the quote is not in the text of this article; copy it word for word",
    "quote_not_in_seen_text": "the quote is in this article but not in the part you received; read it first",
}


def feedback(verdict):
    """Tool-result text that tells the model what failed, one line per problem."""
    lines = ["Citation check failed:"]
    for p in verdict.problems:
        lines.append("- article %s: %s (%s)" % (p["article_id"], p["problem"], _EXPLAIN[p["problem"]]))
    return "\n".join(lines)
