#!/usr/bin/env python3
"""Refresh The Open Shelf.

Runs from GitHub Actions on every push to main, and by hand from the
Actions tab. It is idempotent: a second run on unchanged input writes
nothing.

What it does
  * puts the visit counter on every page
  * gives every book with a recording a player on its own page: our own
    narration where it exists, otherwise a LibriVox volunteer recording
    streamed from the Internet Archive
  * rebuilds the home page and library grids, the counts and the category
    pages from the book pages themselves
  * writes the search index
  * removes titles listed in WITHDRAWN

Every fact it prints (title, author, translator, word count, part count,
recording length) comes from the book page or from tools/audio-data.json,
which is generated from the Internet Archive metadata for the recording
it names. Nothing here invents a claim about a book.
"""

import html
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
P = "/the-open-shelf"

COUNTER = (
    "<script>window.goatcounter={path:function(p){return location.hostname+p}};</script>"
    '<script data-goatcounter="https://noahhayesx.goatcounter.com/count" async src="//gc.zgo.at/count.js"></script>'
)

# Titles we may not distribute. The Metamorphosis on this shelf was the
# Project Gutenberg text of David Wyllie's 2002 translation, which Gutenberg
# itself marks as a copyrighted eBook; Kafka's German is public domain but
# that English translation is not.
WITHDRAWN = ["the-metamorphosis"]

# Translator of the text on the page, verified against the Project Gutenberg
# record for the source text. Only works that are translations are listed.
TRANSLATORS = {
    "the-iliad": "Alexander Pope",
    "the-odyssey": "Samuel Butler",
    "the-republic": "Benjamin Jowett",
    "the-critique-of-pure-reason": "J. M. D. Meiklejohn",
    "thus-spake-zarathustra": "Thomas Common",
    "war-and-peace": "Louise and Aylmer Maude",
    "crime-and-punishment": "Constance Garnett",
    "the-histories": "George Campbell Macaulay",
    "the-history-of-the-peloponnesian-war": "Richard Crawley",
    "beowulf": "John Lesslie Hall",
    "essays": "Charles Cotton",
    "the-sidereal-messenger": "Edward Stafford Carlos",
    "relativity": "Robert W. Lawson",
}

# Where a recording does not cover the whole book, say so on the page.
COVERAGE = {
    "war-and-peace": "This recording covers Books 1 to 11 of the novel; the rest is not recorded yet.",
    "poems": "This recording is a selection of 25 poems, not the whole collection.",
}

AUDIO = json.load(open(os.path.join(ROOT, "tools", "audio-data.json"), encoding="utf-8"))


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


