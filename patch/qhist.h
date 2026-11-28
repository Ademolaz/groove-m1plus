/* M1+ Music Queue History: the local songs played, newest last, one file on the card (patch/qhist.c, docs/modules/qhist.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 */
#pragma once

/* the log: QH_MAGIC, then one line a song, oldest first (the file's order is the history's: no clock is needed) */
#define QH_FILE CARD_DIR "/queue-history"
#define QH_MAGIC "M1H1\n"

/* One entry of the loaded History. The fields are cut for display (title, artist and album at QH_DISP - 1 bytes, on a UTF-8 boundary); the path is whole. */
typedef struct {
    unsigned ckey; /* the playing track's cover key (cc_album_key) at the time, 0 never */
    int cue; /* the CUE track's start (REC_CUE_START), 0 for a plain file: path and cue name the song */
    const char *path; /* inside the block qhist_load returned */
    char title[QH_DISP], artist[QH_DISP], album[QH_DISP];
} qh_entry;

/* Appends one song to the log (the magic line first into an empty file; a file left without its last newline gets "\x18\n" first, so a reader drops the cut line); past QH_COMPACT lines the
 * file is rewritten with the newest QH_MAX, one entry a (path, cue). The tags have no control bytes (scrobble's copies), the path is not "". 0 when written, -1 when not (no card, the kill switch, the file
 * not opened or nothing written: the caller tries again). */
int qhist_add(unsigned ckey, int cue, const char *title, const char *artist, const char *album, const char *path);
/* The History: at most QH_MAX entries, the newest first, a song once (its newest line wins). One heap block (the entries, then their paths) the caller gives back to qhist_free; NULL with *n 0 when there
 * is none or no memory. A bad line is skipped, never the file. */
qh_entry *qhist_load(int *n);
void qhist_free(qh_entry *e);
/* Empties the History (the file rewritten with the magic line only). 0 when done, -1 when not (no card, the kill switch, the write failed). */
int qhist_clear(void);
