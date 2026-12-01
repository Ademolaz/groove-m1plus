/* M1+ Music Artists: the stock Local Music artists as an A-Z list in the Songs page's manner; a tap opens Cover Flow on that artist's albums.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 * The artist-to-Cover-Flow flow follows q2-pod: its Artists list hands an artist's albums to
 * coverflow_artist. On the M1 Plus the list is our own page instead of a hooked stock one.
 *
 * The list is the stock Artists list, sorted as the album Artist order is (ar_sort below):
 * loadLocalClassList(0xf004), which runs
 * GetAllAlbumArtist or getAllArtist as the stock Artists page's own artist/album-artist switch
 * (the artist_type global) says, each row named by REC_TITLE as the stock rows are.
 *
 * The page is the Songs page's structure (patch/songs.c, docs/modules/songs.md): the asset's stock list_view > scroll_view holds ONE content view, view_grid, that paints
 * the rows (a name and the chevron, no widget per row), the bare letter headers and the pinned header itself in its EVT_AFTER_PAINT; the large title is a label of the
 * content and the navbar shows the small one once it has scrolled away; the compact A-Z rail and its bubble (patch/azlist.c, shared with Songs) are widgets of the window
 * beside the scroll_view. Row text is the Albums page's tile text (patch/grid.c: a name cut once with an ellipsis).
 *
 * The navbar's "..." (the capsule's left cap, NAV_VIEW_X) opens the shared card (patch/viewsort.c): Search Artists (Artists only), the Show group (Artists, Album Artists: Artists
 * only) and the Name order, which a tap on the ticked row reverses (A-Z, Z-A; saved per page in artists-sort, genres-sort, composers-sort). A Show row makes the same change the stock
 * Artists page's own switch handler does (@0x537370): artist_type set, [PLAYSET] ARTISTTYPE saved with write_int_config, and the stock page's reload flag (0xa0b490) raised so
 * a later stock Artists page rebuilds; the stock handler's toast and style swap are its own page's. The title reads "Artists" or "Album Artists". The list is then queried again.
 * Everything stock reads artist_type for (this list, an artist's albums in Cover Flow and the album page) follows.
 *
 * The same page lists Genres (class 0xf006) and Composers (0xf005) for the menu's Genres and Composers rows (artists_open's argument is the stock Home tile; 0 is
 * Artists): the title is the row's text, the card has the Name order alone and the order is the stock query's (Z-A reversed). A composer's tap is an artist's (Cover Flow on the
 * composer's albums: loadAlbumList(0xf005), class 0xff02); a genre's tap lists the genre's songs on our Songs page (songs_open_genre). Where the window will not open
 * the tile's stock page opens. docs/modules/artists.md.
 *
 * Artists and Album Artists rows carry the artist's photo (docs/modules/artists.md "Artist photos"): a 40 px circle at x 16, the name from x 68; the circle is decoded by the page's own timer, one a tick
 * (ar_on_photo, patch/artistphoto.c ap_lookup / grid ring), never in a paint; a row without one shows the shared placeholder. A source's Artists rows are the same rows: the picture is the
 * file the source keeps for the artist's coverArt id (src->cover; ar_src_row), the placeholder with a spinner while it is fetched, the placeholder alone when the server has none.
 *
 * No stock function is hooked. The page is opened from the M1+ Music menu's Artists, Genres and Composers rows and
 * everything here runs from its own widgets; nothing of it outlives the window.
 */
#include "offsets.inc"
#include "stock.h"
#include "home.h"
#include "covercache.h"
#include "common.h"
#include "grid.h"
#include "azlist.h"
#include "i18n.h"
#include "viewsort.h"
#include "search.h"
#include "artistphoto.h"
#include "libsrc.h"
#include "artists.h"
#include "albums.h"
#include "artsplit.h"
#include "genresplit.h"
#include "coverflow.h"
#include "entries.h"
#include "rowmenu.h"
#include "songops.h"
#include "pins.h"

#define AR_ROW \
    52 /* tools/pod_ui.py ROW_H: the menu's rows (the Artists rows were 52 px before the page took the Songs page's structure) */
#define AR_TOP \
    SG_TITLE_H /* the content y of the first header: right under the large title's row (Songs has the pills there too) */
#define AR_BOTTOM 12 /* air under the last row */
#define AR_TEXT_X 24
#define AR_PHOTO AP_ROW_D /* the artist's circle (Artists and Album Artists only), 40 px at x 16, centred in the row */
#define AR_PHOTO_X 16
#define AR_NAME_X \
    68 /* the name and the hairline of a row with a circle start here (AR_TEXT_X on Genres and Composers) */
#define AR_PHOTO_MS 16 /* the photo loader's tick */
#define AR_RETRY_MS 1000
#define AR_TEXT_Y \
    ((AR_ROW - LIST_TITLE_H) / \
     2) /* the name's 24 px box (LIST_TITLE_H), centred in the row: a row cut by the window's edge has its name cut by the scroll_view's clip, as the Songs page's texts */
#define AR_TEXT_H LIST_TITLE_H
#define AR_TEXT_END \
    (LIST_TEXT_X + \
     LIST_TEXT_W_CHEV) /* the names are cut here (278), the chevron at AR_CHEV_X: the list-row spec; both move left by az_inset while the rail is shown (x 252 and 262) */
#define AR_CHEV_X LIST_CHEV_X
#define AR_CHEV_W POD_CHEV_W /* the chevron's bitmap, made by m1_make_chevron (patch/common.c) */
#define AR_CHEV_H POD_CHEV_H
#define AR_W 320 /* the content's width: the list_view's (the scroll_view clips at 310) */
#define MAX_ARTISTS 20000 /* one byte of rank and four of order each, no widget: bounded by the stock list's own size */
#define AR_TILES (GRID_VIEW_H / AR_ROW + 6) /* the text ring: the rows in view, two beyond and the history */

