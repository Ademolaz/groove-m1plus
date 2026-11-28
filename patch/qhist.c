/* M1+ Music Queue History: the local songs played, kept on the card (docs/modules/qhist.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * The log and its reader. patch/scrobble.c owns the play (the seconds heard, the tags) and calls qhist_add once a play has been heard QH_MIN_S seconds. One text file, QH_FILE:
 *   M1H1\n
 *   <cover key, 8 hex>\t<CUE start>\t<title>\t<artist>\t<album>\t<path>\n          (one line a song played, the oldest first: the file's order is the history's, so no clock is needed)
 * Appended (open O_APPEND, write, fsync, close), as patch/listens.c does, a file left without its last newline (a cut write) getting "\x18\n" first. Past QH_COMPACT lines the file is
 * rewritten whole, atomically (m1_card_write), with the newest QH_MAX, a song (path and CUE start) once; qhist_clear rewrites it to the magic line. The reader is tolerant: a line with a
 * control byte (the cut-write mark), too few fields or a bad number is skipped and so is a cut last line, never the file; a file whose first line is neither the magic line nor a cut one is
 * not ours (no entries). A reader takes six fields or more: fields are only ever added at the end. tools/qhist_model.py is the reader's model.
 */
#include "offsets.inc"
#include "stock.h"
#include "covercache.h"
#include "home.h"
#include "common.h"
#include "qhist.h"

/* One line split: the cover key, the CUE start and the four text fields (title, artist, album, path) as spans of the line. */
typedef struct {
    unsigned ckey;
    int cue;
    const char *f[4];
    unsigned n[4];
} qh_line;

/* A line picked: where it is in the buffer and its path (what a song is named by, with the CUE start). */
typedef struct {
    unsigned off, len, poff, plen;
    int cue;
} qh_sel;

static int qh_same(const char *a, const char *b, unsigned n) {
    while (n && *a == *b) ++a, ++b, --n;
    return !n;
}

static int qh_ctl(const char *s, unsigned n) {
    unsigned i;
    for (i = 0; i < n; ++i) {
        unsigned char c = (unsigned char)s[i];
        if ((c < 0x20 && c != '\t') || c == 0x7f) return 1; /* (the tab is the separator) */
    }
    return 0;
}

/* One line (no newline) into l; 0 when it is not an entry. */
static int qh_parse(const char *s, unsigned n, qh_line *l) {
    const char *fs[6];
    unsigned fl[6], i, start = 0, nf = 0, v = 0;
    if (!n || n >= QH_LINE || qh_ctl(s, n)) return 0;
    for (i = 0; i <= n; ++i)
        if (i == n || s[i] == '\t') { /* (the end closes the last field; fields past the sixth are ignored) */
            if (nf < 6) fs[nf] = s + start, fl[nf] = i - start;
            ++nf, start = i + 1;
        }
    if (nf < 6 || fl[0] != 8 || !fl[1] || !fl[5] || fs[5][0] != '/') return 0;
    for (i = 0; i < 8; ++i) {
        char c = fs[0][i];
        unsigned x = c >= '0' && c <= '9'   ? (unsigned)(c - '0')
                     : c >= 'a' && c <= 'f' ? (unsigned)(c - 'a' + 10)
                     : c >= 'A' && c <= 'F' ? (unsigned)(c - 'A' + 10)
                                            : 16;
        if (x > 15) return 0;
        v = v << 4 | x;
    }
    l->ckey = v;
    i = fs[1][0] == '-', v = 0; /* the CUE start: an optional sign and one to nine digits */
    if (fl[1] - i < 1 || fl[1] - i > 9) return 0;
    for (; i < fl[1]; ++i) {
        if (fs[1][i] < '0' || fs[1][i] > '9') return 0;
        v = v * 10 + (unsigned)(fs[1][i] - '0');
    }
    l->cue = fs[1][0] == '-' ? -(int)v : (int)v;
    for (i = 0; i < 4; ++i) l->f[i] = fs[i + 2], l->n[i] = fl[i + 2];
    return 1;
}

/* The file's tail (QH_READ bytes at most) into a block of its own, one byte more for a NUL; *n its length, *whole 1 when it begins at the file's start. NULL: no card, no file, nothing in it,
 * no memory or not read. */
static char *qh_read(unsigned *n, int *whole) {
    long size, from;
    char *buf;
    int fd, r = 1;
    unsigned got = 0;
    if (!m1_card_mounted()) return (char *)0;
    fd = open(QH_FILE, O_RDONLY, 0);
    if (fd < 0) return (char *)0;
    size = lseek(fd, 0, 2);
    from = size > QH_READ ? size - QH_READ : 0;
    buf = size > 0 && lseek(fd, from, 0) == from ? calloc(1, (unsigned)(size - from) + 1) : (char *)0;
    while (buf && r > 0 && got < (unsigned)(size - from)) {
        r = read(fd, buf + got, (unsigned)(size - from) - got);
        if (r > 0) got += (unsigned)r;
    }
    close(fd);
    if (!buf || !got) {
        free(buf);
        return (char *)0;
    }
    *n = got, *whole = from == 0;
    return buf;
}

/* The entries of buf (n bytes, from the file's start when whole), the newest first, a song once (its newest line wins), at most QH_MAX; the count. The last piece with no newline is a cut write and
 * the first of a tail may be, so neither is read. A whole file whose first line is neither the magic line nor a cut one is not ours: none. */
