import hashlib
import os
import re
import unittest

from cite_or_abstain import corpus

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Written by hand from the article headings of the official text, in order.
EXPECTED_IDS = """
1 1-A 1-A-BIS 1-B 1-C 2 2-A 2-B 2-C 2-D 3 4 4-A 4-B 4-C 5 5-A 5-B 5-C 5-D 5-E 5-F
6 7 8 9 10 11 12 13 14 15 16 17 18 18-A 18-B 18-C 18-D 18-E 18-F 18-G 18-H
18-H-BIS 18-H-TER 18-H-QUATER 18-H-QUINTUS 18-I 18-J 18-K 18-L 18-M 19 20 21 22
23 24 25 26 27 28 28-A 29 30 31 32 33 34 35 35-A 35-B 36 37 38 39 40 41 42 43
""".split()

EXPECTED_DEROGATED = "2 2-B 2-C 2-D 4-B 4-C 5-E 13 35 35-A 35-B 36 37 38 40".split()

LEFTOVER = re.compile(
    r"(?:reformad|adicionad|derogad)[ao]s?\s+(?:DOF\s+)?\d{2}-\d{2}-\d{4}"
    r"|Última Reforma DOF|CÁMARA DE DIPUTADOS|Secretaría de Servicios Parlamentarios"
    r"|\b\d+ de 128\b|TRANSITORI|Artículo Primero\.-"
    r"|\b\d{2}-\d{2}-\d{4}\b"
)


class NormalizeIdTest(unittest.TestCase):
    def test_variants(self):
        cases = {
            "Artículo 1o.-A BIS": "1-A-BIS",
            "1o.": "1",
            "2o": "2",
            "art. 5o-a": "5-A",
            "5o.-A": "5-A",
            "18 -J": "18-J",
            "18-H QUÁTER": "18-H-QUATER",
            "18-h quater": "18-H-QUATER",
            "Artículo 18-H QUINTUS.": "18-H-QUINTUS",
            "43": "43",
            "  28-A ": "28-A",
        }
        for raw, expected in cases.items():
            with self.subTest(raw=raw):
                self.assertEqual(corpus.normalize_id(raw), expected)

    def test_rejects_non_ids(self):
        for raw in ("", "fracción IV", "abc", None, "5 y 6"):
            with self.subTest(raw=raw):
                self.assertIsNone(corpus.normalize_id(raw))

    def test_sort_key_follows_the_law(self):
        shuffled = ["18-H-BIS", "1-B", "18-H", "1-A-BIS", "2", "1", "1-A", "18-H-QUINTUS"]
        self.assertEqual(
            sorted(shuffled, key=corpus.id_sort_key),
            ["1", "1-A", "1-A-BIS", "1-B", "2", "18-H", "18-H-BIS", "18-H-QUINTUS"],
        )


