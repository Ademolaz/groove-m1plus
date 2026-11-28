/* M1+ Music listening history: the local songs' listens, one file a local calendar month on the card (patch/listens.c, docs/modules/listens.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 */
#pragma once

#define LS_DIR CARD_DIR "/listens" /* one file a month, "2026-11", local calendar month of the play's start */
#define LS_MAGIC "M1L1\n"

/* One listen (patch/scrobble.c sc_judge): the play's start (Unix time), the seconds heard so far, the track's length (s), the tags and the path (control bytes already
 * spaces in the tags; the path has none, or is ""), the track number (0 none) and the CUE track's start (REC_CUE_START, 0 for a plain file). 0 when it is on the card, with *month the file it went into (year * 100 + month) for listens_more; -1 to try again
 * at the next look (no clock yet, no card, the kill switch, the file not opened or nothing written). */
int listens_add(unsigned start, unsigned heard, int len, const char *artist, const char *album, const char *title,
                const char *path, int track, int cue, int *month);
/* More of that play heard after its line (a pause, a stop, the track left, or a play again): "+<start>\t<seconds>" into the same month's file; 0 when written. */
int listens_more(unsigned start, unsigned extra, int month);
