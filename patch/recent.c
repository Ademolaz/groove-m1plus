/* M1+ Music Recently Played: the albums played last, recorded by the payload (docs/modules/recent.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * The Home shelf that showed them is gone (the Retro redesign: Home's Most Listened section, patch/mostlisten.c, took its place); the
 * list stays because Home's cover build queues these albums first (patch/homecover.c through recent_rekey).
 *
 * Recording. recent_note(track) is called by the places that already see the playing track on a timer: the mini player bar's tick
 * (patch/minibar.c, the Home menu in front) and Now Playing's tick (patch/nowplaying.c). The album's IDENTITY is its title, ASCII case
 * folded (rc_id: the stock list groups albums by title alone), compared with the most recent one held in RAM first: nothing is read or
 * written while it is the same. An empty album tag is not recorded. A new album goes to the front of RECENT_FILE, an album already in
 * it moves there, at most RC_MAX are kept, and the file (on the card, m1_card_write) is written only then, from a fresh read of it (a card swap never carries a list over). The file (tools/pod_recent.py is the
 * model the tests compare with), strictly validated when read (anything else is an empty list):
 *     M1R2\n
 *     <id 8 hex>\t<cover key 8 hex>\t<0|1>\t<album>\t<artist>\t<path>\n      (one line per album, the most recent first)
 * The cover key is the Cover Flow cache key of the album ROW once recent_rekey has seen the stock album list; until then the playing track's.
 */
#include "offsets.inc"
#include "stock.h"
#include "home.h"
#include "covercache.h"
#include "common.h"
#include "podcasts.h"
#include "fnv.h"
#include "scrobble.h"

#define RC_MAGIC "M1R2\n"
#define RC_MAGIC_LEN 5

typedef struct {
    unsigned
        key; /* the album's identity (rc_id: its title, ASCII case folded, as getAllAlbum groups albums), never 0 */
    unsigned
        ckey; /* the Cover Flow cache key of its cover (cc_album_key): the album row's once res, else the playing track's */
    int res; /* ckey (and the artist) come from the stock album row */
    char album[RC_STR], artist[RC_STR], path[RC_PATH];
} ent_t;

static struct {
    ent_t ent[RC_MAX];
    unsigned n; /* albums held, most recent first */
    int loaded; /* ent holds the file's content (the first note reads it) */
} rc __attribute__((section(".scratch")));

/* ---------------------------------------------------------------------------
 * The file
 */
static int rc_bad(unsigned char c) { return c < 0x20 || c == 0x7f; }

static int rc_hex(unsigned c) {
    if (c - '0' < 10) return (int)(c - '0');
    if (c - 'a' < 6) return (int)(c - 'a' + 10);
    return -1;
}

/* 8 lowercase hex digits at p as a number; 0 when one is not (the caller refuses a zero key anyway). */
static unsigned rc_hex8(const char *p) {
    unsigned v = 0, k;
    int d;
    for (k = 0; k < 8; ++k) {
        d = rc_hex((unsigned char)p[k]);
        if (d < 0) return 0;
        v = v << 4 | (unsigned)d;
    }
    return v;
}

/* The field at *pp up to the byte `end` (a tab or a newline), at most max - 1 bytes, no control byte: copied to out, *pp after the end
 * byte; the length, or -1 when it is malformed. */
static int rc_field(const char **pp, const char *stop, char end, char *out, unsigned max) {
    const char *p = *pp;
    unsigned n = 0;
    while (p < stop && *p != end) {
        if (rc_bad((unsigned char)*p) || n + 1 >= max) return -1;
        out[n++] = *p++;
    }
    if (p >= stop) return -1; /* no end byte: the file stops inside the line */
    out[n] = 0;
    *pp = p + 1;
    return (int)n;
}

/* RECENT_FILE into rc.ent; anything malformed reads as an empty list. */
static void rc_load(void) {
    char buf[RC_FILE_MAX + 1];
    const char *p = buf, *stop;
    int fd, n, ok = 1;
    unsigned i, j, key, ckey;
    rc.n = 0;
    rc.loaded = 1;
    if (!m1_card_mounted()) return; /* the list belongs to the card: no card, no list */
    fd = open(RECENT_FILE, O_RDONLY, 0);
    if (fd < 0) return;
    n = read(fd, buf, sizeof buf);
    close(fd);
    if (n < RC_MAGIC_LEN || n > RC_FILE_MAX) return;
    stop = buf + n;
    for (i = 0; i < RC_MAGIC_LEN; ++i)
        if (buf[i] != RC_MAGIC[i]) return;
    p += RC_MAGIC_LEN;
    while (ok && p < stop) {
        ent_t *e = &rc.ent[rc.n];
        if (rc.n >= RC_MAX || stop - p < 21) {
            ok = 0;
            break;
        }
        key = rc_hex8(p); /* identity, tab, cover key, tab, 0 or 1, tab */
        ckey = rc_hex8(p + 9);
        if (!key || !ckey || p[8] != '\t' || p[17] != '\t' || (p[18] != '0' && p[18] != '1') || p[19] != '\t') {
            ok = 0;
            break;
        }
        for (j = 0; j < rc.n; ++j)
            if (rc.ent[j].key == key) ok = 0;
        e->res = p[18] == '1';
        p += 20;
        e->key = key;
        e->ckey = ckey;
        ok = ok && rc_field(&p, stop, '\t', e->album, RC_STR) > 0 && rc_field(&p, stop, '\t', e->artist, RC_STR) >= 0 &&
             rc_field(&p, stop, '\n', e->path, RC_PATH) >= 0;
        if (ok) ++rc.n;
    }
    if (!ok) rc.n = 0;
}

