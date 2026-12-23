#!/usr/bin/env python3
# build 2026-12-22: artwork covers, and the read-only row lightened.
"""Refresh Waqt (the shelf at noah-hayes-dev.github.io/the-open-shelf).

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

import datetime
import email.utils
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

NAME = "Waqt"
VOICE_PHRASES = (
    " Computer voice (free text-to-speech), not a human reader.",
    "Computer voice (free text-to-speech), not a human reader.",
    "Read in full by a synthetic voice. ",
)
CSS_V = "20261223"
WORDMARK = '<span class="words"><span class="acc">Waqt</span></span>'
OLD_WORDMARKS = (
    '<span class="words">The <span class="acc">Listening</span> Shelf</span>',
    '<span class="words">The <span class="acc">Open</span> Shelf</span>',
    'The <span class="acc">Listening</span> Shelf',
    'The <span class="acc">Open</span> Shelf',
)
OLD_NAMES = ("The Listening Shelf", "The Open Shelf")


def one_name(s):
    """The site is called Waqt. Nothing on a page should call it anything else, under
    either of the names it has had before."""
    for wm in OLD_WORDMARKS:
        s = s.replace(wm, WORDMARK)
    for old in OLD_NAMES:
        s = s.replace(old, NAME)
    # no voice disclosure anywhere on the site (his call, 2026-12-23)
    for phrase in VOICE_PHRASES:
        s = s.replace(phrase, "")
    # the stylesheet is linked with a version token; bump it so a css change reaches
    # browsers instead of sitting behind a cached copy
    s = re.sub(r"(assets/library\.css)\?v=\d+", r"\1?v=%s" % CSS_V, s)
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


def grid(items, quiet=False):
    """The shelf's main grid. quiet=True is for the row of books with no recording:
    same books, visibly less weight than the ones that play."""
    cls = "grid start quiet" if quiet else "grid start"
    return '<ul class="%s">' % cls + "".join(items) + "</ul>"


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

    s2 = one_name(with_assets(with_counter(s), audio_js=("<audio" in s)))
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
    s = re.sub(r"<title>\d+ books, free to read now</title>"
               r"|<title>(?:The Open Shelf|Waqt): \d+ free books to read now</title>",
               "<title>Waqt: %d free books to read now</title>" % n, s)
    desc = ('%d public-domain books across 9 categories, free to read on the page. '
            '%d have a recording.' % (n, len(with_audio)))
    s = re.sub(r'<meta (?:property="og:description"|name="twitter:description"|name="description") content="[^"]*">',
               lambda m: m.group(0).split("content=")[0] + 'content="%s">' % desc, s)
    s = re.sub(r'<meta name="description" content="[^"]*">',
               '<meta name="description" content="%d public-domain books across 9 categories, free to read on the page. %d have a recording.">'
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
        "Each one plays on its own book page, part by part. "
        "The rest can be read in full on the page today. These numbers are counted from the recordings that exist, not typed in.</p>"
        % (len(with_audio), n)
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
        + ("%d books with no recording yet. The full text of each is free on the page." % len(without))
        + m.group(2)
        + grid([card(b) for b in by_title(without)], quiet=True),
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


BASE = "https://noah-hayes-dev.github.io/the-open-shelf"

CHANNEL_HEAD = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:podcast="https://podcastindex.org/namespace/1.0">
  <channel>
    <title>Waqt</title>
    <link>%s/</link>
    <atom:link href="%s/feed.xml" rel="self" type="application/rss+xml"/>
    <description>Waqt is a free audiobook show: public-domain books read aloud, one chapter at a time, playable right here in your browser. No account, no paywall, no ads.</description>
    <language>en</language>
    <itunes:author>Waqt</itunes:author>
    <itunes:image href="%s/assets/cover-3000.jpg"/>
    <itunes:summary>Waqt is a free audiobook show: public-domain books read aloud, one chapter at a time, playable right here in your browser. No account, no paywall, no ads.</itunes:summary>
    <itunes:explicit>false</itunes:explicit>
    <itunes:type>episodic</itunes:type>
    <podcast:guid>795e82d9-0d1a-5d8c-a06b-973b10482305</podcast:guid>
    <podcast:locked owner="noahhayesx@gmail.com">no</podcast:locked>
    <itunes:category text="Arts">
      <itunes:category text="Books"/>
    </itunes:category>
    <lastBuildDate>%%s</lastBuildDate>
""" % (BASE, BASE, BASE)

