/* M1+ Music timed cover page: stock's bigcover_page (ui/bigcover_page.bin, opened by Now Playing's 500 ms timer after about ten idle seconds) shows a 320 x 320 img_playcover
 * (scale_auto, nearest neighbour) filled from the shared 264 px /tmp/coverpic.jpg or /tmp/externpic.jpg, so the artwork is enlarged 21 % and reads blocky. This page gets a
 * 320 px picture of its own, made from the original track's art and shown 1:1.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * One hook, bigcover_page_init (0x529a24, tools/pod.py BIGCOVER_INIT): the page's init, run by the navigator's page-init dispatcher whenever the page is built, whoever opened it (the
 * timed open is the only caller of navigator_to("bigcover_page"), 0x53d0ec, but the hook does not depend on that). It runs the stock init to completion and then starts a page-scoped
 * 250 ms timer (bc_tick), registers EVT_DESTROY on the window and EVT_AFTER_PAINT on img_playcover. Never at boot, never in the main loop; the kill switch /mnt/mmc/m1plus-off
 * leaves the stock page untouched.
 * The timer, for the track that plays now (cc_playing; a track is its path's hash):
 *   - waits while the cover source is the embedded art or the folder's (2, 3), not a `.downpic` file (5: stock's picture stays) and not being rewritten by demo, and for the shared worker to be free (cc_build_busy, retried for
 *     BC_TRY_MS), then asks it for the track's art at 320 px (cc_build_add_aspect, the Pod cover pane's transient job without stock's square fit, docs/modules/ipod.md) into BC_TMP;
 *   - polls the job (cc_build_done); a finished job's file is decoded and fitted into the page's own 320 x 320 bitmap (cc_decode_fit: the whole picture, centred over the page's
 *     colour, an exact area average, a pixel copy when its longer side is 320 as the worker makes it) and shown by the cover widget's EVT_AFTER_PAINT, over stock's picture;
 *   - gives up (the stock picture stays) when the worker is busy for BC_TRY_MS, the job runs over BC_RUN_MS, no file comes (no art, art under 320 px, an unreadable or corrupt
 *     picture, a stream) or the decode fails; a new track starts over.
 * Stock keeps drawing its 264 px picture underneath and reloading it when the track changes; ours is drawn only while its track is the playing one (checked on every paint), so a late
 * stock reload or a track change never shows the old track's picture. The destroy cancels the job without waiting (cc_build_stop), removes the timer and the files and frees the
 * bitmap. Every failure leaves the stock page as it is. A server track (streamed or downloaded) is keyed by its synthetic REC_ID, never by its path, and its picture is the server's cover file
 * Now Playing draws (sba_rec_cover), fitted into the same bitmap; a downloaded one without it takes the job on its local file, a stream has no other source. docs/modules/bigcover.md.
 */
#include "offsets.inc"
#include "stock.h"
#include "covercache.h"
#include "home.h"
#include "common.h"
#include "sbapi.h"
#include "entries.h"
#include "lyrics.h"

#define BC_SIZE 320 /* the widget's size and the picture's */
#define BC_TICK_MS 250
#define BC_TRY_MS 6000 /* how long a track waits for its cover source and the worker */
#define BC_RUN_MS 10000 /* how long a job may run */
#define BC_SRV_MS 60000 /* how long a server track waits for its cover file to be fetched */
#define BC_TMP "/tmp/m1plus-bigcover.jpg"
#define BC_BG 0xff141414u /* the page's bg_color, #141414: what shows around a non-square picture */
#define BC_IDLE 0 /* the track is known, its job not started */
#define BC_RUN 1 /* the job runs on the shared worker */
#define BC_READY 2 /* the bitmap holds the track's picture */
#define BC_SRV 1 /* bc.srv: the server's cover file */
#define BC_BOOK 2 /* bc.srv: the book's cover */
#define BC_GAVE 3 /* nothing more is tried for this track */

static struct {
    void *win, *img,
        *bmp; /* the page, img_playcover, the 320 x 320 RGBA bitmap (made on first use, freed with the page) */
    unsigned timer, tkey, t1,
        t0; /* the timer, the playing track's key (0 none), time_now_ms of the track's first sight / its job's start */
    unsigned interval,
        synced_key; /* current timer period (BC_TICK_MS / POD_DARK_MS); track key whose stock cover has been synced */
    int st, worker,
        src; /* BC_*; this page holds the shared job set; the cover source the job (or the picture) was made for */
    int srv; /* the picture is not a job's: BC_SRV the server's cover file (a server track, no source word to compare), BC_BOOK the book's cover (np_cover_file still answering it) */
    int cache; /* 168 px covercache placeholder while stock's parser is busy: 0 untried, 1 loaded in bmp, -1 none */
    int dark; /* screen off via bp_light_off */
    int fg; /* page is in the foreground (EVT_WINDOW_TO_BG / FG) */
} bc __attribute__((section(".scratch")));

