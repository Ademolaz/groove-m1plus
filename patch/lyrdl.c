/* M1+ Music Settings > Library > Download Lyrics (docs/modules/lyrdl.md): LRCLIB's lyrics for every library song that has no .lrc, saved as <song>.lrc beside it.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * The list. The library's songs come from stock's Songs query (cc_songs, a deque of our own), run only on the UI thread while our page or Home is in front (docs/modules/payload.md "Stock list
 * queries are page state"). A 30 ms UI timer copies LD_BATCH records at a time into one packed heap block: for each song its path, title, artist and album, each NUL-terminated (CUE tracks, songs
 * with no path, title or artist and Unknown artists are left out). Nothing is stat'ed or measured on the UI thread; the deque is freed once copied. The block then belongs to the worker.
 *
 * The worker. One job in pcnet.c's slot (PN_KIND_LYRICS, pnw_spawn): it touches no widget and calls no stock function. For each song: skipped when <song>.lrc or <song>.LRC exists, or when its
 * path key (dur_key) is in the not-found list; else its length is read with TagLib (dur_probe, the worker's measurement) and LRCLIB's api/get is asked once for that exact track (title, artist,
 * album and length: LRCLIB answers a record only within 2 seconds of the length). The first record with lyrics is saved, synced when it has them, plain otherwise (pj_lrc_each passes the synced
 * text first); a 404, or a record with neither (an instrumental), is "not found" and its key is appended to the list. Requests are LD_GAP_MS apart. A busy answer (503 or 429) waits LD_BUSY_S
 * and asks again, LD_BUSY_TRIES times, then ends the run with PN_OVERLOAD; a network failure ends it at once. Cancel (the page's Stop, pn_cancel(PN_K_LYRICS)) is heard between requests and within
 * a wait. The record the page reads (state, counters, code) is plain words with a store barrier before each.
 *
 * Auto. With Auto Download on, Home (lyrdl_home) starts a run of its own LD_AUTO_MS after it opens when Wi-Fi is connected, no job runs and the library was updated since the last automatic run
 * finished (/mnt/mmc/.m1plus/library-updated, written by Update Library, against LD_STAMP). Only songs that have no .lrc and are not in the not-found list are asked, so an automatic run costs
 * requests only for new songs. A run that ends early (Wi-Fi gone, standby, Stop) writes no stamp: the next Home open tries again.
 */
#include "offsets.inc"
#include "stock.h"
#include "i18n.h"
#include "home.h"
#include "common.h"
#include "entries.h"
#include "covercache.h"
#include "durations.h"
#include "podcasts.h"
#include "pcjson.h"
#include "pcnet.h"
#include "pcnetw.h"

#define P(w, off) (*(void **)((char *)(w) + (off)))

#define LD_MISS CARD_DIR "/lyrics-missing" /* one 8-digit hex path key per line: songs LRCLIB has no lyrics for */
#define LD_STAMP CARD_DIR "/lyrics-auto-done" /* the library-updated time of the last automatic run that finished */
#define LD_LIBUPD CARD_DIR "/library-updated"
#define LD_URL 1600 /* the request: three fields of up to LD_FIELD bytes, escaped (x3), and the rest */
#define LD_FIELD 160 /* bytes of a title, artist or album sent (cut on a character boundary) */
#define LD_PATH 420
#define LD_BATCH 400 /* records copied per UI tick */
#define LD_COPY_MS 30
#define LD_POLL_MS 500
#define LD_AUTO_MS 8000 /* Home's delay before an automatic run (after Home's own 5 s cover check) */
#define LD_GAP_MS 1000 /* between two requests: LRCLIB is a free service */
#define LD_BUSY_S 30 /* a busy answer: wait, then ask again */
#define LD_BUSY_TRIES 3
#define LD_MISS_CAP (1u << 20) /* bytes of the not-found list read (about 116,000 songs) */
#define LD_BLOCK_MIN 65536u

