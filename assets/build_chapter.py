#!/usr/bin/env python3
"""Split a chapter page into bilingual content records plus a template, and rebuild it.

Why this exists
---------------
A chapter page keeps both languages in one file as adjacent elements:

    <span class="fa">…</span><span class="en">…</span>

That is good for the reader (the toggle is CSS only, no fetch) but it makes every
translation a two-file edit that nothing checks. Adding a third language multiplies
the problem: the same paragraph is edited in place, by hand, in fourteen chapters.

This tool separates the two concerns:

  content/<chapter>/content.json   one record per bilingual block: fa, en, optional
                                   further languages with a review status
  content/<chapter>/template.html  the page with each block replaced by {{b001}}
  ch<N>-<slug>/index.html          the rendered page (what visitors and search engines see)

The split is mechanical and lossless: `--check` rebuilds the page in memory and fails
unless it is byte-for-byte what is on disk. So the first migration of a chapter
changes no visible character, and later translation edits touch only one JSON field.

Usage (from the repository root):

  python3 assets/build_chapter.py ch1-tradeoffs --extract   # first time only
  python3 assets/build_chapter.py ch1-tradeoffs --check     # gate: page == rebuild
  python3 assets/build_chapter.py ch1-tradeoffs --build     # write the page
  python3 assets/build_chapter.py ch1-tradeoffs --stats     # what is translated

Record shape. `status` is per language and only ever says what a human verified:

  "b042": {
    "section": "s3-payment",
    "tag": "span",              # span, div or ul — kept so the page keeps its layout
    "order": ["fa", "en"],      # document order of the original pair
    "sep": "",                  # the whitespace that sat between the two elements
    "fa": "…", "en": "…",
    "vi": "…", "vi_status": "machine"
  }

A block without `vi` falls back to English when Vietnamese is built, and the page
says so; nothing is ever presented as reviewed without a native speaker signing it off.
"""
import argparse
import json
import re
from html import escape, unescape
from pathlib import Path
from urllib.parse import urlsplit, urljoin

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content"

# Elements that can carry a translated block on the current pages. Kept explicit so a
# stray class="fa" inside a glossary card is not mistaken for a page block.
LOCALISED_TAGS = ("span", "div", "ul", "p", "li", "h3", "h4")
LANGS = ("fa", "en")
DIRECTION = {"fa": "rtl", "en": "ltr", "vi": "ltr"}

TAG_RE = re.compile(r"<([a-zA-Z][a-zA-Z0-9]*)\b([^>]*?)(/?)>|</([a-zA-Z][a-zA-Z0-9]*)>")
CLASS_RE = re.compile(r"""class\s*=\s*(["'])(.*?)\1""", re.S | re.I)
CLASS_ATTR = re.compile(r"""(class\s*=\s*)(["'])(.*?)\2""", re.S | re.I)
VOID = {"meta", "link", "br", "img", "input", "hr", "source", "area", "base", "col", "wbr"}
RAW_TEXT = re.compile(r"<(script|style|textarea)\b[^>]*>.*?</\1\s*>|<!--.*?-->", re.S | re.I)
PLACEHOLDER = re.compile(r"\{\{(b\d{3,})\}\}")


def mask_raw_text(html):
    """Blank out script/style bodies so a `<` in code is not read as a tag.

    The offsets stay the same, so the returned string can be tokenized and every
    position still points into the original page.
    """
    return RAW_TEXT.sub(lambda m: m.group(0)[:0] + "".join(
        c if c in "\n\r" else " " for c in m.group(0)), html)


# ---------------------------------------------------------------- reading the page