class CommittedCorpusTest(unittest.TestCase):
    """Checks on data/articles.jsonl as committed. No source text needed."""

    @classmethod
    def setUpClass(cls):
        cls.articles = corpus.load_articles()
        cls.by_id = {a["id"]: a for a in cls.articles}
        cls.manifest = corpus.load_manifest()

    def test_exactly_the_80_articles_in_order(self):
        self.assertEqual([a["id"] for a in self.articles], EXPECTED_IDS)
        self.assertEqual(len(EXPECTED_IDS), 80)

    def test_derogated_are_marked(self):
        self.assertEqual([a["id"] for a in self.articles if a["derogated"]], EXPECTED_DEROGATED)

    def test_reinstated_articles_are_not_derogated(self):
        # Their reform notes say "Derogado DOF ..." but they were added again.
        for art_id in ("4-A", "28-A", "31"):
            with self.subTest(art_id=art_id):
                self.assertFalse(self.by_id[art_id]["derogated"])
                self.assertTrue(any("Derogado" in n["text"] for n in self.by_id[art_id]["notes"]))

    def test_label_matches_id(self):
        for art in self.articles:
            with self.subTest(art=art["id"]):
                self.assertEqual(corpus.normalize_id(art["label"]), art["id"])
                self.assertTrue(art["paragraphs"][0]["text"].startswith(art["label"]))

    def test_no_notes_headers_or_transitory_text_left(self):
        for art in self.articles:
            for p in art["paragraphs"]:
                with self.subTest(art=art["id"], text=p["text"][:60]):
                    self.assertIsNone(LEFTOVER.search(p["text"]))

    def test_reform_notes_are_metadata(self):
        notes = self.by_id["1"]["notes"]
        self.assertEqual(notes[0], {"after": 0, "kind": "reform", "text": "Párrafo reformado DOF 30-12-1980"})
        editorial = [n for n in self.by_id["32"]["notes"] if n["kind"] == "editorial"]
        self.assertEqual(len(editorial), 1)
        self.assertTrue(editorial[0]["text"].startswith("Nota:"))

    def test_note_continuation_is_not_body(self):
        # Source lines 861-863: the article note wraps onto a block of dates.
        art5 = self.by_id["5"]
        self.assertFalse(art5["paragraphs"][-1]["text"].startswith("30-12-2002"))
        self.assertTrue(any(n["text"].endswith("30-12-2002, 07-06-2005") for n in art5["notes"]))

    def test_last_article_stops_before_transitory_provisions(self):
        last = self.articles[-1]
        self.assertEqual(last["id"], "43")
        self.assertTrue(corpus.article_text(last).endswith("federal."))

    def test_chapters_and_sections(self):
        self.assertEqual(self.by_id["1"]["chapter"], "CAPITULO I. Disposiciones generales")
        self.assertTrue(self.by_id["18-B"]["chapter"].startswith("CAPÍTULO III BIS."))
        self.assertEqual(self.by_id["18-B"]["section"], "Sección I. Disposiciones generales")
        self.assertTrue(self.by_id["18-J"]["section"].startswith("Sección II."))
        self.assertIsNone(self.by_id["19"]["section"])
        kinds = [n["kind"] for n in self.by_id["18-B"]["notes"]]
        self.assertEqual(kinds.count("heading"), 2)

    def test_fraction_index(self):
        fractions = [f for f, _ in corpus.chunks(self.by_id["15"])]
        self.assertEqual(fractions[0], None)
        self.assertEqual(fractions[1:4], ["I", "II", "III"])
        self.assertIn("XVI", fractions)
        text_v = dict(corpus.chunks(self.by_id["5"]))["V"]
        self.assertTrue(text_v.startswith("V."))

    def test_parser_version_names_its_output(self):
        # Every change to the parser output gets a new PARSER_VERSION, and the
        # hash it produces from the source text is registered here.
        outputs = {
            "1": "4d825baa09459a058a3afb5717d30a4bee5fd0e27ab4528fca984df2a4a46e6e",
            "2": "899f2a1a8d50116b4c0d1dede9cf4758cfbc187142876d62e1103d855ce7a3ef",
        }
        self.assertEqual(self.manifest["parser_version"], corpus.PARSER_VERSION)
        self.assertEqual(self.manifest["articles_file"]["sha256"], outputs[corpus.PARSER_VERSION])

    def test_manifest_matches_files(self):
        with open(corpus.ARTICLES_FILE, "rb") as fh:
            data = fh.read()
        self.assertNotIn(b"\r\n", data)
        files = self.manifest["articles_file"]
        self.assertEqual(hashlib.sha256(data).hexdigest(), files["sha256"])
        self.assertEqual(files["count"], 80)
        self.assertEqual(files["derogated"], 15)
        self.assertEqual(self.manifest["last_reform_dof"], "12-11-2021")
        self.assertRegex(self.manifest["anchor_pdf"]["sha256"], r"^[0-9a-f]{64}$")
        for key in ("source_text", "anchor_pdf"):
            self.assertNotIn("/", self.manifest[key]["file"])
            self.assertNotIn("\\", self.manifest[key]["file"])


SYNTHETIC = """\
CÁMARA DE DIPUTADOS DEL H. CONGRESO DE LA UNIÓN  LEY DE PRUEBA
Secretaría General
Secretaría de Servicios Parlamentarios                          Última Reforma DOF 01-01-2020

                 LEY DE PRUEBA
                                   TEXTO VIGENTE
                       Última reforma publicada DOF 01-01-2020

                                   CAPITULO I
                             Disposiciones generales

    Artículo 1o.- Primer párrafo del artículo uno, con acentos: año, señal,
pingüino.

                                                     Párrafo reformado DOF 31-12-1998

    I.- Fracción primera.

    II.- Fracción segunda que sigue en la otra
página sin terminar la frase

                                       1 de 2
\fCÁMARA DE DIPUTADOS DEL H. CONGRESO DE LA UNIÓN  LEY DE PRUEBA
Secretaría General
Secretaría de Servicios Parlamentarios                          Última Reforma DOF 01-01-2020

y aquí termina.

                                   Fracción reformada DOF 01-01-2001, 02-02-2002,

                                                         03-03-2003, 04-04-2004

    Nota: El párrafo anterior es una nota editorial de la Cámara.

    Artículo 1o.-A BIS. (Se deroga).

        Artículo adicionado DOF 31-12-1982. Reformado DOF 26-12-1990,
                    21-11-1991. Derogado DOF 15-12-1995

           CAPÍTULO II BIS
De un capítulo con título

          en dos bloques

                                         Capítulo adicionado DOF 09-12-2019

           Sección I
Disposiciones de la sección

    Artículo 2o.-A. Este artículo fue derogado y adicionado de nuevo.

                       Artículo adicionado DOF 26-12-1990. Derogado DOF 30-12-2002. Adicionado DOF 01-12-2004.

                                                     TRANSITORIOS

    Artículo Primero.- Esto ya no es articulado.
"""


