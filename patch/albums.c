/* M1+ Music Albums: the library's albums as a grid of covers or as a list, two modes of one page.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * One page, ui/m1plus_albums.bin: the navbar (Back, "Albums", Cover Flow, the mode toggle, Now Playing) over a stock list, list_view >
 * scroll_view (albums_scrollview), exactly the structure of the library lists, whose ONE child is a custom view, view_grid, that paints the
 * albums itself in its own EVT_AFTER_PAINT, as the Recently Played shelf of the menu does (patch/recent.c). There is no widget per album: a
 * library of any size costs the album deque (the stock list, copied as Cover Flow copies it) and a small ring of decoded covers. The stock
 * scroll_view does the scrolling: the drag, the fling and its animation, the catch of a coasting list (patch/scroll.c), the clamp.
 *
 *   grid mode  GRID_COLS (2) columns of GRID_COVER (144) px covers, GRID_GAP px apart, a one-line album and a
 *              one-line artist under each (two text styles taken from the hidden labels label_grid_title and
 *              label_grid_sub); (patch/offsets.inc); row r starts GRID_ROW_GAP + r * PITCH px down the content.
 *              Or the wall: 3 or 4 columns of smaller covers (GRID_WALL_*), covers only, the album's title on a cover that has
 *              none. The cell geometry is al.g's (COLS, CELL_H, PITCH, RGAP: patch/grid.c grid_wall); the card's ticked Grid row
 *              is the next size (al_set_mode), saved in ALBUMS_COLS_FILE (2, 3 or 4; the list keeps it).
 *   list mode  LIST_ROW_H px rows: a LIST_ART px cover, the album and the artist (two sizes and colours, taken
 *              from two hidden labels of the page, label_row_title and label_row_sub, with
 *              widget_prepare_text_style), a hairline under each row, the row under the finger filled LIST_PRESS.
 *   content    view_grid is as high as the whole content (grid: GRID_ROW_GAP + rows * PITCH, list: count * LIST_ROW_H) and the scroll_view's
 *              virtual_h is set to match (the list_view layouter sums its children's heights into it too); the scroll_view shows it through its
 *              GRID_VIEW_H window at yoffset. The paint moves the canvas origin down by yoffset, so what it draws is in window coordinates (the
 *              top of the window is 0) and only what intersects [0, GRID_VIEW_H) is drawn: a cover with canvas_draw_image (clipped by hand to
 *              the window; the scroll_view also sets the canvas clip to its rectangle), text with canvas_draw_text_in_rect, cut at the window's
 *              edges by that clip.
 *   tiles      GRID_TILES (12) entries (the wall: AL_NEED(cols), at most AL_TILES_MAX; al.g.n). A tile is the album's cover reduced from the Cover Flow cache file (168 px,
 *              box filter) to the mode's cover size (the finished bitmap is kept, not the JPEG). PAINT NEVER DECODES:
 *              it draws the resident tiles and the placeholder for the rest. A page-owned timer (al_on_load, armed
 *              when the view moves or a mode starts, ended when nothing is left to load, removed with the page)
 *              decodes ONE cover per 16 ms tick (two in the wall): the missing cell nearest the middle of the view first (the cells in
 *              view before any other), then the next AL_AHEAD rows in the scroll direction. A tile in that window
 *              is never replaced; the rest of the ring (at least two tiles) is the history, least recently used
 *              replaced, so a reversal finds what it just left. Texts are converted to wide chars with the tile's
 *              record and cut to their width with an ellipsis (measured with the canvas' own font, in the text's own
 *              style) the first time they are drawn.
 *              The loader decodes nothing while the scroll_view is moving (a finger dragging it, or its scroll animator running): a decode
 *              is a few ms on the UI thread and the next touch would wait behind it. Meanwhile it only polls (a compare per tick), and the
 *              scroll events (EVT_SCROLL, the scroll end) re-arm it.
 *              Memory: GRID_TILES (12) bitmaps of at most GRID_COVER^2 * 4 (81 KB) plus one for the placeholder
 *              = 1.08 MB, whatever the library (the wall's ring takes less: about 0.8 MB); a decode also holds the 168 px source (113 KB) for its duration.
 *   art        the cover cache (patch/covercache.c); a missing or empty cache file shows the placeholder
 *              (p_default). Missing files are built in the background by the shared worker (see "The background cache
 *              build" below); the tiles that found no file try again as the worker advances.
 *   touch      the scroll_view's: a drag scrolls, a release flings, a touch on a coasting list stops it and presses nothing. The content view
 *              only sees the pointer events the scroll_view passes on, as the shelf does: DOWN remembers the cell or row under the finger (the
 *              list mode fills the row LIST_PRESS), ABORT (the scroll_view took the gesture as a drag) forgets it, and a release closer than
 *              SC_DRAG_PX (the scroll_view's own drag threshold) to the press on both axes, on the same cell or row, opens the stock album
 *              page as Cover Flow does (cc_open_album). Coordinates go through widget_to_local, which includes the scroll offset.
 *
 * An artist's or composer's page opens with the header instead of the large title: the artist's circle (an artist's only; a composer's header never has one) (AL_PHOTO_D px, made by the loader's first tick, patch/artistphoto.c), the
 * name under it (al_name) and the pills under that; al_top() is where the rows start (docs/modules/albums.md "Scoped to an artist"). An artist with no photo in the cache has the same header without the circle
 * (no placeholder): the name and the pills PH_SHIFT higher, the rows with them. When the page opens it asks the cover worker to look at this artist again (al_recheck, after the page's own cover build); a photo
 * found or removed switches the circle in place (al_layout). A source's artist has the circle when the picture file of its coverArt id is cached, or when it arrives while the page is up (the shared cover poll, al_cp_ask).
 *
 * The navbar is Cover Flow, "..." and Now Playing; the "..." card (patch/viewsort.c) searches (Search Albums; not on a scoped page), sorts (Title, Artist, Recently Added, Year: cc_album_order, saved in
 * ALBUMS_SORT_FILE) and switches the mode. The switch is in place (no window opens or closes): the tiles are dropped, the
 * content is resized and the scroll keeps the first album in view, and the choice is persisted
 * (ALBUMS_FILE, written as the Start-in setting is: 0 list, 1 grid; the grid's size in ALBUMS_COLS_FILE). The menu's Albums row opens the page in the saved mode; if
 * the page cannot open it falls back to the stock Albums list through the Home dispatcher. No stock function is
 * hooked; everything runs from this page's widgets and timers.
 */
#include "offsets.inc"
#include "stock.h"
#include "home.h"
#include "scroll.h"
#include "covercache.h"
#include "common.h"
#include "grid.h"
#include "azlist.h"
#include "i18n.h"
#include "viewsort.h"
#include "search.h"
#include "songops.h"
#include "libsrc.h"
#include "albums.h"
#include "nextalbum.h"
#include "artistphoto.h"
#include "coverflow.h"
#include "entries.h"
#include "rowmenu.h"
#include "pins.h"

/* patch/songs.c: our Songs page on all the artist's (or composer's: scope CLASS_COMPOSERS) songs; -1 when it did not open */

/* the cell geometry is the page's grid's (patch/grid.h grid_wall: the 2-column grid shared with the Recently Played shelf, or the wall of 3 or 4 covers a row) */
#define COLS (al.g.cols)
#define CELL_H (al.g.cell_h)
#define PITCH (al.g.pitch)
#define RGAP (al.g.rgap) /* the first row's gap under the title block, and between rows */
#define AL_W \
    320 /* the content's width: the list_view's (its layouter gives a child a mobile scroll bar's list the full width; the scroll_view clips at 310, the covers end at 308) */
#define AL_MORE_MS 16 /* the loader's tick */
#define AL_AHEAD (al.list ? 2 : 1) /* rows loaded beyond the view in the scroll direction */
/* the most cells a frame can touch: (view + cell) / pitch + 1 rows of `cols`; the ring must hold them, the next
 * row in the scroll direction and leave two tiles of history. The 2-column grid's is GRID_TILES; the wall's covers are smaller, so a longer ring still
 * costs less than the grid's (memory below) */
#define AL_NEED(c) ((c) * ((GRID_VIEW_H + GRID_WALL_SIDE(c)) / (GRID_WALL_SIDE(c) + GRID_WALL_GAP(c)) + 2 + 1) + 2)
#define AL_TILES_MAX AL_NEED(4)
#if GRID_TILES < GRID_COLS * ((GRID_VIEW_H + GRID_CELL_H) / GRID_PITCH + 2 + 1) + 2
#error GRID_TILES cannot hold the visible cells, the next row and the history
#endif
#if AL_TILES_MAX < AL_NEED(3)
#error the 4-column ring cannot be shorter than the 3-column one
#endif
#if AL_NEED(3) * GRID_WALL_SIDE(3) * GRID_WALL_SIDE(3) > GRID_TILES * GRID_COVER * GRID_COVER || \
    AL_NEED(4) * GRID_WALL_SIDE(4) * GRID_WALL_SIDE(4) > GRID_TILES * GRID_COVER * GRID_COVER
#error a wall's ring would take more memory than the grid's
#endif
#if GRID_TILES < (GRID_VIEW_H / LIST_ROW_H) + 2 + 2 + 2
#error GRID_TILES cannot hold the visible rows, the next two and the history
#endif

#define P(w, off) (*(void **)((char *)(w) + (off)))

typedef grid_tile_t tile_t; /* the grid's tile (patch/grid.h) */

