#!/bin/sh
# Two builds from one source.
#
#   public  the shelf a stranger gets: the 52 public-domain books, and no trace
#           of the private file at all. Safe to deploy anywhere.
#   mine    the same shelf plus the private section. Built only for his own
#           phone. private.json and private/ never go into the public tree.
#
# Usage: sh shelf/build.sh [outdir]      (default: shelf/dist)
#
# The gap this leaves: nothing puts a 'mine' build on a device, so the private
# band has never been fed. BUILD.md, beside this script, says why and what the
# two possible routes cost.

set -e
cd "$(dirname "$0")"
out=${1:-dist}
rm -rf "$out"
mkdir -p "$out/public" "$out/mine"

for f in index.html shelf.css shelf.js books.json fonts player.html player.css player.js sw.js demo books \
         manifest.json icon-180.png icon-192.png icon-512.png; do
  [ -e "$f" ] && cp -R "$f" "$out/public/"
done

cp -R "$out/public/." "$out/mine/"

if [ -f private.json ] && [ -d private ]; then
  cp private.json "$out/mine/"
  cp -R private "$out/mine/"
else
  echo "warning: private.json or private/ missing, 'mine' has no private section" >&2
fi

echo "public: $(find "$out/public" -type f | wc -l | tr -d ' ') files, $(du -sh "$out/public" | cut -f1)"
echo "mine:   $(find "$out/mine" -type f | wc -l | tr -d ' ') files, $(du -sh "$out/mine" | cut -f1)"
