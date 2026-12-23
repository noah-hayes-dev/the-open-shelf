# What the player reads

The app follows the timing that comes with a book. It never transcribes audio and never
guesses a sentence boundary.

One folder per book, dropped into `library/<slug>/`:

```
library/bartleby-the-scrivener/
  book.json
  cover.jpg
  audio/01.mp3
  audio/02.mp3
  cues/01.vtt
  cues/02.vtt
```

`book.json`

```json
{
  "slug": "bartleby-the-scrivener",
  "title": "Bartleby, the Scrivener",
  "author": "Herman Melville",
  "category": "fiction",
  "chapters": [
    { "title": "Chapter 1", "audio": "audio/01.mp3", "cues": "cues/01.vtt", "seconds": 1802 }
  ]
}
```

`cues/01.vtt` is plain WebVTT, one cue per sentence:

```
WEBVTT

00:00:00.000 --> 00:00:03.480
I am a rather elderly man.

00:00:03.480 --> 00:00:08.120
The nature of my avocations for the last thirty years
```

The timing can also live inside `book.json`, which is how the shelf ships it: a
book is then one file to deploy and one file to save to the phone.

```json
{ "title": "Complete reading", "audio": "audio/01.mp3", "seconds": 404,
  "cues": [ { "s": 0.0, "e": 1.08, "t": "The Raven" } ] }
```

`tools/mkcues.py` makes either form. It transcribes the recording with word-level
timestamps, matches those words in order against the chapter text, and refuses to
write anything when less than 95% of the words line up, so a cue file is always
measured from the audio rather than guessed:

    pip install faster-whisper
    python3 tools/mkcues.py --text books/the-raven/text/1.txt \
        --audio /tmp/the-raven-1.mp3 --seconds 404 \
        --write books/the-raven/book.json --chapter 0

Silences

- Cues do not cover the pauses. A silence over a second, at the end of a stanza or
  after a full stop, is a gap in the cue list, and the lit line simply stays on the
  line that was last spoken until the next cue starts. The Raven has three such
  gaps and that is correct.
- Do not close a gap by stretching a cue. The highlight would then sit on a line
  before the voice reaches it, which is the worse of the two errors: the app would
  be claiming a sentence that is not being spoken yet.

Rules

- One cue per sentence, in the order it is spoken. The cue text is exactly what the voice
  says, so the highlighted line and the audio cannot drift apart.
- Times are the real length of that sentence's own audio, captured when it was made.
- If a chapter has no cues file, the app plays the audio and shows the cover and the
  chapter name. It does not invent words.
- Everything inside the book folder is what gets saved to the phone for offline play.

Saving to the phone

- The save walks `bookFiles()` in `player.js`: `book.json`, then for each chapter its
  audio, its text, and a cue file only if the chapter names one as a path, then the
  cover. Cues that live inside `book.json` are already saved with it and must not be
  added again.
- Test a save on a book that has cues. The wordless recording is no longer a
  representative save test: it is missing the entry the cue-carrying books have, and
  a save that stops at "Saved 4 of 5" looks perfect on it.