static struct {
    void *win, *view, *sv, *status, *btn; /* btn: the "..." button */
    void *st_title, *st_sub; /* hidden labels whose styles are the list's two text styles */
    void *st_gtitle, *st_gsub; /* and the grid's two */
    void *albums; /* our copy of the stock album rows */
    /* scoped to one artist or composer (albums_open_artist), else all NULL / 0: artist_row is a deque holding a copy of the stock row,
     * scope its list class, keys the albums' cache keys (the library albums' of the same names; NULL: each album keys itself) */
    void *artist_row;
    unsigned scope, *keys;
    unsigned *
        order; /* display order as stock row numbers (cc_album_order, Settings > Library > Album Order); NULL = stock order */
    unsigned count;
    int list; /* 1 list mode, 0 grid */
    int cols; /* the grid's size: 2 (the grid with text), 3 or 4 a row (the wall); kept in the list mode too */
    int press; /* list: the row under the finger, + 1 */
    int seen; /* the scroll offset the loader last looked at (the direction is read from its change) */
    int dir; /* the way the content last went: 1 down the list, -1 back up */
    int noscroll; /* the scroll events could not be registered: the loader keeps polling for as long as the page is up */
    int down; /* the cell or row a press began on, + 1 (0 none) */
    m1_tap_t tap; /* and where (screen coordinates) */
    unsigned more_timer; /* the loader's */
    /* the background cache build (the shared worker, patch/covercache.c): build_timer is the one-shot start, then the poll;
     * own = this page holds the worker's job set; done = the worker's done counter at the last poll */
    unsigned build_timer;
    int own, done;
    void *fade; /* the navbar's fade (img_nb_fade, optional): shown only while the list is scrolled */
    void *small,
        *big; /* label_title (the navbar's small title) and al_title (the large one, the first thing in the content); either may be missing */
    int title_on; /* the small title is shown (the large one has scrolled away, or the scroll events are missing) */
    /* the scan that queues the missing albums runs in AL_SCAN_BATCH steps on build_timer: scanning = a scan is under
     * way (own set held, worker not started); scan_cur / scan_centre = the cc_build_near_step cursor and the album it
     * is centred on; scanned = a finished scan found nothing missing (kept until the page closes: al is cleared on open) */
    int scanning, scanned;
    unsigned scan_cur, scan_centre;
    int fg;
    int sort,
        rev; /* the order shown (cc_sort_mode: CC_SORT_*) and its direction (cc_sort_rev: 1 = Z-A, Oldest First) */
    vs_t vs; /* the "..." card */
    rowmenu_t rm; /* the long press sheet (the album sheet, rowmenu_open_album; the library's page only: rm.on) */
    /* an artist's or composer's page under the name: the Play and Shuffle pills (pills: both widgets exist) and each album's year
     * (cc_album_years of the artist's songs, one entry per stock row, 0 = none; NULL: no years); the library's page has neither */
    void *btn_play, *btn_shuffle;
    int pills;
    unsigned *years;
    unsigned *
        ykey; /* the library page in the Year order: the earliest year tag by stock row (0 none; the same pass as the order), the list's sections and rail; else NULL */
    /* an artist's or composer's page with the name header (head: pills, and the asset's al_name label; a composer never has a photo): the circle (hdr: the photo, else the placeholder; made by the loader, hdr_done once tried)
     * and the name under it (name_lbl) replace the large title (al_title hidden) */
    int head, hdr_done;
    void *name_lbl, *hdr;
    az_t
        az; /* the list mode's sections, rail and pinned header (patch/azlist.c; az.nsec 0: a plain list: the scoped page, a grid) */
    az_t
        gz; /* the grid's sections (Year order, library page): by decade, counted in grid rows of PITCH px (az_decade_sections; gz.nsec 0: the plain grid); gstart[s] = the first album of section s */
    unsigned gstart[SG_MAX_SEC];
    int az_ok; /* the page's rail, bubble and header text styles were found: the list may have sections */
    void *spin; /* a source's loading spinner (al_spin, optional) */
    /* a library source other than the stock one (albums_open_src; NULL = stock, every line below idle): src gives the list (re-read when its gen moves: gen, gen_timer) and the covers
     * (cp asks again while a cover is being fetched); started = the handlers are bound (a page that opened empty binds them at its first album) */
    const lib_src_t *src;
    unsigned gen, rows, gen_timer; /* the source's gen and gen_rows at the last read, and the timer that watches them */
    int started;
    /* circ: the artist has a photo in the cache, so the circle is drawn and the name and pills are PH_SHIFT lower; without it the same header (name, pills, rows) is PH_SHIFT higher (the circle's room is gone, nothing else differs).
     * rk: the re-check of this artist (patch/artistphoto.c ap_recheck) 0 not made, 1 running on the page's set, 2 done (a source's page: 2 = the server has no picture for the artist); rk_ep: ap_epoch() when it started */
    int circ, rk;
    unsigned rk_ep;
    int finding; /* Find Artist Photo is open over this page (the "..." card's row): al_on_fg looks at the photo again when it comes back */
    ls_cpoll_t
        cp; /* the shared cover poll (patch/libsrc.c ls_cover_poll): asks again and turns the cover spinners while a tile's cover is on its way */
    grid_t
        g; /* the tile ring (heap), the placeholder, the cell geometry (cols, pitch, ...), the mode's cover size (g.side): patch/grid.c; LAST (test/pod/albums.py reads the fields above by index) */
} al __attribute__((section(".scratch")));

/* The room of the circle, when the artist page has none (no photo): everything under it is this much higher. */
static int al_gone(void) { return al.circ ? 0 : PH_SHIFT; }

static int al_rows(void) { return ((int)al.count + COLS - 1) / COLS; }
/* The content starts with the large title (the Songs and Artists pages' block); the rows, or the grid's first gap, follow it. An artist's page has the pills
 * under the title: the block ends at AL_PILLS_END and the list's first row is GRID_ROW_GAP under it (the grid's first gap is its own). */
static int al_top(void) {
    int end = al.head ? AL_HEAD_END - al_gone() : AL_PILLS_END;
    return !al.pills ? SG_TITLE_H : al.list ? end + GRID_ROW_GAP : end;
}
/* The list's content is the az_t's (its top is al_top(), al_size keeps it; the section headers between the rows when the Title order has them). */
static int al_gsec(void) { return !al.list && al.gz.nsec; } /* the grid has its decade sections now */
static int al_content(void) {
    return al.list     ? az_rows_end(&al.az)
           : al_gsec() ? az_rows_end(&al.gz)
                       : al_top() + (al_rows() ? RGAP + al_rows() * PITCH : 0);
}
/* The section header's height above the first row now: 0 in a plain grid or list and with Section Headers off. */
static int al_hh(void) { return al.list ? (al.az.nsec ? al.az.hdr_h : 0) : al.gz.nsec ? al.gz.hdr_h : 0; }

/* The sectioned grid's map between albums and grid rows (gz counts rows; a section starts a row of its own): the section of album a, its grid row, the first and the last album of a row, the album range's end. */
static int al_gs_of(int a) {
    int s = al.gz.nsec - 1;
    while (s > 0 && (int)al.gstart[s] > a) --s;
    return s;
}
static int al_g_row(int a) {
    int s = al_gs_of(a);
    return (int)al.gz.sec_start[s] + (a - (int)al.gstart[s]) / COLS;
}
static int al_g_end(int s) { return s + 1 < al.gz.nsec ? (int)al.gstart[s + 1] : (int)al.count; }
static int al_g_first(int row) {
    int s = az_sec_of(&al.gz, row);
    return (int)al.gstart[s] + (row - (int)al.gz.sec_start[s]) * COLS;
}
static int al_g_last(int row) {
    int e = al_g_end(az_sec_of(&al.gz, row)) - 1, a = al_g_first(row) + COLS - 1;
    return a > e ? e : a;
}
/* The content y of album a's cell (its row's top). */
static int al_cell_y(int a) {
    return al.list     ? az_row_y(&al.az, a)
           : al_gsec() ? az_row_y(&al.gz, al_g_row(a))
                       : al_top() + RGAP + a / COLS * PITCH;
}
static int al_max_scroll(void) {
    int m = al_content() - GRID_VIEW_H;
    return m > 0 ? m : 0;
}

/* The scroll_view's offset: px down the content that the top of the window is. */
static int al_off(void) { return grid_sv_off(al.sv); }

/* The same offset measured from the top of the rows (negative while the title block is in view). */
static int al_coff(void) { return al_off() - al_top(); }

/* The navbar's fade (an insensitive image, built hidden) is for rows passing under the bar: shown while the list is scrolled, hidden at rest, where the
 * first row would be darkened by it. Visible and sensitive move together (never a touch target). No fade widget = nothing happens. The small title
 * is the navbar's once the large one has scrolled away (m1_title_gone, the rule every large-title page shares); without the scroll events it stays. */
static void al_fade(void) {
    m1_title_set(al.small, &al.title_on,
                 al.noscroll || (!al.count && al.head && !al.src) ||
                     m1_title_gone(al_off(), al.head ? AL_HEAD_COLLAPSE - al_gone() : 0));
    if (!al.fade) return;
    grid_fade(al.fade, al_off() > 0);
}

/* The persisted view: "1" the grid, "0" the list, anything else ALBUMS_DEFAULT_GRID. */
static int al_use_grid(void) {
    int c = set_read(ALBUMS_FILE, 0);
    return c == '1' ? 1 : c == '0' ? 0 : ALBUMS_DEFAULT_GRID;
}
/* The grid's covers a row, kept in its own file so the list keeps it: "3" and "4" the wall, anything else 2. */
static int al_file_cols(void) {
    int c = set_read(ALBUMS_COLS_FILE, 0);
    return c == '3' ? 3 : c == '4' ? 4 : 2;
}

/* The window repaints (the scroll_view's rectangle: the content view itself is as high as the library). */
static void al_redraw(void) { grid_sv_redraw(al.sv); }

/* ---------------------------------------------------------------------------
 * Tiles
 */

/* The first grid row that touches the view, or the row of scroll offset s. */
static int al_row_of(int s) { return s > RGAP + CELL_H ? (s - RGAP - CELL_H) / PITCH + 1 : 0; }

/* The rows (grid rows, or list rows = albums) that touch the view: [*r0, *r1], r1 < r0 for none. The offset is outside
 * [0, max] while a drag pulls the list past an end (the stock scroll_view's overscroll, the gap above the first row): the
 * rows are kept inside [0, n - 1], never a row before the first (album -1 read past the album list and crashed the app). */
static void al_span(int *r0, int *r1) {
    int n = al.list ? (int)al.count : al_gsec() ? al.gz.count : al_rows(), s = al_coff();
    if (al.list)
        az_span(&al.az, r0, r1);
    else if (al_gsec())
        az_span(&al.gz, r0, r1);
    else
        *r0 = al_row_of(s), *r1 = (s + GRID_VIEW_H - RGAP + PITCH - 1) / PITCH - 1;
    if (*r0 < 0) *r0 = 0;
    if (*r1 > n - 1) *r1 = n - 1;
}

/* The albums [*lo, *hi] the tiles are kept for: those in view and AL_AHEAD rows beyond them in the scroll direction. */
static void al_window(int *lo, int *hi) {
    int per = al.list ? 1 : COLS, n = al.list ? (int)al.count : al_gsec() ? al.gz.count : al_rows(), r0, r1;
    al_span(&r0, &r1);
    if (al.dir < 0)
        r0 -= AL_AHEAD;
    else
        r1 += AL_AHEAD;
    if (r0 < 0) r0 = 0;
    if (r1 > n - 1) r1 = n - 1;
    *lo = al_gsec() ? al_g_first(r0) : r0 * per;
    *hi = al_gsec() ? al_g_last(r1) : (r1 + 1) * per - 1;
    if (*hi > (int)al.count - 1) *hi = (int)al.count - 1;
}

