/* M1+ Music listening history (docs/modules/listens.md): every listen of a local song, kept on the card for listening stats.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * The writer only. patch/scrobble.c owns the listen (the seconds heard, the rule, the tags) and calls listens_add when a play becomes a listen and listens_more for
 * what is heard after it. One text file a local calendar month, LS_DIR "/2026-11", the month of the play's start in the zone of the moment it is written:
 *   M1L1\n
 *   <start>\t<zone offset, minutes>\t<heard s>\t<length s>\t<artist>\t<album>\t<title>\t<path>\t<track>\t<CUE start>\n
 *   +<start>\t<more heard s>\n
 * Appended (open O_APPEND, write, fsync, close), never rewritten; a file left without its last newline (a cut write) gets one first, so the next line stands alone.
 * A reader takes a line of eight fields or more: fields are only ever added at the end. tools/listens_model.py is the reader's model.
 */
#include "offsets.inc"
#include "stock.h"
#include "covercache.h"
#include "home.h"
#include "common.h"
#include "listens.h"

/* Days since 1970-01-01 of a proleptic Gregorian date (y >= 1970): H. Hinnant's days_from_civil. */
static long ls_days(int y, int m, int d) {
    unsigned yoe, doy;
    y -= m <= 2;
    yoe = (unsigned)(y % 400);
    doy = (unsigned)((153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1);
    return (long)(y / 400) * 146097 + (long)(yoe * 365 + yoe / 4 - yoe / 100 + doy) - 719468;
}

/* The local calendar month of t (year * 100 + month) and the zone's offset at t in minutes; -1 when localtime has none. */
static int ls_month(unsigned t, int *off) {
    long lt = (long)t, days;
    const int *tm = localtime(&lt);
    if (!tm) return -1;
    days = ls_days(tm[5] + 1900, tm[4] + 1, tm[3]) - (long)(t / 86400);
    *off = (int)((days * 86400 + (long)tm[2] * 3600 + tm[1] * 60 + tm[0] - (long)(t % 86400)) / 60);
    return (tm[5] + 1900) * 100 + tm[4] + 1;
}

/* Appends n bytes of text (the magic line first into a new file) to month's file; 0 when written. */
static int ls_append(int month, const char *text, unsigned n) {
    char path[sizeof LS_DIR + 12], buf[LS_LINE + sizeof LS_MAGIC + 1], last = '\n';
    unsigned head = 0;
    long size;
    int fd, w;
    if (!m1_card_mounted() || home_off()) return -1;
    snprintf(path, sizeof path, LS_DIR "/%04d-%02d", month / 100, month % 100);
    mkdir(CARD_DIR, 0755);
    mkdir(LS_DIR, 0755);
    fd = open(path, O_RDWR | O_CREAT | O_APPEND, 0644);
    if (fd < 0) return -1;
    size = lseek(fd, 0, 2);
    if (size == 0)
        memcpy(buf, LS_MAGIC, head = sizeof LS_MAGIC - 1);
    else if (size > 0 && lseek(fd, size - 1, 0) == size - 1 && read(fd, &last, 1) == 1 && last != '\n')
        buf[head++] = '\x18',
        buf[head++] =
            '\n'; /* a cut line before: closed with a control byte no field holds (a reader drops it), so this one is not lost with it */
    memcpy(buf + head, text, n);
    w = write(fd, buf, head + n);
    fsync(fd);
    close(fd);
    return w > 0 ? 0 : -1; /* a short write is not repeated: it would leave the half line twice */
}

int listens_add(unsigned start, unsigned heard, int len, const char *artist, const char *album, const char *title,
                const char *path, int track, int cue, int *month) {
    char line[LS_LINE];
    int off = 0, mo = ls_month(start, &off);
    unsigned n;
    if (start < SC_CLOCK_MIN || mo < 0) return -1;
    n = (unsigned)snprintf(line, sizeof line, "%u\t%d\t%u\t%d\t%s\t%s\t%s\t%s\t%d\t%d\n", start, off, heard, len,
                           artist, album, title, path, track, cue);
    if (n >= sizeof line || ls_append(mo, line, n) != 0) return -1; /* (the fields are bounded: never too long) */
    *month = mo;
    return 0;
}

int listens_more(unsigned start, unsigned extra, int month) {
    char line[32];
    unsigned n = (unsigned)snprintf(line, sizeof line, "+%u\t%u\n", start, extra);
    return ls_append(month, line, n);
}
