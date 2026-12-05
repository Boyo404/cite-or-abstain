"""Split the official text of the Ley del IVA into articles.

The input is the layout text extracted from the PDF that the Chamber of
Deputies publishes. The parser only removes page furniture (running headers
and page numbers) and moves editorial notes ("Párrafo reformado DOF ...")
into metadata. It never rewrites the words of the law: every paragraph is
the source lines joined with single spaces.

What it produces, per article:
  id          canonical id, e.g. "1-A-BIS", "5-D", "18-H-QUATER"
  label       the heading as printed, e.g. "Artículo 1o.-A BIS"
  derogated   True when the body is only "(Se deroga)"
  paragraphs  [{"text": ..., "fraction": "IV" or None}]
  notes       reform notes and editorial notes, with the paragraph they follow
  chapter, section   the headings in force where the article starts

Transitional provisions (everything from the first "TRANSITORIOS" heading on)
are cut. They belong to reform decrees, not to the articles.
"""

import json
import os
import re
import unicodedata

# Bump on every change to the parser output and register the new output hash
# in tests/test_corpus.py. "2": wrapped note dates kept out of article bodies.
PARSER_VERSION = "2"

DATA_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data")
ARTICLES_FILE = os.path.join(DATA_DIR, "articles.jsonl")
MANIFEST_FILE = os.path.join(DATA_DIR, "manifest.json")

# -- canonical ids -----------------------------------------------------------

_SUFFIXES = {
    "bis": "BIS",
    "ter": "TER",
    "quater": "QUATER",
    "quintus": "QUINTUS",
    "quinquies": "QUINQUIES",
    "sexies": "SEXIES",
}

_ID_RE = re.compile(
    r"^\s*(?:art(?:iculo|\.)?s?\s*)?"
    r"(\d+)\s*(?:o|º|°)?\s*\.?"
    r"(?:\s*-\s*([a-z])(?![a-z]))?"
    r"(?:\s*\.?\s*-?\s*(bis|ter|quater|quintus|quinquies|sexies))?"
    r"\s*\.?\s*-?\s*$",
    re.IGNORECASE,
)


def fold(text):
    """Lowercase and strip accents. Used for matching, never for storage."""
    decomposed = unicodedata.normalize("NFD", text)
    return "".join(c for c in decomposed if unicodedata.category(c) != "Mn").lower()


def normalize_id(raw):
    """Map any way of writing an article number to its canonical id.

    "Artículo 1o.-A BIS" -> "1-A-BIS", "2o." -> "2", "18 -J" -> "18-J",
    "art. 5o-a" -> "5-A", "18-H QUÁTER" -> "18-H-QUATER".
    Returns None when the text is not an article number.
    """
    if raw is None:
        return None
    m = _ID_RE.match(fold(str(raw)))
    if not m:
        return None
    number, letter, suffix = m.groups()
    parts = [str(int(number))]
    if letter:
        parts.append(letter.upper())
    if suffix:
        parts.append(_SUFFIXES[suffix.lower()])
    return "-".join(parts)


def id_sort_key(article_id):
    """Order ids the way the law does: 1, 1-A, 1-A-BIS, 1-B, 2, ..."""
    parts = article_id.split("-")
    number = int(parts[0])
    letter = ""
    suffix_rank = 0
    for part in parts[1:]:
        if part in _SUFFIXES.values():
            suffix_rank = list(_SUFFIXES.values()).index(part) + 1
        else:
            letter = part
    return (number, letter, suffix_rank)


# -- line classes ------------------------------------------------------------

# Heading of an article: "Artículo 18-H QUÁTER. Para los efectos..." or
# "Artículo 2o. (Se deroga)." at the start of a line.
ARTICLE_RE = re.compile(
    r"^\s*Art[ií]culo\s+"
    r"(\d+\s*(?:o|º|°)?\.?(?:\s*-\s*[A-Z](?![a-záéíóúñ]))?"
    r"(?:\s+(?:BIS|TER|QU[AÁ]TER|QUINTUS|QUINQUIES|SEXIES))?)"
    r"\s*(?:\.\s*-|\.|-)?\s"
)

# Reform notes printed by the Chamber after the paragraph they describe.
NOTE_RE = re.compile(
    r"^(?:"
    r"(?:P[aá]rrafos?|Art[ií]culos?|Fracci[oó]n(?:es)?|Incisos?|Numeral(?:es)?|"
    r"Secci[oó]n|Cap[ií]tulo|Apartados?|Denominaci[oó]n|Subincisos?)"
    r"\s+(?:reformad|adicionad|derogad|recorrid)\w*\b"
    r"|Reforma DOF\b"
    r"|Fe de erratas\b"
    r"|Nota:"
    r")"
)