/* The scoped list's stock "All songs" row (kept as the last tile with two albums or more). */
static int al_is_card(void *rec) { return al.artist_row && rec && I(rec, REC_ID) == ID_ALL_SONGS; }

/* The tile that holds album a, or NULL. */
static tile_t *al_find(int a) { return grid_find(&al.g, a); }

/* The tile of album a: the one it has, else a free one, else the least recently used one outside the window (the
 * window is never replaced: it holds the cells in view and the ones about to be). A new tile gets its texts and cover key. */
static tile_t *al_tile(int a) {
    int lo, hi, fresh;
    tile_t *t;
    al_window(&lo, &hi);
    t = grid_tile(&al.g, a, lo, hi, &fresh);
    if (fresh) {
        void *rec = cc_row(al.albums, al.order, (unsigned)a);
        unsigned row = al.order ? al.order[a] : (unsigned)a; /* (keys and years are by stock row) */
        if (al_is_card(
                rec)) /* All Songs over the artist: no cover file (key 0), the placeholder; an artist's page has no line under it */
            grid_set(t, TR("local_allsong"), "", 0);
        else if (
            al.artist_row) { /* an artist's or composer's album: its year as the grey line, none when no song of it has one */
            char year[5];
            unsigned y = al.src     ? (unsigned)I(rec, REC_YEAR)
                         : al.years ? al.years[row]
                                    : 0; /* (a source's record carries its year) */
            if (y < 1000 || y > 2999) y = 0;
            year[0] = y ? (char)('0' + y / 1000) : 0, year[1] = (char)('0' + y / 100 % 10),
            year[2] = (char)('0' + y / 10 % 10), year[3] = (char)('0' + y % 10), year[4] = 0;
            grid_set(t, cc_str(rec, REC_ALBUM), year, al.keys ? al.keys[row] : cc_album_key(rec));
        } else
            grid_set(t, cc_str(rec, REC_ALBUM), cc_str(rec, REC_ARTIST), al.keys ? al.keys[row] : cc_album_key(rec));
    }
    return t;
}

/* The cover from the cache file, reduced to the mode's size with the box filter. */
static void al_cover_wait(void);
static void al_art(tile_t *t, int a) {
    char url[80];
    int r;
    if (!al.src) {
        grid_art(&al.g, t);
        return;
    }
    memcpy(
        url, "file://",
        8); /* the source's cover file (the Cover Flow cache file of the key): 1 there, 0 asked for (look again shortly), -1 none (the placeholder) */
    r = t->ckey ? al.src->cover(al.src, cc_row(al.albums, al.order, (unsigned)a), t->ckey, url + 7, sizeof url - 7)
                : -1;
    t->load = 0;
    if (r == 1)
        grid_art_url(&al.g, t, url);
    else {
        t->art = 2;
        if (r == 0)
            al_cover_wait(), t->load = 1; /* (the spinner on the disc until the file is there or the source has none) */
    }
}

/* ---------------------------------------------------------------------------
 * Paint (the cell paint is the grid's, patch/grid.c; the list mode's rows are this page's own)
 */

static tile_t *al_tile(int a);
static tile_t *al_tile_of(void *ctx, int a) {
    (void)ctx;
    return al_tile(a);
}

static void al_paint_grid(void *canvas) {
    int r0, r1, last;
    al_span(&r0, &r1);
    if (r1 < r0) return;
    if (al_gsec()) { /* each section is a run of cells from its own first row; the headers over them */
        int s, s1 = az_sec_of(&al.gz, r1);
        for (s = az_sec_of(&al.gz, r0); s <= s1; ++s) {
            int a0 = al_g_first(r0) > (int)al.gstart[s] ? al_g_first(r0) : (int)al.gstart[s];
            int a1 = al_g_last(r1) + 1 < al_g_end(s) ? al_g_last(r1) + 1 : al_g_end(s);
            grid_paint_base(canvas, &al.g, a0, a1, (int)al.gstart[s],
                            az_row_y(&al.gz, (int)al.gz.sec_start[s]) - al_off(), GRID_VIEW_H, al_tile_of, (void *)0);
        }
        az_paint_heads(&al.gz, canvas);
        return;
    }
    last = (r1 + 1) * COLS;
    if (last > (int)al.count) last = (int)al.count;
    grid_paint(canvas, &al.g, r0 * COLS, last, RGAP - al_coff(), GRID_VIEW_H, al_tile_of, (void *)0);
}

static void al_paint_list(void *canvas) {
    int r0, r1;
    al_span(&r0, &r1);
    grid_list_paint(canvas, &al.g, al.st_title, al.st_sub, r0, r1, al_off(), GRID_VIEW_H, al.press, 0, 1, al_tile_of,
                    (void *)0); /* patch/grid.c */
    az_paint_heads(&al.az, canvas); /* the section letters, then over everything the pinned band and its letter */
}

/* The artist's circle (AL_PHOTO_D px at AL_PHOTO_X, AL_PHOTO_Y in the content; the loader made it): the part inside the window. */
static void al_paint_head(void *canvas) {
    int y = AL_PHOTO_Y - al_off(), top = y < 0 ? -y : 0,
        bottom = y + AL_PHOTO_D > GRID_VIEW_H ? GRID_VIEW_H - y : AL_PHOTO_D;
    int src[4], dst[4];
    if (!al.hdr || bottom <= top) return;
    src[0] = 0, src[1] = top, src[2] = AL_PHOTO_D, src[3] = bottom - top;
    dst[0] = AL_PHOTO_X, dst[1] = y + top, dst[2] = AL_PHOTO_D, dst[3] = bottom - top;
    canvas_draw_image(canvas, al.hdr, src, dst);
}

/* The view's own EVT_AFTER_PAINT: the visible cells or rows and nothing else. It draws what is resident and the placeholder for the rest; it
 * decodes nothing and arms no timer (al_on_load does that). The canvas origin is the content view's, which the scroll_view has moved up by
 * yoffset: it is moved back down by that for the duration of the paint (what canvas_translate does, CANVAS_OY), so the window's top is 0. */