/* A server track (streamed or downloaded): its queue record is in the queue map. */
static int bc_server(void *rec) { return rec && sba_rec_track(*(int *)((char *)rec + REC_ID))[0] != 0; }

/* The playing track and its path; the key is the path's hash (a server track's: its synthetic REC_ID, so a stream address, which carries the login, is never hashed), never 0, 0 for nothing playing or not a file path. */
static const char *bc_track(unsigned *key) {
    void *rec = cc_playing();
    const char *path = rec ? cc_str(rec, REC_PATH) : "";
    *key = bc_server(rec) ? (unsigned)*(int *)((char *)rec + REC_ID) | 1u
           : *path == '/' ? cc_fnv(FNV_SEED, path) | 1u
                          : 0;
    return path;
}

/* The picture file and its temp are removed. */
static void bc_unlink(void) { unlink(BC_TMP), unlink(BC_TMP ".tmp"); }

/* The job goes (never waits) and its files; the page's state for the track is cleared. */
static void bc_drop(void) {
    if (bc.worker) cc_build_stop();
    if (bc.worker || bc.st == BC_RUN) bc_unlink();
    bc.worker = 0;
    if ((bc.st == BC_READY || bc.cache == 1) && bc.img)
        widget_invalidate_force(bc.img, (void *)0); /* stock's picture shows again */
    bc.st = BC_IDLE, bc.srv = 0, bc.cache = 0;
}

/* Stock's parser has finished the playing track: not busy and, for a local file, savecover_path matches path. */
static int bc_parsed(const char *path) {
    if (*(volatile int *)COVER_SRC == COVER_SRC_BUSY) return 0;
    return *path != '/' || !strcmp((const char *)COVER_PARSED, path);
}

/* Stock's picture is the track's own embedded art (source 2) or its folder art (3), which is what the worker searches for, and the source is this track's: stock's parser stores
 * the path it finished a cover for in COVER_PARSED only after it has stored the source, so the source word belongs to the playing track once that buffer equals the track's path
 * (source 1, busy, and a path of the previous track both fail). A `.downpic` file (5, a cached download) is another picture: the page leaves stock's for it. Returns the source, 0 when none. */
static int bc_src(const char *path) {
    int src = *(volatile int *)COVER_SRC;
    if (src != COVER_SRC_EMBEDDED && src != COVER_SRC_FOLDER) return 0;
    return strcmp((const char *)COVER_PARSED, path) ? 0 : src;
}

/* The book's cover when np_cover_file answers it (an audiobook part stock has no picture of, and stock is not busy), else NULL. */
static const char *bc_book_file(void) {
    int busy;
    const char *file = np_cover_file(&busy);
    return file && file == np_book_cover() ? file : (const char *)0;
}

/* The job's source is still the track's current one. A book cover stays only while stock still has no picture: once stock starts on one (busy) it goes. */
static int bc_same(void) {
    unsigned key;
    const char *path = bc_track(&key);
    if (key != bc.tkey) return 0;
    if (bc.srv == BC_BOOK) return bc_book_file() != (const char *)0;
    return bc.srv == BC_SRV || (bc.src && bc_src(path) == bc.src);
}

/* The finished job: its file into the bitmap. READY, or GAVE when there is no file or it does not decode. */
static void bc_finish(void) {
    unsigned *px;
    int ok = 0;
    cc_build_stop(); /* joins the exited worker and frees the set */
    bc.worker = 0;
    if (!bc_same()) { /* the source changed (or is another track's) meanwhile: this result is for another picture, dropped; the tick asks again */
        bc_unlink();
        bc.st = BC_IDLE;
        return;
    }
    if (!access(BC_TMP, F_OK)) {
        if (!bc.bmp) bc.bmp = bitmap_create_ex(BC_SIZE, BC_SIZE, BC_SIZE * 4, BITMAP_RGBA8888);
        px = bc.bmp ? (unsigned *)bitmap_lock_buffer_for_write(bc.bmp) : (unsigned *)0;
        if (px) {
            ok = cc_decode_fit(bc.win, "file://" BC_TMP, 1, BC_SIZE, BC_BG, px);
            bitmap_unlock_buffer(bc.bmp);
        }
    }
    bc_unlink();
    bc.st = ok ? BC_READY : BC_GAVE;
    if (ok && bc.img) widget_invalidate_force(bc.img, (void *)0);
}

