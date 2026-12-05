import importlib.util
import os
import unittest

from cite_or_abstain import corpus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("check_dataset", os.path.join(ROOT, "evals", "check_dataset.py"))
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)

ARTICLES = corpus.load_articles()


def row(**kw):
    base = {
        "id": "X01",
        "pregunta": "¿?",
        "tipo": "juridica",
        "articulos_esperados": ["1"],
        "cita_soporte": "la tasa del 16%",
        "particion": "desarrollo",
        "rubrica": "",
    }
    base.update(kw)
    return base


class ValidateTest(unittest.TestCase):
    def errors(self, *rows):
        return check.validate(list(rows), ARTICLES)

    def test_valid_row(self):
        self.assertEqual(self.errors(row()), [])

    def test_quote_must_be_in_the_first_expected_article(self):
        self.assertEqual(len(self.errors(row(cita_soporte="texto que la ley no dice"))), 1)
        errors = self.errors(row(articulos_esperados=["14", "1"]))
        self.assertEqual(errors, ["X01: cita_soporte not found in article 14"])

    def test_ids_must_be_canonical_and_exist(self):
        self.assertIn("not canonical", self.errors(row(articulos_esperados=["18-H BIS"]))[0])
        self.assertIn("not in data/", self.errors(row(articulos_esperados=["99"]))[0])

    def test_derogated_type_matches_the_corpus(self):
        bad = row(tipo="derogado")
        self.assertIn("derogated=False", self.errors(bad)[0])
        good = row(tipo="derogado", articulos_esperados=["13"], cita_soporte="(Se deroga)")
        self.assertEqual(self.errors(good), [])

    def test_no_answer_questions_quote_nothing(self):
        self.assertEqual(self.errors(row(tipo="sin_respuesta", articulos_esperados=[], cita_soporte="")), [])
        self.assertEqual(len(self.errors(row(tipo="sin_respuesta"))), 1)

    def test_misspelled_field_is_reported_not_raised(self):
        bad = row()
        bad["tpo"] = bad.pop("tipo")
        errors = self.errors(bad)
        self.assertIn("X01: field tipo missing or not str", errors)
        self.assertTrue(any("unknown fields" in e for e in errors))

    def test_quote_must_not_be_empty_when_an_article_is_expected(self):
        for tipo, art_id in (("juridica", "1"), ("coloquial", "1"), ("derogado", "13")):
            with self.subTest(tipo=tipo):
                errors = self.errors(row(tipo=tipo, articulos_esperados=[art_id], cita_soporte="  "))
                self.assertEqual(errors, ["X01: empty cita_soporte"])

    def test_duplicates_and_unknown_values(self):
        self.assertIn("duplicate id", self.errors(row(), row())[0])
        self.assertEqual(len(self.errors(row(particion="otra"))), 1)

    @unittest.skipUnless(os.path.exists(check.DATASET), "no dataset")
    def test_committed_dataset_is_valid(self):
        self.assertEqual(check.validate(check.load(), ARTICLES), [])


if __name__ == "__main__":
    unittest.main()
