# Listening Stats

**Sources:** `patch/listens.c`, `patch/listens.h` (the writer), `patch/scrobble.c` (the listen, the
setting), `tools/listens_model.py` (the reader's model); constants `LS_PATH`, `LS_LINE`, `LS_RETRY` in
`offsets.inc`.

Every listen of a local song is kept on the card, with the seconds actually heard, as the raw
data for listening stats (totals, top artists, albums and songs by calendar month and year). There
is no page yet: this module only records.

No hook of its own. The listen is [Scrobbling](scrobble.md)'s: the same poll, tag-reader start and
rule (a track over 30 s, half or 4 minutes heard), judged separately from the scrobble log.

## Setting

**Settings > Library > Listening Stats**, a switch row (`ACT_LISTENS` 227) in its own card above
Podcasts, **on by default**. Note: "Keeps the songs you play on the card, for listening stats".

- `/mnt/data/m1plus/listening-history` (`LISTENS_FILE`): `0` or `0\n` is off, anything else or no
  file is on. Listed on Settings Files.
- `sc_read` reads both this file and Scrobbling's together, once, by the first call to either
  `sc_on` or `ls_on` (the first poll, a settings page or a switch). The tag reader's hook never
  reads a file, so it never finds only one of them read.
- Off stops recording. The seconds heard while it was on are written first, the time since the
  last look included (as far as the track's end); a write that fails there is not tried again. The
  files already on the card are kept.
- A switch changed during a play (this one or Scrobbling's) leaves that play out of its record:
  its seconds heard count time from before the change, whatever the other switch is. The next
  play is in it. While both are off nothing looks at the player, so a track that started then is
  counted from the first look after one is turned on.

## What is kept

- **Local songs only:** a path starting with `/` that is not a podcast (`pc_is_path`, never polled),
  an audiobook (`bk_is_path`), or a server track (its `REC_ID` in the Subsonic queue map,
  `sba_rec_track`, or a path under the download folder `SBA_MUSIC_DIR`, which the stock library
  scans in: streamed or downloaded). Stream addresses (`http://`, `https://`, `nd://`) fail
  the `/` test. The test runs once per track at the first timer look, because the tag-reader hook
  has no record.
- Kept even though the scrobble log refuses them: an empty or `Unknown` artist.
- Not kept: a track of 30 s or less, and a play under half its length (and under 4 minutes).

## Files

`/mnt/mmc/.m1plus/listens/YYYY-MM` (`LS_DIR`), one file per **local calendar month of the play's
start**, using the time zone in effect when the line is written. The data lives on the card, so it
follows the library.

```
M1L1\n
<start>\t<zone offset, minutes>\t<heard s>\t<length s>\t<artist>\t<album>\t<title>\t<path>\t<track>\t<CUE start>\n
+<start>\t<more heard s>\n
```

- **A listen is a line of eight fields or more.** New fields are only ever added at the end, and a
  reader ignores the ones it does not know, so the magic line stays `M1L1`. Track and CUE start
  default to 0 when missing.

- **start:** the play's second 0 in Unix time (scrobble's pinned start; a clock set later is
  back-computed). **zone offset:** minutes east of UTC at the start, from `localtime` (the day
  difference plus the time of day, no `tm_gmtoff`), so a reader can rebuild the local hour.
- **The line** is written at the listen with the seconds heard so far. **A `+` line** adds the
  seconds heard since the line or the last `+` line. It is written at the first look that no
  longer sees the player playing (a pause, a stop, no track at the queue's end: `sc_still`) and
  when the play is over (the next track, repeat one, a podcast or stream), so a play has any
  number of them. A play over at the tag reader's start (its hook writes no `+` line, and never
  writes a parked one: the poll runs on another thread) has its `+` line written by the next poll;
  a second one of the same play before that is added to it, one of another play replaces it. They go into the same
  file as their line, even past midnight at the end of a month. A reader adds each to the latest
  line with that start.
- **track:** the record's track number, 0 none. **CUE start:** `REC_CUE_START`, 0 for a plain
  file. The tracks of a CUE image share one path, so path and CUE start together name a song.
- **Tags** are scrobble's copies: control bytes become spaces, cut on a UTF-8 boundary under
  `SC_STR` / `SC_TITLE`. A missing title is the file name. **Path:** up to `LS_PATH` - 1 bytes; a
  longer one, or one with a control byte, is written as an empty field.
- **Write:** `mkdir` of `CARD_DIR` and `LS_DIR`, then one `open(O_APPEND)` + `write` + `fsync` +
  `close`, with the magic line in front when the file is empty. A file that does not end in a
  newline (a cut write) gets `\x18` (no field holds a control byte) and a newline first, so a
  reader drops the cut line, however many fields it kept, and the new line is not lost with it. The files
  are never rewritten. A short write is not repeated.
- **Not written, tried again:** a clock before 2020, no card, the kill switch, a failed open or a
  write of nothing. The listen's line waits `LS_RETRY` seconds between tries, and has a last one when the play is over. The seconds of a failed `+` line go with the next one (the
  next pause, or the play's end).

Size: about 120 bytes per listen plus the path, so 30 listens a day come to roughly 2 MB a year.

## Reader model

`tools/listens_model.py` `parse(data)` returns a month's plays (start, offset, heard with the `+`
lines added, length, tags, path, track, CUE start) and skips a broken line, a line with a control
byte other than the tab (closed after a cut write), a cut last line and a `+` line without its
listen. A cut magic line (the same mark) still lets the lines after it be read. `month_name(start, offset)` names the file. `test/pod/listens.py` checks the payload
against it.

## Limits

- The seconds heard since a play's line or its last `+` line are lost if the player is switched
  off while it is still playing (the line itself is already on the card). A pause or the queue's
  end saves them first.
- At the queue's end the seconds between the last look and the track's end are not counted (at
  most one poll interval).
- Plays below the listen rule (a skip after 20 s) add no seconds anywhere.
- Repeat one: the play before gets the seconds from its last look to its end when the time since
  that look (less the new play's position) reaches the end, within `SC_SLACK_S`. Going back to
  the start mid-track adds nothing after the last look.
- The `+` line of a play that ended at the tag reader's start waits for the next poll, and is lost
  if the player is switched off before it. A play that becomes a listen only then (its end
  extrapolated) has its line written under the hook, as the scrobble log's line is.
- Scrobbling's limits apply: a track that no timer saw has no length and is not kept, and an
  unseen pause in a stretch extrapolated to the track's end counts as heard.
- Genre, album artist and composer are not in the line. They can be looked up from the library by
  path while the file stays where it was.