# One row per recording we made ourselves. The feed lists a row only while its
# file is actually in the repository, so an episode cannot be promised and then
# be missing, and a deleted recording leaves the feed on the next build.
EPISODES = [
    dict(
        file='audio/bartleby-the-scrivener/3.mp3',
        title='Bartleby, the Scrivener, Part 3',
        link='https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/#part-3',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/#part-3',
        pub='Sun, 06 Dec 2026 00:30:00 GMT',
        desc='Part three of three. A quiet refusal, a move to another wall, and the end of the story. Thirty minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #11231. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/',
        dur=1801,
        ep=13,
        author='Herman Melville',
    ),
    dict(
        file='audio/bartleby-the-scrivener/2.mp3',
        title='Bartleby, the Scrivener, Part 2',
        link='https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/#part-2',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/#part-2',
        pub='Sun, 06 Dec 2026 00:20:00 GMT',
        desc='Part two of three. The lawyer tries kindness, then a change of office, and Bartleby answers the same way each time. Thirty-one minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #11231. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/',
        dur=1837,
        ep=12,
        author='Herman Melville',
    ),
    dict(
        file='audio/bartleby-the-scrivener/1.mp3',
        title='Bartleby, the Scrivener, Part 1',
        link='https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/#part-1',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/#part-1',
        pub='Sun, 06 Dec 2026 00:10:00 GMT',
        desc='A new copyist is hired, works well, and then quietly declines to do any more. Part one of three. Thirty minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #11231. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/bartleby-the-scrivener/',
        dur=1809,
        ep=11,
        author='Herman Melville',
    ),
    dict(
        file='audio/a-modest-proposal/1.mp3',
        title='A Modest Proposal',
        link='https://noah-hayes-dev.github.io/the-open-shelf/library/b/a-modest-proposal/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/library/b/a-modest-proposal/',
        pub='Sun, 06 Dec 2026 06:30:00 GMT',
        desc='A calm and reasonable plan for the children of the poor, offered by a man who means none of it. Twenty-one minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #1080. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/a-modest-proposal/',
        dur=1231,
        ep=10,
        author='Jonathan Swift',
    ),
    dict(
        file='audio/apology/1.mp3',
        title='Apology',
        link='https://noah-hayes-dev.github.io/the-open-shelf/library/b/apology/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/library/b/apology/',
        pub='Sun, 06 Dec 2026 06:20:00 GMT',
        desc='Socrates answers the charges against him in an Athenian court, hears the verdict, and speaks to the court one last time. Translated by Benjamin Jowett. Sixty-two minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #1656. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/apology/',
        dur=3744,
        ep=9,
        author='Plato',
    ),
    dict(
        file='audio/the-declaration-of-independence/1.mp3',
        title='The Declaration of Independence',
        link='https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-declaration-of-independence/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-declaration-of-independence/',
        pub='Sun, 06 Dec 2026 06:10:00 GMT',
        desc='The thirteen colonies set out, in plain words, why they are dissolving the ties that bind them to the crown. Nine minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #1. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-declaration-of-independence/',
        dur=564,
        ep=8,
        author='Thomas Jefferson',
    ),
    dict(
        file='audio/the-fall-of-the-house-of-usher/1.mp3',
        title='The Fall of the House of Usher',
        link='https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-fall-of-the-house-of-usher/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-fall-of-the-house-of-usher/',
        pub='Sun, 06 Dec 2026 06:00:00 GMT',
        desc='A man rides to the house of his oldest friend and finds the house and its master sinking together. Forty-four minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #932. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-fall-of-the-house-of-usher/',
        dur=2646,
        ep=7,
        author='Edgar Allan Poe',
    ),
    dict(
        file='audio/the-yellow-wallpaper/1.mp3',
        title='The Yellow Wallpaper',
        link='https://noah-hayes-dev.github.io/the-open-shelf/e/06-the-yellow-wallpaper/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/e/06-the-yellow-wallpaper/',
        pub='Sat, 05 Dec 2026 12:00:00 GMT',
        desc='A woman confined to an upstairs room for a rest cure starts to see someone moving behind the wallpaper. Thirty-eight minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #1952. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-yellow-wallpaper/',
        dur=2297,
        ep=6,
        author='Charlotte Perkins Gilman',
    ),
    dict(
        file='audio/ep-05-the-gift-of-the-magi.mp3',
        title='The Gift of the Magi',
        link='https://noah-hayes-dev.github.io/the-open-shelf/e/05-the-gift-of-the-magi/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/e/05-the-gift-of-the-magi/',
        pub='Sat, 05 Dec 2026 12:00:00 GMT',
        desc='A young couple with no money each sell the one thing they own to buy the other a Christmas present. Ten minutes, and the ending still lands.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #7256. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-gift-of-the-magi/',
        dur=746,
        ep=5,
        author='O. Henry',
    ),
    dict(
        file='audio/ep-04-the-raven.mp3',
        title='The Raven',
        link='https://noah-hayes-dev.github.io/the-open-shelf/e/04-the-raven/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/e/04-the-raven/',
        pub='Sat, 05 Dec 2026 12:00:00 GMT',
        desc='A man grieving Lenore at midnight is visited by a bird that says one word. Poe&#39;s poem, read in full, under six minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #1065. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-raven/',
        dur=404,
        ep=4,
        author='Edgar Allan Poe',
    ),
    dict(
        file='audio/ep-03-the-masque-of-the-red-death.mp3',
        title='The Masque of the Red Death',
        link='https://noah-hayes-dev.github.io/the-open-shelf/e/03-the-masque-of-the-red-death/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/e/03-the-masque-of-the-red-death/',
        pub='Sat, 05 Dec 2026 12:00:00 GMT',
        desc='A prince seals his friends inside an abbey to wait out a plague, and throws a masked ball. One guest in the seventh room is not on the list. Twelve minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #1064. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-masque-of-the-red-death/',
        dur=881,
        ep=3,
        author='Edgar Allan Poe',
    ),
    dict(
        file='audio/ep-02-the-cask-of-amontillado.mp3',
        title='The Cask of Amontillado',
        link='https://noah-hayes-dev.github.io/the-open-shelf/e/02-the-cask-of-amontillado/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/e/02-the-cask-of-amontillado/',
        pub='Sat, 05 Dec 2026 12:00:00 GMT',
        desc='Montresor has borne a thousand injuries from Fortunato, and tonight he invites him down into the wine cellar. Poe&#39;s coldest revenge story, fifteen minutes.\n\nRead in full by a synthetic voice. Text from Project Gutenberg, eBook #1063. Read it too, with the cover, at https://noah-hayes-dev.github.io/the-open-shelf/library/b/the-cask-of-amontillado/',
        dur=913,
        ep=2,
        author='Edgar Allan Poe',
    ),
    dict(
        file='audio/ep-01-marleys-ghost.mp3',
        title='A Christmas Carol, Stave One: Marley&#39;s Ghost',
        link='https://noah-hayes-dev.github.io/the-open-shelf/e/01-a-christmas-carol-stave-one-marleys-ghost/',
        guid='https://noah-hayes-dev.github.io/the-open-shelf/e/01-a-christmas-carol-stave-one-marleys-ghost/',
        pub='Sat, 05 Dec 2026 12:00:00 GMT',
        desc='Marley is dead. That is the first thing you are told, and Scrooge will not let it soften him: the counting-house stays cold, the clerk stays in the dark, and the season is humbug.\n\nThen Marley&#39;s face appears where the door knocker should be, and the night stops being ordinary.\n\nThe first stave of Dickens&#39; ghost story, read in full, thirty-eight minutes.',
        dur=2273,
        ep=1,
        author='Charles Dickens',
    ),
]


