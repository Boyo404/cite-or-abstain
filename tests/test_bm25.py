import unittest

from cite_or_abstain import bm25, corpus


def art(art_id, *paragraphs):
    """Tiny article for unit tests: paragraphs are (fraction, text)."""
    return {
        "id": art_id,
        "label": "Artículo " + art_id,
        "derogated": False,
        "paragraphs": [{"fraction": f, "text": t} for f, t in paragraphs],
        "notes": [],
    }


TOY = [
    art("1", (None, "Artículo 1. Están obligadas al pago del impuesto las personas físicas.")),
    art(
        "2-A",
        (None, "Artículo 2-A. Se aplica la tasa del 0% a lo siguiente:"),
        ("I", "I. La enajenación de animales y vegetales no industrializados."),
        ("II", "II. La enajenación de medicinas de patente y productos destinados a la alimentación."),
    ),
    art("5", (None, "Artículo 5. Para que sea acreditable el impuesto deberán reunirse los requisitos.")),
    art("5-A", (None, "Artículo 5-A. Cuando el contribuyente haya efectuado el acreditamiento.")),
    art("18-H-BIS", (None, "Artículo 18-H BIS. El incumplimiento de las obligaciones digitales.")),
]


class TokenizeTest(unittest.TestCase):
    def test_accents_case_stopwords_plurals(self):
        self.assertEqual(bm25.tokenize("La ENAJENACIÓN de los Bienes"), ["enajenacion", "bien"])
        self.assertEqual(bm25.tokenize("servicios"), ["servicio"])
        self.assertEqual(bm25.tokenize(""), [])


class MentionTest(unittest.TestCase):
    def test_mentions(self):
        cases = {
            "¿Qué dice el artículo 5o.-A?": ["5-A"],
            "art. 18-H bis y el art 2o-A": ["18-H-BIS", "2-A"],
            "Artículo 18-H QUÁTER, fracción II": ["18-H-QUATER"],
            "el artículo 5o. fracción V": ["5"],
            "arte moderno 5": [],
            # Other laws: no shortcut into the VAT law.
            "¿Qué dice el artículo 9 de la LISR?": [],
            "artículo 5o. del Reglamento de la Ley del IVA": [],
            "artículo 17-A del Código Fiscal de la Federación": [],
            "art. 29 del CFF y el artículo 32 de la LIVA": ["32"],
            "artículo 2o.-A de la Ley del Impuesto al Valor Agregado": ["2-A"],
            "artículo 1o.-A de esta Ley": ["1-A"],
            "sin artículo": [],
        }
        for query, expected in cases.items():
            with self.subTest(query=query):
                self.assertEqual(bm25.mentioned_articles(query), expected)


class ToyIndexTest(unittest.TestCase):
    def setUp(self):
        self.index = bm25.BM25Index(TOY)

    def test_shortcut_takes_the_longest_match(self):
        hits = self.index.search("¿qué dice el artículo 5o.-A?", k=3)
        self.assertEqual(hits[0].article_id, "5-A")
        self.assertEqual(hits[0].via, "shortcut")

    def test_shortcut_ignores_articles_that_do_not_exist(self):
        hits = self.index.search("artículo 99 tasa del 0%", k=3)
        self.assertTrue(all(h.via == "bm25" for h in hits))
        self.assertEqual(hits[0].article_id, "2-A")

    def test_hit_reports_the_fraction(self):
        hits = self.index.search("medicinas de patente", k=1)
        self.assertEqual((hits[0].article_id, hits[0].fraction), ("2-A", "II"))

    def test_one_hit_per_article_and_k(self):
        hits = self.index.search("enajenación tasa", k=10)
        ids = [h.article_id for h in hits]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertLessEqual(len(self.index.search("impuesto", k=2)), 2)

    def test_no_terms_no_hits(self):
        self.assertEqual(self.index.search("de la el", k=5), [])

    def test_shortcut_can_be_turned_off(self):
        hits = self.index.search("artículo 5o.-A", k=5, shortcut=False)
        self.assertTrue(all(h.via == "bm25" for h in hits))

    def test_deterministic(self):
        self.assertEqual(self.index.search("impuesto", k=5), self.index.search("impuesto", k=5))


class RealCorpusSmokeTest(unittest.TestCase):
    """Sanity checks on the committed corpus. Not the evaluation set."""

    @classmethod
    def setUpClass(cls):
        cls.index = bm25.BM25Index(corpus.load_articles())

    def top(self, query, k=5):
        return [h.article_id for h in self.index.search(query, k=k)]

    def test_named_article_comes_first(self):
        self.assertEqual(self.top("artículo 18-J fracción II")[0], "18-J")
        self.assertEqual(self.top("Art. 1o.-A BIS")[0], "1-A-BIS")

    def test_derogated_article_is_reachable_by_name(self):
        self.assertEqual(self.top("¿sigue vigente el artículo 5o.-E?")[0], "5-E")

    def test_plain_legal_queries(self):
        self.assertIn("2-A", self.top("tasa del 0% enajenación de alimentos"))
        self.assertIn("5", self.top("requisitos para que sea acreditable el impuesto"))
        self.assertIn("18-D", self.top("servicios digitales residentes en el extranjero sin establecimiento"))
        self.assertIn("20", self.top("uso o goce temporal de casa habitación exento"))


if __name__ == "__main__":
    unittest.main()
