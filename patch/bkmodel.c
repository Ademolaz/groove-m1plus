/* M1+ Music Audiobooks, the model: the books on the card, their parts in reading order, the progress by bytes, the MP4 memory guard.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 * The MP4 walk (bk_mp4_*) follows q2-pod's patch/chapters.c (mp4_samples, mp4_index_bytes, mp4_fits; MIT, DiamondBond): moov / trak / mdia / minf / stbl down to the
 * stsz / stz2 sample counts, 28 bytes a sample, MemAvailable less 16 MiB. Ours reads with open / read / lseek and refuses what q2-pod's breaks out of.
 * Nothing here runs by itself and nothing is hooked: the Audiobooks page (a later increment) calls it. docs/modules/audiobooks.md has the rules and the numbers.
 */
#include "offsets.inc"
#include "stock.h"
#include "covercache.h"
#include "common.h"
#include "podcasts.h"
#include "books.h"

_Static_assert(sizeof(bk_book_t) == BK_BOOK_SIZE, "bk_book_t");
_Static_assert(sizeof(bk_part_t) == BK_PART_SIZE, "bk_part_t");

#define BM_DNAME 11 /* struct dirent (32-bit, MIPS o32): d_name at 11 */
#define BM_PATH 400
#define BM_ROOT "/mnt/mmc"

/* ---------------------------------------------------------------------------
 * Small helpers (the payload links no libc string functions of its own)
 */
static unsigned bm_len(const char *s) {
    unsigned n = 0;
    while (s[n]) ++n;
    return n;
}

static int bm_lc(int c) { return (unsigned)(c - 'A') < 26u ? c + 32 : c; }

static int bm_dig(int c) { return (unsigned)(c - '0') < 10u; }

/* s is exactly the lower-case word w, ASCII case aside. */
static int bm_ieq(const char *s, const char *w) {
    while (*s && *w && bm_lc((unsigned char)*s) == *w) ++s, ++w;
    return !*s && !*w;
}

/* out (size) ends with s appended; 0 when it does not fit. */
static int bm_cat(char *out, unsigned size, const char *s) {
    unsigned n = bm_len(out), m = bm_len(s);
    if (n + m + 1 > size) return 0;
    memcpy(out + n, s, m + 1);
    return 1;
}

/* A title from s (n bytes, or to its NUL when n < 0) into out of size bytes, cut before a UTF-8 continuation byte. */
static void bm_title(char *out, unsigned size, const char *s, int n) {
    unsigned len = 0;
    while ((n < 0 || len < (unsigned)n) && s[len]) ++len;
    if (len >= size) {
        len = size - 1;
        while (len && ((unsigned char)s[len] & 0xc0) == 0x80) --len;
    }
    memcpy(out, s, len);
    out[len] = 0;
}

/* root/a[/b] into out; 0 when it does not fit. */
static int bm_join(char *out, unsigned size, const char *root, const char *a, const char *b) {
    out[0] = 0;
    return bm_cat(out, size, root) && bm_cat(out, size, "/") && bm_cat(out, size, a) &&
           (!b || (bm_cat(out, size, "/") && bm_cat(out, size, b)));
}

/* A name worth looking at: not empty, not a dot file or folder (macOS ._ files, .DS_Store), short enough, no control byte. */
static int bm_name_ok(const char *name) {
    unsigned i;
    if (!name[0] || name[0] == '.' || bm_len(name) >= BK_FILE) return 0;
    for (i = 0; name[i]; ++i)
        if ((unsigned char)name[i] < 32) return 0;
    return 1;
}

/* A directory: opendir works. */
static int bm_is_dir(const char *path) {
    void *d = opendir(path);
    if (d) closedir(d);
    return d != (void *)0;
}

int bk_root(char *out) {
    void *d;
    char *ent;
    int found = 0;
    memcpy(out, BM_ROOT "/Audiobooks", sizeof(BM_ROOT "/Audiobooks"));
    if (bm_is_dir(out)) return 1;
    d = opendir(BM_ROOT);
    if (!d) return 0;
    while (!found && (ent = readdir(d)) != (char *)0) {
        const char *n = ent + BM_DNAME;
        char path[BK_FILE + 20];
        if (!bm_ieq(n, "audiobooks")) continue;
        memcpy(path, BM_ROOT "/", sizeof(BM_ROOT "/"));
        if (bm_cat(path, sizeof path, n) && bm_is_dir(path)) memcpy(out, path, bm_len(path) + 1), found = 1;
    }
    closedir(d);
    return found;
}

/* ---------------------------------------------------------------------------
 * Natural order
 */
static int bm_key(int c) { return c == '/' ? 1 : bm_lc(c); }