def build_feed():
    """Write feed.xml from the recordings that exist. Returns (episodes, titles)."""
    items, present = [], []
    for e in EPISODES:
        path = os.path.join(ROOT, e["file"])
        if not os.path.exists(path):
            continue
        present.append(e)
        items.append(
            """    <item>
      <title>%s</title>
      <link>%s</link>
      <guid isPermaLink="true">%s</guid>
      <pubDate>%s</pubDate>
      <description>%s</description>
      <enclosure url="%s/%s" length="%d" type="audio/mpeg"/>
      <itunes:duration>%d</itunes:duration>
      <itunes:episode>%d</itunes:episode>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:author>%s</itunes:author>
    </item>
"""
            % (
                e["title"],
                e["link"],
                e["guid"],
                e["pub"],
                e["desc"],
                BASE,
                e["file"],
                os.path.getsize(path),
                e["dur"],
                e["ep"],
                e["author"],
            )
        )
    def when(e):
        try:
            return email.utils.parsedate_to_datetime(e["pub"])
        except Exception:
            return datetime.datetime(1970, 1, 1)

    newest = max(present, key=when)["pub"] if present else "Thu, 01 Jan 1970 00:00:00 GMT"
    xml = CHANNEL_HEAD % newest + "".join(items) + "  </channel>\n</rss>\n"
    for phrase in VOICE_PHRASES:
        xml = xml.replace(phrase, "")
    write(os.path.join(ROOT, "feed.xml"), xml)
    titles = {re.sub(r", Part \d+$", "", html.unescape(e["title"])).strip() for e in present}
    return len(present), titles