class ParserTest(unittest.TestCase):
    def setUp(self):
        self.result = corpus.parse(SYNTHETIC)
        self.by_id = {a["id"]: a for a in self.result.articles}

    def test_articles_and_cut(self):
        self.assertEqual([a["id"] for a in self.result.articles], ["1", "1-A-BIS", "2-A"])
        self.assertEqual(self.result.last_reform, "01-01-2020")
        self.assertNotIn("Primero", corpus.article_text(self.result.articles[-1]))

    def test_page_break_inside_a_paragraph_is_rejoined(self):
        texts = [p["text"] for p in self.by_id["1"]["paragraphs"]]
        self.assertIn(
            "II.- Fracción segunda que sigue en la otra página sin terminar la frase y aquí termina.",
            texts,
        )
        self.assertEqual(self.result.page_joins, 1)

    def test_text_is_not_rewritten(self):
        first = self.by_id["1"]["paragraphs"][0]["text"]
        self.assertEqual(
            first, "Artículo 1o.- Primer párrafo del artículo uno, con acentos: año, señal, pingüino."
        )

    def test_notes(self):
        notes = self.by_id["1"]["notes"]
        self.assertEqual([n["kind"] for n in notes], ["reform", "reform", "editorial"])
        self.assertEqual(notes[0]["after"], 0)
        # A block with only dates right after a note continues that note.
        self.assertEqual(
            notes[1]["text"], "Fracción reformada DOF 01-01-2001, 02-02-2002, 03-03-2003, 04-04-2004"
        )
        multi = self.by_id["1-A-BIS"]["notes"][0]["text"]
        self.assertTrue(multi.endswith("21-11-1991. Derogado DOF 15-12-1995"))

    def test_derogated_by_body_not_by_note(self):
        self.assertTrue(self.by_id["1-A-BIS"]["derogated"])
        self.assertFalse(self.by_id["2-A"]["derogated"])

    def test_headings(self):
        art = self.by_id["2-A"]
        self.assertEqual(art["chapter"], "CAPÍTULO II BIS. De un capítulo con título en dos bloques")
        self.assertEqual(art["section"], "Sección I. Disposiciones de la sección")
        self.assertEqual([n["kind"] for n in art["notes"]], ["heading", "reform"])

    def test_fractions(self):
        fractions = [p["fraction"] for p in self.by_id["1"]["paragraphs"]]
        self.assertEqual(fractions, [None, "I", "II"])

    def test_every_line_is_accounted_for(self):
        lines = SYNTHETIC.split("\n")
        body = [i for i in range(self.result.body_start, self.result.cut_at) if lines[i].strip()]
        self.assertEqual(sorted(self.result.line_class), body)

    def test_windows_line_endings(self):
        same = corpus.parse(SYNTHETIC.replace("\n", "\r\n"))
        self.assertEqual(
            corpus.dump_articles(same.articles), corpus.dump_articles(self.result.articles)
        )


SOURCE_TEXT = os.environ.get("LIVA_TEXT")


@unittest.skipUnless(SOURCE_TEXT and os.path.exists(SOURCE_TEXT), "set LIVA_TEXT to the source text")
class SourceTextTest(unittest.TestCase):
    """Runs only where the official text is available (not in CI)."""

    @classmethod
    def setUpClass(cls):
        with open(SOURCE_TEXT, "rb") as fh:
            cls.raw = fh.read()
        cls.text = cls.raw.decode("utf-8")
        cls.result = corpus.parse(cls.text)

    def test_source_is_the_one_in_the_manifest(self):
        manifest = corpus.load_manifest()
        self.assertEqual(hashlib.sha256(self.raw).hexdigest(), manifest["source_text"]["sha256"])

    def test_rebuild_matches_committed_data(self):
        with open(corpus.ARTICLES_FILE, encoding="utf-8", newline="") as fh:
            self.assertEqual(corpus.dump_articles(self.result.articles), fh.read())

    def test_heading_count_matches_a_plain_grep(self):
        lines = self.text.replace("\r\n", "\n").split("\n")
        grep = [l for l in lines[: self.result.cut_at] if re.match(r"^\s*Artículo\s+\d", l)]
        self.assertEqual(len(grep), 80)

    def test_every_line_is_accounted_for(self):
        lines = self.text.replace("\r\n", "\n").split("\n")
        body = [i for i in range(self.result.body_start, self.result.cut_at) if lines[i].strip()]
        self.assertEqual(sorted(self.result.line_class), body)


if __name__ == "__main__":
    unittest.main()