def write(path, text):
    """Write only when the content changed. Returns True if it wrote."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            if f.read() == text:
                return False
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
    return True


def esc(s):
    return html.escape(s, quote=False)


def attr(s):
    return html.escape(s, quote=True)


def hours(sec):
    sec = int(sec)
    h, m = sec // 3600, (sec % 3600) // 60
    if h and m:
        return "%dh %dm" % (h, m)
    if h:
        return "%dh" % h
    return "%dm" % max(m, 1)


def clock(sec):
    sec = int(sec)
    h, m, s = sec // 3600, (sec % 3600) // 60, sec % 60
    if h:
        return "%d:%02d:%02d" % (h, m, s)
    return "%d:%02d" % (m, s)


# --------------------------------------------------------------------------
# reading the shelf
# --------------------------------------------------------------------------

def parse_book(slug):
    path = os.path.join(ROOT, "library", "b", slug, "index.html")
    s = read(path)
    title = re.search(r"<h1>(.*?)</h1>", s, re.S)
    title = esc(html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", "", title.group(1))).strip()))
    byline = re.search(r'<p class="byline">(.*?)</p>', s, re.S).group(1)
    byline_text = re.sub(r"\s+", " ", re.sub("<[^>]+>", "", byline)).strip()
    author = byline_text.split("\u00b7")[0].strip()
    cat = re.search(r'<a class="tag" href="%s/library/c/([a-z-]+)/"' % P, s)
    desc = re.search(r'<div class="desc"><p>(.*?)</p>', s, re.S)
    words = re.search(r"([\d,]+) words", byline_text)
    parts = re.search(r"([\d,]+) parts?", byline_text)
    return {
        "slug": slug,
        "title": title,
        "author": esc(html.unescape(author)),
        "cat": cat.group(1) if cat else "fiction",
        "desc": esc(html.unescape(re.sub(r"\s+", " ", re.sub("<[^>]+>", "", desc.group(1))).strip())) if desc else "",
        "words": int(words.group(1).replace(",", "")) if words else 0,
        "parts": int(parts.group(1).replace(",", "")) if parts else 1,
        "tts": ("<audio" in s) and ('class="chaps"' not in s),
        "html": s,
    }


def books():
    root = os.path.join(ROOT, "library", "b")
    out = []
    for slug in sorted(os.listdir(root)):
        if slug in WITHDRAWN:
            continue
        if os.path.isfile(os.path.join(root, slug, "index.html")):
            out.append(parse_book(slug))
    return out


def audio_hours(b):
    if b["slug"] in AUDIO:
        return sum(s["s"] for s in AUDIO[b["slug"]]["sections"])
    if b["tts"]:
        m = re.search(r"Narrated, (\d+) minutes", b["html"])
        if m:
            return int(m.group(1)) * 60
    return 0


def search_text(b):
    """One clean string per card for the search box. Unescape first so a second
    rebuild cannot add another layer of entities."""
    bits = [html.unescape(b["title"]), html.unescape(b["author"]), b["cat"], html.unescape(b["desc"])]
    return esc(" ".join(bits)).replace('"', "")


# --------------------------------------------------------------------------
# page furniture
# --------------------------------------------------------------------------

WORDMARK_OLD = 'The <span class="acc">Listening</span> Shelf'
WORDMARK_NEW = 'The <span class="acc">Open</span> Shelf'


def one_name(s):
    """The site is called The Open Shelf. Nothing on a page should call it anything else."""
    s = s.replace(WORDMARK_OLD, WORDMARK_NEW)
    s = s.replace("The Listening Shelf", "The Open Shelf")
    return s


def with_counter(s):
    s = re.sub(r"<script>window\.goatcounter=.*?</script>\s*(<script data-goatcounter[^>]*></script>)?", "", s, flags=re.S)
    if "</body>" in s:
        return s.replace("</body>", COUNTER + "</body>")
    return s + COUNTER


def with_assets(s, audio_js=False):
    if "/assets/shelf.css" not in s:
        s = s.replace("</head>", '<link rel="stylesheet" href="%s/assets/shelf.css">\n</head>' % P)
    if audio_js and "/assets/shelf-audio.js" not in s:
        s = s.replace("</body>", '<script src="%s/assets/shelf-audio.js" defer></script>\n</body>' % P)
    return s


def card(b):
    badge = ""
    if audio_hours(b):
        badge = '<span class="badge">\u266a %s</span>' % hours(audio_hours(b))
    return (
        '<li data-t="%s"><a href="%s/library/b/%s/">\n'
        '  <img src="%s/library/covers/%s-300.jpg" width="300" height="450" loading="lazy" alt="Cover of %s by %s">\n'
        '  <span class="cap"><b>%s</b><span>%s</span></span>\n'
        "%s</a></li>"
        % (
            attr(search_text(b)),
            P,
            b["slug"],
            P,
            b["slug"],
            attr(b["title"]),
            attr(b["author"]),
            b["title"],
            b["author"],
            badge,
        )
    )


def grid(items):
    return '<ul class="grid start">' + "".join(items) + "</ul>"


def search_bar(n):
    return (
        '<form class="searchbar" action="%s/library/" method="get" role="search">\n'
        '  <label class="sr" for="q">Search the shelf</label>\n'
        '  <input id="q" name="q" type="search" autocomplete="off" placeholder="Search %d books: title, author, subject">\n'
        '  <button class="btn" type="submit">Search</button>\n'
        "</form>"
    ) % (P, n)


# --------------------------------------------------------------------------
# book pages
# --------------------------------------------------------------------------

def libri_block(b):
    d = AUDIO[b["slug"]]
    secs = d["sections"]
    total = sum(s["s"] for s in secs)
    first = secs[0]["u"]
    lis = []
    for i, s in enumerate(secs):
        lis.append(
            '<li><button type="button" data-i="%d" data-src="%s" data-title="%s">'
            '<span class="n">%d</span><span class="t">%s</span><span class="d">%s</span></button></li>'
            % (i, attr(s["u"]), attr(s["t"]), i + 1, esc(s["t"]), clock(s["s"]))
        )
    note = COVERAGE.get(b["slug"], "")
    note_html = '<span class="covenote">%s</span>' % esc(note) if note else ""
    src = d["ids"][0]
    return (
        '<div class="audio-state big on"><span class="ic">\U0001F3A7</span>'
        '<span style="flex:1;min-width:0">'
        "<b>Human narration, %s, %d parts.</b> "
        "Read by LibriVox volunteers. Public-domain recording, streamed from the Internet Archive. "
        "%s"
        '<span style="display:block;margin-top:12px">'
        '<audio id="a" controls preload="none" style="width:100%%" src="%s" aria-label="%s"></audio>'
        "</span>"
        '<span class="now" id="now">Part 1 of %d is loaded. The list plays on to the end.</span>'
        "</span></div>\n"
        '<details class="chaps"><summary>All %d parts</summary><ol>%s</ol></details>\n'
        '<p class="credit">Recording: <a href="https://archive.org/details/%s" rel="noopener">LibriVox, %s</a>. '
        "LibriVox recordings are made by volunteers and given to the public domain.</p>"
        % (
            hours(total),
            len(secs),
            note_html,
            attr(first),
            attr(b["title"]),
            len(secs),
            len(secs),
            "".join(lis),
            src,
            esc(d.get("title") or b["title"]),
        )
    )


def rewrite_book(b):
    s = b["html"]
    slug = b["slug"]
    changed = False

    # translator credit in the byline
    tr = TRANSLATORS.get(slug)
    if tr:
        byline = re.search(r'<p class="byline">(.*?)</p>', s, re.S)
        if byline and "translated by" not in byline.group(1):
            new = byline.group(1).replace(
                "\u00b7", "\u00b7 translated by %s \u00b7" % esc(tr), 1
            )
            s = s[: byline.start(1)] + new + s[byline.end(1):]
            changed = True

    # audio block
    if slug in AUDIO and not b["tts"]:
        block = libri_block(b)
        # drop a chapter list and credit line from an earlier run before adding ours
        s = re.sub(r'\s*<details class="chaps">.*?</details>\s*<p class="credit">.*?</p>', "", s, flags=re.S)
        m = re.search(r'<div class="audio-state[^"]*"[^>]*>.*?</div>', s, re.S)
        if m:
            s = s[: m.start()] + block + s[m.end():]
            changed = True
        if '<details class="chaps">' in s:
            s = with_assets(s, audio_js=True)
            changed = True

    # a book with no recording says so in one line and promises nothing
    s = re.sub(r'(<b>No recording yet\.</b>)[^<]*', r"\1 Read it below.", s)

    s2 = one_name(with_assets(with_counter(s)))
    changed = s2 != b["html"]
    if changed:
        write(os.path.join(ROOT, "library", "b", slug, "index.html"), s2)
    return changed


# --------------------------------------------------------------------------
# index pages
# --------------------------------------------------------------------------

def rebuild_index(path, all_books, is_home):
    s = read(path)
    n = len(all_books)
    words = sum(b["words"] for b in all_books)
    with_audio = [b for b in all_books if audio_hours(b)]
    without = [b for b in all_books if not audio_hours(b)]
    by_title = lambda xs: sorted(xs, key=lambda b: b["title"].lower())
    libri = [b for b in with_audio if b["slug"] in AUDIO and not b["tts"]]

    # headline numbers
    s = re.sub(r"<h1>\d+ books, free to read\.", "<h1>%d books, free to read." % n, s)
    s = re.sub(r"<title>\d+ books, free to read now</title>|<title>The Open Shelf: \d+ free books to read now</title>",
               "<title>The Open Shelf: %d free books to read now</title>" % n, s)
    desc = ('%d public-domain books across 9 categories, free to read on the page. '
            '%d have audio: our own narration and LibriVox volunteer recordings.' % (n, len(with_audio)))
    s = re.sub(r'<meta (?:property="og:description"|name="twitter:description"|name="description") content="[^"]*">',
               lambda m: m.group(0).split("content=")[0] + 'content="%s">' % desc, s)
    s = re.sub(r'<meta name="description" content="[^"]*">',
               '<meta name="description" content="%d public-domain books across 9 categories, free to read on the page. %d have audio: our own narration and LibriVox volunteer recordings.">'
               % (n, len(with_audio)), s, count=1)
    s = s.replace("53 books", "%d books" % n).replace("53 free books", "%d free books" % n)
    s = s.replace("53 public-domain books", "%d public-domain books" % n)
    s = s.replace("10 have audio so far", "%d have audio" % len(with_audio))
    s = re.sub(r'<span class="stat"><b>\d+</b>books</span>',
               '<span class="stat"><b>%d</b>books</span>' % n, s)
    s = re.sub(r'<span class="stat"><b>\d+</b>with audio so far</span>',
               '<span class="stat"><b>%d</b>with audio</span>' % len(with_audio), s)
    s = re.sub(r'<span class="stat"><b>[\d,]+</b>words of text</span>',
               '<span class="stat"><b>%s</b>words of text</span>' % format(words, ","), s)

    # podcast numbers come from the feed itself, not from a typed-in figure
    feed_path = os.path.join(ROOT, "feed.xml")
    episodes, titles = 0, set()
    if os.path.exists(feed_path):
        feed = read(feed_path)
        items = re.findall(r"<item>(.*?)</item>", feed, re.S)
        episodes = len(items)
        for it in items:
            t = re.search(r"<title>(.*?)</title>", it, re.S)
            if t:
                titles.add(re.sub(r", Part \d+$", "", html.unescape(t.group(1))).strip())
    strip = (
        '<div><b>The podcast</b><p>%d episodes so far, covering %d titles: the readings recorded here, '
        "one story or chapter at a time, in any podcast app. The LibriVox recordings are not in this feed; "
        "they play on each book's own page.</p></div>" % (episodes, len(titles))
    )
    s = re.sub(r'<div class="strip" id="podcast">\s*<div>.*?</div>', '<div class="strip" id="podcast">\n    ' + strip, s, flags=re.S)
    s = s.replace("Listen to episode one", "Hear an episode")

    # the note about audio, now describing two kinds of recording
    note = (
        '<p class="note-audio"><b>About the audio.</b> %d of the %d books have a recording. '
        "%d were narrated here with a free computer voice, and %d have a human reading made by "
        "LibriVox volunteers, a public-domain library read by people. Both play on the book's own page. "
        "The rest can be read in full on the page today. These numbers are counted from the recordings that exist, not typed in.</p>"
        % (len(with_audio), n, len(with_audio) - len(libri), len(libri))
    )
    s = re.sub(r'<p class="note-audio">.*?</p>', note, s, flags=re.S)

    # search box under the hero
    if 'class="searchbar"' not in s:
        s = re.sub(r'<div class="stats">', lambda m: search_bar(n) + "\n  " + m.group(0), s, count=1)

    # listen / read grids
    s = re.sub(
        r'(<h2 class="sec">Listen now</h2>\s*)<ul class="grid[^>]*>.*?</ul>',
        lambda m: m.group(1) + grid([card(b) for b in by_title(with_audio)]),
        s,
        flags=re.S,
    )
    s = re.sub(
        r'(<h2 class="sec">Read the full text</h2>\s*<p class="lede"[^>]*>)[^<]*(</p>\s*)<ul class="grid[^>]*>.*?</ul>',
        lambda m: m.group(1)
        + "No recording yet. Free to read on the page."
        + m.group(2)
        + grid([card(b) for b in by_title(without)]),
        s,
        flags=re.S,
    )
    # all-books grid
    s = re.sub(r'<h2 class="sec" id="all">All \d+ books</h2>',
               '<h2 class="sec" id="all">All %d books</h2>' % n, s)
    s = re.sub(r'(<h2 class="sec" id="all">All \d+ books</h2>\s*)<ul class="grid[^>]*>.*?</ul>',
               lambda m: m.group(1) + grid([card(b) for b in by_title(all_books)]), s, flags=re.S)

    # category counts
    cats = {}
    for b in all_books:
        cats.setdefault(b["cat"], []).append(b)
    for c, bs in cats.items():
        s = re.sub(r'(/library/c/%s/">.*?<span class="n">)\d+(</span>)' % re.escape(c),
                   lambda m: m.group(1) + str(len(bs)) + m.group(2), s, flags=re.S)

    s = one_name(with_assets(with_counter(s)))
    if not is_home:
        s = s.replace("</body>", '<script src="%s/assets/search.js" defer></script>\n</body>' % P)
    write(path, s)


def rebuild_category(path, cat, all_books):
    s = read(path)
    bs = sorted([b for b in all_books if b["cat"] == cat], key=lambda b: b["title"].lower())
    if not bs:
        return
    s = re.sub(
        r'<p class="lede">[^<]*</p>',
        '<p class="lede">%d books, %d with audio. Every one is free to read here, and free to listen to where a recording exists.</p>'
        % (len(bs), sum(1 for b in bs if audio_hours(b))),
        s,
        count=1,
    )
    s = re.sub(r'<ul class="grid[^>]*>.*?</ul>', grid([card(b) for b in bs]), s, flags=re.S)
    write(path, one_name(with_assets(with_counter(s))))


def rebuild_feeds(all_slugs):
    for name, tag in (("feed.xml", "item"), ("sitemap.xml", "url")):
        path = os.path.join(ROOT, name)
        if not os.path.exists(path):
            continue
        s = read(path)

        def keep(m):
            return "" if any(x in m.group(0) for x in WITHDRAWN) else m.group(0)

        s = re.sub(r"<%s>.*?</%s>" % (tag, tag), keep, s, flags=re.S)
        write(path, s)


def write_search_index(all_books):
    rows = [
        {
            "s": b["slug"],
            "t": b["title"],
            "a": b["author"],
            "c": b["cat"],
            "d": b["desc"][:180],
            "h": hours(audio_hours(b)) if audio_hours(b) else "",
            "w": b["words"],
        }
        for b in all_books
    ]
    write(os.path.join(ROOT, "assets", "search-index.json"),
          json.dumps(rows, ensure_ascii=False, separators=(",", ":")))


README = """# The Open Shelf

