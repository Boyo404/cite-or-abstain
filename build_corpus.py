"""Rebuild data/articles.jsonl and data/manifest.json from the official text.

    python build_corpus.py --text liva__2026-10-02.txt --pdf LIVA.pdf
    python build_corpus.py --text liva__2026-10-02.txt --pdf LIVA.pdf --check

--text is the layout text of the PDF that the Chamber of Deputies publishes
(https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf). --check only passes
with the exact text named in data/manifest.json. A new extraction with
`pdftotext -layout -enc UTF-8` (Xpdf 4.06) yields the same 80 articles and
words, but quotes and spacing differ, so it rebuilds different files.
--pdf is hashed and recorded as the anchor: it says which publication the
text came from. --check rebuilds in memory and fails if the committed files
differ. Only file names and hashes go into the manifest, never local paths.
"""

import argparse
import hashlib
import json
import os
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from cite_or_abstain import corpus  # noqa: E402

SOURCE_URL = "https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf"


def sha256_bytes(data):
    return hashlib.sha256(data).hexdigest()


def file_info(path):
    with open(path, "rb") as fh:
        data = fh.read()
    return {"file": os.path.basename(path), "sha256": sha256_bytes(data), "bytes": len(data)}


def build(text_path, pdf_path=None):
    """Return (articles_jsonl_text, manifest_dict)."""
    with open(text_path, "rb") as fh:
        raw = fh.read()
    result = corpus.parse(raw.decode("utf-8"))
    jsonl = corpus.dump_articles(result.articles)
    manifest = {
        "law": "Ley del Impuesto al Valor Agregado",
        "short_name": "LIVA",
        "last_reform_dof": result.last_reform,
        "source_url": SOURCE_URL,
        "source_text": file_info(text_path),
        "anchor_pdf": file_info(pdf_path) if pdf_path else None,
        "articles_file": {
            "file": "articles.jsonl",
            "sha256": sha256_bytes(jsonl.encode("utf-8")),
            "count": len(result.articles),
            "derogated": sum(1 for a in result.articles if a["derogated"]),
        },
        "transitory_cut_at_line": result.cut_at + 1,
        "parser_version": corpus.PARSER_VERSION,
    }
    return jsonl, manifest


def dump_manifest(manifest):
    return json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--text", required=True, help="layout text of the official PDF")
    ap.add_argument("--pdf", help="official PDF, hashed as the anchor")
    ap.add_argument("--out", default=corpus.DATA_DIR, help="output folder (default: data/)")
    ap.add_argument("--check", action="store_true", help="compare with the files in --out, write nothing")
    args = ap.parse_args(argv)

    jsonl, manifest = build(args.text, args.pdf)
    manifest_text = dump_manifest(manifest)
    targets = {
        os.path.join(args.out, "articles.jsonl"): jsonl,
        os.path.join(args.out, "manifest.json"): manifest_text,
    }
    if args.check:
        stale = []
        for path, content in targets.items():
            try:
                with open(path, encoding="utf-8", newline="") as fh:
                    if fh.read() != content:
                        stale.append(os.path.basename(path))
            except FileNotFoundError:
                stale.append(os.path.basename(path))
        if stale:
            print("out of date: " + ", ".join(stale))
            return 1
        print("data/ matches the source text")
        return 0
    os.makedirs(args.out, exist_ok=True)
    for path, content in targets.items():
        with open(path, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(content)
    files = manifest["articles_file"]
    print("%d articles (%d derogated), last reform DOF %s" % (files["count"], files["derogated"], manifest["last_reform_dof"]))
    print("articles.jsonl sha256 %s" % files["sha256"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
