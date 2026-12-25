#!/usr/bin/env python3
"""Check and stamp the translations of the Code on the Go page (roles/code).

The language list is the <option value="xx"> list in
roles/code/templates/index.html.j2. Each language has the text file
roles/code/templates/content/<xx>.md.j2. The English file en.md.j2 is the
source text.

The first line of each text file is a stamp:

    {% set code_text = {"source": "<hash>", "date": "YYYY-MM-DD"} %}

  source  the first 12 hex digits of the SHA-256 of the English text (without
          its stamp line) at the time the file was written or translated
  date    the date of that text; the page shows it as "Text updated"

Check (the default):
  - each language in the list has a text file, and each text file is in the list
  - each file has a stamp
  - each file has the same structure as en.md.j2: headings, list items, HTML
    tags, links and Jinja expressions
  - the English stamp agrees with the English text: if not, the English text
    changed and was not stamped
  - each translation was made from the current English text: if not, the
    translation is OLD and must be translated again
  The exit code is 1 if a problem is found, else 0.

Stamp (after you change or translate a text):
    scripts/code-i18n-check.py --stamp en           # after a change to English
    scripts/code-i18n-check.py --stamp de fr        # after new translations
  The stamp gets the hash of the current English text and the date of today
  (or --date YYYY-MM-DD). A file with a structure problem is not stamped.

Workflow when the English text changes:
  1. Change en.md.j2, then stamp it:   --stamp en
  2. Run the check: it lists each translation as OLD.
  3. Translate each OLD file again, then stamp it.

The script uses only the Python standard library. It reads the files of the
repository; it does not change a box.
"""

import argparse
import datetime
import hashlib
import os
import re
import sys

ROLE_DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "roles", "code")
SOURCE_LANG = "en"
OPTION = re.compile(r'<option value="([a-z]+)"')
STAMP = re.compile(r'^\{% set code_text = \{"source": "([0-9a-f]{12})", "date": "(\d{4}-\d{2}-\d{2})"\} %\}$')
STAMP_FORMAT = '{{% set code_text = {{"source": "{source}", "date": "{date}"}} %}}'


def langs_of(role):
    with open(os.path.join(role, "templates", "index.html.j2"), encoding="utf-8") as f:
        return OPTION.findall(f.read())


def text_path(role, lang):
    return os.path.join(role, "templates", "content", f"{lang}.md.j2")


def read_text(role, lang):
    """Return (stamp match or None, body without the stamp line)."""
    with open(text_path(role, lang), encoding="utf-8") as f:
        text = f.read()
    first, _, rest = text.partition("\n")
    stamp = STAMP.match(first)
    return stamp, (rest if stamp else text)


def text_hash(body):
    return hashlib.sha256(body.encode("utf-8")).hexdigest()[:12]


def structure(body):
    """The parts of a text that a translation must keep."""
    shape = []
    for line in body.splitlines():
        m = re.match(r"^(#{1,6}) ", line)
        if m:
            shape.append(f"heading {len(m.group(1))}")
        m = re.match(r"^(\s*)(\d+\.|-) ", line)
        if m:
            kind = "numbered item" if m.group(2)[0].isdigit() else "bullet item"
            shape.append(f"{kind} (indent {len(m.group(1))})")
        for tag in re.findall(r"<(/?[a-zA-Z]+)[^>]*>|(<!--|-->)", line):
            shape.append(f"HTML {tag[0] or tag[1]}")
    return {
        "layout": shape,
        "links": re.findall(r"\]\(([^)\s]+)\)|href=\"([^\"]+)\"", body),
        "jinja": re.findall(r"\{\{.*?\}\}|\{#.*?#\}|\{%.*?%\}", body),
    }


def compare(src, other):
    """Return a short description of the first difference, or ''."""
    for part in ("layout", "links", "jinja"):
        a, b = src[part], other[part]
        if a != b:
            for i, (x, y) in enumerate(zip(a, b)):
                if x != y:
                    return f"{part} item {i + 1}: English has {x!r}, this file has {y!r}"
            return f"{part}: English has {len(a)} items, this file has {len(b)}"
    return ""


def check(role):
    problems = 0
    langs = langs_of(role)
    if SOURCE_LANG not in langs:
        print(f"BAD     the language list in index.html.j2 has no '{SOURCE_LANG}'")
        return 1
    files = sorted(f[:-6] for f in os.listdir(os.path.join(role, "templates", "content")) if f.endswith(".md.j2"))
    for lang in sorted(set(files) - set(langs)):
        print(f"EXTRA   {lang}: {lang}.md.j2 has no <option> in index.html.j2, so the page does not offer it")
        problems += 1
    src_stamp, src_body = read_text(role, SOURCE_LANG)
    src_hash = text_hash(src_body)
    src_shape = structure(src_body)
    for lang in langs:
        if not os.path.exists(text_path(role, lang)):
            print(f"MISSING {lang}: no {lang}.md.j2")
            problems += 1
            continue
        stamp, body = read_text(role, lang)
        diff = compare(src_shape, structure(body))
        if diff:
            print(f"BAD     {lang}: structure is not the same as {SOURCE_LANG}.md.j2: {diff}")
            problems += 1
        elif not stamp:
            print(f"BAD     {lang}: the first line is not a stamp (run --stamp {lang})")
            problems += 1
        elif stamp.group(1) != src_hash:
            if lang == SOURCE_LANG:
                print(f"OLD     {lang}: the English text changed after its stamp (run --stamp {lang})")
            else:
                print(f"OLD     {lang}: translated from an older English text, {stamp.group(2)}")
            problems += 1
        else:
            print(f"OK      {lang} {stamp.group(2)}")
    if src_stamp and src_stamp.group(1) != src_hash:
        print("        After a change to the English text: stamp it, then translate each OLD file again.")
    print(f"{len(langs)} languages, {problems} problems")
    return 1 if problems else 0


def stamp(role, langs, date):
    errors = 0
    known = langs_of(role)
    _, src_body = read_text(role, SOURCE_LANG)
    src_hash = text_hash(src_body)
    src_shape = structure(src_body)
    for lang in langs:
        if lang not in known or not os.path.exists(text_path(role, lang)):
            print(f"SKIP    {lang}: not in the language list, or no {lang}.md.j2")
            errors += 1
            continue
        _, body = read_text(role, lang)
        diff = compare(src_shape, structure(body))
        if diff:
            print(f"SKIP    {lang}: structure is not the same as {SOURCE_LANG}.md.j2: {diff}")
            errors += 1
            continue
        with open(text_path(role, lang), "w", encoding="utf-8") as f:
            f.write(STAMP_FORMAT.format(source=src_hash, date=date) + "\n" + body)
        print(f"STAMPED {lang} {src_hash} {date}")
    return 1 if errors else 0


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--role", default=ROLE_DEFAULT, help="the code role directory (default: %(default)s)")
    p.add_argument("--stamp", nargs="+", metavar="LANG", help="stamp these languages")
    p.add_argument("--date", default=datetime.date.today().isoformat(), help="date for --stamp (default: today)")
    args = p.parse_args(argv)
    role = os.path.normpath(args.role)
    if args.stamp:
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date):
            p.error("--date must be YYYY-MM-DD")
        return stamp(role, args.stamp, args.date)
    return check(role)


if __name__ == "__main__":
    sys.exit(main())