# A block made only of DOF dates and separators: "30-12-2002, 07-06-2005".
DATES_ONLY_RE = re.compile(
    r"^(?:DOF\s+)?\d{2}-\d{2}-\d{4}(?:\s*[,.;y]?\s*(?:DOF\s+)?\d{2}-\d{2}-\d{4})*\s*[,.;]?$"
)

HEADING_RE = re.compile(r"^(CAP[IÍ]TULO|Secci[oó]n)\s+[IVXL]+(?:\s+BIS)?$")
FRACTION_RE = re.compile(r"^([IVXL]+)\s*\.\s*-?\s")
FOOTER_RE = re.compile(r"^\d+ de \d+$")
TRANSITORY_RE = re.compile(r"^TRANSITORIOS?$")
DEROGATED_RE = re.compile(r"^\(Se deroga\)\.?$")
LAST_REFORM_RE = re.compile(r"Última reforma publicada DOF (\d{2}-\d{2}-\d{4})")


def is_page_furniture(line):
    s = line.replace("\f", "").strip()
    return (
        s.startswith("CÁMARA DE DIPUTADOS DEL H. CONGRESO DE LA UNIÓN")
        or s == "Secretaría General"
        or s.startswith("Secretaría de Servicios Parlamentarios")
        or bool(FOOTER_RE.match(s))
    )


def article_heading(line):
    """Canonical id if the line opens an article, else None."""
    if "...." in line:
        return None
    m = ARTICLE_RE.match(line)
    return normalize_id(m.group(1)) if m else None


# -- parser ------------------------------------------------------------------


class ParseResult:
    def __init__(self):
        self.articles = []
        self.last_reform = None
        self.body_start = None  # 0-based line index
        self.cut_at = None  # 0-based index of the first TRANSITORIOS line
        # 0-based line index -> class, for every non-blank line of the body
        self.line_class = {}
        self.page_joins = 0


def _blocks(lines, start, end, result):
    """Yield blocks of (index, text) lines separated by blank lines.

    Page furniture is dropped and recorded. A block that a page break split in
    two is rejoined when the text before the break does not end in ".", ":"
    or ";".
    """
    block = []
    pending_break = False
    for i in range(start, end):
        line = lines[i]
        if is_page_furniture(line):
            result.line_class[i] = "page"
            if block:
                yield block, pending_break
                block = []
            pending_break = True
            continue
        if not line.strip():
            if block:
                yield block, pending_break
                block = []
                pending_break = False
            continue
        block.append((i, line))
    if block:
        yield block, pending_break


def _join(block):
    return " ".join(line.strip() for _, line in block)


def _classify(text, first_line):
    if NOTE_RE.match(text):
        return "note"
    if HEADING_RE.match(first_line.replace("", "").strip()):
        return "heading"
    if article_heading(text) or ARTICLE_RE.match(text):
        return "article"
    return "body"


