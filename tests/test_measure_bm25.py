import importlib.util
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("measure_bm25", os.path.join(ROOT, "evals", "measure_bm25.py"))
measure_bm25 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(measure_bm25)


class SummaryLinesTest(unittest.TestCase):
    def test_empty_group_prints_na(self):
        _, summary = measure_bm25.measure([], index=None)
        lines = measure_bm25.summary_lines(summary)
        total = [l for l in lines if l.startswith("total")][0]
        self.assertIn("0/0 = n/a", total)

    def test_full_group_prints_the_value(self):
        summary = {"total": {"n": 4, "recall@1": {"found": 1, "value": 0.25},
                             "recall@5": {"found": 2, "value": 0.5},
                             "recall@10": {"found": 4, "value": 1.0}}}
        line = measure_bm25.summary_lines(summary)[1]
        self.assertIn("1/4 = 0.25", line)
        self.assertIn("4/4 = 1.00", line)


if __name__ == "__main__":
    unittest.main()