/* Ask the worker for the track's art. Whether it is running; busy or not yet allowed: nothing is changed (the next tick retries). */
static void bc_start_job(const char *path, int lit) {
    int busy, src = bc_src(path);
    if (*path != '/' || !src || !np_cover_file(&busy) || busy || cc_build_busy() || !lit) return;
    bc_unlink();
    if (!cc_build_open(1, CC_MISSING)) return;
    if (cc_build_add_aspect(path, BC_TMP, BC_SIZE, src) != 1 || !cc_build_start()) {
        cc_build_stop();
        bc.st = BC_GAVE;
        return;
    }
    bc.worker = 1, bc.st = BC_RUN, bc.src = src, bc.t0 = time_now_ms();
}

/* A picture file (a server track's cover, or a book's) decoded and fitted into the page's bitmap at 320 px (the 168 px file enlarged by the same exact average). 1 when it is up. */
static int bc_show(const char *url, int srv) {
    unsigned *px;
    int ok = 0;
    if (!bc.bmp) bc.bmp = bitmap_create_ex(BC_SIZE, BC_SIZE, BC_SIZE * 4, BITMAP_RGBA8888);
    px = bc.bmp ? (unsigned *)bitmap_lock_buffer_for_write(bc.bmp) : (unsigned *)0;
    if (px) {
        ok = cc_decode_fit(bc.win, url, 1, BC_SIZE, BC_BG, px);
        bitmap_unlock_buffer(bc.bmp);
    }
    if (!ok) return 0;
    bc.st = BC_READY, bc.srv = srv;
    if (bc.img) widget_invalidate_force(bc.img, (void *)0);
    return 1;
}

/* A server track's picture: the cover file Now Playing draws (sba_rec_cover on the queue record, asked for when it is not cached). 1 when it is up; 0 to go on (not cached yet: asked and looked at
 * again next tick; or none: a downloaded track then takes the job below, a stream keeps stock's). */
static int bc_server_art(void *rec, int *wait) {
    char url[120];
    int r;
    memcpy(url, "file://", 8);
    r = sba_rec_cover(rec, url + 7, sizeof url - 7);
    *wait = r == 0;
    return r == 1 && bc_show(url, BC_SRV);
}

/* An audiobook part stock has no picture of (np_cover_file answers the book's cover, not a /tmp file): the book's cover, shown as a server track's is (its file is the track's own). */
static int bc_book_art(void) {
    const char *file = bc_book_file();
    char url[NP_COVER_URL];
    if (!file || strlen(file) + 8 > sizeof url) return 0;
    memcpy(url, "file://", 7), memcpy(url + 7, file, strlen(file) + 1);
    return bc_show(url, BC_BOOK);
}

/* Temporary 168 px covercache thumbnail while stock's parser is still extracting a slow/hi-res track's cover. */
static int bc_cache_art(void *rec) {
    char url[80];
    unsigned *px;
    int ok = 0;
    unsigned akey = rec ? cc_album_key(rec) : 0;
    if (!akey || !cc_url(url, akey)) return 0;
    if (!bc.bmp) bc.bmp = bitmap_create_ex(BC_SIZE, BC_SIZE, BC_SIZE * 4, BITMAP_RGBA8888);
    px = bc.bmp ? (unsigned *)bitmap_lock_buffer_for_write(bc.bmp) : (unsigned *)0;
    if (px) {
        ok = cc_decode_fit(bc.win, url, 1, BC_SIZE, BC_BG, px);
        bitmap_unlock_buffer(bc.bmp);
    }
    if (!ok) return 0;
    bc.cache = 1;
    if (bc.img) widget_invalidate_force(bc.img, (void *)0);
    return 1;
}

