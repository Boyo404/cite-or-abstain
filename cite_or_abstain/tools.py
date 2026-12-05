"""The tools the model can call, their JSON schemas and their execution.

search_law and get_article read the law; answer and abstain end the
conversation and are handled by the agent, not here. Every tool output is a
JSON string with finite numbers only: the BM25 shortcut score (infinity) is
sent as null, with "via": "shortcut".

A ToolBox lives for one conversation. It records in `seen` every article id
its outputs showed the model, and seen_text() returns, per article, the exact
law text the model received: search snippets (without the " [...]" marker),
the character ranges of get_article pages (contiguous pages joined) and the
baseline context. The verifier accepts a quote only if it is in that text.
"""

import json
import math

from .corpus import article_text, chunks, normalize_id

DEFAULT_K = 5
DEFAULT_MAX_CHARS = 6000  # the longest article (5) has about 17,600 characters
DEFAULT_SNIPPET_CHARS = 300

SEARCH_LAW = {
    "name": "search_law",
    "description": (
        "BM25 keyword search over the articles of the Ley del Impuesto al Valor Agregado. "
        "Returns the best articles with the fraction that matched and a short snippet. "
        "Naming an article (\"artículo 5o.-A\") puts it first. Rephrase with the law's own "
        "words if the results do not fit."
    ),
    "input_schema": {
        "type": "object",
        "properties": {"query": {"type": "string", "description": "Search terms, in Spanish."}},
        "required": ["query"],
        "additionalProperties": False,
    },
}

GET_ARTICLE = {
    "name": "get_article",
    "description": (
        "Full text of one article, in pages. Pass next_offset from the previous page to read on. "
        "Derogated articles come with their reform notes."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "article_id": {"type": "string", "description": "Article id, e.g. \"5\", \"1-A\", \"18-H BIS\"."},
            "offset": {"type": "integer", "description": "Character offset to start from (default 0)."},
        },
        "required": ["article_id"],
        "additionalProperties": False,
    },
}

ANSWER = {
    "name": "answer",
    "description": (
        "Final answer, in Spanish, with at least one citation. Each quote must be copied word for "
        "word from an article text returned by the tools in this conversation, with at least 5 words "
        "or 25 characters; it is checked."
    ),
    "input_schema": {
        "type": "object",
        "properties": {
            "answer": {"type": "string"},
            "citations": {
                "type": "array",
                "minItems": 1,
                "items": {
                    "type": "object",
                    "properties": {"article_id": {"type": "string"}, "quote": {"type": "string"}},
                    "required": ["article_id", "quote"],
                    "additionalProperties": False,
                },
            },
        },
        "required": ["answer", "citations"],
        "additionalProperties": False,
    },
}

ABSTAIN = {
    "name": "abstain",
    "description": "Use when the law does not answer the question or the retrieved text does not support an answer.",
    "input_schema": {
        "type": "object",
        "properties": {"reason": {"type": "string"}},
        "required": ["reason"],
        "additionalProperties": False,
    },
}

AGENT_TOOLS = [SEARCH_LAW, GET_ARTICLE, ANSWER, ABSTAIN]
BASELINE_TOOLS = [ANSWER, ABSTAIN]
DECISIONS = ("answer", "abstain")


def _finite(score):
    return round(score, 4) if math.isfinite(score) else None


def _dump(payload):
    return json.dumps(payload, ensure_ascii=False, allow_nan=False)


_MARK = " [...]"


def _cut(text, limit):
    """(law text shown, text sent): the snippet without and with the cut marker."""
    if len(text) <= limit:
        return text, text
    shown = text[:limit].rstrip()
    return shown, shown + _MARK