def scan(html):
    """Return the bilingual blocks of a page, in document order.

    A block is two adjacent sibling elements of the same tag whose class lists carry the
    same style tokens and opposite language tokens: `<span class="fa">` next to
    `<span class="en">`, but also `<div class="fa story">` next to `<div class="en story">`
    and `<div class="grid-3 fa">` next to `<div class="grid-3 en">`. The second form wraps
    a whole card grid, so the pair is treated as one block and replaced whole.

    Adjacency matters: the language toggle is two CSS rules on `.fa`/`.en` elements, so a
    pair split by other markup must fail loudly here instead of silently rendering half a
    sentence.
    """
    stack, found = [], []
    for m in TAG_RE.finditer(mask_raw_text(html)):
        if m.group(1):
            tag = m.group(1).lower()
            attrs = m.group(2) or ""
            cls = CLASS_RE.search(attrs)
            el = {
                "tag": tag,
                "start": m.start(),
                "open_end": m.end(),
                "class": cls.group(2).strip() if cls else None,
                "open_tag": html[m.start():m.end()],
                "parent": stack[-1] if stack else None,
            }
            if tag not in VOID and not m.group(3):
                stack.append(el)
            local = localisation(el["class"])
            if local:
                el["lang"], el["style"] = local
                found.append(el)
        else:
            tag = m.group(4).lower()
            # HTML lets a paragraph or list item end without its closing tag, so close the
            # nearest matching ancestor instead of requiring it to be on top.
            for i in range(len(stack) - 1, -1, -1):
                if stack[i]["tag"] == tag:
                    stack[i]["close_start"] = m.start()
                    stack[i]["end"] = m.end()
                    del stack[i:]
                    break

    # An unclosed element at the end (valid HTML for <p> and friends) would only matter if
    # it changed a parent, and every block is proven byte-identical by --check anyway.
    missing = [e for e in found if "close_start" not in e]
    if missing:
        e = missing[0]
        raise SystemExit("localised <%s class=%r> at offset %d is never closed"
                         % (e["tag"], e["class"], e["start"]))

    sections = [(m.start(), m.group(1)) for m in
                re.finditer(r'<(?:section|h2|h3)\b[^>]*\bid="([^"]+)"', html)]

    def section_at(pos):
        name = "page"
        for at, ident in sections:
            if at < pos:
                name = ident
            else:
                break
        return name

    blocks, i = [], 0
    while i < len(found):
        a = found[i]
        b = found[i + 1] if i + 1 < len(found) else None
        gap = html[a["close_start"] + len("</%s>" % a["tag"]):b["start"]] if b else None
        adjacent = (
            b is not None
            and a["tag"] == b["tag"]
            and a["lang"] != b["lang"]
            and a["style"] == b["style"]
            and gap.strip() == ""
            and a["parent"] is b["parent"]
        )
        if adjacent:
            blocks.append({
                "id": "b%03d" % (len(blocks) + 1),
                "section": section_at(a["start"]),
                "tag": a["tag"],
                "order": [a["lang"], b["lang"]],
                "sep": gap,
                "span": (a["start"], b["end"]),
                "open": {a["lang"]: a["open_tag"], b["lang"]: b["open_tag"]},
                "inner": {},
            })
            for el in (a, b):
                blocks[-1]["inner"][el["lang"]] = html[el["open_end"]:el["close_start"]]
            i += 2
            continue
        # A translated element with no twin: chapters 2–14 carry a Persian-only index of
        # their teaching examples, which CSS hides from English readers. Keep it as a
        # single-language block so a chapter can still be extracted, and report it.
        blocks.append({
            "id": "b%03d" % (len(blocks) + 1),
            "section": section_at(a["start"]),
            "tag": a["tag"],
            "single": True,
            "order": [a["lang"]],
            "sep": "",
            "span": (a["start"], a["end"]),
            "open": {a["lang"]: a["open_tag"]},
            "inner": {a["lang"]: html[a["open_end"]:a["close_start"]]},
        })
        i += 1
    return blocks


def read_languages(html):
    """The page's language list, if it declares one; otherwise the original pair."""
    m = re.search(r'data-langs="([^"]+)"', html)
    if not m:
        return list(LANGS)
    langs = m.group(1).split()
    if not langs or langs[0] not in LANGS:
        raise SystemExit("data-langs must start with a maintained language (fa or en)")
    return langs


# ---------------------------------------------------------------- content files

def paths(chapter):
    chapter_dir = ROOT / chapter
    page = chapter_dir / "index.html"
    store = CONTENT / chapter
    return chapter_dir, page, store