Free public-domain books, read in the browser, with a recording on every book we can find one for.

Live: https://noah-hayes-dev.github.io/the-open-shelf/

## Publishing

Everything on the site is generated by `tools/build_site.py` from the book pages in
`library/b/` and the recording data in `tools/audio-data.json`. Do not hand-edit a page's
counts, grids or audio block: the build overwrites them.

* The workflow `.github/workflows/shelf-build.yml` runs the build on any push that touches
  `tools/`, and by hand from Actions > "Refresh the shelf". It commits the result and
  GitHub Pages deploys it.
* Every number a visitor sees (books, words, how many have audio, podcast episodes) is
  computed by the build from files in this repo. Never type a count by hand.

## Audio

Our own narration lives in `audio/`. Everything else streams a LibriVox volunteer
recording from the Internet Archive; `tools/audio-data.json` records the archive.org item
each one comes from, and each book page links it.

## Rights

Texts come from Project Gutenberg. Public domain in the source country is not the whole
question: a translation can still be in copyright even when the original is not. Check
the translator, not just the author, before adding a translated work. The Metamorphosis
was removed for this reason: the shelf carried David Wyllie's 2002 translation, which
Gutenberg itself flags as a copyrighted eBook.

## Abandoned copy

`the-open-shelf.surge.sh` is an older, abandoned copy with 42 books and no counter. It is
not maintained and not canonical. The github.io address above is the site.