enum { LD_IDLE = 0, LD_PREP = 1, LD_RUN = 2, LD_DONE = 3 };

static struct {
    volatile int state,
        code; /* LD_*; the last run's result: PN_OK, PN_CANCELLED, PN_NOWIFI, PN_NET, PN_OVERLOAD, PN_STORAGE, PN_MEM */
    volatile unsigned done, total, saved,
        missing; /* songs looked at, songs in the list, lyrics saved, songs not found (this run) */
    volatile int auto_run; /* the run was started by Home */
    char *blk; /* the packed list: the UI thread fills it in LD_PREP, the worker owns it in LD_RUN and frees it */
    unsigned blen, bcap, n;
    void *songs; /* the stock list being copied (LD_PREP) */
    unsigned cur, count;
    unsigned copy_timer, poll_timer, home_timer;
    long stamp; /* the library-updated time an automatic run started with */
    unsigned *miss; /* worker: the not-found keys, sorted */
    unsigned nmiss;
} ld __attribute__((section(".scratch")));

/* ---------------------------------------------------------------------------
 * The worker
 */
static unsigned ld_strlen(const char *s) {
    unsigned n = 0;
    while (s[n]) ++n;
    return n;
}

/* path with its extension replaced by ext into out: 0 when it does not fit or path has no extension in its last component. */
static int ld_lrc_path(const char *path, const char *ext, char *out, unsigned size) {
    unsigned n = ld_strlen(path), dot = n, i;
    for (i = n; i > 0; --i) {
        if (path[i - 1] == '/') break;
        if (path[i - 1] == '.') {
            dot = i - 1;
            break;
        }
    }
    if (dot == n || dot + ld_strlen(ext) + 1 > size) return 0;
    memcpy(out, path, dot);
    memcpy(out + dot, ext, ld_strlen(ext) + 1);
    return 1;
}

static int ld_has_lrc(const char *path) {
    char p[LD_PATH];
    if (ld_lrc_path(path, ".lrc", p, sizeof p) && !access(p, F_OK)) return 1;
    return ld_lrc_path(path, ".LRC", p, sizeof p) && !access(p, F_OK);
}

static int ld_hex(char c) {
    return c >= '0' && c <= '9'   ? c - '0'
           : c >= 'a' && c <= 'f' ? c - 'a' + 10
           : c >= 'A' && c <= 'F' ? c - 'A' + 10
                                  : -1;
}

/* The not-found list into ld.miss, sorted (a shell sort: no recursion, no allocation beyond the array). Missing or unreadable: none. */
static void ld_miss_load(void) {
    unsigned n = 0, i, k = 0, gap, j;
    char *p = m1_read_file(LD_MISS, LD_MISS_CAP, &n);
    ld.miss = (unsigned *)0, ld.nmiss = 0;
    if (!p) return;
    ld.miss = calloc(n / 9 + 1, sizeof(unsigned));
    if (ld.miss)
        for (i = 0; i + 8 <= n; ++i) {
            unsigned v = 0, d;
            for (d = 0; d < 8 && ld_hex(p[i + d]) >= 0; ++d) v = v << 4 | (unsigned)ld_hex(p[i + d]);
            if (d == 8 && (i + 8 == n || p[i + 8] == '\n')) ld.miss[k++] = v;
            while (i < n && p[i] != '\n') ++i;
        }
    free(p);
    for (gap = k / 2; gap; gap /= 2)
        for (i = gap; i < k; ++i)
            for (j = i; j >= gap && ld.miss[j - gap] > ld.miss[j]; j -= gap) {
                unsigned t = ld.miss[j];
                ld.miss[j] = ld.miss[j - gap], ld.miss[j - gap] = t;
            }
    ld.nmiss = k;
}

static int ld_is_missing(unsigned key) {
    unsigned lo = 0, hi = ld.nmiss;
    while (lo < hi) {
        unsigned mid = (lo + hi) / 2;
        if (ld.miss[mid] == key) return 1;
        if (ld.miss[mid] < key)
            lo = mid + 1;
        else
            hi = mid;
    }
    return 0;
}