static void rc_put(char **o, const char *end, const char *s) {
    while (*s && *o < end) *(*o)++ = *s++;
}

static void rc_puthex(char **o, const char *end, unsigned v) {
    char hex[9];
    unsigned k;
    for (k = 0; k < 8; ++k) hex[k] = "0123456789abcdef"[v >> (28 - 4 * k) & 15];
    hex[8] = 0;
    rc_put(o, end, hex);
}

/* The list as the file holds it, on the card (m1_card_write); 0 when it was written. */
static int rc_save(void) {
    char buf[RC_FILE_MAX + 1], *o = buf;
    const char *end = buf + RC_FILE_MAX;
    unsigned i;
    rc_put(&o, end, RC_MAGIC);
    for (i = 0; i < rc.n; ++i) {
        rc_puthex(&o, end, rc.ent[i].key);
        rc_put(&o, end, "\t");
        rc_puthex(&o, end, rc.ent[i].ckey);
        rc_put(&o, end, rc.ent[i].res ? "\t1\t" : "\t0\t");
        rc_put(&o, end, rc.ent[i].album);
        rc_put(&o, end, "\t");
        rc_put(&o, end, rc.ent[i].artist);
        rc_put(&o, end, "\t");
        rc_put(&o, end, rc.ent[i].path);
        rc_put(&o, end, "\n");
    }
    *o = 0;
    return m1_card_write(CARD_DIR, RECENT_FILE, buf, (unsigned)(o - buf), (const void *)0, 0);
}

/* s into out (size bytes with the NUL), control bytes as spaces, cut before a UTF-8 continuation byte that would be split. */
static void rc_copy(char *out, unsigned size, const char *s) {
    unsigned n = 0, j;
    while (s[n]) ++n;
    if (n >= size) {
        n = size - 1;
        while (n && ((unsigned char)s[n] & 0xc0) == 0x80) --n;
    }
    for (j = 0; j < n; ++j) out[j] = rc_bad((unsigned char)s[j]) ? ' ' : s[j];
    out[n] = 0;
}

/* The album's identity: FNV-1a of its title with ASCII letters folded to lower case, never 0. The stock album list (getAllAlbum @0x4eaa04:
 * "select id,album,songer,fileurl from %s group by album COLLATE NOCASE") groups albums by title alone, NOCASE, whatever the artists of
 * the tracks are, so this is the same album exactly when the stock list has one row for both: a compilation's every track is one album. */
static unsigned rc_id(const char *album) {
    unsigned h = m1_fnv_fold(FNV_SEED, album);
    return h | !h;
}

/* 1 for a stream address (a Subsonic server track's queue path). */
static int rc_is_stream(const char *p) {
    static const char *const pre[] = {"http://", "https://", "nd://"};
    unsigned k, j;
    for (k = 0; k < 3; ++k) {
        for (j = 0; pre[k][j] && p[j] == pre[k][j]; ++j) {
        }
        if (!pre[k][j]) return 1;
    }
    return 0;
}

