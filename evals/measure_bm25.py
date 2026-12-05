"""Recall@1, @5 and @10 of the BM25 retriever on the DEVELOPMENT questions only.

    python -I evals/measure_bm25.py               # print the table
    python -I evals/measure_bm25.py --save        # also write evals/results/bm25_desarrollo.json

The held-out questions (particion == "reserva") are dropped before anything
is computed and never reach the retriever: they are run once, at the end.

A question counts as found at k when any of its expected articles is in the
top k ("articulos_esperados" reads as "any of"). Only "juridica" and
"coloquial" questions are measured: the other two types expect no article or
a derogated one named in the question.
"""

import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cite_or_abstain import bm25, corpus  # noqa: E402

DATASET = os.path.join(ROOT, "evals", "preguntas.jsonl")
OUT = os.path.join(ROOT, "evals", "results", "bm25_desarrollo.json")
KS = (1, 5, 10)
TYPES = ("juridica", "coloquial")


def sha256(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()


def development_questions(path=DATASET):
    with open(path, encoding="utf-8") as fh:
        rows = [json.loads(line) for line in fh if line.strip()]
    return [r for r in rows if r["particion"] == "desarrollo" and r["tipo"] in TYPES]


def measure(questions, index):
    per_question = []
    for q in questions:
        hits = index.search(q["pregunta"], k=max(KS))
        ranked = [h.article_id for h in hits]
        rank = next((i + 1 for i, a in enumerate(ranked) if a in q["articulos_esperados"]), None)
        per_question.append(
            {
                "id": q["id"],
                "tipo": q["tipo"],
                "expected": q["articulos_esperados"],
                "ranked": ranked,
                "via": [h.via for h in hits],
                "first_hit_rank": rank,
            }
        )
    groups = {t: [p for p in per_question if p["tipo"] == t] for t in TYPES}
    groups["total"] = per_question
    summary = {}
    for name, items in groups.items():
        summary[name] = {"n": len(items)}
        for k in KS:
            found = sum(1 for p in items if p["first_hit_rank"] is not None and p["first_hit_rank"] <= k)
            summary[name]["recall@%d" % k] = {"found": found, "value": round(found / len(items), 3) if items else None}
    return per_question, summary


def summary_lines(summary):
    """The recall table as text lines; an empty group reads "0/0 = n/a"."""
    lines = ["%-10s %3s  %-11s %-11s %-11s" % ("group", "n", "recall@1", "recall@5", "recall@10")]
    for name, s in summary.items():
        cells = []
        for k in KS:
            cell = s["recall@%d" % k]
            value = "n/a" if cell["value"] is None else "%.2f" % cell["value"]
            cells.append("%d/%d = %s" % (cell["found"], s["n"], value))
        lines.append("%-10s %3d  %-11s %-11s %-11s" % (name, s["n"], *cells))
    return lines


def main(argv=None):
    ap = argparse.ArgumentParser(description="BM25 recall on the development questions.")
    ap.add_argument("--save", action="store_true", help="write the raw output to evals/results/")
    args = ap.parse_args(argv)

    questions = development_questions()
    per_question, summary = measure(questions, bm25.BM25Index(corpus.load_articles()))
    for p in per_question:
        print("%-4s %-9s expected %-22s rank %-4s top5 %s" % (
            p["id"], p["tipo"], ",".join(p["expected"]), p["first_hit_rank"], ",".join(p["ranked"][:5])))
    print()
    for line in summary_lines(summary):
        print(line)
    if args.save:
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        record = {
            "partition": "desarrollo",
            "types": list(TYPES),
            "retriever": "bm25 k1=1.5 b=0.75, article shortcut on",
            "dataset_sha256": sha256(DATASET),
            "articles_sha256": corpus.load_manifest()["articles_file"]["sha256"],
            "summary": summary,
            "per_question": per_question,
        }
        with open(OUT, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(record, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
        print("saved evals/results/bm25_desarrollo.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