/* One key appended to the not-found list (the card only). */
static void ld_miss_add(unsigned key) {
    static const char hexd[] = "0123456789abcdef";
    char line[9];
    int fd, i;
    if (!m1_card_mounted()) return;
    mkdir(CARD_DIR, 0755);
    for (i = 7; i >= 0; --i) line[7 - i] = hexd[key >> (4 * i) & 15];
    line[8] = '\n';
    fd = open(LD_MISS, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0) return;
    m1_write_all(fd, line, sizeof line);
    close(fd);
}

/* s cut to at most max bytes on a character boundary, into out (max + 1 bytes). */
static void ld_cut(char *out, const char *s, unsigned max) {
    unsigned n = 0;
    while (s[n] && n < max) out[n] = s[n], ++n;
    while (n > 0 && s[n] && ((unsigned char)s[n] & 0xc0) == 0x80) --n; /* (s[n] continues the character cut at n) */
    out[n] = 0;
}

/* "&name=" and s escaped onto url (LD_URL bytes, NUL-terminated); 0 when it does not fit. */
static int ld_param(char *url, const char *name, const char *s) {
    char f[LD_FIELD + 1];
    unsigned used, n;
    if (!m1_cat(url, LD_URL, name)) return 0;
    ld_cut(f, s, LD_FIELD);
    used = ld_strlen(url);
    if (!f[0]) return 1;
    n = m1_urlenc(url, LD_URL, used, f);
    if (!n) return 0;
    url[n] = 0;
    return 1;
}

struct ld_take {
    const char *lrc; /* where the lyrics go */
    unsigned secs; /* the track's length, 0 = unknown */
    int saved, failed;
};

/* pj_lrc_each's callback: the first record with lyrics, when its length agrees with the track's (2 s, LRCLIB's own tolerance), is saved; the rest are not read. */
static int ld_take(void *ctx, const pj_lrc_t *r, const char *text) {
    struct ld_take *t = ctx;
    if (t->secs && r->secs && (r->secs > t->secs + 2 || r->secs + 2 < t->secs))
        return 1; /* not this recording: look at the next */
    if (m1_card_mounted() && m1_save(t->lrc, 0644, text, ld_strlen(text)))
        t->saved = 1;
    else
        t->failed = 1;
    return 0;
}

/* Sleep ms in steps of 100 ms; 1 when cancelled meanwhile. */
static int ld_nap(unsigned ms) {
    while (ms) {
        unsigned s = ms < 100 ? ms : 100;
        if (pnw_cancelled()) return 1;
        usleep(s * 1000);
        ms -= s;
    }
    return pnw_cancelled();
}

/* One song: 1 saved, 0 not found (the key is listed), else -PN_* (the run ends). buf: PN_JSON_CAP + 1 bytes; a: 2 * (PN_LRC_CAP + 1) bytes. */
static int ld_one(const char *path, const char *title, const char *artist, const char *album, char *url, char *buf,
                  char *a) {
    char lrc[LD_PATH], num[24];
    struct ld_take t;
    unsigned got = 0;
    int code = PN_OVERLOAD, tries;
    if (!ld_lrc_path(path, ".lrc", lrc, sizeof lrc)) return 0;
    t.lrc = lrc, t.secs = (unsigned)dur_probe(path), t.saved = t.failed = 0;
    url[0] = 0;
    if (!m1_cat(url, LD_URL, PN_ART_LRCLIB "get?") || !ld_param(url, "track_name=", title) ||
        !ld_param(url, "&artist_name=", artist) || (album[0] && !ld_param(url, "&album_name=", album)))
        return 0; /* (cannot happen: the fields are cut to fit) */
    if (t.secs) {
        pc_fmt(num, sizeof num, "&duration=%d", t.secs);
        if (!m1_cat(url, LD_URL, num)) return 0;
    }
    for (tries = 0; tries <= LD_BUSY_TRIES; ++tries) {
        if (tries && ld_nap(LD_BUSY_S * 1000)) return -PN_CANCELLED;
        code = pnw_json_api(url, buf, &got);
        if (code != PN_OVERLOAD) break;
    }
    if (pnw_cancelled()) return -PN_CANCELLED;
    if (code == PN_OK) {
        pj_lrc_each(buf, got, PN_LRC_CAP, a, a + PN_LRC_CAP + 1, ld_take, &t);
        if (t.saved) return 1;
        if (t.failed) return -PN_STORAGE;
        code = PN_GONE; /* answered, and no record with lyrics of that length: an instrumental, or another recording */
    }
    if (code == PN_GONE) {
        ld_miss_add(dur_key(path));
        return 0;
    }
    return -code;
}