/* One step: the track, its job. */
static void bc_step(int lit) {
    unsigned key, now = time_now_ms();
    void *rec = cc_playing();
    const char *path = bc_track(&key);
    if (key != bc.tkey) { /* a new track (or none): the old one's job and picture go */
        bc_drop();
        bc.tkey = key, bc.t0 = bc.t1 = now;
    }
    if (!key) return;
    if (!lit) {
        if (bc.st == BC_RUN) {
            if (cc_build_done() >= cc_build_total())
                bc_finish();
            else if (now - bc.t0 > BC_RUN_MS) {
                bc_drop();
                bc.st = BC_GAVE;
            }
        }
        return;
    }
    if (bc.synced_key != key && bc_parsed(path)) {
        bigcover_show_info(bc.win);
        bigcover_show_cover(bc.win);
        bc.synced_key = key;
        if (bc.cache) {
            int had = bc.cache == 1;
            bc.cache = 0;
            if (had && bc.img) widget_invalidate_force(bc.img, (void *)0);
        }
    }
    if (bc.st == BC_GAVE) return;
    if (bc.st ==
        BC_READY) { /* the source moved on (another picture, or stock is making a new one): ours goes, the job is asked again */
        if (bc_same()) return;
        bc_drop();
    }
    if (bc.st == BC_RUN) {
        if (cc_build_done() >= cc_build_total())
            bc_finish();
        else if (now - bc.t0 > BC_RUN_MS) {
            bc_drop();
            bc.st = BC_GAVE;
        }
        return;
    }
    if (bc_server(rec)) {
        int wait;
        if (bc_server_art(rec, &wait)) return;
        if (*path !=
            '/') { /* a stream: stock never makes a picture for it, so only the server's file is waited for (fetched meanwhile, the stock page stays) */
            if (!wait || now - bc.t1 > BC_SRV_MS) bc.st = BC_GAVE;
            return;
        }
    }
    if (bc_book_art()) return;
    if (!bc_parsed(path)) {
        if (!bc.cache && *path == '/') bc.cache = bc_cache_art(rec) ? 1 : -1;
        if (now - bc.t1 > BC_TRY_MS) bc.st = BC_GAVE;
        return;
    }
    if (now - bc.t1 > BC_TRY_MS)
        bc.st = BC_GAVE;
    else
        bc_start_job(path, lit);
}

void bc_on_dark(void) {
    if (!bc.win) return;
    bc.dark = 1;
    if (bc.timer && bc.interval != POD_DARK_MS && timer_modify(bc.timer, POD_DARK_MS) == RET_OK)
        bc.interval = POD_DARK_MS;
}

void bc_on_wake(void) {
    unsigned key;
    const char *path;
    if (!bc.win) return;
    bc.dark = 0;
    if (bc.timer && bc.interval != BC_TICK_MS && timer_modify(bc.timer, BC_TICK_MS) == RET_OK) bc.interval = BC_TICK_MS;
    bigcover_show_info(bc.win); /* unconditional: cue tracks share an audio path (same key) */
    path = bc_track(&key);
    if (key && bc.synced_key != key && bc_parsed(path)) {
        bigcover_show_cover(bc.win);
        bc.synced_key = key;
    }
    bc.t1 = time_now_ms();
    bc_step(1);
}

static int bc_tick(const void *timer) {
    int lit;
    unsigned want;
    (void)timer;
    if (!bc.win) return RET_OK; /* not ours any more: a timer that returns RET_OK ends */
    lit = m1_screen_lit();
    bc.dark = !lit;
    want = lit ? BC_TICK_MS : POD_DARK_MS;
    if (bc.timer && bc.interval != want && timer_modify(bc.timer, want) == RET_OK) bc.interval = want;
    bc_step(lit);
    if (bc.fg) idle_keep_awake();
    return RET_REPEAT;
}

/* The cover widget's EVT_AFTER_PAINT: our picture over stock's, while it is the playing track's. */
static int bc_on_paint(void *ctx, void *e) {
    void *canvas = e ? *(void **)((char *)e + EVENT_PAINT_CANVAS) : (void *)0;
    int r[4] = {0, 0, BC_SIZE, BC_SIZE};
    unsigned key;
    void *rec;
    const char *path;
    (void)ctx;
    if (!canvas || !bc.win) return RET_OK;
    rec = cc_playing();
    path = bc_track(&key);
    if (bc.st == BC_READY && bc.bmp && key == bc.tkey && bc_same()) {
        canvas_draw_image(canvas, bc.bmp, r, r);
        return RET_OK;
    }
    if (bc.cache == 1 && bc.bmp && key == bc.tkey && !bc_parsed(path)) {
        canvas_draw_image(canvas, bc.bmp, r, r);
        return RET_OK;
    }
    if (key && *path == '/' && !bc_server(rec) && !bc_book_file() && (!bc_parsed(path) || bc.synced_key != key)) {
        canvas_set_fill_color(canvas, BC_BG);
        canvas_fill_rect(canvas, 0, 0, BC_SIZE, BC_SIZE);
    }
    return RET_OK;
}

