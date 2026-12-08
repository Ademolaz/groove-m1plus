/* M1+ Music Most Listened: a section of the Home instance of the menu below its rows, the ML_TILES songs played most, two covers a row with the song's title and artist under each
 * (docs/modules/mostlisten.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * No stock function is hooked. The section is the menu asset's shelf view (pod_shelf, tools/pod_ui.py shelf(): placed by patch/menu.c below the shown rows, hidden and insensitive until
 * menu_shelf shows it); its header pod_sh_head is given the translation of "Most Listened" here, and its two hidden labels carry the tiles' two text styles. The cells are the Albums grid's
 * (patch/grid.c, GRID_* geometry, GRID_R rounded corners), ceil(songs / 2) rows of them.
 *
 * The songs. Stock's Most Played list (loadLocalClassList CLASS_OFTEN, getAllOftenRecord: the songs ordered by plays, the Songs page's Most Played), copied (cc_often) and its first ML_TILES
 * songs kept as text (title, artist, album, path, CUE start, cover key); the copy is dropped at once. Read only with the Home menu in front (as the shelf's and the cover pass's lists:
 * the query leaves the list in stock's show list): the first time ML_FIRST_MS after the menu opened (its first paint reads nothing), then at every to-foreground (one query: the Most Played list).
 * A tile whose song stays (another place included) keeps its cover; the others are made again.
 *   covers   the album's Cover Flow cache file: the track's own album key (cc_album_key), else the album row's (cc_album_rep_key, one query, asked once per tile); a song without either has
 *            the placeholder. ONE cover per ML_TICK_MS tick, only for the cells in view or within one row of the viewport's bottom (the section is at the foot of the list); paint
 *            never decodes. While the computer holds the card, covers already seen come from patch/covercache.c's RAM copies.
 *   touch    a tap (press and release on the same cell, closer than RC_TAP_PX on both axes) plays that song: the Most Played list is read again, the song found by path and CUE start,
 *            and Now Playing opens on the list from it (pod_open_player, as a row of the Most Played page). A song the list no longer has: nothing happens. The scroll view takes every
 *            drag; the section never consumes an event.
 */
#include "offsets.inc"
#include "stock.h"
#include "home.h"
#include "covercache.h"
#include "common.h"
#include "grid.h"
#include "fnv.h"
#include "songops.h"

typedef struct {
    unsigned id; /* fnv of the path, mixed with the CUE start: the song */
    unsigned ckey; /* its cover's cache key (0: none found yet) */
    int rep; /* the album row's key was asked for (cc_album_rep_key) */
    int cue;
    char title[RC_STR], artist[RC_STR], album[RC_STR], path[RC_PATH];
} ml_ent_t;

static struct {
    ml_ent_t ent[ML_TILES];
    unsigned n; /* songs held, most played first */
    void *win, *shelf, *sv, *head;
    unsigned timer;
    int fg, warm, shown, noscroll, loaded;
    unsigned t_load; /* time_now_ms of the last read of the list */
    int down, down_x, down_y; /* the cell a press began on, + 1; where (screen coordinates) */
    grid_t g;
    unsigned id[ML_TILES]; /* the song each tile was made for */
} ml __attribute__((section(".scratch")));

static int ml_bad(unsigned char c) { return c < 0x20 || c == 0x7f; }

/* s into out (size bytes with the NUL), control bytes as spaces, cut before a UTF-8 continuation byte that would be split. */
static void ml_copy(char *out, unsigned size, const char *s) {
    unsigned n = 0, j;
    while (s[n]) ++n;
    if (n >= size) {
        n = size - 1;
        while (n && ((unsigned char)s[n] & 0xc0) == 0x80) --n;
    }
    for (j = 0; j < n; ++j) out[j] = ml_bad((unsigned char)s[j]) ? ' ' : s[j];
    out[n] = 0;
}

static unsigned ml_id(const char *path, int cue) {
    unsigned h = m1_fnv(FNV_SEED, path);
    h = (h ^ (unsigned)cue) * FNV_PRIME;
    return h | !h;
}

static int ml_row_is(void *r, const ml_ent_t *e) { return !strcmp(cc_str(r, REC_PATH), e->path) && *(int *)((char *)r + REC_CUE_START) == e->cue; }