static void *ld_main(void *arg) {
    char *url = calloc(LD_URL, 1), *buf = calloc(PN_JSON_CAP + 1, 1), *a = calloc(2 * (PN_LRC_CAP + 1), 1);
    const char *p = ld.blk;
    unsigned i, asked = 0;
    int code = PN_OK, r;
    (void)arg;
    if (!url || !buf || !a) code = PN_MEM;
    if (code == PN_OK) ld_miss_load();
    for (i = 0; code == PN_OK && i < ld.n; ++i) {
        const char *path = p, *title = path + ld_strlen(path) + 1, *artist = title + ld_strlen(title) + 1,
                   *album = artist + ld_strlen(artist) + 1;
        p = album + ld_strlen(album) + 1;
        if (pnw_cancelled()) {
            code = PN_CANCELLED;
            break;
        }
        if (!m1_card_mounted()) {
            code = PN_STORAGE;
            break;
        }
        if (!ld_has_lrc(path) && !ld_is_missing(dur_key(path))) {
            if (asked++ && ld_nap(LD_GAP_MS)) {
                code = PN_CANCELLED;
                break;
            }
            r = ld_one(path, title, artist, album, url, buf, a);
            if (r < 0) {
                code = -r;
                break;
            }
            if (r)
                ++ld.saved;
            else
                ++ld.missing;
        }
        __sync_synchronize();
        ld.done = i + 1;
    }
    free(url);
    free(buf);
    free(a);
    free(ld.miss);
    ld.miss = (unsigned *)0, ld.nmiss = 0;
    free(ld.blk);
    ld.blk = (char *)0;
    ld.code = code;
    __sync_synchronize();
    ld.state = LD_DONE;
    pnw_end();
    return (void *)0;
}

/* ---------------------------------------------------------------------------
 * The list (UI thread)
 */
static void ld_copy_free(void) {
    if (ld.songs) deque_destroy(ld.songs);
    ld.songs = (void *)0;
    if (ld.state == LD_PREP) {
        free(ld.blk);
        ld.blk = (char *)0;
    }
}

/* s (NULL counts as "") appended with its NUL; 0 when there is no memory. */
static int ld_put(const char *s) {
    unsigned n = s ? ld_strlen(s) : 0;
    if (ld.blen + n + 1 > ld.bcap) {
        unsigned cap = ld.bcap ? ld.bcap * 2 : LD_BLOCK_MIN;
        char *b;
        while (cap < ld.blen + n + 1) cap *= 2;
        b = calloc(cap, 1);
        if (!b) return 0;
        if (ld.blk) memcpy(b, ld.blk, ld.blen), free(ld.blk);
        ld.blk = b, ld.bcap = cap;
    }
    if (n) memcpy(ld.blk + ld.blen, s, n);
    ld.blk[ld.blen + n] = 0;
    ld.blen += n + 1;
    return 1;
}

static int ld_unknown(const char *artist) {
    return !artist || !artist[0] || !strcasecmp(artist, "Unknown") || !strcasecmp(artist, "Unknown Artist");
}