/* The page is over (or replaced): the job goes, the timer, the files and the bitmap. */
static void bc_stop(void) {
    bc_drop();
    m1_timer_stop(&bc.timer);
    if (bc.bmp) bitmap_destroy(bc.bmp);
    memset(&bc, 0, sizeof bc);
}

static int bc_on_background(void *ctx, void *e) {
    (void)e;
    if (ctx == bc.win) bc.fg = 0;
    return RET_OK;
}

static int bc_on_foreground(void *ctx, void *e) {
    (void)e;
    if (ctx == bc.win) bc.fg = 1;
    return RET_OK;
}

static int bc_on_destroy(void *ctx, void *e) {
    (void)e;
    if (ctx != bc.win) return RET_OK; /* an earlier page's end: the new one keeps its state */
    bc.img = (void *)0; /* (the widget is going: no invalidate) */
    bc_stop();
    return RET_OK;
}

static void bc_start(void *win) {
    if (bc.win) {
        bc.img = (void *)0; /* an earlier page that never said it was gone: its widgets may be gone too */
        bc_stop();
    }
    bc.img = widget_lookup(win, "img_playcover", 1);
    if (!bc.img) {
        memset(&bc, 0, sizeof bc);
        return;
    }
    bc.win = win;
    if (!widget_on(win, EVT_DESTROY, bc_on_destroy, win)) {
        memset(&bc, 0, sizeof bc);
        return;
    }
    bc.timer = timer_add(bc_tick, (void *)0, BC_TICK_MS);
    bc.interval = BC_TICK_MS;
    if (!bc.timer ||
        !widget_on(bc.img, EVT_AFTER_PAINT, bc_on_paint,
                   (void *)0)) { /* the page stays stock; the destroy handler finds no window of ours any more */
        m1_timer_stop(&bc.timer);
        memset(&bc, 0, sizeof bc);
        return;
    }
    {
        unsigned key;
        const char *path = bc_track(&key);
        if (key && bc_parsed(path)) bc.synced_key = key; /* stock init just called bigcover_show_info/cover */
    }
    bc.fg = widget_on(win, EVT_WINDOW_TO_BG, bc_on_background, win) &&
            widget_on(win, EVT_WINDOW_TO_FG, bc_on_foreground, win);
    bc_step(m1_screen_lit());
}

/* The hook (tools/pod.py BIGCOVER_INIT): stock first, then ours. */
int m1plus_bigcover_init(void *win, void *ctx) {
    int ret = stock_bigcover_init_trampoline(win, ctx);
    if (ret == RET_OK && win && access(KILL_SD, F_OK) != 0) bc_start(win);
    return ret;
}

/* ---------------------------------------------------------------------------
 * Idle view (docs/modules/bigcover.md "Idle view"): where Now Playing's timed view goes. Stock's callback 0x53cf48 calls navigator_to("bigcover_page") at 0x53d0ec once the ten second
 * countdown ends, and only while its Cover mode byte (COVER_MODE) is on; that call becomes bc_timed_open (tools/pod.py IDLE_SITE, payload hook 24).
 *
 * The choice is two things: stock's Cover mode byte is the switch (Off), and /mnt/data/m1plus/nowplaying-idle says where it goes when on (IDLE_FILE: Album Cover, Cassette, Vinyl, Lyrics, VU Meter).
 * Settings > Now Playing > Idle Display shows and changes both (idle_choice, idle_set), so stock's own Cover mode row stays in step either way.
 */
#define IDLE_COVER 0 /* the saved destinations, the file's "0", "1", "2", "3", "4" */
#define IDLE_TAPE 1
#define IDLE_VINYL 2
#define IDLE_LYRICS 3
#define IDLE_VU 4

/* The saved destination: IDLE_COVER (default, also for a missing or invalid file), IDLE_TAPE, IDLE_VINYL, IDLE_LYRICS, IDLE_VU. Reading never writes. */
int idle_view(void) {
    int c = set_read(IDLE_FILE, 0);
    return c == '1' ? IDLE_TAPE : c == '2' ? IDLE_VINYL : c == '3' ? IDLE_LYRICS : c == '4' ? IDLE_VU : IDLE_COVER;
}

/* What the row and the picker show: 0 Off (stock's Cover mode byte is off), else 1 + the destination (1 Album Cover, 2 Cassette, 3 Vinyl, 4 Lyrics, 5 VU Meter). Read live, each time. */
int idle_choice(void) { return *(volatile unsigned char *)COVER_MODE ? 1 + idle_view() : 0; }

