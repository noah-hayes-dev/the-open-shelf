# Two builds, and the gap between them

`sh shelf/build.sh` makes two trees from the same source, side by side in
`shelf/dist`:

- `dist/public` — the shelf a stranger gets. The 52 public-domain books, and no
  trace of the private file at all.
- `dist/mine` — the same shelf plus `private.json` and `private/`. Built only for
  his own phone.

Both are a local package. Nothing in CI runs this script: GitHub Pages serves the
repository root directly, so what is live is the source tree itself, and
`dist/public` matches the live site because it is copied from that tree, not
because it is what got deployed. Running the script is a step someone takes by
hand when a tree has to leave the machine. It copies the files it finds and skips
the ones that are absent, so a missing optional file does not stop a build.

`shelf/.gitignore` keeps the private catalogue and the built trees out of the
repository and out of every commit — including the repository's own workflow,
which runs `git add -A` when it rebuilds:

    private.json
    private/
    dist/
    _*.html
    __pycache__/
    *.pyc
    audio/
    .env
    .env.*
    *.key
    *.pem

Tested rather than assumed: with a `private.json`, a `private/` directory
holding a book, a `dist/` tree, a `.pyc`, a private audio file, a draft page and
an `.env` present in `shelf/`, `git status` listed none of them, and still listed
a plain public file sitting beside them.

That is why the deployed site returns 404 for `private.json`: the file has never
been published, and it must not be, because the repository is public.

**Where his own books go.** Anything imported from the phone, and every book that
belongs to him rather than to the public shelf, lives under
`shelf/private/books/`. Never `shelf/books/`: that directory is tracked and holds
the 52 public books, so a blanket ignore there would swallow a real public book
while looking like it was protecting something.

## The gap

**Nothing puts a `mine` build on a device.** The build exists and the private
band works — `shelf.js` fetches `./private.json`, and when it has books the shelf
draws a separate band headed "Yours" and plays them through the identical player.
But how that build reaches a phone was never designed, so the band has never been
fed and the shelf he opens is only ever the 52 public books.

The private band needs its books at the same origin as the shelf. The player
fetches `books/<slug>/book.json` and the audio relative to it, and the offline
layer only stores same-origin responses, so the books must be served from
wherever the shelf is served from. **Drive cannot be that origin**: a browser
fetch to Drive comes back 403 with no CORS headers, public file or not. Storage
is not a source.

## The two routes, and what each costs

**A. Import from the phone.** He downloads a book from the Drive app to the
phone's own storage, and the app takes it through a file picker, keeps it on the
device and plays it.
Costs: a small build — a way to pick a file, a place to keep it (a Blob in
IndexedDB, re-created as a blob URL each session), a book entry on the shelf, and
the player accepting a local file as a chapter source. Nothing leaves the phone,
there is no origin to host, and it plays with no signal afterwards.
Limitation: a picked file has no cue file, so it plays wordless — cover and title,
and no claim about the words, which is the rule the player already follows.

**B. A gated private host.** Cloudflare Pages or Netlify, both free at this size,
with a gate in front.
Costs: nothing to build — the `mine` tree deploys as it is — but the address is
public behind a password. He has said a password on a public site is not
acceptable for in-copyright books, so this route needs his agreement, not just a
build.

Route A is the one that needs no decision from him about exposure; it needs the
build. Route B needs the decision more than the work. Neither is built.

## Getting the books into shape

`shelf/tools/mkparts.py` cuts one long recording into parts that each fit under
the 25 MiB upload limit (the limit is real: the upload path refuses anything
larger, measured at 26,214,400 bytes) and writes the `book.json` that plays them
as chapters. A part is a chapter to the player, so no app code changes for a book
in parts. It prints a catalogue entry carrying the length, because the shelf reads
the length from the catalogue and never from `book.json`; a book without that
field shows no time left.

## Where the fonts came from

`shelf/fonts/` holds Inter, Source Serif 4 and their licence. They were not in
this repository until 2026-12-23: the shelf had been rendering in system
fallbacks without anyone noticing, and the service worker's precache was failing
because it asked for both files. They were read by path out of the `waqt-shelf`
branch of `noah-hayes-dev/waqt` at commit `e8fce33`, from a git bundle of that
branch, and committed here as ordinary new files. The upload form set that
commit's message ("Add files via upload") before it could be changed, which is
why the provenance is written down here instead.

That is also how the precache fault was found; the section below has the
measurement.

## The precache must not be addAll

The service worker precaches the shell on install. That list has to be filed one
file at a time: `cache.addAll` is all or nothing, so a single missing file leaves
the cache **empty** and says nothing, which is a working-looking install and a
cold first open with no signal that finds nothing.

Measured, with the two font files missing from the deployed tree, which is how
the fault was found:

- `addAll` over the whole list: `waqt-shell-v1` exists and holds **0 entries**.
- one `cache.add` per file: **11 entries**, every file except the two fonts, and
  the worker names the two it could not fetch.

So a miss costs that file and nothing else, and the next missing file is a
finding in the console rather than a mystery. If the list is ever edited, keep
the per-file form and keep the warning.

The outer failure is named too: if opening the cache itself is refused, as it is
when storage is blocked, the worker warns with the error instead of ending in a
silent empty cache.