static void ld_finish(int code) {
    ld.code = code;
    __sync_synchronize();
    ld.state = LD_DONE;
}

static int ld_on_poll(const void *unused);

/* The copy, LD_BATCH records a tick; at the end the worker starts. */
static int ld_on_copy(const void *unused) {
    unsigned stop;
    int g;
    (void)unused;
    if (ld.state != LD_PREP || !ld.songs) {
        ld.copy_timer = 0;
        return RET_OK;
    }
    stop = ld.cur + LD_BATCH;
    for (; ld.cur < ld.count && ld.cur < stop; ++ld.cur) {
        void *r = deque_at(ld.songs, ld.cur);
        const char *path = (const char *)P(r, REC_PATH), *title = (const char *)P(r, REC_TITLE),
                   *artist = (const char *)P(r, REC_ARTIST), *album = (const char *)P(r, REC_ALBUM);
        if (!path || !path[0] || !title || !title[0] || ld_unknown(artist)) continue;
        if (I(r, REC_CUE_END) > I(r, REC_CUE_START) || I(r, REC_CUE_START) > 0)
            continue; /* a CUE track: one .lrc per file */
        if (album && !strcasecmp(album, "Unknown")) album = "";
        if (!ld_put(path) || !ld_put(title) || !ld_put(artist) || !ld_put(album)) {
            ld.copy_timer = 0;
            ld_copy_free();
            ld_finish(PN_MEM);
            return RET_OK;
        }
        ++ld.n;
    }
    if (ld.cur < ld.count) return RET_REPEAT;
    ld.copy_timer = 0;
    deque_destroy(ld.songs);
    ld.songs = (void *)0;
    ld.total = ld.n;
    if (!ld.n) {
        free(ld.blk);
        ld.blk = (char *)0;
        ld_finish(PN_OK);
        return RET_OK;
    }
    g = pnw_busy() ? PN_BUSY : pnw_spawn(ld_main, PN_KIND_LYRICS);
    if (g != PN_OK) {
        free(ld.blk);
        ld.blk = (char *)0;
        ld_finish(g);
        return RET_OK;
    }
    ld.state = LD_RUN; /* (the worker's thread reads the block, which this thread no longer touches) */
    if (!ld.poll_timer) ld.poll_timer = timer_add(ld_on_poll, (void *)0, LD_POLL_MS);
    return RET_OK;
}

/* A run: the guards, the stock query, then the copy. PN_OK when it started; else why not (nothing runs). */
static int ld_start(int automatic) {
    int g;
    if (ld.state == LD_PREP || ld.state == LD_RUN) return PN_BUSY;
    if ((g = pn_guard()) != PN_OK) return g;
    if (pnw_busy()) return PN_BUSY;
    ld.done = ld.total = ld.saved = ld.missing = 0;
    ld.blk = (char *)0, ld.blen = ld.bcap = ld.n = 0, ld.cur = 0;
    ld.auto_run = automatic;
    ld.songs = cc_songs();
    ld.count = ld.songs ? deque_size(ld.songs) : 0;
    if (!ld.songs) {
        ld.state = LD_IDLE;
        return cc_list_failed() ? PN_MEM : PN_OK; /* (an empty library: nothing to do) */
    }
    ld.state = LD_PREP;
    ld.copy_timer = timer_add(ld_on_copy, (void *)0, LD_COPY_MS);
    if (!ld.copy_timer) {
        ld_copy_free();
        ld.state = LD_IDLE;
        return PN_MEM;
    }
    if (!ld.poll_timer) ld.poll_timer = timer_add(ld_on_poll, (void *)0, LD_POLL_MS);
    return PN_OK;
}

/* ---------------------------------------------------------------------------
 * Auto
 */
