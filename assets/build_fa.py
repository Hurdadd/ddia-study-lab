#!/usr/bin/env python3
"""Build static Persian URLs under /fa/ for the English-default pages.

The pages already contain both languages; the site used to pick one at runtime,
so Persian text was never a stable, indexable URL. This step mirrors the
EN-default pages, flips them to lang="fa" dir="rtl", translates the head, and
rewrites internal links so the Persian tree stays inside /fa/ while assets and
shared diagrams stay on their canonical English URLs.
"""
import re, sys
from html import escape, unescape
from pathlib import Path
from urllib.parse import urlsplit, urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import seo_meta

BASE = seo_meta.BASE
MIRROR_ATTR = 'data-fa-mirror="1"'
FA_DIGITS = str.maketrans('0123456789', '۰۱۲۳۴۵۶۷۸۹')

def fa_num(n):
    return str(n).translate(FA_DIGITS)

def page_rels(out: Path):
    rels = ['index.html']
    rels += [str(p.relative_to(out)) for p in sorted(out.glob('ch[0-9]*/index.html'))]
    rels += [str(p.relative_to(out)) for p in sorted(out.glob('ch[0-9]*/solutions.html'))]
    rels += ['glossary/index.html']
    rels += [str(p.relative_to(out)) for p in sorted(out.glob('glossary/ch*/index.html'))]
    return rels

def pretty(rel):
    return '/' + (rel[:-len('index.html')] if rel.endswith('index.html') else rel)

def fa_pretty(rel):
    return '/fa/' + (rel[:-len('index.html')] if rel.endswith('index.html') else rel)

def en_url(rel):
    return BASE + pretty(rel)

def fa_url(rel):
    return BASE + fa_pretty(rel)

def fa_description(rel, s):
    m = re.match(r'ch(\d+)-[^/]+/(index|solutions)\.html$', rel)
    if m:
        n, kind = int(m[1]), m[2]
        fa = seo_meta.CH[n][1]
        if kind == 'index':
            return (f'راهنمای مطالعهٔ فصل {fa_num(n)} کتاب DDIA: {fa}. '
                    'نمودارهای تعاملی با روایت گام‌به‌گام، بستهٔ پرسش‌های مصاحبه و تمرین‌های عملی.')
        return (f'حل تمرین‌های فصل {fa_num(n)} کتاب DDIA ({fa}) با دلیل، نمودار و توضیح گام‌به‌گام. '
                'نسخهٔ فارسی راهنمای DDIA Study Lab.')
    if rel == 'index.html':
        return ('راهنمای مطالعهٔ DDIA (ویرایش ۲) به فارسی و انگلیسی: ۱۴ فصل، ۱۶۰ نمودار تعاملی، '
                '۴۳ لَب، ۸۴ تمرین طراحی سیستم و پروژهٔ نهایی پلتفرم AI. بدون بک‌اند و بدون API key.')
    if rel == 'glossary/index.html':
        return ('واژه‌نامهٔ DDIA: ۲۸۷ اصطلاح فنی، هر کدام با یک مثال روزمره، تشبیه، نمودار، '
                'تعریف دقیق و تلهٔ رایج. نسخهٔ فارسی راهنمای DDIA Study Lab.')
    m = re.match(r'glossary/ch(\d+)/index\.html$', rel)
    if m:
        n = int(m[1])
        return (f'واژه‌نامهٔ فصل {fa_num(n)} کتاب DDIA: {seo_meta.CH[n][1]}؛ '
                'هر اصطلاح با مثال ساده، تشبیه، نمودار و تعریف فنی.')
    return 'نسخهٔ فارسی راهنمای مطالعهٔ DDIA Study Lab.'

def fa_title(s, fallback):
    m = re.search(r'data-title-fa="([^"]*)"', s)
    return unescape(m[1]).strip() if m else fallback

def strip_seo(s):
    s = re.sub(r'<meta name="description"[^>]*>', '', s)
    s = re.sub(r'<link rel="canonical"[^>]*>', '', s)
    s = re.sub(r'<link rel="alternate"[^>]*hreflang="[^"]*"[^>]*>', '', s)
    s = re.sub(r'<meta property="og:[^"]*"[^>]*>', '', s)
    s = re.sub(r'<meta name="twitter:[^"]*"[^>]*>', '', s)
    s = re.sub(r'<script type="application/ld\+json">.*?</script>', '', s, flags=re.S)
    return s