def extract(chapter, force=False):
    _, page, store = paths(chapter)
    html = page.read_text(encoding="utf-8")
    if "{{" in html:
        raise SystemExit("%s already contains {{…}}; it looks generated" % page)
    blocks = scan(html)

    order = {b["id"]: b for b in blocks}
    template = html
    for b in sorted(blocks, key=lambda b: b["span"][0], reverse=True):
        start, end = b["span"]
        template = template[:start] + "{{%s}}" % b["id"] + template[end:]

    store.mkdir(parents=True, exist_ok=True)
    content_path = store / "content.json"
    if content_path.exists() and not force:
        raise SystemExit("%s exists; pass --extract --force to overwrite" % content_path)

    data = {
        "chapter": chapter,
        "page": str(page.relative_to(ROOT)),
        "languages": read_languages(html),
        "note": "Generated by assets/build_chapter.py --extract. Edit text here, "
                "then run --build; run --check to prove the page matches.",
        "blocks": {
            b["id"]: {k: b[k] for k in ("section", "tag", "order", "sep", "open", "inner")}
            for b in blocks
        },
    }
    # Flatten `inner` into per-language text so a translator edits one field per language.
    for ident, rec in data["blocks"].items():
        inner = rec.pop("inner")
        for lang, text in inner.items():
            rec[lang] = text
    (store / "content.json").write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n",
                                        encoding="utf-8")
    (store / "template.html").write_text(template, encoding="utf-8")
    singles = [b["id"] for b in blocks if b.get("single")]
    print("extracted %d blocks from %s" % (len(blocks), chapter))
    if singles:
        print("  %d single-language block(s) need an English twin: %s"
              % (len(singles), ", ".join(singles[:10])))
    print("  %s" % content_path.relative_to(ROOT))
    print("  %s" % (store / "template.html").relative_to(ROOT))


def load(chapter):
    _, page, store = paths(chapter)
    template = (store / "template.html").read_text(encoding="utf-8")
    data = json.loads((store / "content.json").read_text(encoding="utf-8"))
    return page, template, data


def localisation(cls):
    """(language, style tokens) when a class list marks a translated element, else None.

    `class="fa"` is the common case; `class="grid-3 fa"` wraps a whole card grid, and the
    style tokens must match on both sides of the pair for it to count as one block.
    """
    if not cls:
        return None
    tokens = cls.split()
    langs = [t for t in tokens if t in LANGS]
    if len(langs) != 1:
        return None
    return langs[0], tuple(t for t in tokens if t != langs[0])


def open_for(rec, lang):
    """The opening tag for `lang`: the original one when it exists, else the English tag
    with its language token swapped, so a translated block keeps its layout and its links."""
    if lang in rec["open"]:
        return rec["open"][lang]
    base = rec["open"].get("en") or next(iter(rec["open"].values()))

    def swap(m):
        tokens = [lang if t in LANGS else t for t in m.group(3).split()]
        return m.group(1) + m.group(2) + " ".join(tokens) + m.group(2)

    return CLASS_ATTR.sub(swap, base, count=1)


def element(rec, lang, text, fallback=False):
    opening = open_for(rec, lang)
    if fallback:
        opening = opening[:-1] + ' lang="en" data-fallback="1">'
    return opening + text + "</%s>" % rec["tag"]


def render(template, data, lang=None):
    """Substitute every block. `lang` builds a single-language page instead of a pair."""
    blocks = data["blocks"]
    missing = sorted(set(PLACEHOLDER.findall(template)) - set(blocks))
    if missing:
        raise SystemExit("template references unknown block(s): %s" % ", ".join(missing))

    def substitute(match):
        ident = match.group(1)
        rec = blocks[ident]
        if lang:
            if lang not in rec["open"] and rec.get("single"):
                return ""   # a Persian-only block has nothing to say in another language
            text = rec.get(lang)
            fallback = text is None
            if fallback:
                text = rec["en"]
            return element(rec, lang, text, fallback=fallback)
        out = rec["sep"].join(element(rec, l, rec[l]) for l in rec["order"])
        for extra in data["languages"]:
            if extra in LANGS:
                continue
            text = rec.get(extra)
            if text:
                out += element(rec, extra, text)
        return out

    return PLACEHOLDER.sub(substitute, template)