static struct {
    void *win, *view, *sv, *list, *status;
    void *title, *big, *fade,
        *st_title; /* label_title (the navbar's), ar_title (the large one), img_nb_fade, the row text style; any may be missing */
    vs_t vs; /* the "..." card */
    int rev; /* the Name order is Z-A (the saved page setting) */
    void *artists; /* our copy of the stock artist rows */
    unsigned *order; /* stock row at each display position; NULL = stock order */
    unsigned char *rank; /* the section rank of each display position */
    unsigned count;
    unsigned cls; /* the stock class listed: CLASS_ARTISTS, CLASS_GENRES or CLASS_COMPOSERS */
    const lib_src_t *src; /* the library source the list comes from (artists_open_src); NULL = the stock library */
    int split; /* the rows are patch/artsplit.c's (the artist split setting is on) or patch/genresplit.c's (Genres, the genre split setting is on): built by the split, not the stock query */
    unsigned gen, rows, gen_timer; /* the source's gen and gen_rows at the last read, and the timer that watches it */
    int home; /* its Home tile (HOME_GENRE, HOME_COMPOSER; 0 for Artists): where a window that will not open falls back */
    void *chev; /* the chevron bitmap */
    int press; /* the row under the finger, + 1 */
    int down; /* the row a press began on, + 1 */
    m1_tap_t tap; /* and where */
    int title_on, noscroll;
    rowmenu_t
        rm; /* the long press sheet (Play, Shuffle, Pin Artist / Unpin Artist; the library's Artists page only: rm.on) */
    void *rm_label, *rm_icon; /* its third row's label and glyph */
    int photo; /* Artists and Album Artists: rows with a circle (the ring decodes it, ar_on_photo) */
    unsigned char *
        pst; /* 2 bits per display position: AP_UNKNOWN / AP_PHOTO / AP_NONE / AP_LEAD (ap_lookup's answer once it is known) */
    unsigned photo_timer; /* the loader's */
    unsigned
        epoch; /* ap_epoch() when the circles were last looked at: a re-check on an artist's page that changed a photo shows here when the page is in front again */
    unsigned
        retry_timer; /* while the Home pass makes photos: asks, every AR_RETRY_MS, whether it is over, then the rows without a file look again */
    az_t al;
    grid_t g; /* the text ring; with photo, the circles too (AR_PHOTO px, the corners cut in the alpha) */
    void *spin; /* a source's loading spinner (ar_spin, optional) */
    ls_cpoll_t
        cp; /* the shared cover poll (patch/libsrc.c): a source's picture on its way is asked for again, its spinner turned */
} ar __attribute__((section(".scratch")));

static void ar_redraw(void) { grid_sv_redraw(ar.sv); }

static const char *ar_name(void *r) {
    const char *s = r ? *(const char **)((char *)r + REC_TITLE) : (const char *)0;
    return s ? s : "";
}

/* The stock row shown at display position i. */
static unsigned ar_stock(unsigned i) { return ar.order ? ar.order[i] : i; }

/* One row for the artist `name`, as the Albums page and Cover Flow take it (artists.h). */
void *artists_find(const char *name) {
    void *list, *one;
    unsigned i, n;
    if (!name || !*name) return (void *)0;
    if (*(volatile int *)ARTIST_TYPE != 1 && as_mask()) {
        one = as_first_row(name); /* the split on: the first name of the field */
        if (one) return one;
    }
    if (loadLocalClassList(CLASS_ARTISTS) <= 0) return (void *)0;
    list = *(void **)PDEQ_SHOWLIST;
    n = list ? deque_size(list) : 0;
    for (i = 0; i < n; i++) {
        void *r = deque_at(list, i);
        if (*(int *)((char *)r + REC_ID) == -1 || cc_nocase(cc_str(r, REC_TITLE), name)) continue;
        one = _create_deque(
            "stSongInfo"); /* the page takes its own copy of the row; this list only carries it there (and keeps the stock list's reload from pulling it away) */
        if (!one) return (void *)0;
        deque_init(one);
        _deque_push_back(one, r);
        return one;
    }
    return (void *)0;
}

/* A tap: an artist's or a composer's albums on our Albums page (Cover Flow if that window will not open); a genre's songs on our Songs page (the stock row tap's classinfo and class 0xff09, songs_open_genre). */
static __attribute__((noinline)) int
ar_open(unsigned i) { /* (a symbol of its own: the tests call it with a display position) */
    if (!ar.artists || i >= ar.count) return RET_OK;
    if (ar.src) {
        albums_open_src(ar.src, deque_at(ar.artists, ar_stock(i)));
    } else if (ar.cls == CLASS_GENRES) {
        void *r = deque_at(ar.artists, ar_stock(i));
        int unknown = *(int *)((char *)r + REC_ID) == -1;
        if (gs_is_row(r))
            songs_open_genre_split(ar_name(r), unknown); /* a name the genre split made: every tag that names it */
        else
            songs_open_genre(ar_name(r), unknown);
    } else if (albums_open_artist(ar.artists, ar_stock(i), ar.cls) == -1)
        coverflow_artist(ar.artists, ar_stock(i), ar.cls);
    return RET_OK;
}

/* The display order: all rows but the "Unknown Artist" row (id -1) are sorted as the album Artist order sorts names (cc_name_keys / cc_key_cmp: digit runs by
 * value, ASCII case aside, a leading "The " and white space dropped, a CJK name placed by its pinyin initials among the Latin ones; ties keep the stock order).
 * The Unknown rows keep their stock positions (stock puts them last) and the sorted rows fill the other positions in order, so "The Beatles" reaches B wherever
 * a fixed row sits. The stock rows are never reordered: order[] is the stock row number at each position; NULL (stock order) when there is no memory. */
static void **ar_rec __attribute__((section(".scratch")));
static const char **ar_key __attribute__((section(".scratch")));

static int ar_fixed(void *r) { return *(int *)((char *)r + REC_ID) == -1; }

static int ar_cmp(unsigned a, unsigned b) {
    int d = cc_key_cmp(ar_key[a], ar_key[b]);
    return d ? d : a < b ? -1 : a > b;
}

static const char *ar_text(const void *ctx, unsigned i) { return ar_name(((void *const *)ctx)[i]); }