static long ld_read_long(const char *path) {
    unsigned n = 0, i;
    long t = 0;
    char *p = m1_read_file(path, 24, &n);
    if (!p) return 0;
    for (i = 0; i < n && p[i] >= '0' && p[i] <= '9'; ++i) t = t * 10 + (p[i] - '0');
    free(p);
    return t;
}

static void ld_stamp_write(long t) {
    char buf[24];
    unsigned o = 0, i = 0;
    char dig[20];
    if (t <= 0) return;
    for (; t; t /= 10) dig[i++] = (char)('0' + t % 10);
    while (i) buf[o++] = dig[--i];
    buf[o++] = '\n';
    m1_card_write(CARD_DIR, LD_STAMP, buf, o, (const void *)0, 0);
}

int lyrdl_auto(void) { return set_read(LYRDL_AUTO_FILE, '0') == '1'; }

int lyrdl_auto_toggle(void) { return home_set_digit(LYRDL_AUTO_FILE, !lyrdl_auto(), 1); }

static int ld_on_home(const void *unused) {
    long upd;
    (void)unused;
    ld.home_timer = 0;
    if (!lyrdl_auto() || !m1_card_mounted() || pnw_busy() || ld.state == LD_PREP || ld.state == LD_RUN) return RET_OK;
    if (!m1_screen_lit() || get_wifisignal() <= 0) return RET_OK;
    upd = ld_read_long(LD_LIBUPD);
    ld.stamp = upd ? upd : 1; /* (a library never updated by M1+ Music counts as one update) */
    if (ld.stamp == ld_read_long(LD_STAMP)) return RET_OK; /* this library was already done */
    ld_start(1);
    return RET_OK;
}

/* Home came to the front: an automatic run a few seconds later, when Auto Download is on. Bounded: one setting read and a timer. */
static int ld_home_fg(void *ctx, void *e) {
    (void)ctx, (void)e;
    if (ld.home_timer || ld.state == LD_PREP || ld.state == LD_RUN || !lyrdl_auto()) return RET_OK;
    ld.home_timer = timer_add(ld_on_home, (void *)0, LD_AUTO_MS);
    return RET_OK;
}

/* Home went to the background or closed: an automatic run that has not made its stock query yet does not start (the query must run with Home in front). */
static int ld_home_bg(void *ctx, void *e) {
    (void)ctx, (void)e;
    if (ld.home_timer) timer_remove(ld.home_timer);
    ld.home_timer = 0;
    return RET_OK;
}

/* The Home instance of the menu is up (patch/home.c beside homecover_start): its foreground arms the automatic run, its background and destroy disarm it. */
void lyrdl_home_start(void *win) {
    if (!win) return;
    widget_on(win, EVT_WINDOW_TO_FG, ld_home_fg, win);
    widget_on(win, EVT_WINDOW_TO_BG, ld_home_bg, win);
    widget_on(win, EVT_DESTROY, ld_home_bg, win);
    ld_home_fg(win, (void *)0);
}

/* ---------------------------------------------------------------------------
 * The page
 */
/* While a run is on: the player stays awake (its Wi-Fi goes with standby) only when the run was started from the page; the page, if open, reads its rows again. Ends itself once the run ended. */
static int ld_on_poll(const void *unused) {
    (void)unused;
    if (ld.state == LD_RUN || ld.state == LD_PREP) {
        if (!ld.auto_run) reset_poweroptions_timer(1, 1, 0);
        lyrdl_refresh();
        return RET_REPEAT;
    }
    if (ld.auto_run && ld.state == LD_DONE && ld.code == PN_OK) ld_stamp_write(ld.stamp);
    ld.poll_timer = 0;
    lyrdl_refresh();
    return RET_OK;
}

int lyrdl_running(void) { return ld.state == LD_PREP || ld.state == LD_RUN; }