static int al_on_paint(void *ctx, void *e) {
    void *canvas = e ? *(void **)((char *)e + EVENT_PAINT_CANVAS) : (void *)0;
    int off = al_off();
    (void)ctx;
    if (!canvas || !al.view || !al.g.tiles || !al.count) return RET_OK;
    I(canvas, CANVAS_OY) += off;
    if (al.circ) al_paint_head(canvas);
    if (al.list)
        al_paint_list(canvas);
    else
        al_paint_grid(canvas);
    I(canvas, CANVAS_OY) -= off;
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * The loader: one cover per tick on the page's own timer
 */

/* The album to decode next, or -1: of the window's albums without a tile that was tried, the cell nearest the middle
 * of the view, the cells in view before the rest (the window is the view and the rows ahead). */
static int al_next_load(void) {
    int lo, hi, a, best = -1, bd = 0x7fffffff, s = al_off();
    if (!al.g.tiles || !al.count) return -1;
    al_window(&lo, &hi);
    for (a = lo; a <= hi; ++a) {
        tile_t *t = al_find(a);
        int top, h, d;
        if (t && t->art) continue;
        top = al_cell_y(a) - s, h = al.list ? LIST_ROW_H : CELL_H;
        d = m1_abs(top + h / 2 - GRID_VIEW_H / 2);
        if (top >= GRID_VIEW_H || top + h <= 0) d += 100000; /* ahead of the view */
        if (d < bd) bd = d, best = a;
    }
    return best;
}

static int al_on_load(const void *unused);
static int al_first(void);
static void al_layout(int circ);
_Static_assert(PH_SHIFT == AL_PHOTO_Y + AL_PHOTO_D && AL_HEAD_END - PH_SHIFT == AL_PILLS_END &&
                   AL_HEAD_PILL_Y - PH_SHIFT == SG_PILL_Y,
               "the artist header without a circle is the one with it, PH_SHIFT higher");

static void al_pic_wait(void);

/* The artist's picture file as "file://<path>" in url (80 bytes), 1 when there is one: a library artist's non-empty -168 file of its key (or of the lead artist's); a source's artist: the file the source keeps for
 * the artist's coverArt id, asked for when it is missing (0 while it is on its way: the shared cover poll looks again, al_pic_wait; -1 none, the empty marker too). */
static int al_head_url(char *url) {
    int st;
    if (al.src) {
        memcpy(url, "file://", 8);
        st = al.src->cover(al.src, deque_at(al.artist_row, 0), 0, url + 7, 80 - 7);
        if (st == 0) al_pic_wait();
        if (st < 0) al.rk = 2; /* (a source's page: the server has no picture, the poll does not ask again) */
        return st == 1;
    }
    st = ap_lookup(cc_str(deque_at(al.artist_row, 0), REC_TITLE), AP_HEAD, url);
    return st == AP_PHOTO || st == AP_LEAD;
}

/* An artist's page of the library (not a composer's, a source's or Unknown Artist's): the "..." card has Find Artist Photo. */
static int al_can_find(void) {
    const char *name;
    if (!al.head || al.src || al.scope != CLASS_ARTISTS || !al.artist_row) return 0;
    name = cc_str(deque_at(al.artist_row, 0), REC_TITLE);
    return I(deque_at(al.artist_row, 0), REC_ID) != -1 && ap_key(name) && ap_key(name) != ap_key("Unknown Artist");
}

/* The "..." card's Select slot on a library artist's page is Pin Artist / Unpin Artist (docs/modules/pins.md): its words and glyph follow the pins file. */
static void al_pin_row(void) {
    int has;
    if (!al.artist_row || !(al.vs.sorts & VS_WITH_SELECT) || !al.vs.label[VS_SELECT]) return;
    has = pins_has_artist(cc_str(deque_at(al.artist_row, 0), REC_TITLE));
    widget_set_tr_text(al.vs.label[VS_SELECT], has ? "Unpin Artist" : "Pin Artist");
    if (al.vs.glyph[VS_SELECT - VS_SORTS])
        image_base_set_image(al.vs.glyph[VS_SELECT - VS_SORTS], has ? "pod_ic_vsunpin" : "pod_ic_vspin");
}

/* Is there a photo for this artist now? */
static int al_has_photo(void) {
    char url[80];
    return al_head_url(url);
}

/* The header's circle, once: the artist's -168 photo (or the lead artist's, ap_lookup; a source's picture file) cut to a circle, a portrait file from its top third (cc_decode box 2, as pv_square cuts it). A photo that
 * does not decode leaves the plain page. */
static void al_head_load(void) {
    char url[80];
    unsigned *px;
    void *b;
    al.hdr_done = 1;
    if (al_head_url(url)) {
        b = ap_bitmap(AL_PHOTO_D, &px);
        if (b) {
            int ok = cc_decode(al.win, url, 1, AL_PHOTO_D, 2, px);
            if (ok) ap_circle(px, AL_PHOTO_D);
            bitmap_unlock_buffer(b);
            if (ok) {
                al.hdr = b;
                return;
            }
            bitmap_destroy(b);
        }
    }
    al_layout(0);
}

/* Arms the loader if there is something to load and it is not running. */
static void al_kick(void) {
    if (al.fg && !al.more_timer && al.view && (al.noscroll || (al.circ && !al.hdr_done) || al_next_load() >= 0))
        al.more_timer = timer_add(al_on_load, (void *)0, AL_MORE_MS);
}

static int al_on_load(const void *unused) {
    int a, n = al.list || al.g.text ? 1 : 2, redraw = 0; /* (the wall's small covers are cheap: two a tick) */
    (void)unused;
    al.more_timer = 0;
    if (!al.view || !al.fg) return RET_OK;
    grid_dir(al_off(), &al.seen, &al.dir);
    if (grid_moving(
            al.sv)) { /* nothing is decoded while it moves: look again next tick (the polling ends with the page, or when nothing is left to load) */
        al_kick();
        return RET_OK;
    }
    if (al.circ && !al.hdr_done) { /* the header's circle first (it is the first thing in view) */
        al_head_load();
        al_redraw();
        al_kick();
        return RET_OK;
    }
    while (n-- > 0 && (a = al_next_load()) >= 0) {
        tile_t *t = al_tile(a);
        int top = al_cell_y(a) - al_off();
        al_art(t, a);
        if (top < GRID_VIEW_H && top + (al.list ? LIST_ROW_H : CELL_H) > 0) redraw = 1;
    }
    if (redraw) al_redraw();
    al_kick();
    return RET_OK;
}

/* The scroll_view's EVT_SCROLL (every change of its offset: the drag, the fling, a scroll_to) and its scroll end: the direction is read and the
 * loader armed. */
static int al_on_scroll(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (!al.view) return RET_OK;
    al_fade();
    grid_dir(al_off(), &al.seen, &al.dir);
    al_kick();
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * The background cache build. Albums with no cache file (neither a picture nor the "no art" marker) are built by the
 * shared worker thread (patch/covercache.c) while the page is up: no Preparing screen, the grid shows the placeholder
 * disc until a cover's file appears. The jobs are the albums nearest the first one in view first. A one-shot timer
 * starts it a moment after the page is up (the scan stats every album's file, so it is not part of opening); a poll
 * every AL_BUILD_MS then watches the worker's done counter and, when it advanced, lets the tiles that found no file try
 * again (al_retry); the loader (al_kick) decodes them one per tick as before. One worker at a time app-wide: when
 * Cover Flow (or another page) holds it, nothing is started. Cancelled and joined when the page goes (or Cover Flow opens).
 */
#define AL_BUILD_START_MS 50
#define AL_BUILD_MS 500
/* The display order of the list: the saved sort. A source has no song library to read the Recently Added and Year orders from: they follow the album records' own
 * creation time and year (cc_album_order_src). */
static unsigned *al_order(void) {
    free(al.ykey);
    al.ykey = (unsigned *)0;
    if (!al.src && !al.artist_row &&
        al.sort == CC_SORT_YEAR) /* the library's Year order: its scan's years are the list's sections */
        return cc_album_order_years(al.albums, al.rev, &al.ykey);
    return (al.src ? cc_album_order_src : cc_album_order_mode)(al.albums, al.sort, al.rev);
}

#define AL_SCAN_BATCH 64 /* albums stat'ed per scan step */
#define AL_SCAN_MS 20 /* between steps: input is served in between */

/* The tiles that were shown as the placeholder for want of a cache file, and whose file exists now, try again. */
static void al_retry(void) {
    char url[80];
    int i, any = 0;
    for (i = 0; al.g.tiles && i < al.g.n; ++i) {
        tile_t *t = &al.g.tiles[i];
        if (t->album && t->art == 2 && cc_url(url, t->ckey)) t->art = 0, any = 1;
    }
    if (any) al_kick();
}

static int al_on_build(const void *unused);
static void al_recheck(void);
static void al_recheck_done(void);

/* A source's covers on the shared poll (patch/libsrc.c ls_cover_poll): a cover the source is fetching (cover() returned 0) is asked for again every LS_COVER_MS while the page is on top, as every tile
 * without a picture is (a tile the source has none for answers -1 again at once); the tiles with load set (patch/grid.c grid_spin_*) show the spinner meanwhile, turned and redrawn by the same tick,
 * and the poll ends when nothing is being fetched or gives up. */
static void al_cp_ask(void) {
    int i;
    if (!al.view || !al.src) return;
    if (al.head && al.scope == CLASS_ARTISTS && !al.circ && al.rk != 2 && al_has_photo())
        al_layout(
            1); /* the artist's picture has arrived: the circle appears in place (still on its way: al_has_photo keeps the poll) */
    for (i = 0; al.g.tiles && i < al.g.n; ++i)
        if (al.g.tiles[i].album && al.g.tiles[i].art == 2) al.g.tiles[i].art = 0;
    al_kick();
}
static int al_cp_spin(void) {
    int n = grid_spin_turn(&al.g);
    if (al.view) al_redraw();
    return n;
}
static void al_cp_giveup(void) {
    int i;
    for (i = 0; al.g.tiles && i < al.g.n; ++i) al.g.tiles[i].load = 0; /* (the placeholder stays, no spinner) */
    if (al.view) al_redraw();
}
static void al_cover_wait(void) {
    grid_spin_open(&al.g, "wf_spin", 14);
    if (al.view) ls_cover_poll(&al.cp, al.win, al_cp_ask, al_cp_spin, al_cp_giveup);
}
/* The artist's picture (a source's page, no circle yet) is on its way: no spinner, the page is the plain header until the poll finds the file. */
static void al_pic_wait(void) {
    if (al.view) ls_cover_poll(&al.cp, al.win, al_cp_ask, al_cp_spin, al_cp_giveup);
}

/* The page's build set released: a running worker is cancelled (joined if it has finished, else left to exit on its own, cc_build_stop). */
static void al_build_end(void) {
    m1_timer_stop(&al.build_timer);
    if (al.own) cc_build_stop();
    al.own = 0;
    al.scanning = 0;
    if (al.rk == 1) al.rk = 0; /* (a re-check cut short is asked for again) */
}

static int al_on_build(const void *unused) {
    int done;
    (void)unused;
    al.build_timer = 0;
    if (!al.view || !al.own) return RET_OK;
    done = cc_build_done();
    if (done != al.done) al.done = done, al_retry();
    if (done >= cc_build_total()) {
        int rk = al.rk == 1;
        al_build_end();
        if (rk)
            al.rk = 2, al_recheck_done();
        else
            al_recheck(); /* the cover build is over: this artist's photo is looked at */
        return RET_OK;
    }
    al.build_timer = timer_add(al_on_build, (void *)0, AL_BUILD_MS);
    if (!al.build_timer) al_build_end(); /* no way to watch it: stop, the covers built so far stay */
    return RET_OK;
}

/* The scan in steps: the first call (the one-shot AL_BUILD_START_MS) opens the set, every call considers AL_SCAN_BATCH
 * albums (nearest the first one in view first, as cc_build_near_step) and, while more remains, re-arms itself AL_SCAN_MS
 * later so input is served between steps. The worker starts only after the last step: it never reads a job being written. */
static int al_on_build_start(const void *unused) {
    (void)unused;
    al.build_timer = 0;
    if (!al.view || !al.count) return RET_OK;
    if (!al.scanning) {
        if (al.own || al.scanned) return RET_OK;
        if (!cc_build_open(al.count, CC_MISSING)) {
            if (cc_build_orphan()) /* a worker stopped by the page before is still inside a job: ask again shortly */
                al.build_timer = timer_add(al_on_build_start, (void *)0, AL_BUILD_MS);
            return RET_OK;
        }
        al.own = al.scanning = 1;
        al.scan_cur = 0, al.scan_centre = (unsigned)al_first();
    }
    if (!cc_build_near_step(al.albums, al.order, al.keys, al.scan_centre, &al.scan_cur, AL_SCAN_BATCH)) {
        al.build_timer = timer_add(al_on_build_start, (void *)0, AL_SCAN_MS);
        if (!al.build_timer) al_build_end(); /* no way to continue: nothing built, the next foreground retries */
        return RET_OK;
    }
    al.scanning = 0;
    if (!cc_build_total())
        al.scanned = 1; /* everything has its file or marker: no more scans until the page is opened again */
    if (!cc_build_start()) { /* nothing missing, no card, no space, no thread: the set is already freed */
        al.own = 0;
        al_recheck();
        return RET_OK;
    }
    al.done = 0;
    al.build_timer = timer_add(al_on_build, (void *)0, AL_BUILD_MS);
    if (!al.build_timer) al_build_end();
    return RET_OK;
}

/* Starts the build a moment from now unless one is going or already due. */
static void al_build_later(void) {
    if (al.view && al.g.tiles && !al.src && !al.own && !al.scanned &&
        !al.build_timer) /* (a source makes its own covers: no cache worker) */
        al.build_timer = timer_add(al_on_build_start, (void *)0, AL_BUILD_START_MS);
}

static void al_reload_with(void *albums, unsigned n, unsigned *keys, unsigned *years);
static void al_scoped_reload(void);
static void al_resort(void);

static int al_on_fg(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    al.fg = 1;
    /* The local library's list is read once at open: songs deleted on an album page above leave the removed album in the grid, and its tile then opens
     * whatever the stock query makes of the stale row. The unscoped list is read again (same list: the records swap, nothing redraws). */
    if (al.started && !al.src) {
        if (al.artist_row)
            al_scoped_reload();
        else {
            void *fresh = cc_albums();
            if (fresh || !cc_list_failed())
                al_reload_with(fresh, fresh ? deque_size(fresh) : 0, (unsigned *)0,
                               (unsigned *)0); /* (a failed read keeps the grid) */
        }
    }
    if (al.started &&
        !al.src) { /* the order changed on a page above (Cover Flow's "..." card shares it): this list follows */
        int sort = al.artist_row ? cc_scoped_sort() : cc_sort_mode(), rev = cc_sort_rev();
        if (sort != al.sort || rev != al.rev) {
            al.sort = sort, al.rev = rev;
            al_resort();
        }
    }
    if (al.finding) { /* back from Find Artist Photo: a photo that was picked shows at once */
        al.finding = 0;
        if (ap_epoch() != al.rk_ep) al_recheck_done();
    }
    al_kick();
    al_build_later();
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * Touch (the pointer events the scroll_view passes down to the content view)
 */

/* The grid album under content point (x, y), or -1 for a gap, the margins and the empty tail of the last row. */
static int al_cell_at(int x, int y) {
    if (al_gsec()) { /* a header (the pinned band too) and the gaps are dead; a section's row r holds its albums from its first */
        int row = az_at(&al.gz, y), cx = x - al.g.margin, ry, a;
        if (row < 0 || cx < 0 || az_pin_hit(&al.gz, y)) return -1;
        ry = y - az_row_y(&al.gz, row);
        if (ry >= CELL_H || cx % al.g.colp >= al.g.side || cx / al.g.colp >= COLS) return -1;
        a = al_g_first(row) + cx / al.g.colp;
        return a <= al_g_last(row) ? a : -1;
    }
    y -= al_top(); /* (the title block above the grid is no cell) */
    if (y < 0 || y >= al_content() - al_top()) return -1;
    return grid_hit(&al.g, x, y, RGAP, (int)al.count);
}

/* The list album under content point y, or -1 below the last row. */
static int al_row_at(int y) {
    return az_pin_hit(&al.az, y)
               ? -1
               : az_at(&al.az, y); /* -1 for a header (the pinned band too), the air below and above */
}

/* The album under the pointer event: its screen position into the content view's coordinates (widget_to_local includes the scroll offset). */
static int al_item_of(void *e) {
    int pt[2];
    grid_ev_local(al.view, e, pt);
    return al.list ? al_row_at(pt[1]) : al_cell_at(pt[0], pt[1]);
}

/* The long press sheet (docs/modules/pins.md): the library's page only (a source's albums are not on the card), a real album (not the All Songs tile, not "Unknown Album": the pins need a title). */
static void *al_pin_rec(int a, unsigned *ckey) {
    unsigned row;
    void *rec;
    if (!al.rm.on || al.src || a < 0 || a >= (int)al.count) return (void *)0;
    row = al.order ? al.order[a] : (unsigned)a;
    rec = deque_at(al.albums, row);
    if (!rec || al_is_card(rec) || I(rec, REC_ID) == -1 || !*cc_str(rec, REC_ALBUM)) return (void *)0;
    if (ckey) *ckey = al.keys ? al.keys[row] : cc_album_key(rec);
    return rec;
}

static int al_pinnable(int a) { return al_pin_rec(a, (unsigned *)0) != (void *)0; }

/* A row of the album sheet (it has closed) for the album it was opened on (pins_album_act). */
static void al_sheet(int a, int act) {
    unsigned ckey = 0;
    void *rec = al_pin_rec(a, &ckey);
    const char *name, *path;
    if (!rec) return;
    name = cc_str(rec, REC_ALBUM), path = cc_str(rec, REC_PATH);
    pins_album_act(name, ckey, path, act);
}

/* A press held RM_LONG_MS on an album: the sheet opens while the finger is down; the press is forgotten, so the release opens nothing. */
static void al_on_hold(int a) {
    unsigned ckey = 0;
    void *rec = al_pin_rec(a, &ckey);
    al.down = 0;
    if (al.list) grid_set_press(&al.press, 0, al.sv);
    if (!rec || !al.fg || al.vs.on) return;
    rowmenu_open_album(&al.rm, a, pins_has_album(cc_str(rec, REC_ALBUM)), al_sheet);
}

static int al_on_down(void *ctx, void *e) {
    int a;
    (void)ctx;
    al.down = 0;
    if (!e || !al.view) return RET_OK;
    a = al_item_of(e);
    al.down = a + 1, m1_tap_at(&al.tap, e);
    if (al.list) grid_set_press(&al.press, a + 1, al.sv);
    if (a >= 0 && al_pinnable(a)) rowmenu_hold_start(a, al_on_hold);
    return RET_OK;
}

static int al_on_move(void *ctx, void *e) {
    (void)ctx;
    if (al.down && e) rowmenu_hold_move(&al.tap, e); /* a drift of SC_DRAG_PX or more is a drag, not a long press */
    return RET_OK;
}

static int al_on_up(void *ctx, void *e) {
    int a = al.down - 1;
    (void)ctx;
    rowmenu_hold_stop();
    al.down = 0;
    if (al.list) grid_set_press(&al.press, 0, al.sv);
    if (a < 0 || !e || !al.view) return RET_OK;
    if (m1_tap_near(&al.tap, e) && al_item_of(e) == a) {
        int row = (int)(al.order ? al.order[a] : (unsigned)a); /* the stock row */
        if (al.src) { /* a source's album: its album page; an artist's All Songs tile: the source's songs of that artist */
            void *rec = deque_at(al.albums, (unsigned)row);
            if (al_is_card(
                    rec)) /* the tile's own record (ID_ALL_SONGS, the artist's id in its path), so the source lists the artist's songs */
                songs_open_src_in(al.src, LS_SONGS, rec, cc_str(deque_at(al.artist_row, 0), REC_TITLE));
            else
                album_open_src(al.src, 0, rec);
            return RET_OK;
        }
        /* the All Songs tile of an artist or a composer: our Songs page on every song (Cover Flow's All albums card; a page that does not open
         * leaves the stock page on the All songs row) */
        if (al_is_card(deque_at(al.albums, (unsigned)row)) &&
            songs_open_artist(deque_at(al.artist_row, 0), al.scope) != -1)
            return RET_OK;
        na_note_albums(al.albums, al.order, al.count, al.scope,
                       al.artist_row); /* the order shown, for Continue with Next Album */
        cc_open_album(al.artist_row, al.scope, row); /* scoped: the artist's list, class 0xff01 / 0xff02 */
        na_note_drop();
    }
    return RET_OK;
}

/* The scroll_view took the gesture as a drag (it aborts its children's press), or the window went to the background. */
static int al_on_abort(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    rowmenu_hold_stop();
    al.down = 0;
    if (al.list) grid_set_press(&al.press, 0, al.sv);
    return RET_OK;
}

static int al_on_bg(void *ctx, void *e) {
    az_rail_end(&al.az);
    al_on_abort(ctx, e);
    rowmenu_close(&al.rm);
    al.fg = 0;
    m1_timer_stop(&al.more_timer);
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * The page and the toggle
 */
/* The navbar's Cover Flow button: the same open as the menu's row (the playing album, else the last), over this
 * page, so Back returns here. */
static int al_on_cover(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (al.src) return RET_OK; /* HOOK: Cover Flow is the stock library's window; a source has none yet */
    al_build_end(); /* one worker at a time: Cover Flow builds what is missing itself, with its Preparing screen */
    if (al.artist_row)
        coverflow_reopen(al.artist_row, al.scope); /* the same artist's covers */
    else
        coverflow_reopen((void *)0, 0);
    return RET_OK;
}

/* A source's artist page: the pills play the source's songs of the artist, the list the All Songs tile opens (the deque's last record, ID_ALL_SONGS, whose path carries the artist's id): in order from the first, or
 * shuffled from a random one. A DSD track that is not on the card asks to download (ls_dsd_confirm copies its row, so the list can go). */
static void al_play_src(int how) {
    void *all, *list;
    int r;
    if (!al.albums || !deque_size(al.albums)) return;
    all = deque_at(al.albums, deque_size(al.albums) - 1);
    if (!al_is_card(all)) return;
    list = al.src->list(al.src, LS_SONGS, all);
    if (!list) { /* the artist's songs are not derived yet (the fill makes the artist files): say so, not nothing */
        if (al.src->state && al.src->state(al.src, LS_SONGS, all) == LS_ST_LOADING)
            pod_toast(TR("Loading…"));
        else
            pod_toast(TR("Can't play"));
        return;
    }
    r = so_play_src(al.src, CLASS_ARTISTS, list, how == SO_SHUFFLE ? -1 : 0, how, pod_open_player);
    if (r == -2) ls_dsd_confirm(al.src, list, how == SO_SHUFFLE ? -1 : 0);
    deque_destroy(list);
}

/* An artist's page: Play is every song of the artist in order from the first, Shuffle the stock Shuffle mode from a random one (the Songs page's pills on the artist's list). */
static int al_on_play(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (al.src && al.artist_row && al.count)
        al_play_src(SO_IN_ORDER);
    else if (al.artist_row && al.count)
        songs_play_artist(deque_at(al.artist_row, 0), al.scope, SO_IN_ORDER);
    return RET_OK;
}

static int al_on_shuffle(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (al.src && al.artist_row && al.count)
        al_play_src(SO_SHUFFLE);
    else if (al.artist_row && al.count)
        songs_play_artist(deque_at(al.artist_row, 0), al.scope, SO_SHUFFLE);
    return RET_OK;
}

static int al_on_destroy(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    m1_timer_stop(&al.more_timer);
    m1_timer_stop(&al.gen_timer);
    ls_cover_end(&al.cp);
    ls_spin_end(al.spin);
    al_build_end(); /* the timer removed, the worker cancelled (cc_build_stop) */
    rowmenu_free(&al.rm);
    grid_free(&al.g);
    if (al.hdr) bitmap_destroy(al.hdr);
    az_free(&al.az);
    if (al.albums) deque_destroy(al.albums);
    if (al.artist_row) deque_destroy(al.artist_row);
    free(al.keys);
    free(al.years);
    free(al.ykey);
    free(al.order);
    memset(&al, 0, sizeof al);
    return RET_OK;
}

/* The rail of the list mode: shown with sections (and the Index Rail switch on), hidden in the grid. */
static void al_rail(void) {
    if (!al.az_ok) return;
    if (al.list)
        az_rail_fit(&al.az, GRID_VIEW_H);
    else {
        m1_show(al.az.rail, 0);
        m1_show(al.az.bubble, 0);
    }
}

static int al_on_rail(void *ctx, void *e) {
    (void)ctx;
    if (al.view && al.list) az_rail_event(&al.az, e);
    return RET_OK;
}

static int al_on_rail_paint(void *ctx, void *e) {
    (void)ctx;
    if (al.view && al.list) az_rail_paint(&al.az, e);
    return RET_OK;
}

/* The sections of the library list in the Title order only: the rank of the first letter of the album's title (cc_name_initial: a CJK title as its pinyin initial, kana
 * as its Hepburn initial), az_sections' labelling (the list keeps its order, a stray stays in the section around it). Z-A mirrors the ranks as the Songs page does
 * (Z is rank 0 .. A rank 25, "#" last, so they still rise down the list) and its letters back. The Artist, Recently Added and Year orders, the artist's own albums (their
 * order is Cover Flow's) and a page without memory or without the furniture: a plain list. */
static void al_sections(void) {
    unsigned char *rank;
    unsigned i;
    al.az.nsec = al.az.years = al.az.nrail = al.gz.nsec = al.gz.count = 0;
    if (!al.az_ok || al.artist_row || !al.count) return;
    if (al.sort ==
        CC_SORT_YEAR) { /* the library's Year order: a section per year (the Unknown ones last), the rail by decade (az_year_sections) */
        unsigned short *year = al.ykey && al.order && !al.src ? calloc(al.count, sizeof *year) : (unsigned short *)0;
        if (!year) return;
        for (i = 0; i < al.count; ++i) {
            unsigned y = al.ykey[al.order[i]];
            year[i] = y >= 1000 && y <= 2999 ? (unsigned short)y : 0;
        }
        az_year_sections(&al.az, year);
        al.gz.sv = al.sv, al.gz.st_hdr = al.az.st_hdr, al.gz.hdr_h = al.az.hdr_h, al.gz.row = PITCH,
        al.gz.top = al_top();
        if (al.gz.hdr_h) /* the grid: by decade (Section Headers off: the plain grid) */
            az_decade_sections(&al.gz, year, (int)al.count, COLS, al.gstart);
        free(year);
        return;
    }
    if (al.sort != CC_SORT_TITLE) return;
    rank = calloc(al.count, 1);
    if (!rank) return;
    for (i = 0; i < al.count; ++i) {
        int k = az_rank_of(cc_name_initial(cc_str(cc_row(al.albums, al.order, i), REC_ALBUM)));
        rank[i] = (unsigned char)(al.rev ? az_flip_rank(k) : k);
    }
    az_sections(&al.az, rank, 1);
    free(rank);
    if (al.rev) /* the letters of the mirrored ranks: rank 0 is Z, 25 is A, 26 is "#" */
        az_flip_letters(&al.az);
}

/* The first album in view: its row's first album in the grid, the top row in the list; inside [0, count - 1] also while
 * the list is pulled past an end (overscroll). */
static int al_first(void) {
    int a = al.list     ? az_row_from(&al.az, al_off() + al_hh()) /* (the row just under the pinned band) */
            : al_gsec() ? (al.count ? al_g_first(az_row_from(&al.gz, al_off() + al_hh())) : 0)
                        : al_row_of(al_coff()) * COLS;
    if (a > (int)al.count - 1) a = (int)al.count - 1;
    return a < 0 ? 0 : a;
}

/* The covers of a mode: the grid's GRID_COVER px with the shelf's GRID_R corners, or the wall's (GRID_WALL_*), blended into black (the view is black, tiles stay opaque);
 * the list's LIST_ART px with LIST_R corners cut in the alpha (a pressed row's fill lies behind them). The cell geometry follows the grid's size in the list mode too (the Year order's
 * sections are counted in grid rows). The ring is the mode's (AL_NEED): call it with no tiles. */
static void al_shape(int list) {
    grid_wall(&al.g, al.cols);
    if (list) grid_shape(&al.g, LIST_ART, LIST_R, 1);
    al.g.n = list || al.cols == 2 ? GRID_TILES : AL_NEED(al.cols);
}

/* The content view as high as the mode's content, and the scroll_view told the same (the list_view layouter sums it again at the next layout). */
static void al_size(void) {
    int h;
    al.az.top = al.gz.top = al_top();
    h = al_content();
    al.az.content = h;
    widget_resize(al.view, AL_W, h);
    widget_set_prop_int(al.sv, "virtual_h", h);
}

/* A coasting list stops (patch/scroll.c sc_down). */
static void al_stop_scroll(void) {
    void *wa = P(al.sv, SC_WA);
    if (wa && I(wa, SC_AN_STATE) == SC_AN_RUNNING && P(wa, SC_AN_WIDGET) == al.sv) {
        widget_animator_destroy(wa);
        stock_scroll_done(al.sv, (void *)0);
    }
}

/* The circle in place: circ 1 draws it with the name and the pills below (AL_NAME_Y, AL_HEAD_PILL_Y); 0 takes its room (PH_SHIFT) out: the same name and pills, the rows with them. The scroll offset is kept inside the new content. */
static void al_layout(int circ) {
    int max;
    if (!al.head || circ == al.circ || !al.view) return;
    al.circ = circ;
    widget_move(al.name_lbl, PH_NAME_X, AL_NAME_Y - al_gone());
    widget_move(al.btn_play, AL_PLAY_X, AL_HEAD_PILL_Y - al_gone());
    widget_move(al.btn_shuffle, AL_SHUFFLE_X, AL_HEAD_PILL_Y - al_gone());
    if (al.hdr) bitmap_destroy(al.hdr);
    al.hdr = (void *)0, al.hdr_done = 0;
    al_stop_scroll();
    al_size();
    max = al_max_scroll();
    if (al_off() > max) widget_set_prop_int(al.sv, "yoffset", max);
    al.seen = al_off();
    al_fade();
    al_redraw();
    al_kick();
}

/* The artist's photo is looked at again by the cover worker (never the UI thread): once, after the page's own cover build, and only when the worker is free (otherwise Home's pass covers it). The albums' first
 * tracks are what the page has. The page's build timer polls it as it does the cover build. */
#define AL_RC_BUF 4096
static void al_recheck(void) {
    char *buf;
    unsigned i, n = 0;
    if (!al.view || !al.head || al.src || al.scope != CLASS_ARTISTS || al.rk || al.own || al.build_timer || !al.albums)
        return;
    al.rk = 2; /* (asked once per open) */
    buf = calloc(1, AL_RC_BUF);
    if (!buf) return;
    for (i = 0; i < (unsigned)deque_size(al.albums); ++i) {
        void *r = deque_at(al.albums, i);
        const char *path = r && I(r, REC_ID) != ID_ALL_SONGS ? cc_str(r, REC_PATH) : "";
        unsigned len = 0;
        while (path[len]) ++len;
        if (!len) continue;
        if (n + len + 2 > AL_RC_BUF) break;
        memcpy(buf + n, path, len);
        n += len;
        buf[n++] = '\n';
    }
    buf[n] = 0;
    al.rk_ep = ap_epoch();
    if (n && ap_recheck(cc_str(deque_at(al.artist_row, 0), REC_TITLE), buf)) {
        al.own = 1, al.rk = 1, al.done = 0;
        al.build_timer = timer_add(al_on_build, (void *)0, AL_BUILD_MS);
        if (!al.build_timer) al_build_end(), al.rk = 2;
    }
    free(buf);
}

/* The re-check is over: if a photo appeared or went, the header switches; a replaced one is read again. */
static void al_recheck_done(void) {
    int want;
    if (!al.view || !al.head || al.src || al.scope != CLASS_ARTISTS) return;
    want = al_has_photo();
    if (want != al.circ)
        al_layout(want);
    else if (want && ap_epoch() != al.rk_ep) {
        if (al.hdr) bitmap_destroy(al.hdr);
        al.hdr = (void *)0, al.hdr_done = 0;
        al_redraw();
        al_kick();
    }
}

/* Switches the mode, or the grid's size, in place: nothing opens or closes. The first album in view stays at the top. */
static void al_set_mode(int list, int cols) {
    int first = al_first(), max, sized = cols != al.cols;
    al_stop_scroll();
    m1_timer_stop(&al.more_timer);
    az_rail_end(&al.az);
    al.list = list, al.cols = cols, al.press = 0, al.down = 0, al.dir = 1;
    grid_drop(&al.g); /* the tiles were made for the other shape */
    al_shape(list);
    if (al.g.tiles) grid_placeholder(&al.g);
    if (sized) al_sections(); /* (the Year order's grid sections are counted in rows of the new size) */
    al_size();
    al_rail();
    max = al_max_scroll();
    first = !first ? 0
            : list ? az_row_y(&al.az, first) - al_hh() /* (a section's first album brings its header to the top) */
            : al_gsec()
                ? az_row_y(&al.gz, al_g_row(first)) - al_hh()
                : al_top() + first / COLS * PITCH; /* (the first album is at the top: the title block with it) */
    widget_set_prop_int(al.sv, "yoffset", first > max ? max : first);
    al.seen = al_off();
    al_fade();
    vs_view(&al.vs, list);
    vs_cols(&al.vs, cols);
    al_redraw();
    al_kick();
}

/* The order changed: the tiles are dropped (they were for other albums), the list starts at the top, the cover scan starts again (nearest the first album in view first). */
static void al_resort(void) {
    free(al.order);
    al.order = al_order();
    if (!al.view || !al.g.tiles) return;
    al_stop_scroll();
    m1_timer_stop(&al.more_timer);
    al_build_end();
    al.scanned = 0;
    al.press = 0, al.down = 0, al.dir = 1;
    grid_drop(&al.g);
    grid_placeholder(&al.g);
    al_sections(); /* (the Title order has them, the others are plain) */
    al_size();
    al_rail();
    widget_set_prop_int(al.sv, "yoffset", 0);
    al.seen = al_off();
    al_fade();
    al_redraw();
    al_kick();
    al_build_later();
}

/* The "..." card's rows: a sort row sets the order in its default direction, the row already ticked reverses it (saved first: a save that fails leaves the old order and its tick); the Grid / List row
 * the other mode, in place, saved (the List row ticked does nothing; the Grid row ticked is the next size, 2, 3, 4 a row, and 2 again); the Search row opens the Search page scoped to albums (patch/search.c; the library search where that will not open). The card closes. */
static int al_on_item(void *ctx, void *e) {
    int k = (int)(long)ctx;
    (void)e;
    if (!al.view) return RET_OK;
    vs_menu(&al.vs, 0, al.sort, al.rev, al.list);
    if (k == VS_SEARCH && al_can_find()) {
        al.rk_ep = ap_epoch(); /* (what the page shows now: al_on_fg looks again when the Find page closes) */
        al.finding = onlineart_open_artist(cc_str(deque_at(al.artist_row, 0), REC_TITLE)) == 0;
    } else if (k == VS_SELECT && (al.vs.sorts & VS_WITH_SELECT) &&
               al.artist_row) { /* Pin Artist / Unpin Artist (a full list: pins_pin_artist shows the toast) */
        const char *name = cc_str(deque_at(al.artist_row, 0), REC_TITLE);
        if (pins_has_artist(name))
            pins_unpin_artist(name);
        else
            pins_pin_artist(name);
        al_pin_row();
    } else if (k == VS_SEARCH) {
        if (al.src)
            search_open_src_in(al.src, SEARCH_ALBUMS); /* the server's search, not the card's */
        else if (search_open_in(SEARCH_ALBUMS) < 0)
            search_open();
    } else if (k == VS_SORTS || k == VS_SORTS + 1) {
        int list = k == VS_SORTS + 1, cols = al.cols;
        if (list == al.list && list) return RET_OK;
        if (!list && !al.list) {
            cols = al.cols == 2 ? 3 : al.cols == 3 ? 4 : 2; /* (the ticked Grid again: the next size) */
            home_write_atomic(ALBUMS_COLS_FILE, cols == 3 ? "3\n" : cols == 4 ? "4\n" : "2\n");
        }
        al_set_mode(list, cols);
        home_write_atomic(ALBUMS_FILE, al.list ? "0\n" : "1\n");
    } else if (k >= 0 && k < VS_SORTS) {
        int rev = k == al.sort ? !al.rev : 0;
        if (cc_sort_mode_set(k, rev) == k) {
            al.sort = k, al.rev = rev;
            al_resort();
        }
    }
    return RET_OK;
}

static int al_on_scrim(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    vs_menu(&al.vs, 0, al.sort, al.rev, al.list);
    return RET_OK;
}

static int al_on_more(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (al.win && al.vs.card) {
        if (!al.vs.on) al_pin_row();
        vs_menu(&al.vs, !al.vs.on, al.sort, al.rev, al.list);
    }
    return RET_OK;
}

/* The grid and the handlers, once there is a list to show (at open; a source's page that opened empty gets them at its first album). 0 if the grid could not be made. */
static int al_begin(void) {
    if (!grid_init(&al.g, al.win, AL_TILES_MAX, GRID_COVER, 0)) {
        grid_free(&al.g);
        return 0;
    }
    if (al.pills) { /* under the large title: the pills as the Songs page's (the label and glyph centred as a pair), shown and live */
        m1_bind(al.win, "btn_play", al_on_play, (void *)0);
        m1_bind(al.win, "btn_shuffle", al_on_shuffle, (void *)0);
        m1_centre_pill(al.btn_play, AL_PLAY_W);
        m1_centre_pill(al.btn_shuffle, AL_SHUFFLE_W);
        if (al.head) { /* the pills sit under the name */
            widget_move(al.btn_play, AL_PLAY_X, AL_HEAD_PILL_Y - al_gone());
            widget_move(al.btn_shuffle, AL_SHUFFLE_X, AL_HEAD_PILL_Y - al_gone());
        }
        m1_show(al.btn_play, 1);
        m1_show(al.btn_shuffle, 1);
    }
    al.g.az = &al.az; /* (list rows lie below the headers) */
    al_shape(al.list);
    al.g.st_title = al.st_gtitle,
    al.g.st_sub = al.st_gsub; /* the grid's two text styles (the list mode's are drawn by this page) */
    grid_placeholder(&al.g);
    al_sections();
    al_size();
    al_rail();
    al.dir = 1;
    al.fg = 1;
    al.noscroll = grid_scroll_bind(al.sv, al_on_scroll, al.small, &al.title_on);
    al_kick();
    al_build_later();
    if (widget_on(al.win, EVT_WINDOW_TO_FG, al_on_fg, (void *)0))
        widget_on(al.win, EVT_WINDOW_TO_BG, al_on_bg, (void *)0);
    else
        widget_on(al.win, EVT_WINDOW_TO_BG, al_on_abort, (void *)0);
    widget_on(al.view, EVT_POINTER_DOWN, al_on_down, (void *)0);
    widget_on(al.view, EVT_POINTER_MOVE, al_on_move, (void *)0);
    widget_on(al.view, EVT_POINTER_UP, al_on_up, (void *)0);
    widget_on(al.view, EVT_POINTER_ABORT, al_on_abort, (void *)0);
    widget_on(al.view, EVT_AFTER_PAINT, al_on_paint, (void *)0);
    if (al.az_ok) {
        az_make_disc(&al.az);
        az_bind_rail(&al.az, al_on_rail, al_on_rail_paint);
    }
    al.started = 1;
    return 1;
}

/* The empty page: the status line says why. A source's page keeps the large title (the content view) and shows, by the source's state: while the list is on its way only the one spinner;
 * no Wi-Fi or a failed request, the reason; else "No albums". */
static void al_empty(void) {
    int st = LS_ST_READY;
    if (al.src && !al.count && al.src->state)
        st = al.src->state(al.src, LS_ALBUMS, al.artist_row ? deque_at(al.artist_row, 0) : (void *)0);
    /* The large title stays; an artist's header page without a source has nothing to show over: the navbar's title instead (al_fade, at the end) */
    m1_show(al.view, !al.head || al.src);
    ls_room(al.status, al.spin,
            LS_ROOM_NAV + (al.count ? 0
                           : al.head
                               ? AL_HEAD_END - al_gone()
                               : SG_TITLE_H)); /* (under the title, or the artist's header, the source's page keeps) */
    m1_show(al.status, !(st == LS_ST_LOADING && al.spin));
    ls_spin(al.spin, st == LS_ST_LOADING && al.spin != (void *)0);
    if (al.az_ok) m1_show(al.az.rail, 0), m1_show(al.az.bubble, 0); /* (nothing to index) */
    widget_set_tr_text(al.status, al.count                  ? "Not enough memory"
                                  : al.artist_row || al.src ? ls_empty_key(st, "No albums")
                                                            : "Update Library first");
    al_fade(); /* (al_open returns after al_empty: the navbar title is set here) */
}

/* The source's gen moved: the list is read again and, if it changed, the tiles are made again (the scroll position stays where the content allows). A list that is the same swaps the records only:
 * a sync that finished with the same albums does not stop a fling or blank the covers. */
static void al_src_reload(void) {
    void *albums = al.src->list(al.src, LS_ALBUMS, al.artist_row ? deque_at(al.artist_row, 0) : (void *)0);
    unsigned n = albums ? deque_size(albums) : 0;
    if (n && al.artist_row && I(deque_at(albums, n - 1), REC_ID) == ID_ALL_SONGS && n - 1 < 2)
        --n; /* (the stock rule: the All Songs tile needs two albums) */
    al_reload_with(albums, n, (unsigned *)0, (unsigned *)0);
}

/* The scoped local list again (an artist's, a composer's): the albums, their cache keys and the years, as al_open reads them. */
static void al_scoped_reload(void) {
    void *albums = (void *)0, *songs;
    unsigned *keys = (unsigned *)0, *years = (unsigned *)0;
    int n = coverflow_artist_albums(al.artist_row, al.scope, 1, &albums, &keys);
    if (n < 0) n = 0;
    if (n && (songs = songs_artist_list(deque_at(al.artist_row, 0), al.scope)) != (void *)0)
        years = cc_album_years(albums, songs);
    al_reload_with(albums, (unsigned)n, keys, years);
}

static int al_same_u(const unsigned *a, const unsigned *b, unsigned n) {
    unsigned i;
    if (!a || !b) return a == b;
    for (i = 0; i < n; ++i)
        if (a[i] != b[i]) return 0;
    return 1;
}

/* The list is now albums (n of them, with keys and years by stock row for a scoped page; the page owns all three). The same albums in the same order with the same years and keys swap the records only; anything else
 * makes the tiles again, which are by display position and hold the years as text and the cover keys. */
static void al_reload_with(void *albums, unsigned n, unsigned *keys, unsigned *years) {
    int max, same = 0;
    if (al.started && n && al.count == n && ls_same_list(al.albums, n, albums, n)) {
        unsigned *old = al.order, *oldy = al.ykey;
        al.ykey = (unsigned *)0; /* (al_order frees it: kept to compare) */
        deque_destroy(al.albums);
        al.albums = albums;
        al.order = al_order();
        /* (a deleted track can move an album in the Year or Recently Added order with the rows the same, change a year, or, for a compilation whose library representative was deleted, its cover key: the tiles are by display position and hold the year and the key, so they are made again) */
        same = old && al.order && al_same_u(old, al.order, n) && al_same_u(al.years, years, n) &&
               al_same_u(al.keys, keys, n) && (!al.ykey || (oldy && al_same_u(oldy, al.ykey, n)));
        free(old);
        free(oldy);
    } else {
        free(al.order);
        if (al.albums) deque_destroy(al.albums);
        al.albums = albums;
        al.order = al_order();
    }
    free(al.keys);
    free(al.years);
    al.keys = keys, al.years = years;
    if (same) return;
    al.count = n;
    al.az.count = (int)n;
    if (n) ls_spin(al.spin, 0);
    if (!al.started) {
        if (!n || !al_begin()) {
            al_empty();
            return;
        }
        m1_show(al.status, 0);
        m1_show(al.view, 1);
        return;
    }
    al_stop_scroll();
    al.press = 0, al.down = 0, al.dir = 1;
    grid_drop(&al.g); /* the tiles were for the old list */
    grid_placeholder(&al.g);
    al_sections();
    if (n)
        m1_show(al.status, 0), m1_show(al.view, 1);
    else
        al_empty();
    al_size();
    al_rail();
    max = al_max_scroll();
    if (al_off() > max) widget_set_prop_int(al.sv, "yoffset", max);
    al.seen = al_off();
    al_fade();
    al_redraw();
    al_kick();
}

static int al_on_gen(const void *unused) {
    unsigned g;
    (void)unused;
    al.gen_timer = 0;
    if (!al.view || !al.src) return RET_OK;
    g = al.src->gen(al.src);
    if (g != al.gen) {
        al.gen = g;
        if (ls_gen_rows(al.src) != al.rows)
            al.rows = ls_gen_rows(al.src), al_src_reload(); /* (a download's progress alone moves no albums) */
    }
    al.gen_timer = timer_add(al_on_gen, (void *)0, LS_GEN_MS);
    return RET_OK;
}

/* The page in the given mode. 0 once it is up, -1 if the window could not open, -2 if the asset is not ours (the
 * page is left again). artist_row (a deque holding the stock row of an artist, or a composer when scope says so) scopes it to that artist's albums: the
 * page then owns the deque, from the moment the window is up. */
static int al_open(int list, void *artist_row, unsigned scope, const lib_src_t *src) {
    if (al.win) return -1;
    memset(&al, 0, sizeof al);
    al.win = window_open("m1plus_albums");
    if (!al.win) return -1;
    al.list = list;
    al.cols = al_file_cols();
    grid_wall(&al.g, al.cols); /* (the geometry is there before the grid is: the content's height, the rows) */
    al.artist_row = artist_row, al.scope = scope;
    al.src = src == &lib_stock ? (const lib_src_t *)0 : src; /* (the stock source is no source: today's code) */
    widget_on(al.win, EVT_DESTROY, al_on_destroy, (void *)0);
    m1_bind(al.win, "btn_return", m1_on_back, (void *)0);
    m1_bind(al.win, "btn_backtoplayer", m1_on_player, (void *)0);
    m1_bind(al.win, "btn_coverflow", al_on_cover, (void *)0);
    m1_bind(al.win, "btn_more", al_on_more, (void *)0);
    al.btn = widget_lookup(al.win, "btn_more", 1);
    al.view = widget_lookup(al.win, "view_grid", 1);
    al.sv = widget_lookup(al.win, "albums_scrollview", 1);
    al.status = widget_lookup(al.win, "label_status", 1);
    al.spin = widget_lookup(al.win, "al_spin", 1); /* optional */
    al.btn_play = widget_lookup(al.win, "btn_play", 1); /* optional: an artist's page only */
    al.btn_shuffle = widget_lookup(al.win, "btn_shuffle", 1);
    al.pills = artist_row && al.btn_play && al.btn_shuffle;
    al.name_lbl = widget_lookup(al.win, "al_name", 1); /* optional: the photo header's name */
    al.head = al.pills && al.name_lbl;
    al.circ =
        al.head && scope == CLASS_ARTISTS &&
        al_has_photo(); /* (the cache says: a photo, else the header has no circle; a composer: none; a source's artist: its picture file, the circle appears when it arrives) */
    al.fade = widget_lookup(al.win, "img_nb_fade", 1); /* optional */
    al.st_title = widget_lookup(al.win, "label_row_title", 1);
    al.st_sub = widget_lookup(al.win, "label_row_sub", 1);
    al.st_gtitle = widget_lookup(al.win, "label_grid_title", 1);
    al.st_gsub = widget_lookup(al.win, "label_grid_sub", 1);
    if (!al.view || !al.sv || !al.status || !al.st_title || !al.st_sub || !al.st_gtitle || !al.st_gsub) {
        navigator_back(); /* an asset that is not ours */
        return -2;
    }
    if (vs_bind(
            &al.vs, al.win, al_on_item, al_on_scrim,
            (artist_row ? VS_ALL_SORTS & ~(1u << CC_SORT_ARTIST) : VS_ALL_SORTS) | VS_WITH_VIEWS |
                ((artist_row ? al_can_find() : ls_caps(al.src) & LS_CAP_SEARCH) ? VS_WITH_SEARCH : 0) |
                (artist_row && al_can_find()
                     ? VS_WITH_SELECT
                     : 0))) { /* (one artist's albums: no Artist row, and no Search row: it searched the whole library's albums; a source without Search: no row. A library artist's page has Find Artist Photo in the Search row's slot) */
        navigator_back(); /* an asset that is not ours */
        return -2;
    }
    if (artist_row && al_can_find()) { /* the slot's own text and glyph */
        widget_set_tr_text(al.vs.label[VS_SEARCH], "Find Artist Photo");
        if (al.vs.glyph[VS_SEARCH - VS_SORTS])
            image_base_set_image(al.vs.glyph[VS_SEARCH - VS_SORTS], "pod_ic_vsphoto");
        al_pin_row(); /* (Select's slot: Pin Artist) */
    }
    al.sort = artist_row ? cc_scoped_sort() : cc_sort_mode();
    al.rev = cc_sort_rev();
    vs_view(&al.vs, list);
    vs_cols(&al.vs, al.cols);
    if (!al.src)
        rowmenu_bind_album(
            &al.rm, al.win); /* the long press sheet of the library's page (an asset without it: no long press) */
    al.az.win = al.win, al.az.sv = al.sv, al.az.top = al_top(), al.az.row = LIST_ROW_H;
    az_prefs(&al.az);
    al.az_ok = az_bind(&al.az, al.win);
    m1_show(al.status, 0);
    al.small = widget_lookup(al.win, "label_title", 1);
    al.big = widget_lookup(al.win, "al_title", 1);
    if (!(ls_caps(al.src) &
          LS_CAP_COVERFLOW)) { /* no Cover Flow for this source: its button goes and the "..." takes the capsule's left cap (the Artists page's), with the title running to it */
        m1_show(widget_lookup(al.win, "btn_coverflow", 1), 0);
        if (al.btn) {
            grid_icons(al.btn, "pod_nav_more", "pod_nav_more_down");
        }
        if (al.small) grid_title_end(al.small, NAV_VIEW_X);
    }
    if (artist_row) { /* the artist's albums and, with two or more, the All Songs row last, titled with the artist (Cover Flow's scoped list) */
        const char *name = cc_str(deque_at(artist_row, 0), REC_TITLE);
        if (al.src) { /* the source's albums of the artist (its record); keys stay NULL: each album keys itself */
            al.albums = al.src->list(al.src, LS_ALBUMS, deque_at(artist_row, 0));
            al.count = al.albums ? deque_size(al.albums) : 0;
            if (al.count && I(deque_at(al.albums, al.count - 1), REC_ID) == ID_ALL_SONGS && al.count - 1 < 2)
                --al.count;
        } else
            al.count = (unsigned)coverflow_artist_albums(artist_row, scope, 1, &al.albums, &al.keys);
        if (!al.src &&
            al.count) { /* the years: one read of the artist's (composer's) songs (the stock queries of the Songs page's artist list) */
            void *songs = songs_artist_list(deque_at(artist_row, 0), scope);
            if (songs) al.years = cc_album_years(al.albums, songs);
        }
        al.order = al_order(); /* the chosen order (Artist as Title); the keys and years stay by stock row */
        az_fit(al.big,
               name); /* both titles cut with an ellipsis to their room (296 px; the 110 px before Cover Flow) */
        az_fit(al.small, name);
        if (al.head) { /* the name under the circle, centred (22 px), in place of the large title */
            az_fit(al.name_lbl, name);
            m1_show(al.name_lbl, 1);
            m1_show(al.big, 0);
            if (!al.circ) widget_move(al.name_lbl, PH_NAME_X, AL_NAME_Y - PH_SHIFT);
        }
    } else {
        az_fit(al.big, TR("Albums")); /* (the language's word) */
        az_fit(al.small, TR("Albums"));
        al.albums = al.src ? al.src->list(al.src, LS_ALBUMS, (void *)0) : cc_albums();
        al.count = al.albums ? deque_size(al.albums) : 0;
        al.order = al_order();
    }
    if (al.src) {
        al.gen = al.src->gen(al.src);
        al.rows = ls_gen_rows(al.src);
        al.gen_timer = timer_add(al_on_gen, (void *)0, LS_GEN_MS);
    }
    al.az.count = (int)al.count;
    if (!al.count || !al_begin()) {
        al_empty();
        return 0;
    }
    return 0;
}

/* The M1+ Music menu's Albums row: the mode used last (the grid on a first use). A window that will not open leaves
 * the stock Albums list, through the Home dispatcher. 0 once something is requested. */
int albums_open(void) {
    int r = al_open(!al_use_grid(), (void *)0, 0, (const lib_src_t *)0);
    if (r == -1 && !al.win) return pod_home_open(HOME_ALBUM);
    return r;
}

/* The page on a library source's albums (patch/libsrc.h): `artist` NULL every album, else the source's artist record (the caller keeps it) and that artist's. NULL or &lib_stock is the stock page
 * (albums_open; an artist then opens as albums_open_artist does). The list is src->list(LS_ALBUMS), re-read when src->gen moves; the covers are src->cover (no cache worker); the Recently Added and Year
 * rows show the source's own order; an album tap opens album_open_src, the All Songs tile songs_open_src_in (the artist's songs); the pills play the artist's songs (al_play_src); the Cover Flow button does nothing for a source. 0 once the page is up, -1 if
 * the window could not open (a source has no stock page to fall back on), -2 if the asset is not ours. */
static int al_open_artist(void *row, unsigned scope, const lib_src_t *src) {
    void *d;
    int r;
    if (al.win || !row) return -1;
    d = so_row_deque(row);
    if (!d) return -1;
    r = al_open(!al_use_grid(), d, scope == CLASS_COMPOSERS ? CLASS_COMPOSERS : CLASS_ARTISTS, src);
    if (!al.win) deque_destroy(d); /* else the window's destroy frees it */
    return r;
}

/* Our Albums page's window is not destroyed yet (the page is a singleton: albums_open_artist answers -1 until then). */
int albums_page_up(void) { return al.win != (void *)0; }

int albums_open_src(const lib_src_t *src, void *artist) {
    if (src == &lib_stock) src = (const lib_src_t *)0;
    if (artist) return al_open_artist(artist, CLASS_ARTISTS, src);
    return src ? al_open(!al_use_grid(), (void *)0, 0, src) : albums_open();
}

static int al_reopen_open(void *d, unsigned scope) { return albums_open_artist(d, 0, scope); }

int albums_reopen_artist(void *artists, unsigned index, unsigned scope) {
    static const m1_reopen_t re = {"m1plus_albums_page", albums_page_up, al_reopen_open};
    void *row = artists && index < deque_size(artists) ? deque_at(artists, index) : (void *)0, *d;
    d = row ? so_row_deque(row) : (void *)0;
    if (!d) return -1;
    return m1_reopen(&re, d, scope);
}

/* The Artists page's row `index` of `artists` (patch/artists.c; the caller keeps its list): the same page, in the mode used last, on that artist's
 * albums (scope CLASS_ARTISTS, or CLASS_COMPOSERS for a composer), the name as its title. 0 once the page is up, -1 if it could not open (the caller
 * opens Cover Flow on the artist), -2 if the asset is not ours. */
int albums_open_artist(void *artists, unsigned index, unsigned scope) {
    return al_open_artist(artists && index < deque_size(artists) ? deque_at(artists, index) : (void *)0, scope,
                          (const lib_src_t *)0);
}