static void ar_sort(void) {
    unsigned i, n = 0, *v;
    int keyed = ar.cls ==
                CLASS_ARTISTS; /* Genres and Composers keep stock's order (the in-memory title sort) unless reversed */
    ar.order = (unsigned *)0;
    ar_key = (const char **)0;
    if (ar.count < 2 || (!keyed && !ar.rev)) return;
    ar.order = calloc(ar.count, sizeof *ar.order);
    ar_rec = calloc(ar.count, sizeof *ar_rec);
    if (ar.order && ar_rec) {
        for (i = 0; i < ar.count; ++i) ar_rec[i] = deque_at(ar.artists, i);
        if (keyed) ar_key = cc_name_keys(ar.count, ar_text, ar_rec);
    }
    if (!ar.order || !ar_rec || (keyed && !ar_key)) {
        free(ar.order);
        ar.order = (unsigned *)0;
    } else {
        v = ar.order; /* the sorted rows first (their stock numbers), then spread over the positions the fixed rows leave */
        for (i = 0; i < ar.count; ++i)
            if (!ar_fixed(ar_rec[i])) v[n++] = i;
        if (keyed) cc_heapsort(v, n, ar_cmp);
        if (ar.rev) /* Z-A: the sorted rows the other way round; the Unknown rows still keep their stock (last) positions */
            for (i = 0; i < n / 2; ++i) {
                unsigned t = v[i];
                v[i] = v[n - 1 - i], v[n - 1 - i] = t;
            }
        /* from the end: the next sorted row sits at or before i, so nothing still to read is overwritten */
        for (i = ar.count; i-- > 0;) v[i] = ar_fixed(ar_rec[i]) ? i : v[--n];
    }
    free(ar_rec);
    free((void *)ar_key);
    ar_rec = (void **)0, ar_key = (const char **)0;
}

/* The section ranks of the display order: the rank of the first character of the name the order compares (a leading "The " dropped, a CJK character as its pinyin
 * initial; a digit, a symbol and a name in another script are "#"), as the Songs page's Initial. The "Unknown ..." row (id -1; stock puts it last) takes the rank of the row before it: it is a stray by
 * nature and, as the last row of a run of single rows, could else tie with the row before it and swallow that row's section. The sections are then az_sections' (the
 * non-decreasing labelling: the list keeps its order, a row out of place stays in the section around it). No memory = a plain list. */
static void ar_sections(void) {
    unsigned i, prev = 0;
    ar.al.nsec = 0;
    ar.rank = calloc(ar.count, 1);
    if (!ar.rank) return;
    for (i = 0; i < ar.count; ++i) {
        void *r = deque_at(ar.artists, ar_stock(i));
        int k = az_rank_of(cc_name_initial(ar_name(r)));
        if (ar.rev) k = az_flip_rank(k); /* Z-A */
        ar.rank[i] = *(int *)((char *)r + REC_ID) == -1 && i ? (unsigned char)prev : (unsigned char)k;
        prev = ar.rank[i];
    }
    az_sections(&ar.al, ar.rank, 1);
    if (ar.rev) /* the headers and the rail show the letters of those ranks: rank 0 is Z, 25 is A, 26 is "#" */
        az_flip_letters(&ar.al);
}

static int ar_content(void) { return az_rows_end(&ar.al) + AR_BOTTOM; }

/* The title: the mode's (or the row's) text, cut to the large title's 250 px and to the navbar's room, as the Songs lists' titles. */
static void ar_title_text(const char *key) {
    az_fit(ar.title, TR(key));
    az_fit(ar.big, TR(key));
}

/* The small title is the navbar's once the large one has scrolled away; the fade is for rows passing under the bar (patch/songs.c sg_title_update). */
static void ar_title_update(void) {
    m1_title_set(ar.title, &ar.title_on, ar.noscroll || m1_title_gone(az_off(&ar.al), 0));
    if (ar.fade) {
        grid_fade(ar.fade, az_off(&ar.al) > 0);
    }
}

/* The title names the mode artist_type selects (Artists / Album Artists), or the page (Genres, Composers). */
static void ar_mode_show(void) {
    if (ar.cls != CLASS_ARTISTS) {
        ar_title_text(ar.cls == CLASS_GENRES ? "Genres" : "Composers");
        return;
    }
    ar_title_text(!ar.src && *(volatile int *)ARTIST_TYPE == 1 ? "Album Artists" : "Artists");
}

/* ---------------------------------------------------------------------------
 * Paint: the rows, the headers and the pinned header in one EVT_AFTER_PAINT of the content view, in window coordinates (patch/songs.c sg_paint_rows)
 */
/* The photo state of display position i (2 bits each). */
static unsigned ar_st(unsigned i) { return ar.pst ? (unsigned)(ar.pst[i >> 2] >> (i & 3) * 2) & 3u : AP_UNKNOWN; }

static void ar_st_set(unsigned i, unsigned v) {
    if (ar.pst) ar.pst[i >> 2] = (unsigned char)((ar.pst[i >> 2] & ~(3u << (i & 3) * 2)) | v << (i & 3) * 2);
}

static grid_tile_t *ar_tile(int a) {
    int lo, hi, fresh;
    grid_tile_t *t;
    az_span(&ar.al, &lo, &hi);
    t = grid_tile(&ar.g, a, lo, hi, &fresh);
    if (fresh) {
        void *rec = deque_at(ar.artists, ar_stock((unsigned)a));
        grid_set(t, ar_name(rec), "", 0);
        if (ar.photo && (ar_fixed(rec) || ar_st((unsigned)a) == AP_NONE))
            t->art = 2; /* no photo: the placeholder, nothing to load */
    }
    return t;
}