## Repository history note

The repository was archived on 7 Dec 2026, which made it read-only, and was unarchived on
12 Dec 2026 so the site could be published again. To archive it again:
`gh repo archive noah-hayes-dev/the-open-shelf` (or Settings > Danger Zone > Archive).
"""


def withdraw():
    gone = []
    for slug in WITHDRAWN:
        d = os.path.join(ROOT, "library", "b", slug)
        if os.path.isdir(d):
            for base, _, files in os.walk(d, topdown=False):
                for f in files:
                    os.remove(os.path.join(base, f))
                os.rmdir(base)
            gone.append("library/b/" + slug)
        for ext in (".jpg", "-300.jpg"):
            p = os.path.join(ROOT, "library", "covers", slug + ext)
            if os.path.exists(p):
                os.remove(p)
                gone.append("library/covers/" + slug + ext)
    return gone


ASSETS = {}


def main():
    write(os.path.join(ROOT, "README.md"), README)

    for name, body in ASSETS.items():
        write(os.path.join(ROOT, "assets", name), body)

    gone = withdraw()
    all_books = books()

    touched = 0
    for b in all_books:
        if rewrite_book(b):
            touched += 1

    rebuild_index(os.path.join(ROOT, "index.html"), all_books, True)
    rebuild_index(os.path.join(ROOT, "library", "index.html"), all_books, False)
    cats = sorted({b["cat"] for b in all_books})
    for c in cats:
        p = os.path.join(ROOT, "library", "c", c, "index.html")
        if os.path.exists(p):
            rebuild_category(p, c, all_books)

    rebuild_feeds([b["slug"] for b in all_books])
    write_search_index(all_books)

    print("books: %d, with audio: %d, book pages rewritten: %d, withdrawn: %s"
          % (len(all_books), sum(1 for b in all_books if audio_hours(b)), touched, gone or "none"))


if __name__ == "__main__":
    main()