def parse(text):
    """Parse the full layout text. Returns a ParseResult."""
    result = ParseResult()
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")

    m = LAST_REFORM_RE.search(text)
    result.last_reform = m.group(1) if m else None

    start = None
    for i, line in enumerate(lines):
        if HEADING_RE.match(line.replace("\f", "").strip()) or article_heading(line):
            start = i
            break
    if start is None:
        raise ValueError("no article found")
    cut = len(lines)
    for i in range(start, len(lines)):
        if TRANSITORY_RE.match(lines[i].replace("\f", "").strip()):
            cut = i
            break
    result.body_start, result.cut_at = start, cut

    # Pass 1: blocks with their class, rejoining paragraphs split by a page.
    items = []  # [kind, text, [line indexes]]
    for block, after_break in _blocks(lines, start, cut, result):
        text_ = _join(block)
        kind = _classify(text_, block[0][1])
        idx = [i for i, _ in block]
        if (
            after_break
            and items
            and items[-1][0] == "body"
            and kind == "body"
            and not items[-1][1].rstrip().endswith((".", ":", ";"))
        ):
            items[-1][1] += " " + text_
            items[-1][2].extend(idx)
            result.page_joins += 1
            continue
        if kind == "body" and items and items[-1][0] == "note" and DATES_ONLY_RE.match(text_):
            # A wrapped note whose dates landed in their own block (source
            # lines 861-863, art. 5o.): the dates belong to the note.
            items[-1][1] += " " + text_
            items[-1][2].extend(idx)
            continue
        if kind == "note":
            # Several notes can share a block, one per line; keep them apart.
            for i, line in block:
                s = line.strip()
                if NOTE_RE.match(s) or not items or items[-1][0] != "note" or i == idx[0]:
                    items.append(["note", s, [i]])
                else:
                    items[-1][1] += " " + s
                    items[-1][2].append(i)
            continue
        if kind == "heading":
            # "CAPITULO I" and its title can share a block: keep them apart.
            first = block[0][1].replace("\f", "").strip()
            title = _join(block[1:])
            text_ = first + (". " + title if title else "")
        items.append([kind, text_, idx])

    # Pass 2: walk the blocks and build articles.
    chapter = section = None
    heading_target = None  # "chapter" or "section" while reading a heading title
    heading_notes = []
    current = None
    for kind, text_, idx in items:
        if kind == "heading":
            label = text_
            if fold(label).startswith("capitulo"):
                chapter, section, heading_target = label, None, "chapter"
            else:
                section, heading_target = label, "section"
            for i in idx:
                result.line_class[i] = "heading"
            continue
        if kind == "body" and heading_target is not None:
            # Title lines of a chapter or section (they can wrap over blocks).
            if heading_target == "chapter":
                chapter += (" " if "." in chapter else ". ") + text_
            else:
                section += (" " if "." in section else ". ") + text_
            for i in idx:
                result.line_class[i] = "heading"
            continue
        if kind == "note" and heading_target is not None:
            # "Capítulo adicionado DOF ..." right under a heading.
            heading_notes.append(text_)
            for i in idx:
                result.line_class[i] = "note"
            continue
        if kind == "article":
            heading_target = None
            m = ARTICLE_RE.match(text_)
            current = {
                "id": normalize_id(m.group(1)),
                "label": "Artículo " + re.sub(r"\s+", " ", m.group(1)).strip(),
                "chapter": chapter,
                "section": section,
                "derogated": False,
                "paragraphs": [],
                "notes": [],
                "source_lines": [idx[0] + 1, idx[-1] + 1],
            }
            for note in heading_notes:
                current["notes"].append({"text": note, "after": None, "kind": "heading"})
            heading_notes = []
            result.articles.append(current)
            current["paragraphs"].append({"text": text_, "fraction": None})
            for i in idx:
                result.line_class[i] = "body"
            continue
        if current is None:
            raise ValueError("text before the first article at line %d" % (idx[0] + 1))
        current["source_lines"][1] = idx[-1] + 1
        if kind == "note":
            kind_ = "editorial" if text_.startswith("Nota:") else "reform"
            current["notes"].append(
                {"text": text_, "after": len(current["paragraphs"]) - 1, "kind": kind_}
            )
            for i in idx:
                result.line_class[i] = "note"
            continue
        fm = FRACTION_RE.match(text_)
        if fm:
            fraction = fm.group(1)
        else:
            previous = current["paragraphs"][-1]["fraction"] if current["paragraphs"] else None
            fraction = previous
        current["paragraphs"].append({"text": text_, "fraction": fraction})
        for i in idx:
            result.line_class[i] = "body"

    for art in result.articles:
        body = _strip_heading(art["paragraphs"][0]["text"])
        art["derogated"] = len(art["paragraphs"]) == 1 and bool(DEROGATED_RE.match(body))
    return result


def _strip_heading(text):
    m = ARTICLE_RE.match(text)
    return text[m.end():].strip() if m else text


def article_text(article):
    """Full text of an article, paragraphs separated by blank lines."""
    return "\n\n".join(p["text"] for p in article["paragraphs"])


def chunks(article):
    """Split an article into retrieval units: the opening text and each fraction.

    Paragraphs that follow a fraction stay with it until the next fraction
    starts. Returns [(fraction or None, text)].
    """
    out = []
    for p in article["paragraphs"]:
        key = p["fraction"]
        if out and out[-1][0] == key:
            out[-1] = (key, out[-1][1] + "\n\n" + p["text"])
        else:
            out.append((key, p["text"]))
    return out


# -- files -------------------------------------------------------------------


def dump_articles(articles):
    """JSONL text, one article per line, identical on every platform."""
    return "".join(json.dumps(a, ensure_ascii=False, sort_keys=True) + "\n" for a in articles)


def load_articles(path=ARTICLES_FILE):
    with open(path, encoding="utf-8") as fh:
        return [json.loads(line) for line in fh if line.strip()]


def load_manifest(path=MANIFEST_FILE):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)
