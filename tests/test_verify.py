import unittest

from cite_or_abstain import corpus, verify

ARTICLES = {a["id"]: a for a in corpus.load_articles()}
QUOTE_1 = "la tasa del 16%"
QUOTE_13 = "(Se deroga)"


def cite(article_id, quote):
    return {"article_id": article_id, "quote": quote}


def seen_whole(*ids):
    """As if the tools had shown each of these articles in full."""
    return {i: [corpus.article_text(ARTICLES[i])] for i in ids}


class VerifyTest(unittest.TestCase):
    def check(self, citations, seen=("1", "13", "5-A")):
        seen_text = seen if isinstance(seen, dict) else seen_whole(*seen)
        return verify.verify_citations(citations, ARTICLES, seen_text)

    def problems(self, citations, seen=("1", "13", "5-A")):
        return [p["problem"] for p in self.check(citations, seen).problems]

    def test_quote_must_be_in_the_text_the_model_received(self):
        opening = {"1": ["Artículo 1o.- Están obligadas al pago del impuesto al valor agregado"]}
        self.assertTrue(self.check([cite("1", "obligadas al pago del impuesto")], seen=opening).ok)
        # In the article, but the model never received that part.
        self.assertEqual(self.problems([cite("1", "aplicando a los valores que señala esta Ley")], seen=opening),
                         ["quote_not_in_seen_text"])
        # Not in the article at all is still quote_not_found.
        self.assertEqual(self.problems([cite("1", "texto que la ley no dice")], seen=opening), ["quote_not_found"])

    def test_seen_pieces_are_matched_one_by_one(self):
        pieces = {"1": ["Están obligadas al pago", "I.- Enajenen bienes."]}
        self.assertTrue(self.check([cite("1", "I.- Enajenen bienes.")], seen=pieces).ok)
        self.assertEqual(self.problems([cite("1", "al pago I.- Enajenen")], seen=pieces), ["quote_not_found"])

    def test_good_citation(self):
        verdict = self.check([cite("1", QUOTE_1)])
        self.assertTrue(verdict.ok)
        self.assertEqual(verdict.problems, [])

    def test_ids_are_normalized(self):
        for raw in ("1o.", "Artículo 1o", "art. 1", " 1 "):
            with self.subTest(raw=raw):
                self.assertTrue(self.check([cite(raw, QUOTE_1)]).ok)
        self.assertTrue(self.check([cite("5o.-A", "Cuando el contribuyente haya efectuado")], seen=("5-A",)).ok)

    def test_derogated_article_can_be_cited(self):
        self.assertTrue(self.check([cite("13", QUOTE_13)]).ok)

    def test_unknown_article(self):
        self.assertEqual(self.problems([cite("99", QUOTE_1)]), ["unknown_article"])
        self.assertEqual(self.problems([cite("tasa", QUOTE_1)]), ["unknown_article"])

    def test_article_must_have_come_from_the_tools(self):
        self.assertEqual(self.problems([cite("1", QUOTE_1)], seen=("13",)), ["not_retrieved"])

    def test_quote_must_be_in_that_article(self):
        self.assertEqual(self.problems([cite("1", "texto que la ley no dice")]), ["quote_not_found"])
        # A real quote from another article does not count for this one.
        self.assertEqual(self.problems([cite("13", QUOTE_1)]), ["quote_not_found"])

    def test_whitespace_is_normalized_but_words_are_not(self):
        self.assertTrue(self.check([cite("1", "la  tasa\ndel\t16%")]).ok)
        self.assertEqual(self.problems([cite("1", "la tasa del 16 %")]), ["quote_not_found"])
        self.assertEqual(self.problems([cite("1", "La Tasa Del 16%")]), ["quote_not_found"])

    def test_empty_quote_fails(self):
        for quote in ("", "   ", "\n"):
            with self.subTest(quote=quote):
                self.assertEqual(self.problems([cite("1", quote)]), ["empty_quote"])

    def test_no_citations_fails(self):
        self.assertEqual(self.problems([]), ["no_citations"])

    def test_malformed_citation(self):
        self.assertEqual(self.problems([{"article_id": "1"}]), ["malformed"])
        self.assertEqual(self.problems(["1"]), ["malformed"])
        self.assertEqual(self.problems(None), ["no_citations"])

    def test_every_citation_counts(self):
        verdict = self.check([cite("1", QUOTE_1), cite("13", "no está")])
        self.assertFalse(verdict.ok)
        self.assertEqual([p["article_id"] for p in verdict.problems], ["13"])

    def test_feedback_names_each_problem(self):
        text = verify.feedback(self.check([cite("99", "x"), cite("1", "no está")]))
        self.assertIn("99", text)
        self.assertIn("quote_not_found", text)


if __name__ == "__main__":
    unittest.main()