def head_tags(rel, title, desc):
    e = lambda v: escape(v, quote=True)
    u, fu, eu = fa_url(rel), en_url(rel), en_url(rel)
    node = {
        '@type': 'LearningResource', 'name': title, 'description': desc, 'url': u,
        'inLanguage': ['fa'], 'isAccessibleForFree': True, 'learningResourceType': 'study guide',
        'about': seo_meta.BOOK, 'author': seo_meta.AUTHOR,
        'isPartOf': {'@type': 'Course', 'name': 'DDIA Study Lab', 'url': BASE + '/fa/'},
    }
    crumb = {'@type': 'BreadcrumbList', 'itemListElement': [
        {'@type': 'ListItem', 'position': 1, 'name': 'DDIA Study Lab', 'item': BASE + '/fa/'},
        {'@type': 'ListItem', 'position': 2, 'name': title, 'item': u},
    ]}
    import json
    return (
        f'<meta name="description" content="{e(desc)}">'
        f'<link rel="canonical" href="{u}">'
        f'<link rel="alternate" hreflang="en" href="{eu}">'
        f'<link rel="alternate" hreflang="fa" href="{u}">'
        f'<link rel="alternate" hreflang="x-default" href="{eu}">'
        f'<meta property="og:type" content="article"><meta property="og:site_name" content="DDIA Study Lab">'
        f'<meta property="og:title" content="{e(title)}"><meta property="og:description" content="{e(desc)}">'
        f'<meta property="og:url" content="{u}"><meta property="og:image" content="{seo_meta.OG}">'
        f'<meta property="og:image:width" content="1200"><meta property="og:image:height" content="630">'
        f'<meta property="og:locale" content="fa_IR"><meta property="og:locale:alternate" content="en_US">'
        f'<meta name="twitter:card" content="summary_large_image"><meta name="twitter:title" content="{e(title)}">'
        f'<meta name="twitter:description" content="{e(desc)}"><meta name="twitter:image" content="{seo_meta.OG}">'
        '<script type="application/ld+json">' + json.dumps(
            {'@context': 'https://schema.org', '@graph': [node, crumb]}, ensure_ascii=False) + '</script>'
    )

def normalize_target(path):
    p = path.lstrip('/')
    if not p:
        return 'index.html'
    if p.endswith('/'):
        return p + 'index.html'
    if '.' not in p.rsplit('/', 1)[-1]:
        return p + '/index.html'
    return p

def rewrite_links(s, rel, fa_set):
    base = 'https://host/' + rel
    def fix(m):
        attr, url = m.group(1), m.group(2)
        if not url or url.startswith(('#', 'mailto:', 'tel:', 'data:', 'javascript:', 'http://', 'https://', '//')):
            return m.group(0)
        parts = urlsplit(urljoin(base, url))
        target = normalize_target(parts.path)
        suffix = (('?' + parts.query) if parts.query else '') + (('#' + parts.fragment) if parts.fragment else '')
        if target in fa_set:
            return f'{attr}="{fa_pretty(target)}{suffix}"'
        if target == 'index.html':
            return f'{attr}="/{suffix}"'
        return f'{attr}="{parts.path}{suffix}"'
    return re.sub(r'\b(href|src)="([^"]*)"', fix, s)

def build(out: Path):
    rels = page_rels(out)
    fa_set = set(rels)
    count = 0
    import json
    for rel in rels:
        src = out / rel
        if not src.exists():
            continue
        s = src.read_text(encoding='utf-8')
        title = fa_title(s, 'DDIA Study Lab')
        desc = fa_description(rel, s)

        # EN page: advertise the mirror and the alternates
        if MIRROR_ATTR not in s:
            s = re.sub(r'<html\b([^>]*)>',
                       lambda m: '<html' + m.group(1).rstrip() + ' ' + MIRROR_ATTR + '>',
                       s, count=1)
        if 'hreflang="fa"' not in s:
            links = (f'<link rel="alternate" hreflang="en" href="{en_url(rel)}">'
                     f'<link rel="alternate" hreflang="fa" href="{fa_url(rel)}">'
                     f'<link rel="alternate" hreflang="x-default" href="{en_url(rel)}">')
            s = s.replace('</head>', links + '</head>', 1)
        src.write_text(s, encoding='utf-8')

        # FA page
        f = strip_seo(s)
        f = re.sub(r'<html\b([^>]*)>',
                   lambda m: '<html' + re.sub(r'\s+', ' ', re.sub(r'\b(?:lang|dir|data-fa-mirror)="[^"]*"', '', m.group(1))).rstrip()
                   + ' lang="fa" dir="rtl" ' + MIRROR_ATTR + '>', f, count=1)
        f = re.sub(r'<title>.*?</title>', '<title>' + escape(title) + '</title>', f, count=1, flags=re.S)
        f = f.replace('</title>', '</title>' + head_tags(rel, title, desc), 1)
        f = rewrite_links(f, rel, fa_set)
        dst = out / 'fa' / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(f, encoding='utf-8')
        count += 1
    return count

if __name__ == '__main__':
    import tempfile, shutil
    root = Path(__file__).resolve().parent.parent
    tmp = Path(tempfile.mkdtemp())
    for rel in page_rels(root / 'public'):
        d = tmp / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(root / 'public' / rel, d)
    n = build(tmp)
    assert n == len(page_rels(tmp)), (n, len(page_rels(tmp)))
    fa = (tmp / 'fa' / 'ch1-tradeoffs' / 'index.html').read_text()
    assert 'lang="fa"' in fa.split('>', 2)[0] or 'lang="fa"' in fa[:400]
    assert 'rel="canonical" href="' + BASE + '/fa/ch1-tradeoffs/"' in fa
    assert 'href="/fa/ch1-tradeoffs/solutions.html#sol-1"' in fa
    assert 'href="/assets/' in fa
    print('build_fa ok;', n, 'pages')