class ToolBox:
    def __init__(self, articles_by_id, index, k=DEFAULT_K, max_chars=DEFAULT_MAX_CHARS,
                 snippet_chars=DEFAULT_SNIPPET_CHARS):
        self.articles = articles_by_id
        self.index = index
        self.k = k
        self.max_chars = max_chars
        self.snippet_chars = snippet_chars
        self.seen = set()
        self.retrieved = []  # ids in the order the tools first showed them
        self._spans = {}  # id -> [(start, end)] of get_article pages
        self._pieces = {}  # id -> [text] of snippets and baseline context

    def _saw(self, art_id):
        if art_id not in self.seen:
            self.seen.add(art_id)
            self.retrieved.append(art_id)

    def _piece(self, art_id, text):
        pieces = self._pieces.setdefault(art_id, [])
        if text not in pieces:
            pieces.append(text)

    def seen_text(self):
        """{article id: [law text the model received]}, pages first, merged when contiguous."""
        out = {}
        for art_id in self.retrieved:
            texts = []
            spans = sorted(self._spans.get(art_id, []))
            merged = []
            for start, end in spans:
                if merged and start <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], end)
                else:
                    merged.append([start, end])
            if merged:
                full = article_text(self.articles[art_id])
                texts += [full[start:end] for start, end in merged]
            texts += [t for t in self._pieces.get(art_id, []) if t not in texts]
            out[art_id] = texts
        return out

    def call(self, name, payload):
        """(output text, is_error) for search_law and get_article."""
        if not isinstance(payload, dict):
            return "Error: the input must be an object.", True
        if name == "search_law":
            return self.search_law(payload)
        if name == "get_article":
            return self.get_article(payload)
        return "Error: unknown tool %r." % name, True

    def _chunk_text(self, art, fraction):
        for key, text in chunks(art):
            if key == fraction:
                return text
        return chunks(art)[0][1]

    def search_law(self, payload):
        query = payload.get("query")
        if not isinstance(query, str) or not query.strip():
            return "Error: query must be a non-empty string.", True
        results = []
        for hit in self.index.search(query, k=self.k):
            art = self.articles[hit.article_id]
            shown, snippet = _cut(self._chunk_text(art, hit.fraction), self.snippet_chars)
            self._piece(hit.article_id, shown)
            results.append({
                "article_id": hit.article_id,
                "label": art["label"],
                "derogated": art["derogated"],
                "fraction": hit.fraction,
                "via": hit.via,
                "score": _finite(hit.score),
                "snippet": snippet,
            })
            self._saw(hit.article_id)
        return _dump({"query": query, "results": results}), False

    def get_article(self, payload):
        raw = payload.get("article_id")
        art_id = normalize_id(raw) if isinstance(raw, str) else None
        if art_id is None or art_id not in self.articles:
            return "Error: unknown article id %r. Use search_law to find it." % (raw,), True
        offset = payload.get("offset", 0)
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            return "Error: offset must be a non-negative integer.", True
        art = self.articles[art_id]
        full = article_text(art)
        if offset and offset >= len(full):
            return "Error: offset %d is past the end (%d characters)." % (offset, len(full)), True
        end = min(offset + self.max_chars, len(full))
        page = {
            "article_id": art_id,
            "label": art["label"],
            "derogated": art["derogated"],
            "chapter": art.get("chapter"),
            "offset": offset,
            "next_offset": end if end < len(full) else None,
            "total_chars": len(full),
            "text": full[offset:end],
        }
        if art["derogated"]:
            page["notes"] = [n["text"] for n in art.get("notes", [])]
        self._spans.setdefault(art_id, []).append((offset, end))
        self._saw(art_id)
        return _dump(page), False

    def baseline_context(self, question):
        """The one search of the baseline: top k articles, each capped at max_chars.

        Each item is the opening text of the article plus the fraction that
        matched, when that is a different chunk.
        """
        context = []
        for hit in self.index.search(question, k=self.k):
            art = self.articles[hit.article_id]
            parts = chunks(art)
            text = parts[0][1]
            if hit.fraction is not None and hit.fraction != parts[0][0]:
                text += "\n\n" + self._chunk_text(art, hit.fraction)
            context.append({
                "article_id": hit.article_id,
                "label": art["label"],
                "derogated": art["derogated"],
                "fraction": hit.fraction,
                "text": text[: self.max_chars],
            })
            self._piece(hit.article_id, text[: self.max_chars])
            self._saw(hit.article_id)
        return context