# ------------------------------------------------------- a single-language page

def pretty(rel):
    return "/" + (rel[:-len("index.html")] if rel.endswith("index.html") else rel)


def normalize_target(path):
    p = path.lstrip("/")
    if not p:
        return "index.html"
    if p.endswith("/"):
        return p + "index.html"
    if "." not in p.rsplit("/", 1)[-1]:
        return p + "/index.html"
    return p


def translated_pages(lang):
    """Pages that actually have content in `lang`, so links point where text exists."""
    pages = set()
    for content in sorted(CONTENT.glob("*/content.json")):
        data = json.loads(content.read_text(encoding="utf-8"))
        if any(rec.get(lang) for rec in data["blocks"].values()):
            pages.add(data["page"])
    return pages


def rebase_links(html, page_rel, lang, pages):
    """Turn relative links into root-absolute ones, and use the translated page when one exists.

    A single-language page lives one directory deeper (`/vi/ch1-tradeoffs/`), so a
    relative `../ch2-nonfunctional/` would resolve to a page that does not exist in that
    language. Root-absolute canonical links keep every cross-chapter link working; only
    pages that are actually translated stay inside the language tree.
    """
    base = "https://host/" + page_rel

    def fix(m):
        attr, url = m.group(1), m.group(2)
        if not url or url.startswith(("#", "mailto:", "tel:", "data:", "javascript:",
                                      "http://", "https://", "//")):
            return m.group(0)
        parts = urlsplit(urljoin(base, url))
        target = normalize_target(parts.path)
        suffix = (("?" + parts.query) if parts.query else "") + \
                 (("#" + parts.fragment) if parts.fragment else "")
        if target in pages:
            return '%s="/%s%s%s"' % (attr, lang, pretty(target), suffix)
        path = pretty(target) if target.endswith("index.html") else parts.path
        return '%s="%s%s"' % (attr, path, suffix)

    return re.sub(r'\b(href|src)="([^"]*)"', fix, html)


def single_language(html, data, lang, page_rel, pages):
    """Make the rendered page a standalone document in one language."""
    html = rebase_links(html, page_rel, lang, pages)

    title = data.get("titles", {}).get(lang) or unescape(
        (re.search(r'data-title-%s="([^"]*)"' % lang, html) or [None, data.get("titles", {}).get("en", "")])[1])

    def head(m):
        attrs = re.sub(r'\b(?:lang|dir)="[^"]*"', "", m.group(1))
        attrs = re.sub(r'data-title-%s="[^"]*"' % lang, "", attrs)
        return '<html%s lang="%s" dir="%s" data-langs="%s" data-default-lang="%s" data-title-%s="%s">' % (
            re.sub(r"\s+", " ", attrs).rstrip(), lang, DIRECTION.get(lang, "ltr"), lang, lang,
            lang, escape(title, quote=True))

    html = re.sub(r"<html\b([^>]*)>", head, html, count=1)
    html = re.sub(r"<title>.*?</title>",
                  lambda m: "<title>%s</title>" % escape(title), html, count=1, flags=re.S)

    desc = data.get("descriptions", {}).get(lang)
    if desc:
        html = re.sub(r'<meta name="description" content="[^"]*">',
                      lambda m: '<meta name="description" content="%s">' % escape(desc, quote=True),
                      html, count=1)

    # The bilingual toggle cannot work on a page that holds one language; the static
    # language selector replaces it (assets/site.js reads data-alt-* when present).
    html = re.sub(r'<button class="langbtn"[^>]*data-lang-toggle[^>]*>.*?</button>',
                  "", html, count=1, flags=re.S)

    notice = data.get("notices", {}).get(lang)
    if notice:
        html = html.replace("<body>", '<body>\n<p class="lang-note">%s</p>' % notice, 1)
    return html