/* The list read again: the first ML_TILES songs as text. A failed read keeps what was held. */
static void ml_load(void) {
    void *list = cc_often();
    unsigned i, n;
    ml.t_load = (unsigned)time_now_ms();
    ml.loaded = 1;
    if (!list) {
        if (!cc_list_failed()) ml.n = 0; /* no song played yet (an empty list): nothing to show */
        return;
    }
    n = deque_size(list);
    if (n > ML_TILES) n = ML_TILES;
    for (i = 0; i < n; ++i) {
        void *r = deque_at(list, i);
        ml_ent_t *e = &ml.ent[i];
        const char *title = cc_str(r, REC_TITLE), *path = cc_str(r, REC_PATH);
        int cue = *(int *)((char *)r + REC_CUE_START);
        unsigned id = ml_id(path, cue);
        if (e->id == id && i < ml.n) continue; /* the same song in the same place: as it was (its cover key included) */
        e->id = id, e->cue = cue, e->rep = 0;
        ml_copy(e->title, sizeof e->title, *title ? title : cc_str(r, REC_NAME));
        ml_copy(e->artist, sizeof e->artist, cc_str(r, REC_ARTIST));
        ml_copy(e->album, sizeof e->album, cc_str(r, REC_ALBUM));
        ml_copy(e->path, sizeof e->path, path);
        e->ckey = *e->album ? cc_album_key(r) : 0;
    }
    ml.n = n;
    deque_destroy(list);
}

/* ---------------------------------------------------------------------------
 * Tiles (the grid's: cell i shows song i)
 */
static int ml_cells(void) { return (int)ml.n; }

/* The tiles for the songs held. A tile whose song moved keeps its cover; the others are made again (grid_set: the texts; a tick makes the cover). */
static void ml_tiles(void) {
    grid_tile_t old[ML_TILES];
    unsigned oid[ML_TILES], i, j, used = 0;
    if (!ml.g.tiles) return;
    memcpy(old, ml.g.tiles, sizeof old);
    memcpy(oid, ml.id, sizeof oid);
    memset(ml.g.tiles, 0, sizeof old);
    memset(ml.id, 0, sizeof ml.id);
    for (i = 0; i < ml.n; ++i) {
        const ml_ent_t *e = &ml.ent[i];
        for (j = 0; j < ML_TILES; ++j)
            if (!(used >> j & 1) && oid[j] == e->id) {
                used |= 1u << j;
                memcpy(&ml.g.tiles[i], &old[j], sizeof old[j]);
                break;
            }
        if (j == ML_TILES) grid_set(&ml.g.tiles[i], e->title, e->artist, e->ckey);
        ml.g.tiles[i].album = (int)i + 1;
        ml.id[i] = e->id;
    }
    for (j = 0; j < ML_TILES; ++j)
        if (!(used >> j & 1)) grid_free_art(&old[j]);
}

/* Tile i's cover: the track's album key, else (once) the album row's. */
static void ml_make(unsigned i) {
    ml_ent_t *e = &ml.ent[i];
    grid_tile_t *t = &ml.g.tiles[i];
    char url[80];
    if (!cc_url(url, e->ckey) && !e->rep && *e->album) {
        unsigned k = cc_album_rep_key(e->album); /* a compilation's track: the cache file is named by the album row */
        e->rep = 1;
        if (k) e->ckey = k, t->ckey = k;
    }
    grid_art(&ml.g, t);
    if (t->art == 2 && !ml.g.placeholder) grid_placeholder(&ml.g);
    widget_invalidate_force(ml.shelf, (void *)0);
}

static int ml_near(int i) {
    if (ml.noscroll) return 1;
    return widget_get_prop_int(ml.shelf, "y", 0) + SH_TOP + i / GRID_COLS * GRID_PITCH <
           widget_get_prop_int(ml.sv, "yoffset", 0) + widget_get_prop_int(ml.sv, "h", 0) + POD_ROW_H;
}

static int ml_next(void) {
    unsigned i;
    if (!ml.shown || !ml.g.tiles) return -1;
    for (i = 0; i < ml.n; ++i)
        if (ml.g.tiles[i].album && !ml.g.tiles[i].art && ml_near((int)i)) return (int)i;
    return -1;
}

/* ---------------------------------------------------------------------------
 * The timer: a one-shot after start (the first read of the list), then one cover per tick until none is left
 */
