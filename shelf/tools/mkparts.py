#!/usr/bin/env python3
"""Cut one long recording into parts that each fit under a size limit, and write
the book.json that plays them as chapters.

Why this exists: a 195 MB book cannot be uploaded to Drive in one piece, because
the upload path refuses anything over 25 MiB. A part is just a chapter to the
player, so a book in eight parts plays with no change to the app. The split has
to happen here, on the machine that holds the file.

    python3 tools/mkparts.py --audio /tmp/meditations.m4a --out /tmp/meditations \
        --title "Meditations" --author "Marcus Aurelius" --cover /tmp/meditations.jpg

Each part is cut on the recording's own timeline with -c copy, so the audio is
not re-encoded and loses nothing. Sizes are checked afterwards: if a part comes
out over the limit, the script cuts again into more parts rather than leaving one
that will be refused.
"""

import argparse
import json
import math
import os
import shutil
import subprocess
import sys

LIMIT = 26214400  # the upload path refuses anything larger, measured


def run(cmd):
    return subprocess.run(cmd, capture_output=True, text=True)


def duration_of(path):
    r = run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
             '-of', 'default=nw=1:nk=1', path])
    try:
        return float(r.stdout.strip())
    except ValueError:
        sys.exit(f'could not read a duration from {path}: {r.stderr.strip()[:200]}')


def cut(src, outdir, parts):
    """Cut src into `parts` even pieces on its own timeline, without re-encoding."""
    total = duration_of(src)
    seg = total / parts
    pattern = os.path.join(outdir, 'part-%02d.m4a')
    for f in os.listdir(outdir):
        if f.startswith('part-'):
            os.remove(os.path.join(outdir, f))
    r = run(['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y', '-i', src,
             '-f', 'segment', '-segment_time', f'{seg:.3f}', '-reset_timestamps', '1',
             '-c', 'copy', pattern])
    if r.returncode != 0:
        sys.exit(f'ffmpeg failed: {r.stderr.strip()[:400]}')
    return sorted(os.path.join(outdir, f) for f in os.listdir(outdir) if f.startswith('part-'))


def drop_tails(files):
    """A cut lands on the timeline, so the last file can be a sliver of a second.
    A sliver is not a part: it is dropped, and the rest keep their order."""
    keep, dropped = [], []
    for f in files:
        if duration_of(f) < 0.5:
            dropped.append(f)
        else:
            keep.append(f)
    for f in dropped:
        os.remove(f)
    if not keep:
        sys.exit('every part came out empty; the recording may be shorter than one part')
    return keep


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True, help='book folder to write into')
    ap.add_argument('--title', required=True)
    ap.add_argument('--author', default='')
    ap.add_argument('--cover', default='')
    ap.add_argument('--limit', type=int, default=LIMIT, help='bytes per part, default 25 MiB')
    ap.add_argument('--label', default='Part', help='what to call each part')
    args = ap.parse_args()

    size = os.path.getsize(args.audio)
    parts = max(1, math.ceil(size / (args.limit * 0.98)))  # a little headroom
    os.makedirs(os.path.join(args.out, 'audio'), exist_ok=True)

    files = cut(args.audio, os.path.join(args.out, 'audio'), parts)
    files = drop_tails(files)
    # a cut on the timeline is only an estimate of size; check, and cut again if needed
    for _ in range(4):
        over = [f for f in files if os.path.getsize(f) > args.limit]
        if not over:
            break
        parts += max(1, len(over))
        files = drop_tails(cut(args.audio, os.path.join(args.out, 'audio'), parts))
    else:
        sys.exit('still over the limit after cutting again; pass a smaller --limit')

    chapters = []
    for i, f in enumerate(files, 1):
        chapters.append({
            'title': f'{args.label} {i}' if len(files) > 1 else args.title,
            'audio': f'audio/{os.path.basename(f)}',
            'seconds': round(duration_of(f), 2),
        })

    cover = ''
    if args.cover:
        os.makedirs(args.out, exist_ok=True)
        cover = f'cover{os.path.splitext(args.cover)[1] or ".jpg"}'
        shutil.copyfile(args.cover, os.path.join(args.out, cover))

    book = {
        'slug': os.path.basename(os.path.normpath(args.out)),
        'title': args.title,
        'author': args.author,
        'category': '',
        'cover': cover or 'cover.jpg',
        'chapters': chapters,
    }
    with open(os.path.join(args.out, 'book.json'), 'w') as fh:
        json.dump(book, fh, separators=(',', ':'))

    biggest = max(os.path.getsize(f) for f in files)
    print(f'{len(files)} parts, largest {biggest:,} bytes, limit {args.limit:,}')
    for c, f in zip(chapters, files):
        print(f'  {c["title"]:<10} {c["seconds"]:>8.1f}s  {os.path.getsize(f):>12,} bytes')

    # the shelf reads the length from the catalogue, not from book.json, so the
    # entry has to carry it; without it the card says nothing about time left
    total = sum(c['seconds'] for c in chapters)
    hours, mins = divmod(int(round(total / 60)), 60)
    dur = (f'{hours}h {mins:02d}m' if hours else f'{mins}m')
    entry = {
        'slug': book['slug'], 'title': book['title'], 'author': book['author'],
        'cover': book['cover'], 'ready': True, 'path': args.out.rstrip('/') + '/book.json',
        'dur': dur,
    }
    print('\ncatalogue entry for books.json or private.json:')
    print('  ' + json.dumps(entry))


if __name__ == '__main__':
    main()