static void ar_paint_rows(void *canvas) {
    int r0, r1, r, off = az_off(&ar.al), tx = ar.photo ? AR_NAME_X : AR_TEXT_X;
    az_span(&ar.al, &r0, &r1);
    for (r = r0; r <= r1; ++r) {
        int y = az_row_y(&ar.al, r) - off;
        if (ar.press == r + 1) az_fill(canvas, 0, y, y + AR_ROW - 1, AR_W, LIST_PRESS);
        az_fill(canvas, tx, y + AR_ROW - 1, y + AR_ROW, az_end(&ar.al) - tx, LIST_HAIR);
        if (ar.photo) grid_blit(canvas, &ar.g, ar_tile(r), AR_PHOTO_X, y + (AR_ROW - AR_PHOTO) / 2, GRID_VIEW_H);
        if (ar.chev) {
            int src[4], dst[4], top = y + (AR_ROW - AR_CHEV_H) / 2;
            if (top >= 0 && top + AR_CHEV_H <= GRID_VIEW_H) {
                src[0] = src[1] = 0, src[2] = AR_CHEV_W, src[3] = AR_CHEV_H;
                dst[0] = AR_CHEV_X - az_inset(&ar.al), dst[1] = top, dst[2] = AR_CHEV_W, dst[3] = AR_CHEV_H;
                canvas_draw_image(canvas, ar.chev, src, dst);
            }
        }
    }
    widget_prepare_text_style(ar.st_title, canvas);
    for (r = r0; r <= r1; ++r)
        grid_text(canvas, ar_tile(r), 0, tx, az_row_y(&ar.al, r) - off + AR_TEXT_Y, AR_TEXT_END - az_inset(&ar.al) - tx,
                  AR_TEXT_H, 0);
    az_paint_heads(&ar.al, canvas); /* the section letters, then over everything the pinned band and its letter */
}

static int ar_on_paint(void *ctx, void *e) {
    void *canvas = e ? *(void **)((char *)e + EVENT_PAINT_CANVAS) : (void *)0;
    int off = az_off(&ar.al);
    (void)ctx;
    if (!canvas || !ar.view || !ar.g.tiles || !ar.count || !ar.artists) return RET_OK;
    I(canvas, CANVAS_OY) += off;
    ar_paint_rows(canvas);
    I(canvas, CANVAS_OY) -= off;
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * The photo loader: one circle per tick on the page's own timer, none while the list moves (the Albums page's loader; paint never opens a file)
 */
/* Row r still needs a look: its tile was not tried, or it has none yet and its state is not "no photo". */
static int ar_wants(int r) {
    grid_tile_t *t;
    t = grid_find(&ar.g, r);
    if (t) return !t->art;
    return ar_st((unsigned)r) != AP_NONE && !ar_fixed(deque_at(ar.artists, ar_stock((unsigned)r)));
}

/* The row to look at next, or -1: of the rows in view the one nearest the middle of the window. */
static int ar_next_photo(void) {
    int lo, hi, r, best = -1, bd = 0x7fffffff;
    if (!ar.photo || !ar.g.tiles || !ar.count || !ar.artists) return -1;
    az_span(&ar.al, &lo, &hi);
    for (r = lo; r <= hi; ++r) {
        int d;
        if (!ar_wants(r)) continue;
        d = m1_abs(az_row_y(&ar.al, r) - az_off(&ar.al) + AR_ROW / 2 - GRID_VIEW_H / 2);
        if (d < bd) bd = d, best = r;
    }
    return best;
}

static int ar_on_retry(const void *unused);
static int ar_src_row(int r, grid_tile_t *t);

/* A row whose file is missing is looked for again once the Home pass that makes the photos is over (the Albums page's al_retry): while a set runs a slow timer waits for its end. */
static void ar_retry_arm(void) {
    if (!ar.retry_timer && ar.view && cc_build_active())
        ar.retry_timer = timer_add(ar_on_retry, (void *)0, AR_RETRY_MS);
}

/* Row r's circle: the -44 file of the name's key (the lead artist's when the name has none), decoded; no file leaves the placeholder, and an empty marker (or a file that does not decode) is remembered as "no photo". */
static void ar_photo_row(int r) {
    grid_tile_t *t = ar_tile(r);
    char url[80];
    int st;
    if (t->art) return;
    if (ar.src) {
        if (ar_src_row(r, t) < 0) ar_st_set((unsigned)r, AP_NONE);
        return;
    }
    st = ap_lookup(ar_name(deque_at(ar.artists, ar_stock((unsigned)r))), AP_LIST, url);
    if (st == AP_PHOTO || st == AP_LEAD) {
        grid_art_url(&ar.g, t, url);
        if (t->art == 1) {
            ar_st_set((unsigned)r, (unsigned)st);
            return;
        }
        st = AP_NONE;
    } else
        t->art = 2;
    if (st == AP_NONE) ar_st_set((unsigned)r, AP_NONE);
    if (st == AP_UNKNOWN) ar_retry_arm();
}

/* A source's pictures on the shared poll (patch/libsrc.c ls_cover_poll): a picture the source is fetching (cover() answered 0) is asked for again every LS_COVER_MS while the page is on top: its tile
 * goes back to not tried, the loader asks again (a picture that is still on its way sets the poll again), and the tiles with load set show the spinner meanwhile, turned and redrawn by the same tick. */
static void ar_kick(void);
static void ar_cp_ask(void) {
    int i;
    if (!ar.view || !ar.src) return;
    for (i = 0; ar.g.tiles && i < ar.g.n; ++i) {
        grid_tile_t *t = &ar.g.tiles[i];
        if (t->album && t->art == 2 && ar_st((unsigned)(t->album - 1)) == AP_UNKNOWN) t->art = 0;
    }
    ar_kick();
}
static int ar_cp_spin(void) {
    int n = grid_spin_turn(&ar.g);
    if (ar.view) ar_redraw();
    return n;
}
static void ar_cp_giveup(void) {
    int i;
    for (i = 0; ar.g.tiles && i < ar.g.n; ++i) ar.g.tiles[i].load = 0; /* (the placeholder stays, no spinner) */
    if (ar.view) ar_redraw();
}

/* Row r of a source: the picture file the source keeps for the artist's coverArt id, asked for when it is missing. 1 decoded into the circle, 0 asked (the poll looks again: the placeholder with the spinner),
 * -1 none (no id, an empty marker, a file that does not decode: the placeholder alone). */
