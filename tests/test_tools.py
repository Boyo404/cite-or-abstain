import json
import unittest

from cite_or_abstain import bm25, corpus, tools

ARTICLES = corpus.load_articles()
BY_ID = {a["id"]: a for a in ARTICLES}
INDEX = bm25.BM25Index(ARTICLES)


def box(**kw):
    return tools.ToolBox(BY_ID, INDEX, **kw)


def strict_json(text):
    """json.loads that refuses NaN and Infinity, like the cassette writer."""
    def no_constants(name):
        raise ValueError("non-finite number in tool output: " + name)
    return json.loads(text, parse_constant=no_constants)


class SearchLawTest(unittest.TestCase):
    def test_shortcut_score_is_not_infinity(self):
        out, is_error = box().call("search_law", {"query": "¿Qué dice el artículo 5o.-A?"})
        self.assertFalse(is_error)
        hits = strict_json(out)["results"]
        self.assertEqual(hits[0]["article_id"], "5-A")
        self.assertEqual(hits[0]["via"], "shortcut")
        self.assertIsNone(hits[0]["score"])

    def test_k_and_snippets(self):
        b = box(k=3, snippet_chars=50)
        out, _ = b.call("search_law", {"query": "tasa del 0% medicinas de patente"})
        hits = strict_json(out)["results"]
        self.assertEqual(len(hits), 3)
        for hit in hits:
            self.assertLessEqual(len(hit["snippet"]), 51 + len(" [...]"))
            self.assertIn(hit["article_id"], BY_ID)
        self.assertEqual(b.seen, {h["article_id"] for h in hits})

    def test_seen_text_is_the_snippet_without_the_marker(self):
        b = box(k=1, snippet_chars=40)
        hit = strict_json(b.call("search_law", {"query": "artículo 1o."})[0])["results"][0]
        self.assertTrue(hit["snippet"].endswith(" [...]"))
        self.assertEqual(b.seen_text(), {"1": [hit["snippet"][: -len(" [...]")]]})

    def test_no_hits_is_not_an_error(self):
        out, is_error = box().call("search_law", {"query": "de la el"})
        self.assertFalse(is_error)
        self.assertEqual(strict_json(out)["results"], [])

    def test_bad_input(self):
        for payload in ({}, {"query": ""}, {"query": 5}, None):
            with self.subTest(payload=payload):
                out, is_error = box().call("search_law", payload)
                self.assertTrue(is_error)


class GetArticleTest(unittest.TestCase):
    def test_long_article_is_paged(self):
        b = box(max_chars=6000)
        full = corpus.article_text(BY_ID["5"])
        self.assertGreater(len(full), 17000)
        pages, offset = [], 0
        while offset is not None:
            out, is_error = b.call("get_article", {"article_id": "5o.", "offset": offset})
            self.assertFalse(is_error)
            page = strict_json(out)
            self.assertLessEqual(len(page["text"]), 6000)
            self.assertEqual(page["total_chars"], len(full))
            pages.append(page["text"])
            offset = page["next_offset"]
        self.assertEqual("".join(pages), full)
        self.assertEqual(b.seen, {"5"})
        self.assertEqual(b.seen_text(), {"5": [full]})  # contiguous pages join, so a quote may cross them

    def test_seen_text_is_only_the_pages_read(self):
        b = box(max_chars=6000)
        b.call("get_article", {"article_id": "5"})
        b.call("get_article", {"article_id": "5", "offset": 12000})
        full = corpus.article_text(BY_ID["5"])
        self.assertEqual(b.seen_text(), {"5": [full[:6000], full[12000:]]})

    def test_short_article_in_one_page(self):
        out, _ = box().call("get_article", {"article_id": "Artículo 1o.-A BIS"})
        page = strict_json(out)
        self.assertEqual(page["article_id"], "1-A-BIS")
        self.assertIsNone(page["next_offset"])

    def test_derogated_article_carries_its_note(self):
        page = strict_json(box().call("get_article", {"article_id": "13"})[0])
        self.assertTrue(page["derogated"])
        self.assertIn("(Se deroga)", page["text"])
        self.assertTrue(any("Derogado" in n for n in page["notes"]))

    def test_unknown_or_bad_input(self):
        b = box()
        for payload in ({"article_id": "99"}, {"article_id": "tasa"}, {}, {"article_id": "1", "offset": -1},
                        {"article_id": "1", "offset": "x"}, {"article_id": "1", "offset": 10 ** 6}):
            with self.subTest(payload=payload):
                self.assertTrue(b.call("get_article", payload)[1])
        self.assertEqual(b.seen, set())

    def test_unknown_tool(self):
        self.assertTrue(box().call("delete_everything", {})[1])


class SchemasTest(unittest.TestCase):
    def test_schemas_are_closed(self):
        for spec in tools.AGENT_TOOLS + tools.BASELINE_TOOLS:
            with self.subTest(tool=spec["name"]):
                self.assertEqual(set(spec), {"name", "description", "input_schema"})
                self.assertFalse(spec["input_schema"]["additionalProperties"])
                self.assertTrue(spec["input_schema"]["required"])
        self.assertEqual([t["name"] for t in tools.AGENT_TOOLS], ["search_law", "get_article", "answer", "abstain"])
        self.assertEqual([t["name"] for t in tools.BASELINE_TOOLS], ["answer", "abstain"])


class BaselineContextTest(unittest.TestCase):
    def test_same_k_and_cap(self):
        b = box(k=4, max_chars=500)
        context = b.baseline_context("tasa del 0% a medicinas de patente y alimentos")
        self.assertEqual(len(context), 4)
        for item in context:
            self.assertLessEqual(len(item["text"]), 500)
        self.assertEqual(b.seen, {c["article_id"] for c in context})
        self.assertEqual(b.seen_text(), {c["article_id"]: [c["text"]] for c in context})
        json.dumps(context, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