/* Stock's Cover mode toggle, as its row's handler does (0x4a0098: [SYSSET] COVERMODE saved with write_int_config, the byte stored), but saved first: -1 when the save failed (write_int_config
 * returns 0 when toolsWriteConfig finished, -1 when it could not open config.ini), and then the byte is as it was. */
static int idle_cover_mode(int on) {
    if (write_int_config(on, "SYSSET", "COVERMODE") != 0) return -1;
    *(volatile unsigned char *)COVER_MODE = (unsigned char)on;
    return 0;
}

/* The picker's rows (0 Off, 1 Album Cover, 2 Cassette, 3 Vinyl, 4 Lyrics, 5 VU Meter), saved: the choice, or -1 with the file, the byte and so the label unchanged. Off only turns stock's byte off (the destination
 * is kept for when it is turned on again); a destination is saved first and turns the byte on when it is off, and the file goes back if that fails. */
int idle_set(int choice) {
    int dest = choice - 1, was = idle_view(), had, changed;
    if (choice < 0 || choice > 5) return -1;
    if (choice == 0) return !*(volatile unsigned char *)COVER_MODE || idle_cover_mode(0) == 0 ? 0 : -1;
    had = access(IDLE_FILE, F_OK) == 0;
    changed = !had || dest != was;
    if (changed && home_set_digit(IDLE_FILE, dest, IDLE_VU) < 0) return -1;
    if (!*(volatile unsigned char *)COVER_MODE && idle_cover_mode(1) != 0) {
        if (changed) {
            if (had)
                home_set_digit(
                    IDLE_FILE, was,
                    IDLE_VU); /* (best effort: a file that cannot be put back still reads as a destination) */
            else
                unlink(IDLE_FILE);
        }
        return -1;
    }
    return choice;
}

/* The hook (tools/pod.py IDLE_SITE): stock's `navigator_to(name)` with name = "bigcover_page" (the delay slot still loads it). Cassette, Vinyl, VU Meter and Lyrics open their own page over Now Playing, which stays
 * under it (the page's back/close returns to it); the stock countdown (reset to 20 by stock after the call), its gating and Now Playing are untouched. Anything else is stock's call, once: the kill
 * switch, a track with no lyric rows for Lyrics (ly_has_rows), a missing or invalid file (Album Cover, whose page the bigcover_page_init hook sharpens), another name, or a page that will not open (-1).
 * A destination whose page is already up (the open functions return 0 for it and open nothing) is left as it is: no second window, no timer, and no stock cover page over the user's view; the
 * countdown restarts as after any open. Not on the boot path; no state of its own. */
int bc_timed_open(const char *name) {
    int v;
    if (!name || strcmp(name, "bigcover_page") != 0 || access(KILL_SD, F_OK) == 0) return navigator_to(name);
    v = idle_view();
    if (v == IDLE_TAPE    ? tape_open_idle() == 0
        : v == IDLE_VINYL ? vinyl_open_idle() == 0
        : v == IDLE_VU    ? vupage_open_idle() == 0
                          : v == IDLE_LYRICS && (idlelyrics_up() || ly_has_rows()) && idlelyrics_open_idle() == 0)
        return 0;
    return navigator_to(name);
}

/* Keep Screen On (Settings > Now Playing > Keep Screen On, /mnt/data/m1plus/nowplaying-awake): off by default.
 * While on, a lit screen and active playback in any display mode reset stock's screen-off countdown at most once every IA_POLL_MS. */
#define IA_POLL_MS 2000

static struct {
    unsigned last_ms;
    int armed;
} ia __attribute__((section(".scratch")));

int idle_awake_setting(void) { return set_read(NPAWAKE_FILE, 0) == '1'; }

int idle_awake_toggle(void) {
    int r = home_set_digit(NPAWAKE_FILE, !idle_awake_setting(), 1);
    if (r >= 0) ia.armed = 0;
    return r;
}

void idle_keep_awake(void) {
    unsigned now;
    if (!m1_screen_lit() || mclGetPlayStatus() != MB_PLAYING) return;
    now = time_now_ms();
    if (ia.armed && (unsigned)(now - ia.last_ms) < IA_POLL_MS) return;
    ia.armed = 1;
    ia.last_ms = now;
    if (!idle_awake_setting()) return;
    reset_poweroptions_timer(0, 0, 1);
}