static int ar_src_row(int r, grid_tile_t *t) {
    char url[80];
    int c;
    memcpy(url, "file://", 8);
    c = ar.src->cover(ar.src, deque_at(ar.artists, ar_stock((unsigned)r)), 0, url + 7, sizeof url - 7);
    t->load = 0;
    if (c == 1) {
        grid_art_url(&ar.g, t, url);
        if (t->art == 1) {
            ar_st_set((unsigned)r, AP_PHOTO);
            return 1;
        }
        return -1;
    }
    t->art = 2;
    if (c == 0) {
        t->load = 1;
        grid_spin_open(&ar.g, "wf_spin", 14);
        ls_cover_poll(&ar.cp, ar.win, ar_cp_ask, ar_cp_spin, ar_cp_giveup);
    }
    return c;
}

static int ar_on_photo(const void *unused);

static void ar_kick(void) {
    if (ar.photo && !ar.photo_timer && ar.view && ar_next_photo() >= 0)
        ar.photo_timer = timer_add(ar_on_photo, (void *)0, AR_PHOTO_MS);
}

static int ar_on_retry(const void *unused) {
    int i;
    (void)unused;
    ar.retry_timer = 0;
    if (!ar.view || !ar.g.tiles) return RET_OK;
    if (cc_build_active()) { /* still making photos (or covers): ask again */
        ar_retry_arm();
        return RET_OK;
    }
    for (i = 0; i < ar.g.n; ++i) {
        grid_tile_t *t = &ar.g.tiles[i];
        if (t->album && t->art == 2 && ar_st((unsigned)(t->album - 1)) == AP_UNKNOWN) t->art = 0;
    }
    ar_kick();
    return RET_OK;
}