/* The track the player is on: its album to the front of the list. 1 when the list changed (and was written). */
int recent_note(void *t) {
    const char *album;
    unsigned key, i, at;
    ent_t e;
    pc_note(
        t); /* Podcasts: the place, the played mark, the speed (patch/pcmodel.c); every page that sees the playing track on a timer calls this */
    scrobble_note(t); /* the seconds heard, a listen to the scrobble log (patch/scrobble.c) */
    if (!t) return 0;
    if (pc_spoken_path(cc_str(t, REC_PATH))) return 0; /* an episode or a book part is not an album of the shelf */
    if (rc_is_stream(cc_str(t, REC_PATH)))
        return 0; /* a server track's path is its stream address (a credential, dead on the shelf): never written to the card */
    album = cc_str(t, REC_ALBUM);
    if (!*album) return 0; /* an untagged album is not recorded */
    key = rc_id(album);
    if (rc.loaded && rc.n && rc.ent[0].key == key) return 0; /* the common case: nothing changed, nothing read */
    if (!m1_card_mounted()) return 0; /* the list lives on the card: no card, nothing recorded */
    rc_load(); /* a change is rare: start from what the card in the slot holds now, never from a list kept from another card */
    if (rc.n && rc.ent[0].key == key) return 0;
    for (at = 0; at < rc.n && rc.ent[at].key != key; ++at) {
    }
    if (at <
        rc.n) { /* an album already in the list moves to the front as it is (a resolved cover key and artist stay) */
        memcpy(&e, &rc.ent[at], sizeof e);
    } else {
        e.key = key;
        e.ckey = cc_album_key(t); /* the track's own key until the stock album row says better (rc_resolve) */
        e.res = 0;
        rc_copy(e.album, sizeof e.album, album);
        rc_copy(e.artist, sizeof e.artist, cc_str(t, REC_ARTIST));
        rc_copy(e.path, sizeof e.path, cc_str(t, REC_PATH));
    }
    if (at == rc.n) { /* a new album: the oldest one goes when the list is full */
        if (rc.n < RC_MAX) ++rc.n;
        at = rc.n - 1;
    }
    for (i = at; i > 0; --i)
        memcpy(&rc.ent[i], &rc.ent[i - 1],
               sizeof e); /* (an explicit call: the payload links no compiler-made memcpy) */
    memcpy(&rc.ent[0], &e, sizeof e);
    rc_save(); /* a failed write loses nothing but this entry: the list in RAM is current until the next read */
    return 1;
}

/* ---------------------------------------------------------------------------
 * The setting (Settings > Home Screen > Recent Albums): the file holds "0" for off, anything else or no file is on.
 */
int recent_setting(void) { return set_read(SHELF_FILE, '1') != '0'; }

int recent_toggle(void) {
    int next = !recent_setting();
    return home_write_atomic(SHELF_FILE, next ? "1\n" : "0\n") == 0 ? next : -1;
}

/* ---------------------------------------------------------------------------
 * Tiles (the grid's, patch/grid.c: cell i shows entry i)
 */

/* ---------------------------------------------------------------------------
 * The timer: a one-shot after start, then one tile per tick until none is left
 */


/* ---------------------------------------------------------------------------
 * The shelf as the list and the switch say
 */

/* ---------------------------------------------------------------------------
 * Paint: the resident covers and the texts (the grid's cell paint). Nothing is decoded here.
 */

/* ---------------------------------------------------------------------------
 * Touch
 */

/* The stock row of the album: by the key, else the title (ASCII case aside; the "Unknown Album" row never), else the recorded track
 * path. -1 when the library has none. */
static int rc_find(void *albums, const ent_t *e, int by_key) {
    unsigned n = deque_size(albums), i;
    for (i = 0; by_key && i < n; ++i)
        if (cc_album_key(deque_at(albums, i)) == e->ckey) return (int)i;
    for (i = 0; i < n; ++i) {
        void *r = deque_at(albums, i);
        if (*(int *)((char *)r + REC_ID) != -1 && !cc_nocase(cc_str(r, REC_ALBUM), e->album)) return (int)i;
    }
    for (i = 0; *e->path && i < n; ++i)
        if (!strcmp(cc_str(deque_at(albums, i), REC_PATH), e->path)) return (int)i;
    return -1;
}

/* The cover keys checked against an album list someone else loaded (patch/homecover.c's scan, from the menu's to-foreground): every entry
 * gets its row's key and artist, resolved or not. A key resolved under an earlier row rule (the album's first track since V2.1qH) or the
 * playing track's key names a file the builder never makes, so the tile kept the placeholder while a tap (by title) opened the album.
 * rows gets the shelf's albums as indices into albums, most recent first (the build queues them first); returns their count. */
int recent_rekey(void *albums, unsigned *rows) {
    unsigned i, changed = 0;
    int n = 0;
    if (!albums) return 0;
    if (!rc.loaded) rc_load();
    for (i = 0; i < rc.n; ++i) {
        ent_t *e = &rc.ent[i];
        int at = rc_find(albums, e, 0);
        void *row = at >= 0 ? deque_at(albums, (unsigned)at) : (void *)0;
        if (!row) continue;
        if (rows) rows[n++] = (unsigned)at;
        if (e->res && e->ckey == cc_album_key(row)) continue;
        e->ckey = cc_album_key(row);
        e->res = 1;
        rc_copy(e->artist, sizeof e->artist, cc_str(row, REC_ARTIST));
        changed = 1;
    }
    if (changed) rc_save();
    return n;
}

/* ---------------------------------------------------------------------------
 * The window's events
 */
