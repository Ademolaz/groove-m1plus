# Queue History

**Sources:** `patch/qhist.c`, `patch/qhist.h` (the log and its loader), `patch/scrobble.c` (the
writer: `sc_qhist`, `sc_unpark_qh`), `tools/qhist_model.py` (the reader's model); constants `QH_*`
in `offsets.inc`; tests in `test/pod/qhist.py`.

The local songs played, newest last, kept on the card so the Queue page can show what was heard
before the playing track. The log is its own small file, not the [Listening Stats](listens.md)
ledger: it needs every song heard a few seconds (skipped ones too), and it must be rewritable for
Clear. There is no setting; Clear is the way to empty it.

## What is kept

- A local song once its seconds heard (`sc.heard`) reach `QH_MIN_S` (3 s), skipped or not. Pauses in
  between count; the seconds need not be in a row.
- **Local songs only** (`sc.local`): no stream, podcast, audiobook, Subsonic or downloaded
  Subsonic track. A song whose path is empty (too long, or with a control byte) has no entry.
- **No clock check:** a device whose clock was never set still gets History, because the file's
  order is the history's order.
- A new play of the same song (repeat one, or the same song later) writes again. The loader keeps
  the newest line of a song (path and CUE start), so it moves to the front.
- Written with Scrobbling and Listening Stats both off, so the poll runs and asks the player
  whatever the switches are ([scrobble](scrobble.md)).

## File

`/mnt/mmc/.m1plus/queue-history` (`QH_FILE`). The data lives on the card because it names library
items.

```
M1H1\n
<cover key, 8 hex>\t<CUE start>\t<title>\t<artist>\t<album>\t<path>\n
```

- **One line per song played, the oldest first.** No timestamp. **Cover key:** `cc_album_key` of
  the playing record (as `recent_note` records it), taken at the first look. **CUE start:**
  `REC_CUE_START`, 0 for a plain file; path and CUE start name the song. Tags are scrobble's
  copies (control bytes are spaces); the path is at most `LS_PATH` - 1 bytes.
- **A reader takes six fields or more:** new fields are only added at the end.
- **Append:** `mkdir` of `CARD_DIR`, one `open(O_APPEND)` + `write` + `fsync` + `close`, the magic
  line first into an empty file. A file that does not end in a newline (a cut write) gets `\x18\n`
  first, so the reader drops the cut line and the new one is not lost with it. A short write is
  not repeated.
- **Not written, tried again:** no card, the kill switch (`home_off`), a failed open or a write of
  nothing. The poll tries again after `LS_RETRY` seconds, and once more when the play is over.
- **Compaction:** the append counts the file's lines; past `QH_COMPACT` (200) entries the file is
  rewritten whole and atomically (`m1_card_write`) with the newest `QH_MAX` (100), a song once,
  the oldest first, the lines as they were. A junk line and a cut last line go with it. A failed
  rewrite leaves the file as it was.
- **Clear** (`qhist_clear`): the file rewritten to the magic line only. Nothing is written without
  a mounted card or with the kill switch.

## Loader (`qhist_load`)

At most `QH_MAX` entries, **newest first**, a song once. Tolerant: a line with a control byte
(the cut-write mark), too few fields, a cover key that is not 8 hex digits, a CUE start that is
not an optional sign and 1-9 digits, a path not starting with `/`, or `QH_LINE` bytes or more is
skipped; a cut last line is dropped. A file whose first line is neither `M1H1` nor a cut one is
not ours (no entries). A file over `QH_READ` (256 KB) is read from its tail. One bad line never
empties History. The file is read into one block and freed before the call returns.

## Writer (`patch/scrobble.c`)

- **Poll:** `sc_judge` calls `sc_qhist` first. When `sc.heard >= QH_MIN_S` it appends the entry
  from the play's own fields (`sc.path`, tags, `sc.cue`, `sc.ckey`), once per play
  (`SC_DONE_QH`); `sc_play` starts the next play with the bit clear.
- **The tag reader's hook never writes.** `scrobble_started` returns only while the settings are
  not read yet (boot), so it never reads a file. A play it ends (`sc_leave` under `sc.hook`) can
  have crossed 3 s only there: a poll saw it playing, then none ran (a page with no timer, the
  screen off), and the next track's start counted the rest of the track as heard. That play's
  line is **parked** in `qhp` (a copy of the fields, filled only while empty, `set` stored last
  behind a compiler barrier) and the next poll writes it first (`sc_unpark_qh`), once, not tried
  again. A second park cannot meet the first: the next play can only gain heard seconds from a
  poll, and every poll unparks first.
- **A switch turned on** while no switch was on for the play (`sc.live` 0) starts that play over at
  the next look, as before the poll ran with both off; `sc.qkeep` carries its `SC_DONE_QH` bit
  across, so the song is not written twice.

## Reader model

`tools/qhist_model.py`: `entries(data)`, `load(data)` (the loader's answer, fields cut at
`QH_DISP` - 1 bytes on a UTF-8 boundary) and `compact(data)` (the file after a rewrite).
`test/pod/qhist.py` checks the payload against it.

## Reader (the Queue page)

[queue](queue.md) "History" is the only reader. It calls `qhist_load` when the page reads the queue
(`qp_load`), keeps the block until the next read or the page's close (`qhist_free`), and calls
`qhist_clear` from its own "Clear" on the History line.

- `qh_entry *qhist_load(int *n)`: `n` entries, newest first, or `NULL` with `*n` 0. An entry holds
  `ckey`, `cue`, `title`, `artist`, `album` (each `QH_DISP` bytes, cut for display) and `path`
  (whole, inside the same block). Free with `qhist_free`.
- `qhist_clear()` returns 0 when done, -1 when not (no card, the kill switch, a failed write).
- The playing song is written at 3 s but not drawn: the page drops the entry whose path and `cue`
  match the playing record.
- The cover key is `ckey`; when that file is missing the page falls back to the album name through
  the cover map.

## Limits

- The parked line is not tried again if the write fails.
- A song first heard in a play that no timer saw (played under a stock page) has no seconds heard
  and no entry.