static int ar_on_photo(const void *unused) {
    int r;
    (void)unused;
    ar.photo_timer = 0;
    if (!ar.view || !ar.g.tiles) return RET_OK;
    if (grid_moving(
            ar.sv)) { /* a decode is a few ms on the UI thread and the next touch would wait behind it: look again next tick */
        ar_kick();
        return RET_OK;
    }
    r = ar_next_photo();
    if (r >= 0) {
        ar_photo_row(r);
        ar_redraw();
    }
    ar_kick();
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * Touch on the rows (patch/songs.c: DOWN remembers, ABORT forgets, UP within the drag threshold on the same row acts)
 */
static int ar_item_of(void *e) {
    int pt[2];
    grid_ev_local(ar.view, e, pt);
    return az_pin_hit(&ar.al, pt[1]) ? -1 : az_at(&ar.al, pt[1]); /* (the pinned band is dead) */
}

/* The long press sheet (docs/modules/pins.md): the library's Artists (and Album Artists) page only, a real artist (not the Unknown Artist row; the pins need a name that has a photo key and fits the file). The artist's stock row. */
static void *ar_pin_rec(int a) {
    void *rec;
    const char *name;
    if (!ar.rm.on || ar.src || ar.cls != CLASS_ARTISTS || a < 0 || a >= (int)ar.count) return (void *)0;
    rec = deque_at(ar.artists, ar_stock((unsigned)a));
    name = ar_name(rec);
    if (!rec || *(int *)((char *)rec + REC_ID) == -1 || !*name || !ap_key(name) || strlen(name) >= PIN_STR)
        return (void *)0;
    return rec;
}

/* A row of the sheet (it has closed): Play, Shuffle (all the artist's songs, as the scoped Albums page's pill and disc), Pin Artist / Unpin Artist for the artist it was opened on. */
static void ar_sheet(int a, int act) {
    void *rec = ar_pin_rec(a);
    const char *name;
    if (!rec) return;
    name = ar_name(rec);
    if (act == RMP_UNPIN) {
        if (pins_has_artist(name))
            pins_unpin_artist(name);
        else
            pins_pin_artist(name);
    } else if (songs_play_artist(rec, CLASS_ARTISTS, act == RMP_SHUFFLE ? SO_SHUFFLE : SO_IN_ORDER) < 0)
        pod_toast(TR("Can't play"));
}

/* A press held RM_LONG_MS on an artist: the sheet opens while the finger is down; the press is forgotten, so the release opens nothing. */
static void ar_on_hold(int a) {
    void *rec = ar_pin_rec(a);
    int has;
    ar.down = 0;
    grid_set_press(&ar.press, 0, ar.sv);
    if (!rec || ar.vs.on) return;
    has = pins_has_artist(ar_name(rec));
    if (ar.rm_label) widget_set_tr_text(ar.rm_label, has ? "Unpin Artist" : "Pin Artist");
    if (ar.rm_icon) widget_set_prop_str(ar.rm_icon, "image", has ? "rm_ic_unpin" : "rm_ic_pin");
    rowmenu_open_queue(&ar.rm, a, ar_sheet);
}

static int ar_on_down(void *ctx, void *e) {
    int a;
    (void)ctx;
    ar.down = 0;
    if (!e || !ar.view || !ar.count) return RET_OK;
    a = ar_item_of(e);
    ar.down = a + 1, m1_tap_at(&ar.tap, e);
    grid_set_press(&ar.press, a + 1, ar.sv);
    if (a >= 0 && ar_pin_rec(a)) rowmenu_hold_start(a, ar_on_hold);
    return RET_OK;
}

static int ar_on_move(void *ctx, void *e) {
    (void)ctx;
    if (ar.down && e) rowmenu_hold_move(&ar.tap, e); /* a drift of SC_DRAG_PX or more is a drag, not a long press */
    return RET_OK;
}

static int ar_on_up(void *ctx, void *e) {
    int a = ar.down - 1;
    (void)ctx;
    rowmenu_hold_stop();
    grid_press_end(&ar.down, &ar.press, ar.sv);
    if (a < 0 || !e || !ar.view) return RET_OK;
    if (m1_tap_near(&ar.tap, e) && ar_item_of(e) == a) ar_open((unsigned)a);
    return RET_OK;
}

static int ar_on_abort(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    rowmenu_hold_stop();
    grid_press_end(&ar.down, &ar.press, ar.sv);
    return RET_OK;
}

static int ar_on_rail(void *ctx, void *e) {
    (void)ctx;
    if (ar.view) az_rail_event(&ar.al, e);
    return RET_OK;
}

static int ar_on_rail_paint(void *ctx, void *e) {
    (void)ctx;
    if (ar.view) az_rail_paint(&ar.al, e);
    return RET_OK;
}

static int ar_on_scroll(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (ar.view) ar_title_update(), ar_kick();
    return RET_OK;
}

/* The page is in front again: a re-check on an artist's page since the circles were last looked at made, replaced or removed a photo, so every circle is looked for again (the tiles dropped, the answers forgotten; one decode a tick as ever). */
/* The local list is read once at open: songs deleted elsewhere (an album page above) leave an artist (genre, composer) that has none, and a row then opens another one. Back on the page the stock query is read
 * again and compared with the page's rows (the capped count): 1 when they differ (a list that is now empty too). */
static void ar_load(int keep);
static int ar_local_changed(void) {
    void *list = ar.split                         ? (ar.cls == CLASS_GENRES ? gs_rows() : as_rows())
                 : loadLocalClassList(ar.cls) > 0 ? *(void **)PDEQ_SHOWLIST
                                                  : (void *)0;
    unsigned n = list ? deque_size(list) : 0;
    int changed;
    if (n > MAX_ARTISTS) n = MAX_ARTISTS;
    changed = (n || ar.count) && !(n && ar.artists && ar.count == n && ls_same_list(ar.artists, n, list, n));
    if (list && ar.split)
        deque_destroy(list);
    else if (list)
        deque_clear(list); /* (read for the comparison alone: the page has its own rows) */
    return changed;
}

static int ar_on_fg(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (!ar.src && ar.view && ar_local_changed()) {
        ar.epoch = ap_epoch(); /* (the page is made again below: its circles are looked for afresh) */
        ar_load(1);
        return RET_OK;
    }
    if (!ar.photo || ar.src || !ar.view || ar.epoch == ap_epoch())
        return RET_OK; /* (a source has no photos to change) */
    ar.epoch = ap_epoch();
    if (ar.pst) memset(ar.pst, 0, (ar.count + 3) / 4);
    grid_drop(&ar.g);
    ar.g.placeholder = ap_placeholder(ar.win, AR_PHOTO);
    ar_redraw();
    ar_kick();
    return RET_OK;
}

static int ar_on_bg(void *ctx, void *e) {
    az_rail_end(&ar.al);
    rowmenu_close(&ar.rm);
    return ar_on_abort(ctx, e);
}

static int ar_on_destroy(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    m1_timer_stop(&ar.photo_timer);
    m1_timer_stop(&ar.retry_timer);
    m1_timer_stop(&ar.gen_timer);
    ls_spin_end(ar.spin);
    ls_cover_end(&ar.cp);
    if (ar.artists) deque_destroy(ar.artists);
    grid_free(&ar.g);
    az_free(&ar.al);
    if (ar.chev) bitmap_destroy(ar.chev);
    rowmenu_free(&ar.rm);
    free(ar.order);
    free(ar.rank);
    free(ar.pst);
    memset(&ar, 0, sizeof ar);
    return RET_OK;
}

/* (Re)build the list from the stock query, with artist_type as it is: a copy of the stock rows, so Cover
 * Flow's own queries cannot pull it away. A source's list is the deque src->list made, owned by the page. keep: a re-read for a changed source keeps the scroll position. */
static void *ar_pre __attribute__((
    section(".scratch"))); /* a source's list already read by ar_on_gen, which ar_load takes instead of asking again */

static void ar_load(int keep) {
    void *list;
    int h, off = keep ? az_off(&ar.al) : 0, st = LS_ST_READY;
    if (ar.artists) deque_destroy(ar.artists);
    ar.artists = (void *)0;
    free(ar.order);
    free(ar.rank);
    free(ar.pst);
    ar.order = (unsigned *)0, ar.rank = (unsigned char *)0, ar.pst = (unsigned char *)0;
    ar.count = 0, ar.press = ar.down = ar.split = 0;
    ar.al.count = 0, ar.al.nsec = 0;
    grid_drop(&ar.g); /* (the circles, the placeholder too) */
    if (ar.photo) ar.g.placeholder = ap_placeholder(ar.win, AR_PHOTO);
    if (!keep)
        widget_set_prop_int(
            ar.sv, "yoffset",
            0); /* (a list read again keeps its place: it is put back below, or cut to the last there is) */
    if (ar.src) {
        ar.gen = ar.src->gen ? ar.src->gen(ar.src) : 0;
        ar.rows = ar.src->gen ? ls_gen_rows(ar.src) : 0;
        list = ar_pre ? ar_pre : ar.src->list(ar.src, LS_ARTISTS, (void *)0);
        ar_pre = (void *)0;
        if (list && deque_size(list))
            ar.artists = list, ar.count = deque_size(list);
        else if (list)
            deque_destroy(list);
        if (!ar.count && ar.src->state) st = ar.src->state(ar.src, LS_ARTISTS, (void *)0);
        if (ar.count > MAX_ARTISTS) ar.count = MAX_ARTISTS;
        if (ar.count) ar_sort();
    } else if (ar.cls == CLASS_ARTISTS && *(volatile int *)ARTIST_TYPE != 1 && as_mask() &&
               (list = as_rows())) { /* the artist split is on: one row per name (patch/artsplit.c) */
        ar.split = 1;
        ar.artists = list, ar.count = deque_size(list);
        if (ar.count > MAX_ARTISTS) ar.count = MAX_ARTISTS;
        ar_sort();
    } else if (ar.cls == CLASS_GENRES && gs_mask() &&
               (list = gs_rows())) { /* the genre split is on: one row per name (patch/genresplit.c) */
        ar.split = 1;
        ar.artists = list, ar.count = deque_size(list);
        if (ar.count > MAX_ARTISTS) ar.count = MAX_ARTISTS;
        ar_sort();
    } else if ((list = loadLocalClassList(ar.cls) > 0 ? *(void **)PDEQ_SHOWLIST : (void *)0) && deque_size(list) &&
               (ar.artists = lib_take_list(
                    list))) { /* (the rows are the page's now, not copied: *pdeq_showlist is left empty) */
        ar.count = deque_size(ar.artists);
        if (ar.count > MAX_ARTISTS) ar.count = MAX_ARTISTS;
        ar_sort(); /* Genres and Composers stay in stock's order (toolsQueryDbTable's in-memory title sort) unless Z-A */
    }
    ar.al.count = (int)ar.count;
    if (ar.photo && ar.count)
        ar.pst = calloc((ar.count + 3) / 4, 1); /* (no memory = every row unknown: the circles are looked for again) */
    if (ar.count) ar_sections();
    ar.al.content = ar_content();
    h = ar.count ? ar.al.content : GRID_VIEW_H;
    widget_resize(ar.view, AR_W, h);
    widget_set_prop_int(ar.sv, "virtual_h", h);
    m1_show(ar.list,
            ar.count != 0 ||
                ar.src != (const lib_src_t *)0); /* (a source's page keeps the large title when it has no rows) */
    ls_room(ar.status, ar.spin,
            LS_ROOM_NAV + (ar.src ? SG_TITLE_H : 0)); /* (under the title the source's page keeps) */
    m1_show(ar.status, ar.count == 0 && !(st == LS_ST_LOADING && ar.spin));
    if (!ar.count) widget_set_tr_text(ar.status, ar.src ? ls_empty_key(st, "No artists") : "Update Library first");
    ls_spin(ar.spin, st == LS_ST_LOADING && ar.count == 0 && ar.spin != (void *)0);
    if (!ar.count) widget_set_prop_int(ar.sv, "yoffset", 0);
    az_rail_fit(&ar.al, GRID_VIEW_H);
    if (off > 0 && ar.count) {
        int max = ar.al.content - GRID_VIEW_H;
        widget_set_prop_int(ar.sv, "yoffset", off < max ? off : max > 0 ? max : 0);
    }
    ar_title_update();
    ar_redraw();
    ar_kick();
}

/* The page's saved order: artists-sort, genres-sort or composers-sort, one character: '0' Name A-Z (the default and any other content), 'a' Name Z-A. */
static const char *ar_sort_file(void) {
    return ar.cls == CLASS_GENRES      ? GENRES_SORT_FILE
           : ar.cls == CLASS_COMPOSERS ? COMPOSERS_SORT_FILE
                                       : ARTISTS_SORT_FILE;
}

static void ar_card(int on) { vs_menu(&ar.vs, on, 0, ar.rev, !ar.src && *(volatile int *)ARTIST_TYPE == 1); }

/* A source's list changed (its gen moved): read it again, keeping the scroll position. A list that is the same rows swaps the records only (the circles and a fling stay). Not while the page is
 * buried, a finger is down, the list moves or the card is open (the gen is looked at again next tick). Repeats while the page lives. */
static int ar_on_gen(const void *unused) {
    (void)unused;
    if (ar.view && ar.src && ar.src->gen(ar.src) != ar.gen && !ar.down && !ar.press && !ar.vs.on &&
        !grid_moving(ar.sv) && m1_is_top(ar.win)) {
        unsigned g = ar.src->gen(ar.src);
        void *list;
        unsigned n;
        if (ls_gen_rows(ar.src) == ar.rows) { /* only a download's progress moved: no artist changed */
            ar.gen = g;
            return RET_REPEAT;
        }
        list = ar.src->list(ar.src, LS_ARTISTS, (void *)0);
        n = list ? deque_size(list) : 0;
        if (n > MAX_ARTISTS) n = MAX_ARTISTS;
        if (n && ar.count == n && ls_same_list(ar.artists, n, list, n)) {
            deque_destroy(ar.artists);
            ar.artists = list;
            ar.gen = g, ar.rows = ls_gen_rows(ar.src); /* (else every later gen move would read the list again) */
        } else {
            ar_pre = list;
            ar_load(1);
        }
    }
    return RET_REPEAT;
}

/* The Show group's rows (Artists only): flip the stock setting the way the stock switch does, then list again; the row already ticked does nothing. */
static void ar_set_type(int type) {
    if (ar.src || ar.cls != CLASS_ARTISTS || type == (*(volatile int *)ARTIST_TYPE == 1)) return;
    *(volatile int *)ARTIST_TYPE = type;
    write_int_config(type, "PLAYSET", "ARTISTTYPE");
    *(volatile unsigned char *)ARTIST_RELOAD = 1;
    ar_mode_show();
    ar_load(0);
}

/* The card's rows: Search Artists opens the Search page scoped to artists (the library search where that will not open); Artists / Album Artists set the type; the Name row reverses the order
 * (saved first: a save that fails leaves the order and its tick). The card closes. */
static int ar_on_item(void *ctx, void *e) {
    int k = (int)(long)ctx;
    (void)e;
    if (!ar.view) return RET_OK;
    ar_card(0);
    if (k == VS_SEARCH) {
        if (ar.src)
            search_open_src_in(ar.src, SEARCH_ARTISTS); /* the server's search */
        else if (search_open_in(SEARCH_ARTISTS) < 0)
            search_open();
    } else if (k == VS_SORTS || k == VS_SORTS + 1) {
        ar_set_type(k == VS_SORTS + 1);
    } else if (k == 0) {
        int rev = !ar.rev;
        if (home_write_atomic(ar_sort_file(), rev ? "a\n" : "0\n") == 0) {
            ar.rev = rev;
            ar_load(0);
        }
    }
    return RET_OK;
}

static int ar_on_scrim(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    ar_card(0);
    return RET_OK;
}

static int ar_on_more(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (ar.win && ar.vs.card) ar_card(!ar.vs.on);
    return RET_OK;
}

/* The M1+ Music menu's Artists row (home 0), or Genres (HOME_GENRE) or Composers (HOME_COMPOSER): the same page on another stock class. 0 once the page is up, -1 if
 * it could not open (Genres and Composers then open the tile's stock page, as the Songs lists do). */
static int ar_open_page(int home, const lib_src_t *src) {
    int az_ok;
    if (ar.win) return -1;
    memset(&ar, 0, sizeof ar);
    ar.src = src;
    ar.cls = home == HOME_GENRE ? CLASS_GENRES : home == HOME_COMPOSER ? CLASS_COMPOSERS : CLASS_ARTISTS;
    ar.home = ar.cls == CLASS_ARTISTS ? 0 : home;
    ar.win = window_open("m1plus_artists");
    if (!ar.win) {
        int h = ar.home;
        memset(&ar, 0, sizeof ar);
        return h ? pod_home_open(h) : -1;
    }
    widget_on(ar.win, EVT_DESTROY, ar_on_destroy, (void *)0);
    m1_bind(ar.win, "btn_return", m1_on_back, (void *)0);
    m1_bind(ar.win, "btn_backtoplayer", m1_on_player, (void *)0);
    ar.list = widget_lookup(ar.win, "artists_listview", 1);
    ar.sv = widget_lookup(ar.win, "artists_scrollview", 1);
    ar.view = widget_lookup(ar.win, "view_grid", 1);
    ar.status = widget_lookup(ar.win, "label_status", 1);
    ar.spin = widget_lookup(ar.win, "ar_spin", 1); /* optional: a source's loading spinner */
    ar.title = widget_lookup(ar.win, "label_title", 1);
    ar.big = widget_lookup(ar.win, "ar_title", 1);
    ar.fade = widget_lookup(ar.win, "img_nb_fade", 1);
    ar.st_title = widget_lookup(ar.win, "label_row_title", 1);
    ar.al.win = ar.win, ar.al.sv = ar.sv, ar.al.top = AR_TOP, ar.al.row = AR_ROW;
    az_prefs(&ar.al);
    az_ok = az_bind(&ar.al, ar.win);
    m1_bind(ar.win, "btn_more", ar_on_more, (void *)0);
    if (!ar.list || !ar.sv || !ar.view || !ar.status || !ar.st_title || !az_ok) {
        int h = ar.home;
        navigator_back(); /* an asset that is not ours */
        return h ? pod_home_open(h) : -1;
    }
    ar.photo =
        ar.cls ==
        CLASS_ARTISTS; /* (a source's artists too: the server's pictures) Genres and Composers rows stay as they were: no circle, the name at AR_TEXT_X */
    if (!grid_init(&ar.g, ar.win, AR_TILES, ar.photo ? AR_PHOTO : 0, ar.photo ? AR_PHOTO / 2 : 0)) {
        int h = ar.home;
        grid_free(&ar.g);
        navigator_back();
        return h ? pod_home_open(h) : -1;
    }
    if (ar.photo) {
        grid_shape(&ar.g, AR_PHOTO, AR_PHOTO / 2,
                   1); /* the corners cut in the alpha: the pressed row's fill shows behind the circle */
        ar.g.person = 1; /* a portrait picture is cut from its top third, as the artist cache cuts it */
    }
    if (vs_bind(
            &ar.vs, ar.win, ar_on_item, ar_on_scrim,
            ar.cls == CLASS_ARTISTS && !ar.src
                ? (1u << 0) | VS_WITH_VIEWS | VS_WITH_SEARCH
                : (1u << 0) |
                      (ar.cls == CLASS_ARTISTS && (ls_caps(ar.src) & LS_CAP_SEARCH)
                           ? VS_WITH_SEARCH
                           : 0))) { /* (Name alone on Genres and Composers; they have no Search scope or Show group) */
        int h = ar.home;
        grid_free(&ar.g);
        navigator_back(); /* an asset that is not ours */
        return h ? pod_home_open(h) : -1;
    }
    if (ar.cls == CLASS_ARTISTS && !ar.src) { /* the long press sheet (an asset without it: no long press) */
        rowmenu_bind_queue(&ar.rm, ar.win);
        ar.rm_label = widget_lookup(ar.win, "rm_label2", 1);
        ar.rm_icon = widget_lookup(ar.win, "rm_icon2", 1);
    }
    ar.rev = set_read(ar_sort_file(), '0') == 'a';
    az_make_disc(&ar.al);
    ar.chev = m1_make_chevron();
    ar.noscroll = grid_scroll_bind(ar.sv, ar_on_scroll, ar.title, &ar.title_on);
    widget_on(ar.win, EVT_WINDOW_TO_BG, ar_on_bg, (void *)0);
    ar.epoch = ap_epoch();
    widget_on(ar.win, EVT_WINDOW_TO_FG, ar_on_fg, (void *)0);
    widget_on(ar.view, EVT_POINTER_DOWN, ar_on_down, (void *)0);
    widget_on(ar.view, EVT_POINTER_MOVE, ar_on_move, (void *)0);
    widget_on(ar.view, EVT_POINTER_UP, ar_on_up, (void *)0);
    widget_on(ar.view, EVT_POINTER_ABORT, ar_on_abort, (void *)0);
    widget_on(ar.view, EVT_AFTER_PAINT, ar_on_paint, (void *)0);
    az_bind_rail(&ar.al, ar_on_rail, ar_on_rail_paint);
    ar_mode_show();
    ar_load(0);
    if (ar.src && ar.src->gen) ar.gen_timer = timer_add(ar_on_gen, (void *)0, LS_GEN_MS);
    return 0;
}

int artists_open(int home) { return ar_open_page(home, (const lib_src_t *)0); }

/* The same Artists page from a library source (src->list(LS_ARTISTS)): NULL or &lib_stock is artists_open(0). A non-stock page has Name order alone on its card (no Show group,
 * no library Search), re-reads when src->gen moves, and an artist's tap calls albums_open_src. */
int artists_open_src(const lib_src_t *src) {
    return ar_open_page(0, src && src != &lib_stock ? src : (const lib_src_t *)0);
}
