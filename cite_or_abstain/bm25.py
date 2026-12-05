"""BM25 retrieval over the articles, standard library only.

The index unit is a chunk: the opening text of an article or one of its
fractions. A query scores every chunk; an article takes the score of its best
chunk, so the result list is per article and says which fraction matched.

Shortcut: when the query names an article ("artículo 5o.-A", "art. 18-J")
and that article exists, it goes first, before any BM25 hit.
"""

import math
import re
from collections import Counter, namedtuple

from .corpus import chunks, fold, id_sort_key, normalize_id

Hit = namedtuple("Hit", "article_id score fraction via")

# Short Spanish stopword list: function words that carry no legal meaning.
STOPWORDS = frozenset(
    """
    a al algo algun alguna algunas alguno algunos ante antes aquel asi aun bajo
    cada como con contra cual cuales cuando de del desde donde dos e el ella
    ellas ello ellos en entre era es esa esas ese eso esos esta estan estas este
    esto estos fue ha han hasta hay la las le les lo los mas me mi mis mucho muy
    ni no nos o otra otras otro otros para pero poco por porque que quien se
    segun ser si sin sino sobre su sus tal tambien tan te tiene tienen todo
    todos tu tus u un una unas uno unos y ya yo
    """.split()
)

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def stem(token):
    """Very light plural folding: "servicios" -> "servicio", "bienes" -> "bien"."""
    if len(token) > 4 and token.endswith("es") and token[-3] in "lrndzjs":
        return token[:-2]
    if len(token) > 3 and token.endswith("s"):
        return token[:-1]
    return token


def tokenize(text):
    return [stem(t) for t in _TOKEN_RE.findall(fold(text)) if t not in STOPWORDS]


# "artículo 5o.-A", "art. 18-H bis", "artículos 2o-A", "art 32"
_MENTION_RE = re.compile(
    r"\bart(?:[ií]culos?|s?\.)?\s*"
    r"(\d+\s*(?:o|º|°)?\s*\.?"
    r"(?:\s*-\s*[a-z](?![a-záéíóúñ]))?"
    r"(?:\s*\.?\s*-?\s*(?:bis|ter|qu[aá]ter|quintus|quinquies|sexies)\b)?)",
    re.IGNORECASE,
)


# Another law or regulation named right after the article: "artículo 9 de la
# LISR", "del Reglamento", "del Código Fiscal". Matched on folded text. "Ley del
# IVA", "Ley del Impuesto al Valor Agregado", "LIVA" and "esta Ley" do not count.
_OTHER_LAW_RE = re.compile(
    r"\b(?:lisr|cff|lieps|lfd|cpeum|rmf|rlisr|rliva|rcff|reglamento|codigo|constitucion|miscelanea"
    r"|ley(?!\s+del?\s+(?:iva|impuesto\s+al\s+valor))\s+(?:del?|federal|general|sobre|aduanera|organica))\b"
)


def mentioned_articles(query):
    """Canonical ids of the VAT law that the query names, in order, without repeats.

    A mention followed by the name of another law or regulation is skipped:
    "artículo 9 de la LISR" is not article 9 of this law.
    """
    out = []
    mentions = list(_MENTION_RE.finditer(query))
    for n, m in enumerate(mentions):
        end = mentions[n + 1].start() if n + 1 < len(mentions) else len(query)
        tail = fold(query[m.end():min(end, m.end() + 80)])
        if _OTHER_LAW_RE.search(tail):
            continue
        art_id = normalize_id(m.group(1))
        if art_id and art_id not in out:
            out.append(art_id)
    return out


class BM25Index:
    def __init__(self, articles, k1=1.5, b=0.75):
        self.k1 = k1
        self.b = b
        self.ids = set()
        self.order = {}
        self.units = []  # (article_id, fraction, Counter, length)
        for position, art in enumerate(articles):
            self.ids.add(art["id"])
            self.order[art["id"]] = position
            for fraction, text in chunks(art):
                tf = Counter(tokenize(text))
                self.units.append((art["id"], fraction, tf, sum(tf.values())))
        n = len(self.units)
        self.avgdl = (sum(u[3] for u in self.units) / n) if n else 0.0
        df = Counter()
        for _, _, tf, _ in self.units:
            df.update(tf.keys())
        # BM25 idf with the +1 that keeps it positive (Lucene variant).
        self.idf = {t: math.log(1 + (n - d + 0.5) / (d + 0.5)) for t, d in df.items()}

    def _score(self, terms, tf, length):
        score = 0.0
        norm = self.k1 * (1 - self.b + self.b * length / self.avgdl) if self.avgdl else self.k1
        for t in terms:
            f = tf.get(t)
            if f:
                score += self.idf[t] * f * (self.k1 + 1) / (f + norm)
        return score

    def search(self, query, k=5, shortcut=True):
        """Top k articles for the query, best first.

        Ties are broken by the order of the articles in the law, so the same
        query always returns the same list.
        """
        hits = []
        seen = set()
        if shortcut:
            for art_id in mentioned_articles(query):
                if art_id in self.ids and len(hits) < k:
                    hits.append(Hit(art_id, float("inf"), None, "shortcut"))
                    seen.add(art_id)
        terms = set(tokenize(query))
        best = {}
        if terms:
            for art_id, fraction, tf, length in self.units:
                s = self._score(terms, tf, length)
                if s > 0 and (art_id not in best or s > best[art_id][0]):
                    best[art_id] = (s, fraction)
        ranked = sorted(best.items(), key=lambda kv: (-kv[1][0], self.order[kv[0]]))
        for art_id, (s, fraction) in ranked:
            if len(hits) >= k:
                break
            if art_id not in seen:
                hits.append(Hit(art_id, s, fraction, "bm25"))
                seen.add(art_id)
        return hits


def sorted_ids(ids):
    return sorted(ids, key=id_sort_key)