/* Download Missing Lyrics: a run, or a toast saying why not. */
void lyrdl_run(void) {
    int g = ld_start(0);
    if (g == PN_OK) {
        if (ld.state == LD_IDLE) pod_toast(TR("No songs"));
        lyrdl_refresh();
        return;
    }
    if (g == PN_NOWIFI)
        pod_toast(TR("Connect to Wi-Fi first"));
    else if (g == PN_BUSY)
        pod_toast(TR("Another download is running"));
    else if (g == PN_NOCLOCK)
        pod_toast(TR("Set the date first"));
    else
        pod_toast(TR("Storage unavailable"));
}

/* Stop: the copy is dropped, or the worker is asked to end (it ends between requests). */
void lyrdl_stop(void) {
    if (ld.state == LD_PREP) {
        if (ld.copy_timer) timer_remove(ld.copy_timer);
        ld.copy_timer = 0;
        ld_copy_free();
        ld_finish(PN_CANCELLED);
        lyrdl_refresh();
    } else if (ld.state == LD_RUN)
        pn_cancel(PN_K_LYRICS);
}

/* Retry Not Found: the list is deleted, so the next run asks LRCLIB again for those songs. */
void lyrdl_retry(void) {
    if (lyrdl_running()) {
        pod_toast(TR("Stop the download first"));
        return;
    }
    unlink(LD_MISS);
    pod_toast(TR("Not found songs will be asked again"));
    lyrdl_refresh();
}

/* The page shows: its rows follow a run in progress. */
void lyrdl_watch(void) {
    if (!ld.poll_timer && lyrdl_running()) ld.poll_timer = timer_add(ld_on_poll, (void *)0, LD_POLL_MS);
}

static void ld_count(char *buf, unsigned n, unsigned v) {
    if (v >= 1000)
        snprintf(buf, n, "%u,%03u", v / 1000, v % 1000);
    else
        snprintf(buf, n, "%u", v);
}

/* The Status row: Ready, Preparing, 120/812, Done, Stopped, or the reason a run ended. */
void lyrdl_status_text(char *buf, unsigned n) {
    char a[16], b[16];
    if (ld.state == LD_PREP)
        snprintf(buf, n, "%s", TR("Preparing"));
    else if (ld.state == LD_RUN) {
        ld_count(a, sizeof a, ld.done), ld_count(b, sizeof b, ld.total);
        snprintf(buf, n, "%s/%s", a, b);
    } else if (ld.state == LD_IDLE)
        snprintf(buf, n, "%s", TR("Ready"));
    else
        switch (ld.code) {
        case PN_OK:
            snprintf(buf, n, "%s", TR("Done"));
            break;
        case PN_CANCELLED:
            snprintf(buf, n, "%s", TR("Stopped"));
            break;
        case PN_NOWIFI:
            snprintf(buf, n, "%s", TR("No Wi-Fi"));
            break;
        case PN_NET:
        case PN_CERT:
        case PN_NOCERT:
            snprintf(buf, n, "%s", TR("Can't connect"));
            break;
        case PN_OVERLOAD:
            snprintf(buf, n, "%s", TR("Lyrics Service Busy"));
            break;
        case PN_STORAGE:
        case PN_CARDFULL:
            snprintf(buf, n, "%s", TR("Storage unavailable"));
            break;
        case PN_BUSY:
            snprintf(buf, n, "%s", TR("Another download is running"));
            break;
        default:
            snprintf(buf, n, "%s", TR("Not enough memory"));
        }
}

/* The Saved row: lyrics saved by the last (or running) run; "" before any. */
void lyrdl_saved_text(char *buf, unsigned n) {
    buf[0] = 0;
    if (ld.state != LD_IDLE) ld_count(buf, n, ld.saved);
}

/* The Not Found row: the songs in the not-found list (its lines). */
void lyrdl_missing_text(char *buf, unsigned n) {
    unsigned len = 0, i, c = 0;
    char *p = m1_read_file(LD_MISS, LD_MISS_CAP, &len);
    for (i = 0; p && i < len; ++i)
        if (p[i] == '\n') ++c;
    free(p);
    ld_count(buf, n, c);
}