static unsigned qh_pick(const char *buf, unsigned n, int whole, qh_sel *sel) {
    unsigned end, k = 0, i;
    while (n && buf[n - 1] != '\n') --n;
    if (!n) return 0;
    if (whole) {
        for (i = 0; buf[i] != '\n'; ++i) {
        }
        if (!(i == 4 && qh_same(buf, "M1H1", 4)) && !qh_ctl(buf, i)) return 0;
    }
    end = n - 1; /* the newline that closes the line */
    while (k < QH_MAX) {
        unsigned start = end;
        qh_line l;
        while (start && buf[start - 1] != '\n') --start;
        if (!start) break; /* the first line: the magic line (or a cut piece of a tail) */
        if (qh_parse(buf + start, end - start, &l)) {
            for (i = 0; i < k; ++i)
                if (sel[i].cue == l.cue && sel[i].plen == l.n[3] && qh_same(buf + sel[i].poff, l.f[3], l.n[3])) break;
            if (i == k) {
                sel[k].off = start, sel[k].len = end - start, sel[k].poff = (unsigned)(l.f[3] - buf),
                sel[k].plen = l.n[3], sel[k].cue = l.cue;
                ++k;
            }
        }
        end = start - 1;
    }
    return k;
}

/* A field of n bytes into out (size bytes): cut before a UTF-8 continuation byte. */
static void qh_cut(char *out, unsigned size, const char *s, unsigned n) {
    if (n >= size) {
        n = size - 1;
        while (n && ((unsigned char)s[n] & 0xc0) == 0x80) --n;
    }
    memcpy(out, s, n);
    out[n] = 0;
}

qh_entry *qhist_load(int *count) {
    qh_sel sel[QH_MAX];
    char *buf, *pool;
    qh_entry *out = (qh_entry *)0;
    unsigned len, k, i, paths = 0;
    int whole;
    *count = 0;
    buf = qh_read(&len, &whole);
    if (!buf) return out;
    k = qh_pick(buf, len, whole, sel);
    for (i = 0; i < k; ++i) paths += sel[i].plen + 1;
    if (k) out = calloc(1, k * sizeof *out + paths);
    if (out) {
        pool = (char *)(out + k);
        for (i = 0; i < k; ++i) {
            qh_line l;
            qh_parse(buf + sel[i].off, sel[i].len, &l); /* (it was parsed once: it is an entry) */
            out[i].ckey = l.ckey, out[i].cue = l.cue;
            qh_cut(out[i].title, sizeof out[i].title, l.f[0], l.n[0]);
            qh_cut(out[i].artist, sizeof out[i].artist, l.f[1], l.n[1]);
            qh_cut(out[i].album, sizeof out[i].album, l.f[2], l.n[2]);
            memcpy(pool, l.f[3], l.n[3]);
            pool[l.n[3]] = 0;
            out[i].path = pool;
            pool += l.n[3] + 1;
        }
        *count = (int)k;
    }
    free(buf);
    return out;
}

void qhist_free(qh_entry *e) { free(e); }

/* The file rewritten with its newest QH_MAX entries, a song once, the oldest first (the lines as they are: nothing cut). Done in the one block the file was read into: the lines move down. */
static void qh_compact(void) {
    qh_sel sel[QH_MAX];
    char *buf;
    unsigned len, k, out = 0;
    int whole;
    buf = qh_read(&len, &whole);
    if (!buf) return;
    k = qh_pick(buf, len, whole, sel);
    while (k--) {
        memmove(buf + out, buf + sel[k].off, sel[k].len);
        out += sel[k].len;
        buf[out++] = '\n';
    }
    m1_card_write(CARD_DIR, QH_FILE, QH_MAGIC, sizeof QH_MAGIC - 1, buf, out);
    free(buf);
}

int qhist_add(unsigned ckey, int cue, const char *title, const char *artist, const char *album, const char *path) {
    char buf[8 + QH_LINE], chunk[512], last = '\n';
    unsigned head = 0, n, i, lines = 0;
    long size;
    int fd, w, r;
    if (!m1_card_mounted() || home_off()) return -1;
    n = (unsigned)snprintf(buf + 8, QH_LINE, "%08x\t%d\t%s\t%s\t%s\t%s\n", ckey, cue, title, artist, album, path);
    if (n >= QH_LINE) return -1; /* (the fields are bounded: never too long) */
    mkdir(CARD_DIR, 0755);
    fd = open(QH_FILE, O_RDWR | O_CREAT | O_APPEND, 0644);
    if (fd < 0) return -1;
    size = lseek(fd, 0, 2);
    if (size == 0) {
        head = sizeof QH_MAGIC - 1;
        memcpy(buf + 8 - head, QH_MAGIC, head);
    } else if (size > 0 && lseek(fd, size - 1, 0) == size - 1 && read(fd, &last, 1) == 1 && last != '\n')
        buf[6] = '\x18', buf[7] = '\n',
        head =
            2; /* a cut line before: closed with a control byte no field holds (a reader drops it), so this one is not lost with it */
    w = write(fd, buf + 8 - head, head + n);
    fsync(fd);
    if (w > 0 && lseek(fd, 0, 0) == 0) /* the lines the file holds now (the magic line is one) */
        while ((r = read(fd, chunk, sizeof chunk)) > 0)
            for (i = 0; i < (unsigned)r; ++i) lines += chunk[i] == '\n';
    close(fd);
    if (w <= 0) return -1; /* a short write is not repeated: it would leave the half line twice */
    if (lines > QH_COMPACT + 1) qh_compact();
    return 0;
}

int qhist_clear(void) {
    if (!m1_card_mounted() || home_off()) return -1;
    return m1_card_write(CARD_DIR, QH_FILE, QH_MAGIC, sizeof QH_MAGIC - 1, "", 0) >= 0 ? 0 : -1;
}