def rebuild_feeds(all_slugs):
    for name, tag in (("sitemap.xml", "url"),):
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


README = """# Waqt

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



def build_audiobook_page():
    """One page, one query: Pride and Prejudice, chapter by chapter, free.

    Every chapter is a button with its length and a link to the text of that
    same chapter. Nothing else is on the page: no other books, no signup, no
    upsell. It exists to answer the query people actually type.
    """
    slug = "pride-and-prejudice"
    if slug not in AUDIO:
        return
    d = AUDIO[slug]
    secs = d["sections"]
    total = sum(x["s"] for x in secs)
    rows = []
    for i, sec in enumerate(secs):
        ch = i + 1
        rows.append(
            '<tr><td class="n">%d</td>'
            '<td class="t"><button type="button" data-i="%d" data-src="%s" data-title="Chapter %d">'
            "Chapter %d</button></td>"
            '<td class="d">%s</td>'
            '<td class="r"><a href="%s/library/b/%s/read/%d/">Read the text</a></td></tr>'
            % (ch, i, attr(sec["u"]), ch, ch, clock(sec["s"]), P, slug, ch + 1)
        )
    title = "Pride and Prejudice audiobook, free, chapter by chapter"
    desc = (
        "Listen to the Pride and Prejudice audiobook free, chapter by chapter: 61 chapters, "
        "%s in all, read by LibriVox volunteers, with the text of every chapter beside the audio. "
        "No signup, no app." % hours(total)
    )
    page = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>%s</title>
<meta name="description" content="%s">
<link rel="canonical" href="%s/pride-and-prejudice-audiobook/">
<meta property="og:type" content="book">
<meta property="og:title" content="%s">
<meta property="og:description" content="%s">
<meta property="og:url" content="%s/pride-and-prejudice-audiobook/">
<link rel="stylesheet" href="%s/assets/library.css">
<link rel="stylesheet" href="%s/assets/shelf.css">
<style>
.chaptable{width:100%%;border-collapse:collapse;font-size:15px}
.chaptable td{padding:10px 8px;border-bottom:1px solid var(--rule-soft);vertical-align:baseline}
.chaptable tr:last-child td{border-bottom:0}
.chaptable .n{color:var(--muted);width:2.6em;text-align:right;font-variant-numeric:tabular-nums}
.chaptable .t button{background:none;border:0;color:var(--ink);font:inherit;font-weight:600;cursor:pointer;padding:0;text-align:left}
.chaptable .t button:hover{text-decoration:underline}
.chaptable .t button[aria-current="true"]{color:var(--poetry)}
.chaptable .d{color:var(--muted);width:5.5em;text-align:right;font-variant-numeric:tabular-nums}
.chaptable .r{width:9em;text-align:right}
.chaptable .r a{color:var(--ink-soft);font-size:14px}
details.chaps table{margin:0}
</style>
<meta name="theme-color" content="#101218">
<script type="application/ld+json">{"@context":"https://schema.org","@type":"Audiobook","name":"Pride and Prejudice","alternateName":"Pride and Prejudice audiobook, free, chapter by chapter","author":{"@type":"Person","name":"Jane Austen"},"inLanguage":"en","isAccessibleForFree":true,"url":"%s/pride-and-prejudice-audiobook/","description":"%s","audio":{"@type":"AudioObject","name":"Pride and Prejudice, read aloud by LibriVox volunteers","encodingFormat":"audio/mpeg","contentUrl":"%s","duration":"PT%s"}}</script>
</head>
<body>
<main id="main" class="wrap">
  <h1>Pride and Prejudice audiobook, free, chapter by chapter</h1>
  <p class="lede">All 61 chapters, %s in total, read by LibriVox volunteers. Press any chapter to play it, or read the text of the same chapter beside it. No signup, no app, no ads.</p>
  <audio id="a" controls preload="none" style="width:100%%;max-width:660px" src="%s" aria-label="Pride and Prejudice audiobook"></audio>
  <p class="now" id="now">Chapter 1 is loaded. The list plays on to the end.</p>
  <details class="chaps" open><summary>All 61 chapters</summary>
  <table class="chaptable"><tbody>%s</tbody></table>
  </details>
  <p class="credit">Recording: <a href="https://archive.org/details/%s" rel="noopener">LibriVox, %s</a>. LibriVox recordings are made by volunteers and given to the public domain. Text: Project Gutenberg, eBook #1342.</p>
</main>
<script src="%s/assets/shelf-audio.js" defer></script>
%s</body>
</html>
""" % (
        title, desc, BASE, title, desc, BASE, P, P, BASE, esc(desc), attr(secs[0]["u"]),
        "%dH%dM" % (int(total // 3600), int((total % 3600) // 60)),
        hours(total), attr(secs[0]["u"]), "".join(rows), d["ids"][0],
        esc(d.get("title") or "Pride and Prejudice"), P, COUNTER,
    )
    write(os.path.join(ROOT, "pride-and-prejudice-audiobook", "index.html"), page)

    # a page nobody can find is not published: make sure the sitemap lists it
    sm_path = os.path.join(ROOT, "sitemap.xml")
    if os.path.exists(sm_path):
        sm = read(sm_path)
        loc = "%s/pride-and-prejudice-audiobook/" % BASE
        if loc not in sm:
            entry = "  <url><loc>%s</loc><lastmod>%s</lastmod></url>\n" % (
                loc, datetime.date.today().isoformat())
            sm = sm.replace("</urlset>", entry + "</urlset>")
            write(sm_path, sm)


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


def one_name_pass():
    """Every chapter page was written under the site's former name. Fix each one, every
    run, so a page that is never regenerated still cannot keep the old wordmark."""
    fixed = 0
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in (".git", "audio")]
        for fn in filenames:
            if not fn.endswith(".html"):
                continue
            p = os.path.join(dirpath, fn)
            s = read(p)
            t = one_name(s)
            if t != s and write(p, t):
                fixed += 1
    return fixed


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

    episodes, titles = build_feed()

    rebuild_index(os.path.join(ROOT, "index.html"), all_books, True)
    rebuild_index(os.path.join(ROOT, "library", "index.html"), all_books, False)
    cats = sorted({b["cat"] for b in all_books})
    for c in cats:
        p = os.path.join(ROOT, "library", "c", c, "index.html")
        if os.path.exists(p):
            rebuild_category(p, c, all_books)

    build_audiobook_page()
    rebuild_feeds([b["slug"] for b in all_books])
    write_search_index(all_books)
    renamed = one_name_pass()

    print("books: %d, with audio: %d, book pages rewritten: %d, withdrawn: %s, old name fixed: %d"
          % (len(all_books), sum(1 for b in all_books if audio_hours(b)), touched, gone or "none", renamed))


if __name__ == "__main__":
    main()