int bk_natcmp(const char *a, const char *b) {
    const char *a0 = a, *b0 = b;
    for (;;) {
        int ca = (unsigned char)*a, cb = (unsigned char)*b;
        if (bm_dig(ca) &&
            bm_dig(
                cb)) { /* digit runs by value: leading zeros dropped, then the longer is the larger, then the digits */
            const char *ea, *eb;
            unsigned la, lb, i;
            while (*a == '0') ++a;
            while (*b == '0') ++b;
            for (ea = a; bm_dig((unsigned char)*ea);) ++ea;
            for (eb = b; bm_dig((unsigned char)*eb);) ++eb;
            la = (unsigned)(ea - a), lb = (unsigned)(eb - b);
            if (la != lb) return la < lb ? -1 : 1;
            for (i = 0; i < la; ++i)
                if (a[i] != b[i]) return a[i] < b[i] ? -1 : 1;
            a = ea, b = eb;
            continue;
        }
        ca = bm_key(ca), cb = bm_key(cb);
        if (ca != cb) return ca < cb ? -1 : 1;
        if (!ca) break;
        ++a, ++b;
    }
    for (a = a0, b = b0; *a && *a == *b;)
        ++a, ++b; /* equal by the rules above: a plain compare keeps the order total */
    return (unsigned char)*a == (unsigned char)*b ? 0 : (unsigned char)*a < (unsigned char)*b ? -1 : 1;
}

/* ---------------------------------------------------------------------------
 * The files of a book
 */
typedef void (*bm_visit_t)(void *ctx, const char *rel, const char *full, unsigned kb);

static int bm_cover_rank(const char *name) {
    static const char *const names[] = {"cover.jpg",  "cover.png",  "cover.jpeg",
                                        "folder.jpg", "folder.png", "folder.jpeg"};
    unsigned i;
    for (i = 0; i < sizeof names / sizeof *names; ++i)
        if (bm_ieq(name, names[i])) return (int)i;
    return -1;
}

static void bm_find_cover(const char *root, const char *dir, char *out) {
    char path[BM_PATH];
    void *d;
    char *ent;
    int best = 99;
    out[0] = 0;
    if (!bm_join(path, sizeof path, root, dir, (const char *)0) || !(d = opendir(path))) return;
    while ((ent = readdir(d)) != (char *)0) {
        const char *name = ent + BM_DNAME;
        int r;
        if (!bm_name_ok(name)) continue;
        r = bm_cover_rank(name);
        if (r >= 0 && r < best) best = r, bm_title(out, BK_FILE, name, -1);
    }
    closedir(d);
}

/* The cache key of a book's own art (bk_art_cover): the control byte keeps it apart from an album of an artist called audiobooks. */
unsigned bk_art_key_of(const char *dir) { return cc_key_of("\x01" BK_KEY_PREFIX, dir); }

/* The cover of the book a part's path (an Audiobooks path) is in, as "file://<path>" in url (size, 80 at least): the book folder's cover.* / folder.* when the stock decoder takes it
 * (pc_cover_ok), else the book's own art file from the cover cache when it is there. Never starts the worker (the Audiobooks page does). NULL: another path, no cover, no art yet.
 * A file straight in Audiobooks is a book of its own: no folder, only the cache file. One readdir of the folder. */
const char *bk_art_cover(const char *path, char *url, unsigned size) {
    static const char prefix[] = BM_ROOT "/audiobooks/";
    char root[BK_FILE + 20], name[BK_FILE], file[BK_FILE], full[BM_PATH];
    unsigned n = 0;
    const char *p;
    if (!bk_is_path(path) || size < 80) return (const char *)0;
    p = path + sizeof prefix - 1;
    while (p[n] && p[n] != '/') ++n;
    if (n >= BK_FILE) return (const char *)0;
    memcpy(name, p, n), name[n] = 0;
    if (p[n] == '/' && bk_root(root)) { /* (a folder: its picture file first) */
        bm_find_cover(root, name, file);
        if (file[0] && bm_join(full, sizeof full, root, name, file) && pc_cover_ok(full) && bm_len(full) + 8 <= size) {
            memcpy(url, "file://", 7);
            memcpy(url + 7, full, bm_len(full) + 1);
            return url;
        }
    }
    return cc_url(url, bk_art_key_of(name));
}

typedef struct {
    unsigned parts, kb;
} bm_sum_t;

/* ---------------------------------------------------------------------------
 * The parts
 */
typedef struct {
    bk_part_t *out;
    int n, max;
} bm_load_t;

/* ---------------------------------------------------------------------------
 * Progress by bytes
 */

/* ---------------------------------------------------------------------------
 * The MP4 memory guard
 */