static void ml_unarm(void) { m1_timer_stop(&ml.timer); }

static int ml_work(void) {
    int i = ml_next();
    if (i >= 0) ml_make((unsigned)i);
    return ml_next() >= 0;
}

static int ml_dark(const void *timer);

static int ml_tick(const void *timer) {
    (void)timer;
    if (!ml.win || !ml.fg) {
        ml.timer = 0;
        return RET_OK;
    }
    if (!m1_screen_lit()) {
        ml.timer = timer_add(ml_dark, (void *)0, POD_DARK_MS);
        return RET_OK;
    }
    if (!ml_work()) {
        ml.timer = 0;
        return RET_OK;
    }
    return RET_REPEAT;
}

static int ml_dark(const void *timer) {
    (void)timer;
    ml.timer = 0;
    if (!ml.win || !ml.fg) return RET_OK;
    if (!m1_screen_lit())
        ml.timer = timer_add(ml_dark, (void *)0, POD_DARK_MS);
    else if (ml_next() >= 0) {
        ml.timer = timer_add(ml_tick, (void *)0, ML_TICK_MS);
        if (ml.timer && !ml_work()) ml_unarm();
    }
    return RET_OK;
}

static void ml_kick(void) {
    if (ml.timer || !ml.win || !ml.fg || !ml.warm || ml_next() < 0) return;
    ml.timer = timer_add(ml_tick, (void *)0, ML_TICK_MS);
}

static int ml_on_scroll(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (ml.win) ml_kick();
    return RET_OK;
}

/* The section as the songs held say: shown (ceil(songs / 2) rows of cells) with at least one song, else hidden. */
static void ml_apply(void) {
    int want = ml.n > 0;
    ml_tiles();
    if (want) widget_resize(ml.shelf, SH_W, SH_H((ml_cells() + GRID_COLS - 1) / GRID_COLS));
    if (want || want != ml.shown) menu_shelf(ml.win, want);
    ml.shown = want;
    if (want) {
        widget_invalidate_force(ml.shelf, (void *)0);
        ml_kick();
    }
}