def page_html(chapter, lang=None):
    page, template, data = load(chapter)
    html = render(template, data, lang)
    if lang:
        html = single_language(html, data, lang, data["page"], translated_pages(lang))
    return html


def build(chapter, lang=None, out=None):
    page, _, _ = load(chapter)
    html = page_html(chapter, lang)
    target = Path(out) if out else page
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html, encoding="utf-8")
    print("wrote %s (%d bytes)" % (target, len(html.encode("utf-8"))))


def check(chapter, lang=None, out=None):
    page, template, data = load(chapter)
    target = Path(out) if out else page
    on_disk = target.read_text(encoding="utf-8")
    rebuilt = page_html(chapter, lang)
    if on_disk == rebuilt:
        print("OK %s%s: %d blocks, page matches the rebuild byte for byte"
              % (chapter, " [%s]" % lang if lang else "", len(data["blocks"])))
        return 0
    for n, (a, b) in enumerate(zip(on_disk, rebuilt), 1):
        if a != b:
            lo = max(0, n - 60)
            print("MISMATCH at character %d" % n)
            print("  disk:    %r" % on_disk[lo:n + 60])
            print("  rebuild: %r" % rebuilt[lo:n + 60])
            break
    else:
        print("MISMATCH: lengths differ (%d vs %d)" % (len(on_disk), len(rebuilt)))
    return 1


def stats(chapter):
    _, _, data = load(chapter)
    blocks = data["blocks"]
    # Any two-letter field with text is a language; `xx_status` says who verified it.
    extra = sorted({k for rec in blocks.values() for k, v in rec.items()
                    if len(k) == 2 and k.isalpha() and isinstance(v, str) and k not in LANGS})
    langs = list(data["languages"]) + extra
    print("%s: %d blocks, languages: %s" % (chapter, len(blocks), " ".join(langs)))
    for lang in langs:
        have = sum(1 for b in blocks.values() if b.get(lang))
        machine = sum(1 for b in blocks.values() if b.get(lang + "_status") == "machine")
        print("  %-3s %3d/%d translated%s" % (
            lang, have, len(blocks), (" (%d machine, %d reviewed)" % (machine, have - machine))
            if machine else ""))
    empty = [b for b, rec in blocks.items() if not rec.get("fa") or not rec.get("en")]
    if empty:
        print("  WARNING: %d block(s) have an empty fa or en field: %s"
              % (len(empty), ", ".join(empty[:8])))
    singles = [b for b, rec in blocks.items() if rec.get("single")]
    if singles:
        print("  WARNING: %d single-language block(s) have no twin, so other languages "
              "cannot show them: %s" % (len(singles), ", ".join(singles[:8])))
    sections = {}
    for rec in blocks.values():
        sections[rec["section"]] = sections.get(rec["section"], 0) + 1
    print("  sections: " + ", ".join("%s(%d)" % (s, n) for s, n in sections.items()))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("chapter", help="chapter directory, e.g. ch1-tradeoffs")
    ap.add_argument("--extract", action="store_true", help="write content.json + template.html")
    ap.add_argument("--force", action="store_true", help="allow --extract to overwrite content.json")
    ap.add_argument("--build", action="store_true", help="render the page from content")
    ap.add_argument("--check", action="store_true", help="prove the page equals the rebuild")
    ap.add_argument("--stats", action="store_true", help="report translation coverage")
    ap.add_argument("--lang", help="render a single-language page (en, fa, vi, …)")
    ap.add_argument("--out", help="write to this path instead of the chapter page")
    args = ap.parse_args()

    chapter = args.chapter.rstrip("/")
    if not (ROOT / chapter).is_dir():
        raise SystemExit("no such chapter directory: %s" % chapter)
    if args.extract:
        extract(chapter, force=args.force)
    if args.build:
        build(chapter, lang=args.lang, out=args.out)
    if args.check:
        raise SystemExit(check(chapter, lang=args.lang, out=args.out))
    if args.stats:
        stats(chapter)
    if not any((args.extract, args.build, args.check, args.stats)):
        ap.print_help()


if __name__ == "__main__":
    main()