static unsigned long long bm_be(const unsigned char *p, int n) {
    unsigned long long v = 0;
    while (n--) v = v << 8 | *p++;
    return v;
}

static int bm_tag(const unsigned char *p, const char *tag) {
    return p[0] == (unsigned char)tag[0] && p[1] == (unsigned char)tag[1] && p[2] == (unsigned char)tag[2] &&
           p[3] == (unsigned char)tag[3];
}

static int bm_is_mp4(const char *path) {
    const char *dot = path + bm_len(path);
    while (dot > path && dot[-1] != '.' && dot[-1] != '/') --dot;
    return dot > path && dot[-1] == '.' && (bm_ieq(dot, "m4b") || bm_ieq(dot, "m4a") || bm_ieq(dot, "mp4"));
}

static int bm_pread(int fd, unsigned long long at, void *buf, unsigned n) {
    unsigned got = 0;
    int r;
    if (at > 0x7fffffffull || lseek(fd, (long)at, 0) != (long)at) return 0;
    while (got < n && (r = read(fd, (char *)buf + got, n - got)) > 0) got += (unsigned)r;
    return got == n;
}

typedef struct {
    int fd;
    int reads; /* headers still allowed */
    int stsz; /* sample tables found */
    int bad;
    unsigned long long samples;
} bm_mp4_t;

/* The stsz / stz2 sample counts under [at, end): moov, trak, mdia, minf and stbl are walked. Anything that does not fit its parent is bad. */
static void bm_mp4_walk(bm_mp4_t *m, unsigned long long at, unsigned long long end, int depth) {
    while (!m->bad && end - at >= 8) {
        unsigned char h[16];
        unsigned long long size, head = 8;
        if (m->reads-- <= 0 || !bm_pread(m->fd, at, h, 8)) {
            m->bad = 1;
            return;
        }
        size = bm_be(h, 4);
        if (size == 1) {
            if (end - at < 16 || !bm_pread(m->fd, at + 8, h + 8, 8)) {
                m->bad = 1;
                return;
            }
            size = bm_be(h + 8, 8), head = 16;
        } else if (!size)
            size = end - at; /* to the end of the file */
        if (size < head || size > end - at) { /* truncated or malformed */
            m->bad = 1;
            return;
        }
        if (depth < 5 && (bm_tag(h + 4, "moov") || bm_tag(h + 4, "trak") || bm_tag(h + 4, "mdia") ||
                          bm_tag(h + 4, "minf") || bm_tag(h + 4, "stbl")))
            bm_mp4_walk(m, at + head, at + size, depth + 1);
        else if (bm_tag(h + 4, "stsz") || bm_tag(h + 4, "stz2")) {
            if (size < head + 12 ||
                !bm_pread(m->fd, at + head, h, 12)) { /* version / flags, sample size (stz2: field size), count */
                m->bad = 1;
                return;
            }
            m->samples += bm_be(h + 8, 4), ++m->stsz;
        }
        at += size;
    }
}

unsigned bk_mp4_index_kb(const char *path) {
    bm_mp4_t m;
    long size;
    unsigned long long kb;
    if (!bm_is_mp4(path)) return 0;
    m.fd = open(path, O_RDONLY, 0); /* (no O_LARGEFILE: a file of 2 GB or more fails with EOVERFLOW) */
    if (m.fd < 0) return BK_MP4_BAD;
    size = lseek(m.fd, 0, 2);
    m.reads = BK_MP4_MAX_READS, m.stsz = m.bad = 0, m.samples = 0;
    if (size > 0 && size < 0x7fffffffl)
        bm_mp4_walk(&m, 0, (unsigned long long)size, 0);
    else
        m.bad = 1;
    close(m.fd);
    if (m.bad || !m.stsz) return BK_MP4_BAD;
    kb = (m.samples * BK_MP4_SAMPLE_BYTES + 1023) >> 10;
    return kb >= BK_MP4_BAD ? BK_MP4_BAD : (unsigned)kb;
}

unsigned bk_parse_meminfo(const char *buf) {
    static const char key[] = "MemAvailable:";
    const char *p;
    unsigned v = 0, i;
    for (p = buf; *p; ++p) {
        for (i = 0; i < sizeof key - 1 && p[i] == key[i]; ++i) {
        }
        if (i == sizeof key - 1) break;
    }
    if (!*p) return 0;
    p += sizeof key - 1;
    while (*p == ' ' || *p == '\t') ++p;
    for (i = 0; bm_dig((unsigned char)p[i]); ++i) {
        if (v > 429496728u) return 0; /* (4 TB) */
        v = v * 10 + (unsigned)(p[i] - '0');
    }
    return i ? v : 0;
}