static int ml_first(const void *timer) {
    (void)timer;
    ml.timer = 0; /* this one ends with the return */
    if (!ml.win || !ml.fg) return RET_OK;
    ml.warm = 1;
    ml_load();
    ml_apply();
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * Paint and touch
 */
static grid_tile_t *ml_tile_of(void *ctx, int a) {
    (void)ctx;
    return &ml.g.tiles[a];
}

static int ml_on_paint(void *ctx, void *e) {
    void *canvas = e ? *(void **)((char *)e + EVENT_PAINT_CANVAS) : (void *)0;
    (void)ctx;
    if (!canvas || !ml.win || !ml.shown || !ml.g.tiles) return RET_OK;
    grid_paint(canvas, &ml.g, 0, ml_cells(), SH_TOP, 0, ml_tile_of, (void *)0);
    return RET_OK;
}

static int ml_pe(void *e, int field) { return *(int *)((char *)e + field); }

static int ml_local(void *e) {
    int pt[2];
    pt[0] = ml_pe(e, PE_X), pt[1] = ml_pe(e, PE_Y);
    widget_to_local(ml.shelf, pt);
    return grid_cell_at(pt[0], pt[1], SH_TOP, ml_cells());
}

/* Cell i's song plays: Now Playing on the Most Played list from that song. */
static void ml_play(int i) {
    const ml_ent_t *e;
    void *list;
    unsigned n, k;
    if (i < 0 || (unsigned)i >= ml.n) return;
    e = &ml.ent[i];
    list = cc_often();
    if (!list) return;
    n = deque_size(list);
    for (k = 0; k < n && !ml_row_is(deque_at(list, k), e); ++k) {
    }
    if (k < n) pod_open_player(list, (int)k, CLASS_OFTEN);
    deque_destroy(list);
}

static int ml_on_down(void *ctx, void *e) {
    (void)ctx;
    ml.down = 0;
    if (!e || !ml.win || !ml.shown) return RET_OK;
    ml.down = ml_local(e) + 1;
    ml.down_x = ml_pe(e, PE_X), ml.down_y = ml_pe(e, PE_Y);
    return RET_OK;
}

static int ml_on_up(void *ctx, void *e) {
    int a = ml.down - 1, dx, dy;
    (void)ctx;
    ml.down = 0;
    if (a < 0 || !e || !ml.win || !ml.shown) return RET_OK;
    dx = m1_abs(ml_pe(e, PE_X) - ml.down_x);
    dy = m1_abs(ml_pe(e, PE_Y) - ml.down_y);
    if (dx < RC_TAP_PX && dy < RC_TAP_PX && ml_local(e) == a) ml_play(a);
    return RET_OK;
}

static int ml_on_abort(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    ml.down = 0;
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * The window's events
 */
static void ml_stop(void) {
    ml_unarm();
    grid_free(&ml.g);
    memset(&ml, 0, sizeof ml);
}

static int ml_on_destroy(void *ctx, void *e) {
    (void)e;
    if (ctx == ml.win) ml_stop();
    return RET_OK;
}

static int ml_on_background(void *ctx, void *e) {
    (void)e;
    if (!ml.win || ctx != ml.win) return RET_OK;
    ml.fg = 0;
    ml.down = 0;
    ml_unarm();
    return RET_OK;
}

/* The tiles that show the placeholder are tried again (their album's cover may have been made since: a cover pass that ran after the tile was made, Rebuild Covers,
 * Find Cover): art 0 is what ml_next takes, and the album row's key is asked for once more. A tile with its cover is left alone; one cover a tick, as always. */
static void ml_retry(void) {
    unsigned i;
    int any = 0;
    if (!ml.shown || !ml.g.tiles) return;
    for (i = 0; i < ml.n; ++i)
        if (ml.g.tiles[i].album && ml.g.tiles[i].art == 2) ml.g.tiles[i].art = 0, ml.ent[i].rep = 0, any = 1;
    if (any) ml_kick();
}

/* The menu is in front again: the list is read again (a song played since moves up), and only the tiles whose song changed are redone. */
static int ml_on_foreground(void *ctx, void *e) {
    (void)e;
    if (!ml.win || ctx != ml.win) return RET_OK;
    ml.fg = 1;
    if (!ml.warm) {
        if (!ml.timer) ml.timer = timer_add(ml_first, (void *)0, ML_FIRST_MS);
        return RET_OK;
    }
    ml_load(); /* every time: a song played since moves up at once */
    ml_apply();
    ml_retry();
    return RET_OK;
}

/* The Home instance of the menu is up (patch/home.c). */
void mostlisten_start(void *win) {
    if (!win) return;
    if (ml.win) ml_stop();
    ml.win = win;
    ml.shelf = widget_lookup(win, "pod_shelf", 1);
    ml.sv = widget_lookup(win, "pod_scrollview", 1);
    ml.head = widget_lookup(win, "pod_sh_head", 1);
    ml.fg = 1;
    if (!ml.shelf || !ml.sv || !ml.head || !widget_on(win, EVT_DESTROY, ml_on_destroy, win) ||
        !widget_on(win, EVT_WINDOW_TO_BG, ml_on_background, win) || !widget_on(win, EVT_WINDOW_TO_FG, ml_on_foreground, win) ||
        !widget_on(ml.shelf, EVT_AFTER_PAINT, ml_on_paint, (void *)0) || !widget_on(ml.shelf, EVT_POINTER_DOWN, ml_on_down, (void *)0) ||
        !widget_on(ml.shelf, EVT_POINTER_UP, ml_on_up, (void *)0) || !widget_on(ml.shelf, EVT_POINTER_ABORT, ml_on_abort, (void *)0) ||
        !grid_init(&ml.g, win, ML_TILES, GRID_COVER, GRID_R)) {
        ml_stop();
        return;
    }
    ml.g.st_title = widget_lookup(win, "pod_sh_title", 1), ml.g.st_sub = widget_lookup(win, "pod_sh_sub", 1);
    if (!ml.g.st_title || !ml.g.st_sub) {
        ml_stop();
        return;
    }
    widget_set_tr_text(ml.head, "Most Listened");
    ml.timer = timer_add(ml_first, (void *)0, ML_FIRST_MS); /* the list is read after the first paint */
    if (!ml.timer) {
        ml_stop();
        return;
    }
    ml.noscroll = !widget_on(ml.sv, EVT_SCROLL, ml_on_scroll, (void *)0);
}
