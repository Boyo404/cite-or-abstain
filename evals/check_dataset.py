"""Validate evals/preguntas.jsonl against the committed corpus in data/.

    python -I evals/check_dataset.py

Checks, for every question:
  - the fields and their types, unique ids, a known type and partition;
  - every expected article id is canonical and exists in data/articles.jsonl;
  - cita_soporte is not empty and appears word for word (spacing aside) in the first expected
    article, and that article is derogated exactly when the type is "derogado";
  - "sin_respuesta" questions expect no article and quote nothing.

It does not look at answers or results, so it is safe to run on the held-out
questions. Exit code 0 when the dataset is valid, 1 otherwise.
"""

import json
import os
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cite_or_abstain import corpus  # noqa: E402

DATASET = os.path.join(ROOT, "evals", "preguntas.jsonl")
FIELDS = {
    "id": str,
    "pregunta": str,
    "tipo": str,
    "articulos_esperados": list,
    "cita_soporte": str,
    "particion": str,
    "rubrica": str,
}
TYPES = {"juridica", "coloquial", "sin_respuesta", "derogado"}
PARTITIONS = {"desarrollo", "reserva"}


def load(path=DATASET):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def squash(text):
    return re.sub(r"\s+", " ", text).strip()


def validate(rows, articles):
    """List of error strings; empty when the dataset is valid."""
    by_id = {a["id"]: a for a in articles}
    errors = []
    seen = Counter(r.get("id") for r in rows)
    errors += ["%s: duplicate id" % i for i, n in seen.items() if n > 1]
    for row in rows:
        qid = row.get("id", "?")
        bad_field = False
        for field, kind in FIELDS.items():
            if not isinstance(row.get(field), kind):
                errors.append("%s: field %s missing or not %s" % (qid, field, kind.__name__))
                bad_field = True
        if set(row) - set(FIELDS):
            errors.append("%s: unknown fields %s" % (qid, sorted(set(row) - set(FIELDS))))
        if bad_field:
            continue
        if row["tipo"] not in TYPES:
            errors.append("%s: unknown tipo %r" % (qid, row["tipo"]))
        if row["particion"] not in PARTITIONS:
            errors.append("%s: unknown particion %r" % (qid, row["particion"]))
        expected = row["articulos_esperados"]
        if row["tipo"] == "sin_respuesta":
            if expected or row["cita_soporte"]:
                errors.append("%s: sin_respuesta must expect no article and quote nothing" % qid)
            continue
        if not expected:
            errors.append("%s: no expected article" % qid)
            continue
        for art_id in expected:
            if corpus.normalize_id(art_id) != art_id:
                errors.append("%s: id %r is not canonical (%r)" % (qid, art_id, corpus.normalize_id(art_id)))
            elif art_id not in by_id:
                errors.append("%s: article %s is not in data/" % (qid, art_id))
        first = by_id.get(expected[0])
        if first is None:
            continue
        if not squash(row["cita_soporte"]):
            errors.append("%s: empty cita_soporte" % qid)
        elif squash(row["cita_soporte"]) not in squash(corpus.article_text(first)):
            errors.append("%s: cita_soporte not found in article %s" % (qid, expected[0]))
        if first["derogated"] != (row["tipo"] == "derogado"):
            errors.append("%s: article %s derogated=%s but tipo=%s" % (qid, expected[0], first["derogated"], row["tipo"]))
    return errors


def main(argv=None):
    rows = load()
    errors = validate(rows, corpus.load_articles())
    counts = Counter((r.get("tipo"), r.get("particion")) for r in rows)
    print("questions: %d" % len(rows))
    for (tipo, part), n in sorted(counts.items()):
        print("  %-14s %-10s %d" % (tipo, part, n))
    for e in errors:
        print("ERROR " + e)
    print("errors: %d" % len(errors))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
