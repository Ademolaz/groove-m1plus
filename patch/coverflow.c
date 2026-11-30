/* M1+ Music Cover Flow: the stock Local Music albums as a cover carousel inside demo.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * After the design of q2-pod's Cover Flow (https://github.com/DiamondBond/q2-pod). The depth renderer
 * (pose/project/unproject/column/draw_cover/coverflow_render, after Rockbox PictureFlow), the
 * thumbnail-cache design (one pthread, free-space guard, empty-file "no art" marker, ART_NEAR window)
 * and the texture-ring bookkeeping follow its design; everything that touches the device -- the
 * stock queries, the art calls, the page, its layout and its touch handling -- is written for the
 * M1 Plus, which has a touchscreen and no scroll wheel, so the wheel-only parts of q2-pod
 * (keys 172/173, ringnav, scrub) are gone; a transparent touch layer of the page's own drives the
 * shelf (drag, fling, snap, tap by x): its own position in depth mode, a stock slide_menu in the flat fallback.
 *
 * No stock function is hooked. The page is opened from a row of the M1+ Music menu (the library's
 * albums) or from a row of the M1+ Music Artists list (one artist's
 * albums, coverflow_artist: q2-pod's ARTIST_ALBUMS scope, with the stock "All songs" row as its All
 * albums card), and everything here is reached only from that page's own widgets, timers and its
 * one worker thread. A tap on the centre cover opens our album page (open_album; the stock page when it does not open).
 *
 * The shelf is the 168 px one (offsets.inc: 276 px frame, DRAG_PX 108); the cache files carry
 * their size (<key>-168.jpg). The captions are hscroll_labels in the asset (tools/pod_ui.py). With
 * CF_HOST the renderer alone is built for the host (test/coverflow.py). docs/architecture.md.
 */
#include "offsets.inc"
#include "entries.h"
#include "artsplit.h"

#include "coverflow.h" /* CF_ONE, CF_REACH, CF_RING, cfg_t, coverflow_render */
#define CF_WANTED (CF_RING + 1) /* the covers the loader keeps decoded: the ring and the next one ahead */
#define CF_SLOTS (CF_WANTED + 1) /* texture slots: those and one left behind, for a reversal */
#define CF_TEXELS (ART_SIZE * ART_SIZE)
#define CF_MAXW CFL_W /* the most columns a shelf has: the per-column spans below */

#ifdef CF_HOST
#include <stdlib.h>
#include <string.h>
#else
#include "stock.h"
#include "i18n.h"
#include "home.h"
#endif
#include "covercache.h"
#include "viewsort.h"
#include "search.h"
#include "songops.h"
#include "nextalbum.h"
#include "common.h"
#include "fnv.h"

/* patch/songs.c: our Songs page on all the artist's (or composer's: scope CLASS_COMPOSERS) songs; -1 when it did not open */

/* ===========================================================================
 * The depth renderer (q2-pod, after Rockbox PictureFlow). All integer: 16.16 turns and
 * rotations, geometry in 1/16 px, row spans in 1/256 px. Built on the host too (test/coverflow.py).
 */

/* cos and sin of 0 to 90 degrees in 3.75 degree steps, 16.16 (a shelf turns its side covers cfg_t.turn steps) */
static const int cf_cos[25] = {65536, 65396, 64975, 64277, 63303, 62058, 60547, 58777, 56756,
                               54491, 51993, 49273, 46341, 43211, 39896, 36410, 32768, 28986,
                               25080, 21066, 16962, 12785, 8554,  4286,  0};
static const int cf_sin[25] = {0,     4286,  8554,  12785, 16962, 21066, 25080, 28986, 32768,
                               36410, 39896, 43211, 46341, 49273, 51993, 54491, 56756, 58777,
                               60547, 62058, 63303, 64277, 64975, 65396, 65536};

#define CF_GO_FADE 64 /* coverflow_morph: the first quarter fades the side covers, the rest moves the centre cover */
#define CF_GO_SLIDE 160 /* coverflow_morph back: in the last 5/8 the side covers slide in from the edges, easing out */
#define CF_GO_SLIDE_FROM (7 * CF_ONE / 2) /* from this many albums further out (past the shelf's fade) */
#define CF_TURN_IN_NEAR 150 /* coverflow_turn_in: the near edge starts this % of its height, close to the eye */

/* cfg_t (a shelf's geometry) is in coverflow.h. */
const cfg_t cf_portrait = {CF_VIEW_W,  CF_VIEW_H, CF_CX,   CF_TOP, ART_SIZE, CF_EYE, CF_X1, CF_XS, CF_Z1, CF_ZS,
                           CF_REFLECT, 0,         CF_TURN, 0,      0,        0,      0,     0,     0};
const cfg_t cf_land = {CFL_W,      CFL_H, CFL_CX,  CFL_TOP, ART_SIZE, CF_EYE, CFL_X1, CFL_XS, CF_Z1, CF_ZS,
                       CF_REFLECT, 1,     CF_TURN, 0,       0,        0,      0,      0,      0};

/* A right-hand cover t (16.16, >= 0) from the visual position: centre xc and depth zc (1/16 px),
 * rotation c, s (16.16) and brightness (of 256). Left covers mirror it. */
typedef struct {
    int xc, zc, c, s, bright;
} pose_t;

static void pose(const cfg_t *g, int t, pose_t *p) {
    int x1 = g->x1, a = (t < CF_ONE ? t : CF_ONE) * g->turn, i, f;
    a -= a * g->fold >> 8; /* folded, the covers turn back towards facing front */
    if (t < CF_ONE) {
        /* xc = A t + B t^2: x1 at t = 1, arriving at the stack's xs slope, and quick at
         * first, so the covers turning in and out mid-step keep clear of each other. */
        int sq = (int)((unsigned)t * (unsigned)t >> 16);
        p->xc = (16 * (2 * x1 - g->xs) * t + 16 * (g->xs - x1) * sq) >> 16;
        p->zc = 16 * g->z1 * t >> 16;
        p->bright = 256 - ((256 - CF_BRIGHT1) * t >> 16);
    } else {
        int e = t - CF_ONE;
        p->xc = 16 * x1 + (16 * g->xs * e >> 16);
        p->zc = 16 * g->z1 + (16 * g->zs * e >> 16);
        p->bright = e < CF_ONE       ? CF_BRIGHT1 - ((CF_BRIGHT1 - CF_BRIGHT2) * e >> 16)
                    : e < 2 * CF_ONE ? CF_BRIGHT2 * (2 * CF_ONE - e) >> 16
                                     : 0;
    }
    if (g->tail) /* the iPod page's longer shelf: a light dim to g->tail at three out, gone by 3.5 */
        p->bright = t < 3 * CF_ONE       ? 256 - (int)((256 - g->tail) * (unsigned)t / (3 * CF_ONE))
                    : t < 7 * CF_ONE / 2 ? g->tail * (7 * CF_ONE - 2 * t) >> 16
                                         : 0;
    if (g->fold > 0) { /* folded: a flat deck, every cover g->spread apart at depth g->deck, the centre no different */
        int xf = 16 * g->spread * (t >> 4) >> 12;
        p->xc += (xf - p->xc) * g->fold >> 8;
        p->zc += (16 * g->deck - p->zc) * g->fold >> 8;
    }
    i = a >> 16, f = a >> 4 & 4095;
    p->c = cf_cos[i] + (i < g->turn ? (cf_cos[i + 1] - cf_cos[i]) * f >> 12 : 0);
    p->s = cf_sin[i] + (i < g->turn ? (cf_sin[i + 1] - cf_sin[i]) * f >> 12 : 0);
}

/* Screen x (1/16 px right of the centre line) of the cover point u (1/16 px from its middle). */
static int project(const cfg_t *g, const pose_t *p, int u) {
    int eye = 16 * g->eye;
    return (p->xc + (u * p->c >> 16)) * eye / (eye + p->zc - (u * p->s >> 16));
}

/* The cover point under screen x dx (1/16 px right of the centre line), the inverse of project;
 * 0 when the column misses the cover. *h gets the cover's projected height there (1/256 px). */
static int unproject(const cfg_t *g, const pose_t *p, int dx, int *u, int *h) {
    int eye = 16 * g->eye, half = 8 * g->art, den = (eye * p->c + dx * p->s) >> 16;
    if (den <= 0) return 0;
    *u = (dx * (eye + p->zc) - eye * p->xc) / den;
    if (*u < -half || *u >= half) return 0;
    *h = g->art * 256 * eye / (eye + p->zc - (*u * p->s >> 16));
    return 1;
}

#define HOT static inline __attribute__((always_inline)) /* -Oz would call these per pixel */

/* p scaled by b (of 256), per 8-bit channel; alpha is left 0. */
HOT unsigned shade(unsigned p, unsigned b) {
    return ((p & 0xff00ffu) * b >> 8 & 0xff00ffu) | ((p & 0xff00u) * b >> 8 & 0xff00u);
}

/* The frame being drawn, nearest cover first: each pixel's alpha byte holds the coverage so far
 * (255 opaque), and a layer only fills what is left, which composites as drawing back to front
 * would. Per column, rows solid_top to solid_bottom are known opaque and skipped outright. */
typedef struct {
    const cfg_t *g;
    unsigned *d; /* the logical (0, 0) pixel */
    int cs, rs; /* pixels from one logical column / row to the next: 1 and pitch, or pitch and -1 */
    short solid_top[CF_MAXW], solid_bottom[CF_MAXW];
} shelf_t;

/* colour (alpha ignored) under what is already at px, covering cov (of 256) of the pixel */
HOT void put(unsigned *px, unsigned colour, unsigned cov) {
    unsigned a = *px >> 24, have = a + (a >> 7), w = cov * (256 - have) >> 8;
    if (!a && cov == 256) {
        *px = colour | 0xff000000u;
        return;
    }
    if (!w) return;
    have += w;
    *px = ((*px & 0xffffffu) + shade(colour, w)) | (have > 255 ? 255u : have) << 24;
}

/* One texture column (texels ART_SIZE apart) h high (1/256 px) on the horizon at frame column col,
 * its partial end rows by coverage, then its reflection fading out below. */
static void column(shelf_t *f, int col, const unsigned *tex, int h, int bright) {
    if (h < 16) return;
    const cfg_t *g = f->g;
    unsigned *d = f->d + col * f->cs;
    int top = 256 * (g->top + g->art / 2) - h / 2, bottom = top + h, step = (ART_SIZE << 20) / (h >> 4);
    int solid_top = f->solid_top[col], solid_bottom = f->solid_bottom[col];
    int y = top >> 8, end = (bottom + 255) >> 8, last = end < g->h ? end : g->h;
    int first = y, final = end - 1; /* the rows the edges cross */
    int v = (((y << 8) + 128 - top) >> 4) * step >> 4, pitch = f->rs; /* v: 16.16 texel row */
    unsigned *px,
        haze = shade(g->bg, 256 - (unsigned)bright); /* the fade: towards black, or towards bg (still opaque) */
    if (y < 0) v -= y * step, y = 0;
    px = d + y * pitch;
    while (y < last) {
        int run;
        if (y >= solid_top && y < solid_bottom) {
            int skip = solid_bottom - y;
            v += skip * step, px += skip * pitch, y = solid_bottom;
            continue;
        }
        run = y < solid_top && solid_top < last ? solid_top : last; /* up to the opaque span */
        for (; y < run; ++y, v += step, px += pitch) {
            int row = v < 0 ? 0 : v >> 16 >= ART_SIZE ? ART_SIZE - 1 : v >> 16;
            unsigned cov = 256;
            if (y == first || y == final) {
                int from = y << 8 > top ? y << 8 : top, to = (y + 1) << 8 < bottom ? (y + 1) << 8 : bottom;
                cov = (unsigned)(to - from);
            }
            put(px, shade(tex[row * ART_SIZE], (unsigned)bright) + haze, cov);
        }
    }
    /* The reflection starts where the body ends, sharing the row the body only partly covers. */
    {
        int reflect = h * g->reflect / g->art, stop = (bottom + reflect + 255) >> 8;
        int fade = reflect > 0 ? (256 << 16) / reflect : 0; /* fading per 1/256 px, 16.16 */
        unsigned dim = (unsigned)bright * CF_REFLECT_TOP >> 8;
        int s0, s1;
        if (stop > g->h) stop = g->h;
        for (y = bottom >> 8, px = d + y * pitch; reflect && y < stop; ++y, px += pitch) {
            int from = y << 8 > bottom ? y << 8 : bottom, dist = ((from + ((y + 1) << 8)) >> 1) - bottom, mirrored, row;
            unsigned cov;
            if (dist >= reflect) break;
            if (y < 0 || (y >= solid_top && y < solid_bottom)) continue;
            mirrored = dist * step >> 8 >> 16; /* texel rows up from the bottom edge */
            row = ART_SIZE - 1 - (mirrored >= ART_SIZE ? ART_SIZE - 1 : mirrored);
            cov = (unsigned)(((y + 1) << 8) - from) * (256u - (unsigned)(dist * fade >> 16)) >> 8;
            if (g->bg)
                put(px, tex[row * ART_SIZE], cov * dim >> 8);
            else
                put(px, shade(tex[row * ART_SIZE], dim), cov);
        }
        /* The rows this body covers whole are opaque now: join them to the known span, or keep
         * the longer of the two. */
        s0 = (top + 255) >> 8, s1 = bottom >> 8;
        s0 = s0 < 0 ? 0 : s0, s1 = s1 > g->h ? g->h : s1;
        if (s1 <= s0) return;
        if (solid_bottom > solid_top && s0 <= solid_bottom && s1 >= solid_top) {
            s0 = s0 < solid_top ? s0 : solid_top;
            s1 = s1 > solid_bottom ? s1 : solid_bottom;
        } else if (s1 - s0 <= solid_bottom - solid_top)
            return;
        f->solid_top[col] = (short)s0, f->solid_bottom[col] = (short)s1;
    }
}

/* The cover t (16.16, signed) turns from the visual position, under what is drawn. dim (0 .. 256) scales brightness. */
static void draw_cover(shelf_t *f, int t, const unsigned *tex, int dim) {
    pose_t p;
    int side = t < 0 ? -1 : 1, a, b, lo, hi, v, bright;
    const cfg_t *g = f->g;
    int half = 8 * g->art;
    pose(g, t * side, &p);
    bright = p.bright * dim >> 8;
    if (bright <= 0 || !tex) return;
    a = project(g, &p, -half), b = project(g, &p, half);
    lo = (16 * g->cx + (a < b ? a : b)) >> 4, hi = (16 * g->cx + (a < b ? b : a)) >> 4;
    for (v = lo; v <= hi; ++v) { /* v: the column as if the cover were on the right */
        int col = side > 0 ? v : 2 * g->cx - 1 - v, u, h, k;
        if (col < 0 || col >= g->w || !unproject(g, &p, (2 * v + 1 - 2 * g->cx) * 8, &u, &h)) continue;
        k = (u + half) * ART_SIZE / (16 * g->art); /* the texture column under that point */
        if (k < 0) k = 0;
        if (k >= ART_SIZE) k = ART_SIZE - 1;
        column(f, col, tex + (side > 0 ? k : ART_SIZE - 1 - k), h, bright);
    }
}

/* The ring slot of the k-th nearest pair's nearer (i 0) or farther (i 1) cover at frac: the side
 * the position is moving away from is farther. */
static int slot(int frac, int k, int i) { return (i == 0) == (frac < 0) ? CF_REACH - k : CF_REACH + k; }

static void finish_bg(const cfg_t *g, unsigned *d, int pitch) {
    int x, y, pw = g->rot ? g->h : g->w, ph = g->rot ? g->w : g->h;
    for (y = 0; y < ph; ++y) { /* over black, or over g->bg: what the covers do not cover of each pixel */
        unsigned *p = d + y * pitch;
        x = pw;
        if (g->bg) do {
                unsigned a = *p >> 24, have = a + (a >> 7);
                *p = ((*p & 0xffffffu) + shade(g->bg, 256 - have)) | 0xff000000u;
                ++p;
            } while (--x);
        else
            do *p++ |= 0xff000000u;
            while (--x);
    }
}

/* The shelf at frac (16.16, -CF_ONE/2 to under CF_ONE/2) past its centre cover: ring[j] is the
 * texture of the cover j - CF_REACH from the centre, or 0 to leave it out. Nearest first; nearer
 * covers and their reflections overlap farther ones. The bitmap d (pitch pixels a line) holds the
 * whole frame: g->w x g->h, or for a rotated shelf g->h wide and g->w high, where the logical
 * (x, y) lands at physical (g->h - 1 - y, x) and the renderer simply walks columns down the bitmap
 * and rows leftwards, so the turn costs no copy and no second bitmap. */
void coverflow_render(const cfg_t *g, unsigned *d, int pitch, int frac, const unsigned *const ring[CF_RING]) {
    shelf_t f;
    int x, y, k, i, pw = g->rot ? g->h : g->w, ph = g->rot ? g->w : g->h;
    f.g = g;
    f.d = g->rot ? d + (g->h - 1) : d;
    f.cs = g->rot ? pitch : 1, f.rs = g->rot ? -1 : pitch;
    for (x = 0; x < g->w; ++x) f.solid_top[x] = f.solid_bottom[x] = 0;
    for (y = 0; y < ph; ++y) memset(d + y * pitch, 0, pw * 4);
    if (g->fold >= 192 && g->dir) /* the deck: the covers coming in (g->dir's side) lie over the ones before them */
        for (k = 0; k < CF_RING; ++k) {
            int j = g->dir > 0 ? CF_RING - 1 - k : k;
            draw_cover(&f, (j - CF_REACH) * CF_ONE - frac, ring[j], 256);
        }
    else
        for (k = 0; k <= CF_REACH; ++k)
            for (i = 0; i < (k ? 2 : 1); ++i) {
                int j = slot(frac, k, i);
                draw_cover(&f, (j - CF_REACH) * CF_ONE - frac, ring[j], 256);
            }
    finish_bg(g, d, pitch);
}

/* One cover as ip_tilt draws Now Playing's (patch/ipod.c): its edges at columns l and r, h0 and h1 px tall, centred on
 * row cy, every column's height linear in x and its texture column the perspective one, its reflection reflect px under
 * a cover of the shelf's art size. */
static void tilted(shelf_t *f, cfg_t *fg, const unsigned *tex, int l, int r, int h0, int h1, int cy, int reflect) {
    int x, k;
    fg->top = cy - fg->art / 2; /* column() centres on top + art / 2 */
    fg->reflect = reflect;
    if (!tex || r <= l) return;
    for (x = l < 0 ? 0 : l; x < r && x < fg->w; ++x) {
        int t = ((2 * (x - l) + 1) << 11) / (r - l);
        int q = (int)(((unsigned)t * (unsigned)h1 << 12) / (unsigned)(h0 * 4096 - (h0 - h1) * t));
        k = q * ART_SIZE >> 12;
        column(f, x, tex + (k < ART_SIZE ? k : ART_SIZE - 1), (h0 << 8) - (((h0 - h1) << 8) * t >> 12), 256);
    }
}

/* The centre cover going to Now Playing's turned cover (patch/ipod.c ip_tilt), u 0 (the shelf at rest) .. 256:
 * until CF_GO_FADE the side covers fade out where they are, then the centre cover's near (left) and far edges
 * travel (smoothstep) to columns xl and xr, hl and hr px tall, centred on row cy (logical frame rows), its texture
 * columns in perspective and its reflection shortening to reflect. At u 0 it is the shelf's own frame at frac 0.
 * back (the way back, u falling): instead of fading in, the side covers slide in from both edges in the last
 * CF_GO_SLIDE, as a shelf, each from CF_GO_SLIDE_FROM albums further out, easing out. */
void coverflow_morph(const cfg_t *g, unsigned *d, int pitch, int u, const unsigned *const ring[CF_RING], int xl, int xr,
                     int hl, int hr, int cy, int reflect, int back) {
    shelf_t f;
    cfg_t fg = *g;
    int x, y, k, i, m, cy0 = g->top + g->art / 2, dim, off = 0;
    f.g = &fg;
    f.d = d;
    f.cs = 1, f.rs = pitch;
    for (x = 0; x < g->w; ++x) f.solid_top[x] = f.solid_bottom[x] = 0;
    for (y = 0; y < g->h; ++y) memset(d + y * pitch, 0, g->w * 4);
    u = u < 0 ? 0 : u > 256 ? 256 : u;
    dim = u < CF_GO_FADE ? 256 - u * 256 / CF_GO_FADE : 0;
    if (back) {
        int s = u < CF_GO_SLIDE ? u * 256 / CF_GO_SLIDE : 256;
        dim = s < 256 ? 256 : 0,
        off = (int)((long long)CF_GO_SLIDE_FROM * (s * s) >> 16); /* quick in, slowing to rest */
    }
    m = u <= CF_GO_FADE ? 0 : (u - CF_GO_FADE) * 256 / (256 - CF_GO_FADE);
    m = m * m * (768 - 2 * m) >> 16; /* smoothstep 0 .. 256 */
    fg.fold = 0;
    tilted(&f, &fg, ring[CF_REACH], g->cx - g->art / 2 + ((xl - (g->cx - g->art / 2)) * m >> 8),
           g->cx + g->art / 2 + ((xr - (g->cx + g->art / 2)) * m >> 8), g->art + ((hl - g->art) * m >> 8),
           g->art + ((hr - g->art) * m >> 8), cy0 + ((cy - cy0) * m >> 8),
           g->reflect + ((reflect * g->art / (hl > 0 ? hl : 1) - g->reflect) * m >> 8));
    f.g = g; /* the side covers stay on the shelf, fading (or sliding in) */
    for (k = 1; dim && k <= CF_REACH; ++k)
        for (i = 0; i < 2; ++i) {
            int j = i ? CF_REACH + k : CF_REACH - k;
            draw_cover(&f, (j - CF_REACH) * CF_ONE + (i ? off : -off), ring[j], dim);
        }
    finish_bg(g, d, pitch);
}

/* The second half of the card's flip when a track plays from it: the album's cover turns in from edge-on (at column
 * xs, its near edge CF_TURN_IN_NEAR % of hl) to Now Playing's turned cover (as coverflow_morph's end), u 0 .. 256,
 * while the side covers left behind the card fade out (the first half). */
void coverflow_turn_in(const cfg_t *g, unsigned *d, int pitch, int u, const unsigned *const ring[CF_RING], int xs,
                       int xl, int xr, int hl, int hr, int cy, int reflect) {
    shelf_t f;
    cfg_t fg = *g;
    int x, y, m, k, i, dim;
    f.g = &fg;
    f.d = d;
    f.cs = 1, f.rs = pitch;
    for (x = 0; x < g->w; ++x) f.solid_top[x] = f.solid_bottom[x] = 0;
    for (y = 0; y < g->h; ++y) memset(d + y * pitch, 0, g->w * 4);
    u = u < 0 ? 0 : u > 256 ? 256 : u;
    m = 256 - u, m = 256 - (m * m >> 8); /* ease out: quick from edge-on, settling into place */
    fg.fold = 0;
    tilted(&f, &fg, ring[CF_REACH], xs + ((xl - xs) * m >> 8), xs + ((xr - xs) * m >> 8),
           hl * CF_TURN_IN_NEAR / 100 + ((hl - hl * CF_TURN_IN_NEAR / 100) * m >> 8), hr, cy,
           reflect * g->art / (hl > 0 ? hl : 1));
    dim = u < 128 ? 256 - u * 2 : 0; /* the side covers left behind the card fade out as it turns in */
    f.g = g;
    for (k = 1; dim && k <= CF_REACH; ++k)
        for (i = 0; i < 2; ++i) {
            int j = i ? CF_REACH + k : CF_REACH - k;
            draw_cover(&f, (j - CF_REACH) * CF_ONE, ring[j], dim);
        }
    finish_bg(g, d, pitch);
}

/* Sky-blue gloss header colour at row ry of card_hdr (r | g << 8 | b << 16, matching the iPod classic Cover Flow card). */
static unsigned card_hdr_col(int ry, int card_hdr) {
    int h = card_hdr > 2 ? card_hdr - 2 : 1, t = ry > 0 ? ry - 1 : 0;
    int r = 0x5a + (0x96 - 0x5a) * t / h;
    int g = 0xae + (0xd1 - 0xae) * t / h;
    int b = 0xe4 + (0xf6 - 0xe4) * t / h;
    if (ry <= 1) return 0xe8bb74u;
    return (unsigned)(r | g << 8 | b << 16);
}

/* One column of the flipped back tracklist card: the card's own picture (face: card_w x card_h, the settled card's pixels with its text)
 * or, with no face, a sketch of it (sky-blue glossy header, white track area and blue selection bar). */
static void card_column(shelf_t *f, int col, int cy, int h, int rx, int card_w, int card_h, int card_hdr, int card_rows,
                        int sel_row, int bright, const unsigned *face) {
    const cfg_t *g = f->g;
    unsigned *d, *px;
    int top, bottom, step, y, end, last, first, final, v, pitch = f->rs, s0, s1;
    int border_x = rx == 0 || rx == card_w - 1, list_h = card_h - card_hdr - 1;
    if (h < 16) return;
    d = f->d + col * f->cs;
    top = 256 * cy - h / 2, bottom = top + h, step = (card_h << 20) / (h >> 4);
    y = top >> 8, end = (bottom + 255) >> 8, last = end < g->h ? end : g->h;
    first = y, final = end - 1;
    v = (((y << 8) + 128 - top) >> 4) * step >> 4;
    if (y < 0) v -= y * step, y = 0;
    for (px = d + y * pitch; y < last; ++y, v += step, px += pitch) {
        int ry = v < 0 ? 0 : v >> 16 >= card_h ? card_h - 1 : v >> 16;
        unsigned cov = 256, c;
        if (y == first || y == final) {
            int from = y << 8 > top ? y << 8 : top, to = (y + 1) << 8 < bottom ? (y + 1) << 8 : bottom;
            cov = (unsigned)(to - from);
        }
        if (face)
            c = face[ry * card_w + rx] & 0xffffffu;
        else if (ry == 0 || (border_x && ry <= card_hdr))
            c = 0xb8976bu;
        else if (border_x)
            c = 0xd4cec8u;
        else if (ry == card_hdr)
            c = 0xbc9252u;
        else if (ry < card_hdr)
            c = ry >= 9 && ry <= 14 && rx >= 10 && rx < card_w * 3 / 5 ? 0xf8f8f8u
                : ry >= 25 && ry <= 28 && rx >= 10 && rx < card_w / 2  ? 0xf4ece2u
                                                                       : card_hdr_col(ry, card_hdr);
        else {
            int rel = ry - card_hdr - 1;
            int ri = list_h > 0 && card_rows > 0 ? rel * card_rows / list_h : 0;
            if (ri == sel_row) {
                int r0 = ri * list_h / card_rows, r1 = (ri + 1) * list_h / card_rows;
                c = rel == r0 ? 0xf8dd9au : rel == r1 - 1 ? 0x814f15u : 0xdc972cu;
            } else
                c = 0xffffffu;
        }
        put(px, shade(c, (unsigned)bright), cov);
    }
    s0 = (top + 255) >> 8, s1 = bottom >> 8;
    s0 = s0 < 0 ? 0 : s0, s1 = s1 > g->h ? g->h : s1;
    if (s1 > s0) f->solid_top[col] = (short)s0, f->solid_bottom[col] = (short)s1;
}

void coverflow_flip(const cfg_t *g, unsigned *d, int pitch, int u, const unsigned *const ring[CF_RING], int card_y,
                    int card_w, int card_h, int card_hdr, int card_rows, int sel_row, int axis, int spin,
                    const unsigned *face) {
    shelf_t f;
    cfg_t fg = *g;
    int x, y, w, h, cy0, cy1, cy, ang, ai, af, c, s, bright, eye, half_w, a, b, lo, hi, col, k, i;
    pose_t p;
    f.g = &fg;
    f.d = d;
    f.cs = 1, f.rs = pitch;
    for (x = 0; x < g->w; ++x) f.solid_top[x] = f.solid_bottom[x] = 0;
    for (y = 0; y < g->h; ++y) memset(d + y * pitch, 0, g->w * 4);
    if (u < 1) u = 1;
    if (u > 256) u = 256;
    if (u < 256) {
        w = g->art + ((card_w - g->art) * u >> 8);
        h = (g->art + ((card_h - g->art) * u >> 8)) & ~1;
        cy0 = g->top + g->art / 2, cy1 = card_y + card_h / 2;
        cy = cy0 + ((cy1 - cy0) * u >> 8);
        ang = (u < 128 ? u : 256 - u) * 24 << 9; /* 0 .. 24 (90 deg) in 16.16 */
        ai = ang >> 16, af = ang >> 4 & 4095;
        if (ai >= 24)
            c = 0, s = CF_ONE;
        else {
            c = cf_cos[ai] + ((cf_cos[ai + 1] - cf_cos[ai]) * af >> 12);
            s = cf_sin[ai] + ((cf_sin[ai + 1] - cf_sin[ai]) * af >> 12);
        }
        if (u >= 128) s = -s; /* keep turning the same way past 90 degrees */
        s *= spin;
        bright = 216 + (40 * c >> 16);
        if (c > 256) {
            int abs_s = s < 0 ? -s : s;
            int z_flip = 16 * (((w * abs_s) >> 16) / 3); /* slight Z pull-back mid-spin so corners stay inside */
            p.xc = 0, p.zc = z_flip, p.c = c, p.s = s, p.bright = bright;
            eye = 16 * g->eye, half_w = 8 * w;
            a = project(g, &p, -half_w), b = project(g, &p, half_w);
            lo = (16 * axis + (a < b ? a : b)) >> 4, hi = (16 * axis + (a < b ? b : a)) >> 4;
            if (lo < 0) lo = 0;
            if (hi >= g->w) hi = g->w - 1;
            fg.top = cy - h / 2, fg.art = h;
            fg.reflect = u < 96 ? g->reflect * (96 - u) / 96 : 0;
            for (col = lo; col <= hi; ++col) {
                int dx = (2 * col + 1 - 2 * axis) * 8, den = (eye * c + dx * s) >> 16, upt, ph_col;
                if (den <= 0) continue;
                upt = (dx * (eye + z_flip)) / den;
                if (upt < -half_w || upt >= half_w) continue;
                ph_col = h * 256 * eye / (eye + z_flip - (upt * s >> 16));
                if (u < 128) {
                    int tc = (upt + half_w) * ART_SIZE / (16 * w);
                    if (tc < 0) tc = 0;
                    if (tc >= ART_SIZE) tc = ART_SIZE - 1;
                    if (ring[CF_REACH]) column(&f, col, ring[CF_REACH] + tc, ph_col, bright);
                } else {
                    int rx = (upt + half_w) * card_w / (16 * w);
                    if (rx < 0) rx = 0;
                    if (rx >= card_w) rx = card_w - 1;
                    card_column(&f, col, cy, ph_col, rx, card_w, card_h, card_hdr, card_rows, sel_row, bright, face);
                }
            }
        }
    }
    /* Side covers stay where they are behind the floating card. */
    fg = *g;
    fg.fold = 0;
    for (k = 1; k <= CF_REACH; ++k)
        for (i = 0; i < 2; ++i) {
            int j = i ? CF_REACH + k : CF_REACH - k;
            draw_cover(&f, (j - CF_REACH) * CF_ONE, ring[j], 256);
        }
    finish_bg(g, d, pitch);
}

#ifndef CF_HOST
/* ===========================================================================
 * The page. UI thread only, except the worker thread marked below.
 */

#define POSITION_FILE \
    CARD_DIR "/coverflow-position" /* the centre album's key (8 hex digits), so a reboot opens on it */
#define ART_NEAR 3 /* flat fallback: real art only this many covers either side */
#define PLACEHOLDER "p_default" /* the 254 px no-cover tile (mod_icons nocover), Now Playing's too */
#define POLL_MS 250
#define LOAD_MS 1 /* the texture loader: one decode per main-loop turn, input in between */
#define MAX_ALBUMS 4000 /* the job array and the slide_menu's children are bounded */
#define CF_SAMPLES 8 /* pointer samples kept for the fling velocity */

enum { CF_COVERS, CF_PREPARING }; /* CF_COVERS is 0: a zeroed cf is on it */
enum { ARTIST_ALBUMS = 1 }; /* cf.scoped, as q2-pod's */

static struct {
    void *win, *covers, *slide, *name, *artist, *status, *cancel;
    void *
        songs; /* btn_songs, the artist page's other button: our Songs page on the artist (hidden unless the stock list had the All songs row) */
    void *input; /* the transparent touch layer over the covers, the frame's size */
    int land; /* landscape: the frame is the body under the navbar, turned a quarter */
    void *albums; /* our copy of the stock album rows */
    unsigned *
        order; /* the library shelf's display order, as the stock row numbers (cc_album_order; scoped: the same order with Artist as Title, cc_scoped_sort); NULL = stock order */
    unsigned count; /* how many of them are covers (scoped: the card only with two albums) */
    /* Scoped (ARTIST_ALBUMS, else 0): albums holds one artist's album rows as the stock artist
     * page lists them (loadAlbumList 0xf004), the last one the stock "All songs" row, shown as
     * the All albums card; artist_row is a deque holding our copy of that artist's row; keys[i]
     * is album i's cache key, the library album of the same name's, so the covers are the main
     * Cover Flow's files. No saved album: the main Cover Flow's last album is left alone. */
    int scoped;
    unsigned
        scope; /* scoped: the stock class the row came from, CLASS_ARTISTS or CLASS_COMPOSERS (what loadAlbumList takes) */
    void *artist_row;
    unsigned *keys;
    int owns; /* this page holds the shared worker's job set (cc_build_*) */
    unsigned timer;
    unsigned saved_album; /* the centre album's key, kept across opens and reboots */
    int screen, album;
    /* touch: the pointer is down (and grabbed); a horizontal drag has started, from the finger at origin;
     * the press stopped a snap animation; the greatest excursion from the down point (either axis); the
     * offset the press found; the recent samples for the fling velocity (a ring, the newest at sample) */
    int built; /* the covers screen's widgets exist (once per page) */
    int vk_taken; /* 1 from a volume key press this page took until its release */
    int dragging, active, interrupted, reach, down_x, down_y, origin, base_off;
    int sample, samples, sx[CF_SAMPLES], st[CF_SAMPLES];
    /* the snap animation: from and to offsets, its start (time_now_ms) and length, and its timer */
    int snap_from, snap_to, snap_ms;
    unsigned snap_t0, snap_timer;
    /* the main page's "..." card and scrubber (an artist's page has neither): the card (vs.card NULL: no card), the order shown (CC_SORT_*, reversed) and for Year each stock row's year
     * (cc_album_order_years, else NULL); the scrubber's widgets (scrub NULL: none), a finger on it, the playing album's place found when it went down (-1 none), the swell centre its
     * ticks were last painted at, and the bubble's small font (a year) */
    vs_t vs;
    void *more;
    int sort, rev;
    unsigned *years;
    void *scrub, *count_lab, *bubble, *bubble_letter;
    int scrubbing, play_at, scrub_px, bub_small, bar; /* (bar: the Slider setting as scrub_show last read it) */
    /* the bubble's and the counter's text while a finger is down ("" none); landscape draws them into the frame */
    char bub_txt[8], cnt_txt[24];
    /* a finger moving on the scrubber: the x of its last move and the one-shot timer that applies it (0: none waiting) */
    int scrub_want;
    unsigned scrub_timer;
    unsigned scrub_at; /* when the scrubber last moved the shelf (time_now_ms): on_load waits for it to rest */
} cf __attribute__((section(".scratch")));

/* The depth renderer's state: the frame, the textures of the covers around the visual position
 * and the placeholder's. No frame: the flat fallback (stock images on the slide_menu). */
static struct {
    void *frame; /* bitmap_t *, RGBA8888: CF_VIEW_W x CF_VIEW_H, or in landscape the body (CFL_H x CFL_W) */
    unsigned *tex; /* CF_SLOTS texture slots, then the placeholder */
    int album[CF_SLOTS]; /* each slot's album + 1; 0 is empty */
    const unsigned *art[CF_SLOTS]; /* its texture: the slot's own, or the placeholder (the album has no art) */
    int c, frac, drawn; /* the position the frame holds, once drawn */
    unsigned bg; /* and the background it was drawn over (the accent or the background can change under an open page) */
    int dir; /* the way the shelf last went: 1 towards later albums, -1 back */
    int seen; /* the centre album the last paint saw + 1; 0 none yet */
    unsigned load_timer; /* the texture loader's timer (the page's own) */
} fx __attribute__((section(".scratch")));

/* Depth mode's shelf, owned here (no stock widget is laid out as it moves): the committed album and the
 * offset from it, in the slide_menu's xoffset units (CF_VIEW_H a cover, positive towards the previous
 * albums). The flat fallback keeps both in its slide_menu. */
static struct {
    int value, off;
} cfpos __attribute__((section(".scratch")));

/* The whole frame is due for a repaint: the shelf moved or its album changed. AWTK repaints only the dirty
 * rectangles (canvas_begin_frame 0x6447b4 clips the canvas to them, canvas_set_clip_rect), and the stock
 * slide_menu marks only its own rectangle, CF_VIEW_W x CF_VIEW_H, when its xoffset or value changes
 * (slide_menu_set_prop 0x613c94 and slide_menu_set_value 0x613a1c -> widget_invalidate 0x668d9c), which is
 * not the landscape frame: without this only that part of the frame changed on the screen. The touch layer
 * is the frame's size in both modes. */
static void scrub_redraw(void);
static void redraw(void) {
    if (cf.input) widget_invalidate_force(cf.input, (void *)0);
    scrub_redraw(); /* the ticks follow the shelf */
}

static unsigned album_count(void) { return cf.albums ? cf.count : 0; }
static int clamp_i(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }
static void *album_at(unsigned i) { return i < album_count() ? cc_row(cf.albums, cf.order, i) : (void *)0; }

/* The All albums card: the "All songs" row the stock artist query appends (getAlbumByArtist). */
static int is_card(void *r) { return cf.scoped && r && I(r, REC_ID) == ID_ALL_SONGS; }

/* The artist (or composer) has songs: the stock list ended with the All songs row (load_artist keeps cf.albums whole, also when the card is dropped from the
 * shelf); songs_open_artist runs the artist's or the composer's queries (0xf004 / 0xff01 -> 0xff11, 0xf005 / 0xff02 -> 0xff14). */
static int has_songs(void) {
    unsigned n = cf.scoped && cf.albums ? deque_size(cf.albums) : 0;
    return n && I(deque_at(cf.albums, n - 1), REC_ID) == ID_ALL_SONGS;
}

/* Album i's cache key; 0 (the card) has no art. */
static unsigned key_at(unsigned i) {
    void *r = album_at(i);
    if (!r || is_card(r)) return 0;
    return cf.keys ? cf.keys[cf.order ? cf.order[i] : i] : cc_album_key(r); /* (the keys are by stock row) */
}

/* The cache is built by the shared worker (patch/covercache.c, cc_build_*): its thread touches no widget, deque or
 * image manager; this page only polls its counters from its own timer. */
static void stop_timer(void) { m1_timer_stop(&cf.timer); }

/* This page's job set released: a running worker is cancelled (joined if it has finished, else left to exit on its own, cc_build_stop). */
static void build_end(void) {
    if (cf.owns) cc_build_stop();
    cf.owns = 0;
}

static void fx_close(void) {
    m1_timer_stop(&fx.load_timer);
    if (fx.frame) bitmap_destroy(fx.frame);
    free(fx.tex);
    memset(&fx, 0, sizeof fx);
}

/* The page's shelf now: the portrait one, or the landscape one turned a quarter; over a background that is not black (Light's paper, Tinted's washed black) the same over that
 * colour (bg: the covers fade towards it, as on the Pod's white Cover Flow). The colour is the palette's own for the page's black, so the frame has no edge on the page. */
static const cfg_t *shelf(void) {
    static cfg_t lit __attribute__((section(".scratch")));
    const cfg_t *g = cf.land ? &cf_land : &cf_portrait;
    unsigned i, bg = pal_light() ? LIGHT_PAPER * 0x010101u : pal_map(0xff000000u) & 0xffffffu;
    if (!bg) return g;
    for (i = 0; i < sizeof lit / sizeof(int); ++i)
        ((int *)&lit)[i] = ((const int *)g)[i]; /* (a struct copy would call memcpy) */
    lit.bg = bg;
    return &lit;
}

/* An opaque frame bitmap for g: its logical w x h, or h x w when it is turned. */
static void *frame_new(const cfg_t *g) {
    int pw = g->rot ? g->h : g->w, ph = g->rot ? g->w : g->h;
    void *b = bitmap_create_ex(pw, ph, pw * 4, BITMAP_RGBA8888);
    if (b) *(unsigned short *)((char *)b + BITMAP_FLAGS) |= 1; /* OPAQUE: every pixel is */
    return b;
}

/* The frame and every texture at once, or neither: the flat covers then stand in. */
static int fx_open(const cfg_t *g) {
    unsigned *placeholder;
    int i;
    memset(&fx, 0, sizeof fx);
    fx.frame = frame_new(g);
    fx.tex = fx.frame ? calloc((CF_SLOTS + 1) * CF_TEXELS, 4) : (unsigned *)0;
    if (!fx.tex) {
        fx_close();
        return 0;
    }
    placeholder = fx.tex + CF_SLOTS * CF_TEXELS;
    for (i = 0; i < CF_TEXELS; ++i) placeholder[i] = 0xff2b2b2bu; /* until the theme image loads */
    fx.dir = 1;
    return 1;
}

#define PLACE (fx.tex + CF_SLOTS * CF_TEXELS) /* the placeholder texture */

/* ---------------------------------------------------------------------------
 * The shelf's position. Depth mode keeps it in cfpos and stock is not involved: the stock slide_menu
 * lays out every one of its children on each xoffset or value change (slide_menu_set_prop 0x613c94 ->
 * widget_layout_children 0x656d1c, slide_menu_set_value 0x6139fc), O(albums) per drag step, so depth
 * mode has none. The flat fallback's covers are that slide_menu's image children, so it keeps driving
 * the stock widget through its public properties ("value", "xoffset", "h"; no field offset pinned).
 */
static void show_album(void);

static int depth(void) { return fx.frame != (void *)0; }
static int shelf_up(void) { return depth() ? cf.input != (void *)0 : cf.slide != (void *)0; }
static int stride(void) { return depth() ? CF_VIEW_H : widget_get_prop_int(cf.slide, "h", CF_VIEW_H); }
static int offset(void) { return depth() ? cfpos.off : widget_get_prop_int(cf.slide, "xoffset", 0); }
static int value(void) { return depth() ? cfpos.value : widget_get_prop_int(cf.slide, "value", 0); }
static int count(void) { return depth() ? (int)album_count() : (int)widget_count_children(cf.slide); }

static __attribute__((noinline)) void set_offset(int off) {
    if (depth())
        cfpos.off = off;
    else
        widget_set_prop_int(cf.slide, "xoffset", off);
    redraw();
}

/* A new committed album (v differs from value()): the captions follow. */
static __attribute__((noinline)) void set_value(int v) {
    if (!depth()) {
        slide_menu_set_value(cf.slide, v); /* EVT_VALUE_CHANGED -> on_changed -> show_album */
        return;
    }
    cfpos.value = v;
    show_album();
}

static int floor_div(int a, int b) { /* floor division, b > 0 */ return a / b - (a % b < 0); }

/* The visual position from the committed album and the live drag/animation offset. The stock commit
 * is value - round(xoffset / item width), the item width being the slide_menu's height (its delta
 * index @0x612360), so the continuous position is p = value - offset / stride: a positive offset (a
 * drag to the right) walks back towards the previous album. Depth mode keeps the same units. c gets
 * the centre album of n and frac (16.16, -1/2 to under 1/2) how far past it the shelf stands, the
 * renderer's sign. */
static int visual(int n, int *c, int *frac) {
    int s = stride(), d = offset(), q;
    if (n <= 0 || s <= 0) return 0;
    q = floor_div(2 * d + s, 2 * s); /* round(d / s) */
    *c = clamp_i(
        value() - q, 0,
        n - 1); /* the shelf has ends: past one (the overscroll, under half a cover) the end cover stays the centre */
    *frac = ((value() - *c) * s - d) * CF_ONE / s; /* p - c */
    return s;
}

/* ---------------------------------------------------------------------------
 * Textures. Paint uses only what is resident (fx_ring) and never touches a file: the placeholder stands
 * in for a cover not decoded yet, and a page-owned timer (on_load, UI thread: the stock image calls are
 * not known to be thread-safe, so the worker never makes them) decodes one wanted cover per callback,
 * nearest first, then the next one in the direction of travel; the slot reused is the one farthest from
 * the centre that is not wanted, so the cover just left behind survives a reversal. An artist's shelf
 * wants nothing past its ends. Each decode still stalls the UI thread for its length (not measured on
 * the device yet; measure before moving decoding to a worker).
 */
static int around(int c, int k, int n) { /* album c + k of n; -1 past the shelf's ends (every shelf has them) */
    int a = c + k;
    return a >= 0 && a < n ? a : -1;
}

/* The k-th album wanted around c, nearest first: c, then each ring distance ahead of the travel then
 * behind it, then the next one ahead; -1 for none. */
static int wanted(int c, int n, int k) {
    if (k == 0) return around(c, 0, n);
    if (k < CF_RING) return around(c, (k + 1) / 2 * (k & 1 ? fx.dir : -fx.dir), n);
    return k == CF_RING ? around(c, (CF_REACH + 1) * fx.dir, n) : -1;
}

static int resident(int a) { /* the slot holding album a, or -1 */
    int i;
    for (i = 0; i < CF_SLOTS; ++i)
        if (fx.album[i] == a + 1) return i;
    return -1;
}

static int distance(int a, int c) { /* along the shelf */ return m1_abs(a - c); }

/* Album a decoded into a free slot, else into the farthest unwanted one (CF_SLOTS > CF_WANTED: there is one). */
static void fx_load(int a, int c, int n) {
    char url[80];
    const char *file;
    int i, k, far = -1, slot = -1;
    for (i = 0; i < CF_SLOTS; ++i) {
        int b = fx.album[i] - 1, keep = 0, d;
        if (b < 0) {
            slot = i;
            break;
        }
        for (k = 0; k < CF_WANTED; ++k) keep |= wanted(c, n, k) == b;
        d = distance(b, c);
        if (!keep && d > far) far = d, slot = i;
    }
    if (slot < 0) return;
    fx.album[slot] = a + 1;
    file = cc_url(url, key_at((unsigned)a));
    fx.art[slot] = file && cc_decode(cf.win, file, 1, ART_SIZE, 0, fx.tex + slot * CF_TEXELS)
                       ? fx.tex + slot * CF_TEXELS
                       : PLACE; /* no art, or no cache file yet */
}

/* Each ring slot's texture at centre c from what is resident (the placeholder for a cover not decoded
 * yet, 0 past an artist's ends); 1 if a wanted cover is missing. Never loads. */
static int fx_ring(int c, int n, const unsigned *ring[CF_RING]) {
    int j, k, missing = 0;
    for (j = 0; j < CF_RING; ++j) {
        int a = around(c, j - CF_REACH, n), i = a < 0 ? -1 : resident(a);
        ring[j] = a < 0 ? (const unsigned *)0 : i < 0 ? PLACE : fx.art[i];
    }
    for (k = 0; k < CF_WANTED; ++k) {
        int a = wanted(c, n, k);
        if (a >= 0 && resident(a) < 0) missing = 1;
    }
    return missing;
}

/* Up to budget wanted covers decoded at the shelf's current position, the frame redrawn if any came;
 * 1 if more are wanted. */
static int fx_fill(int budget) {
    int c, frac, n = count(), k, done = 0, more = 0;
    if (!depth() || !visual(n, &c, &frac)) return 0;
    for (k = 0; k < CF_WANTED; ++k) {
        int a = wanted(c, n, k);
        if (a < 0 || resident(a) >= 0) continue;
        if (done == budget) {
            more = 1;
            break;
        }
        fx_load(a, c, n);
        ++done;
    }
    if (done) {
        fx.drawn = 0;
        redraw();
    }
    return more;
}

/* One decode per tick. While a finger is on the scrubber the shelf moves album by album with it, and a decode stalls the UI thread (the next move waits for it) for a cover the
 * shelf has usually left by then: the tick waits until the shelf has stayed on one album CF_SCRUB_SETTLE_MS, then the covers come one per tick as at any other time. */
static int on_load(const void *unused) {
    unsigned rest;
    (void)unused;
    fx.load_timer = 0;
    if (cf.screen != CF_COVERS || !shelf_up()) return RET_OK;
    rest = (unsigned)time_now_ms() - cf.scrub_at;
    if (cf.scrubbing && rest < CF_SCRUB_SETTLE_MS) {
        fx.load_timer = timer_add(on_load, (void *)0, CF_SCRUB_SETTLE_MS - rest);
        return RET_OK;
    }
    if (fx_fill(1)) fx.load_timer = timer_add(on_load, (void *)0, LOAD_MS);
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * Landscape's overlay: what the frame carries besides the covers, drawn into the physical bitmap
 * through the same quarter-turn map (logical (x, y) is the pixel at row x, column CFL_H - 1 - y).
 * The captions use the page's font straight from the canvas (widget_prepare_text_style puts the
 * caption label's font and size there; canvas_draw_text @0x645348 reads them the same way): each
 * glyph's 8-bit alpha is blended in turned, positioned as the canvas does, x + glyph.x,
 * y + glyph.y + ascent, advancing by the glyph's advance + 1 (4 for a missing glyph).
 */
#define CAP_MAX 64 /* wide chars kept per caption, the ellipsis included */

typedef struct {
    short x, y;
    unsigned short w, h, advance;
    unsigned char format, pitch;
    const unsigned char *data;
} glyph_t;

/* The physical pixel of the logical (x, y), 0 outside the frame. */
static unsigned *turned(unsigned *d, int pitch, int x, int y) {
    return (unsigned)x < CFL_W && (unsigned)y < CFL_H ? d + x * pitch + (CFL_H - 1 - y) : (unsigned *)0;
}

static int advance(void *font, unsigned size, unsigned ch, glyph_t *g) {
    return font_get_glyph(font, ch, size, g) ? 4 : g->advance + 1;
}

/* The wide string s (len chars) with its line top at y, centred in CFL_CAP_W, cut with an ellipsis
 * when it is wider; colour rgb. */
static void caption(unsigned *d, int pitch, void *canvas, unsigned *s, int len, int y, unsigned rgb) {
    void *font = *(void **)((char *)canvas + CANVAS_FONT);
    unsigned size = *(unsigned short *)((char *)canvas + CANVAS_FONT_SIZE);
    int adv[CAP_MAX], i, w = 0, x, ascent;
    short vm[4];
    glyph_t g;
    if (!font || !len) return;
    for (i = 0; i < len; ++i) w += adv[i] = advance(font, size, s[i], &g);
    if (w > CFL_CAP_W) {
        int ell = advance(font, size, ELLIPSIS, &g);
        for (w = 0, i = 0; i < len && w + adv[i] + ell <= CFL_CAP_W; ++i) w += adv[i];
        s[i] = ELLIPSIS, adv[i] = ell, len = i + 1, w += ell;
    }
    font_get_vmetrics(vm, font, size);
    ascent = vm[0];
    x = (CFL_W - w) / 2;
    for (i = 0; i < len; x += adv[i++]) {
        int r, c;
        if (font_get_glyph(font, s[i], size, &g) || !g.data || g.format != GLYPH_FORMAT_ALPHA) continue;
        for (r = 0; r < g.h; ++r)
            for (c = 0; c < g.w; ++c) {
                unsigned a = g.data[r * g.w + c];
                unsigned *px = a ? turned(d, pitch, x + g.x + c, y + g.y + ascent + r) : (unsigned *)0;
                if (px) *px = m1_mix(*px, rgb, a);
            }
    }
}

/* One caption line from a UTF-8 string, in the label's own size (the canvas takes its style). */
static void caption_line(unsigned *d, int pitch, void *canvas, void *label, const char *text, int y, unsigned rgb) {
    unsigned s[CAP_MAX];
    unsigned n = 0, len = 0;
    while (text[n] && n < 255) ++n;
    widget_prepare_text_style(label, canvas);
    tk_utf8_to_utf16_ex(text, n, s, CAP_MAX - 1);
    s[CAP_MAX - 1] = 0; /* never read past the array, whatever the conversion leaves */
    while (s[len]) ++len;
    caption(d, pitch, canvas, s, (int)len, y, rgb);
}

/* The centre album's two caption lines, in the labels' own sizes and colours (tools/pod_ui.py). */
static void captions_land(unsigned *d, int pitch, void *canvas) {
    void *r = album_at((unsigned)cf.album);
    if (!r) return;
    caption_line(d, pitch, canvas, cf.name, is_card(r) ? TR("All albums") : cc_str(r, REC_ALBUM), CFL_ALBUM_Y,
                 ui_ink(0xffffffffu) & 0xffffffu);
    caption_line(d, pitch, canvas, cf.artist, cc_str(r, REC_ARTIST), CFL_ARTIST_Y, ui_ink(0xffaaaaaau) & 0xffffffu);
}

/* How much of the pixel (x, y) of an n px square with corner radius r is inside it, 0..255: from the distance of the pixel's centre to the corner's circle, in quarter pixels. */
static int round_cover(int x, int y, int n, int r) {
    int dx = 0, dy = 0, d;
    if ((unsigned)x >= (unsigned)n || (unsigned)y >= (unsigned)n) return 0;
    if (x < r)
        dx = 4 * (r - x) - 2;
    else if (x >= n - r)
        dx = 4 * (x - (n - r)) + 2;
    if (y < r)
        dy = 4 * (r - y) - 2;
    else if (y >= n - r)
        dy = 4 * (y - (n - r)) + 2;
    d = (int)m1_isqrt((unsigned)(dx * dx + dy * dy));
    return clamp_i(128 + 64 * (4 * r - d), 0, 255);
}

/* The scrubber's bubble and counter while a finger is on the ticks (text in cf.bub_txt / cf.cnt_txt, set by scrub_labels): the bubble is cf_bubble's square (the A-Z rail's, its
 * fill and rim through the palette) centred on the centre cover with the letter or the year in the label's size, the counter is the line CFL_COUNT_Y in cf_count's size, under the
 * centre cover. The widgets themselves stay hidden: text is drawn into the frame as the captions are. */
static void scrub_land(unsigned *d, int pitch, void *canvas) {
    if (*cf.bub_txt) {
        int n = SG_BUBBLE, x0 = CFL_CX - n / 2, y0 = CFL_TOP + ART_SIZE / 2 - n / 2, x, y;
        int px = cf.bub_small ? SG_BUBBLE_PX_YEAR : SG_BUBBLE_PX;
        unsigned rim = pal_map(0xff3a3a3au) & 0xffffffu, fill = pal_map(0xff262626u) & 0xffffffu;
        for (y = 0; y < n; ++y)
            for (x = 0; x < n; ++x) {
                unsigned *p = turned(d, pitch, x0 + x, y0 + y);
                int o = round_cover(x, y, n, CFL_BUBBLE_R), i = round_cover(x - 1, y - 1, n - 2, CFL_BUBBLE_R - 1);
                if (!p) continue;
                if (o) *p = m1_mix(*p, rim, (unsigned)o);
                if (i) *p = m1_mix(*p, fill, (unsigned)i);
            }
        caption_line(d, pitch, canvas, cf.bubble_letter, cf.bub_txt, y0 + (n - px) / 2,
                     ui_ink(0xffffffffu) & 0xffffffu);
    }
    if (*cf.cnt_txt)
        caption_line(d, pitch, canvas, cf.count_lab, cf.cnt_txt, CFL_COUNT_Y, ui_ink(0xffaaaaaau) & 0xffffffu);
}

/* The touch layer's EVT_AFTER_PAINT: the frame, from resident textures only (an artist's shelf
 * stops at both ends, q2-pod coverflow_bounded: no repeats); missing covers go to the loader. */
static int on_paint(void *ctx, void *e) {
    int c, frac, n, r[4];
    const unsigned *ring[CF_RING];
    void *canvas = e ? *(void **)((char *)e + EVENT_PAINT_CANVAS) : (void *)0;
    const cfg_t *g = shelf();
    (void)ctx;
    if (!canvas || !depth() || cf.screen != CF_COVERS || !shelf_up()) return RET_OK;
    n = count();
    if (!visual(n, &c, &frac)) return RET_OK;
    if (fx.seen && c != fx.seen - 1) fx.dir = c < fx.seen - 1 ? -1 : 1; /* the way it went, for the prefetch */
    fx.seen = c + 1;
    if (fx_ring(c, n, ring) && !fx.load_timer) fx.load_timer = timer_add(on_load, (void *)0, LOAD_MS);
    if (!fx.drawn || c != fx.c || frac != fx.frac || g->bg != fx.bg) {
        unsigned *d = (unsigned *)bitmap_lock_buffer_for_write(fx.frame);
        int pitch = (int)(bitmap_get_line_length(fx.frame) / 4);
        if (!d) return RET_OK;
        coverflow_render(g, d, pitch, frac, ring);
        if (cf.land) {
            captions_land(d, pitch, canvas);
            scrub_land(d, pitch, canvas);
        }
        bitmap_unlock_buffer(fx.frame);
        fx.c = c, fx.frac = frac, fx.bg = g->bg, fx.drawn = 1;
    }
    r[0] = 0, r[1] = 0, r[2] = g->rot ? g->h : g->w, r[3] = g->rot ? g->w : g->h;
    canvas_draw_image(canvas, fx.frame, r, r);
    return RET_OK;
}

/* Flat fallback (no depth frame): the children are stock images, real art only near the centre.
 * The picture is set only when it changes, so a commit costs one property read per child and a
 * file check for the few covers in the window (q2-pod's cover()). */
static void flat_cover(void *img, unsigned i, int near) {
    char url[80];
    const char *want = PLACEHOLDER;
    const char *file = near ? cc_url(url, key_at(i)) : (const char *)0;
    if (file) want = file;
    if (strcmp(widget_get_prop_str(img, "image", ""), want)) image_base_set_image(img, want);
}

/* Album over artist under the covers; the card is All albums over the artist. */
static void captions(void *r) {
    widget_set_text_utf8(cf.name, is_card(r) ? TR("All albums") : cc_str(r, REC_ALBUM));
    widget_set_text_utf8(cf.artist, cc_str(r, REC_ARTIST));
}

static void show_album(void) {
    unsigned n = album_count(), c = (unsigned)value();
    void *r = album_at(c);
    if (!r) return;
    cf.album = (int)c;
    if (!cf.scoped) cf.saved_album = cc_album_key(r);
    captions(r);
    if (cf.land) fx.drawn = 0; /* the captions are part of the frame: draw it again */
    redraw();
    if (!depth()) {
        unsigned i;
        for (i = 0; i < n; ++i) {
            unsigned d = i > c ? i - c : c - i;
            flat_cover(widget_get_child(cf.slide, i), i, d <= ART_NEAR);
        }
    }
}

static int on_changed(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (cf.screen == CF_COVERS) show_album();
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * Touch. A transparent view over the covers takes every pointer event in the frame and drives
 * the shelf through set_offset and set_value, so nothing depends on a stock widget's own drag or
 * on clicks reaching its children. A gesture is a tap
 * while the finger stays within TAP_SLOP of where it went down (both axes, the release included);
 * a horizontal drag starts once the finger is DRAG_START along the carousel and no further across,
 * its travel counted from that threshold (no jump), and then moves the shelf with the finger
 * (DRAG_PX per album); a mostly vertical gesture is neither. A release settles: a drag coasts by
 * the fling (the velocity over the last FLING_WINDOW ms, the release included) and eases to a
 * cover, a press that stopped an animation eases to the nearest cover, and a tap is hit-tested
 * by x: the centre cover opens its album, a side cover is brought to the centre. The easing is
 * by elapsed time (1 - (1 - p)^3 over SNAP_BASE_MS + SNAP_ALBUM_MS per album of travel), so a
 * late timer callback does not stretch it, and a nonzero offset always has its timer running.
 * All in the UI thread; the timer is the page's own, removed at destroy.
 */

/* Every shelf has ends (no wrap, as Apple's): an offset of `albums` covers (positive: towards the first album)
 * stays within the albums, so p = value - offset / h never leaves 0..n-1. Past an end only the finger goes, rubber-banded
 * (rubber), and the snap eases back to the bound. */
static int bound(int albums) {
    int v = value(), n = count();
    return clamp_i(albums, v - (n - 1), v);
}

/* The rubber band: past an end the shelf follows the finger at half speed and saturates at OVER_MAX (2/5 of a cover,
 * so the end cover stays the centre: the renderer's offset from the centre stays under 1/2). With x the finger's travel
 * past the end, the shelf shows m * x / (x + 2 m), m = OVER_MAX; unrubber is its inverse (a press that finds the shelf
 * overscrolled picks the travel up where it was). The flat fallback's slide_menu would show its wrapped covers, so it has none. */
static int rubber(int off, int h) {
    int lo = bound(-0x7fff) * h, hi = bound(0x7fff) * h, m = h * OVER_NUM / OVER_DEN, x;
    if (!depth()) return clamp_i(off, lo, hi);
    if (off > hi)
        x = off - hi, off = hi + m * x / (x + 2 * m);
    else if (off < lo)
        x = lo - off, off = lo - m * x / (x + 2 * m);
    return off;
}

static int unrubber(int off, int h) {
    int lo = bound(-0x7fff) * h, hi = bound(0x7fff) * h, m = h * OVER_NUM / OVER_DEN, s;
    if (!depth() || h <= 0) return off;
    if (off > hi)
        s = off - hi, off = hi + (s >= m ? 64 * m : 2 * m * s / (m - s));
    else if (off < lo)
        s = lo - off, off = lo - (s >= m ? 64 * m : 2 * m * s / (m - s));
    return off;
}

static void snap_stop(void) { m1_timer_stop(&cf.snap_timer); }

/* The offset reached its target: commit it as the stock widget does (offset back to 0 and
 * value - offset / h; the target is within the shelf), and the captions follow. */
static void commit(void) {
    int h = stride(), n = count(), q, v, now;
    if (n <= 0 || h <= 0) return;
    q = cf.snap_to / h;
    now = value();
    v = clamp_i(now - q, 0, n - 1);
    set_offset(0);
    if (v != now)
        set_value(v);
    else
        show_album();
}

/* The eased offset at time now: 1 - (1 - p)^3 of the way, p the elapsed share of snap_ms; exactly
 * the target once the time is up. */
static int eased(unsigned now) {
    unsigned el = now - cf.snap_t0;
    int q, e;
    if (el >= (unsigned)cf.snap_ms) return cf.snap_to;
    q = 256 - (int)(el * 256 / (unsigned)cf.snap_ms); /* 1 - p, of 256 */
    e = 4096 - (q * q * q >> 12); /* 1 - (1 - p)^3, of 4096 */
    return cf.snap_from + (cf.snap_to - cf.snap_from) * e / 4096;
}

static void snap_land(void) { /* on the target: commit it */
    cf.snap_timer = 0;
    set_offset(cf.snap_to);
    commit();
}

static int on_snap(const void *unused) {
    int off;
    (void)unused;
    cf.snap_timer = 0;
    if (cf.screen != CF_COVERS || !shelf_up()) return RET_OK;
    off = eased(time_now_ms());
    if (off == cf.snap_to) {
        snap_land();
        return RET_OK;
    }
    set_offset(off);
    cf.snap_timer = timer_add(on_snap, (void *)0, SNAP_MS);
    if (!cf.snap_timer) snap_land(); /* no timer: finish now rather than leave the shelf between covers */
    return RET_OK;
}

/* Ease the offset from where it is to `albums` covers away from the committed one (positive:
 * towards the previous albums, as a drag to the right does). */
static void snap(int albums) {
    int h = stride(), d;
    snap_stop();
    cf.snap_from = offset();
    cf.snap_to = bound(albums) * h;
    d = m1_abs(cf.snap_to - cf.snap_from);
    if (!d || h <= 0) {
        snap_land();
        return;
    }
    cf.snap_ms = SNAP_BASE_MS + SNAP_ALBUM_MS * d / h;
    if (cf.snap_ms > SNAP_MAX_MS) cf.snap_ms = SNAP_MAX_MS;
    cf.snap_t0 = time_now_ms();
    cf.snap_timer = timer_add(on_snap, (void *)0, SNAP_MS);
    if (!cf.snap_timer) snap_land();
}

static void open_album(int index);

/* x along the carousel, y across it: portrait takes the event's numbers as they come; landscape
 * turns the point back by the frame's map (logical (x, y) is physical (CFL_H - 1 - y, x)). */
static void where(void *e, int *x, int *y);

static void tap(int x) {
    const cfg_t *g = shelf();
    pose_t p1;
    int d = x - g->cx, a, b, far;
    pose(g, CF_ONE, &p1);
    a = project(g, &p1, -8 * g->art), b = project(g, &p1, 8 * g->art);
    far = 16 * m1_abs(d) > (a > b ? a : b) ? 2 : 1; /* past the first cover's drawn outer edge (1/16 px) */
    if (m1_abs(d) < g->art / 2) { /* the centre cover */
        if (!offset()) open_album(value());
        return;
    }
    snap(d < 0 ? far : -far); /* a side cover comes to the centre */
}

static int pe(void *e, int field) { return *(int *)((char *)e + field); }

static void where(void *e, int *x, int *y) {
    int p[2];
    p[0] = pe(e, PE_X), p[1] = pe(e, PE_Y);
    if (cf.land) {
        widget_to_local(cf.input, p);
        *x = p[1], *y = CFL_H - 1 - p[0];
    } else {
        *x = p[0], *y = p[1];
    }
}

/* Finger travel per album along the carousel. */
static int drag_px(void) { return cf.land ? CFL_DRAG_PX : DRAG_PX; }

/* The finger at (x, y) at time t, from a move or the release: the excursion, the drag's start (its
 * travel counted from the threshold, so the shelf neither jumps by it nor loses a sparse event's
 * travel beyond it), the shelf under the finger, the sample. */
static void track(int x, int y, int t) {
    int dx = x - cf.down_x, dy = y - cf.down_y;
    if (m1_abs(dx) > cf.reach) cf.reach = m1_abs(dx);
    if (m1_abs(dy) > cf.reach) cf.reach = m1_abs(dy);
    if (!cf.active && m1_abs(dx) >= DRAG_START && m1_abs(dx) >= m1_abs(dy))
        cf.active = 1, cf.origin = cf.down_x + (dx > 0 ? DRAG_START : -DRAG_START);
    if (cf.active) {
        int h = stride(), off = cf.base_off + (x - cf.origin) * h / drag_px();
        set_offset(rubber(off, h));
    }
    cf.sample = (cf.sample + 1) % CF_SAMPLES;
    cf.sx[cf.sample] = x, cf.st[cf.sample] = t;
    if (cf.samples < CF_SAMPLES) ++cf.samples;
}

/* The fling, in offset units: the finger's velocity from the oldest sample of the last FLING_WINDOW
 * ms to the newest (none but the newest: it rested, no fling), coasting FLING_MS, at most three
 * covers. Kept in offset units to the end, not rounded to whole finger pixels per ms. */
static int fling(int h) {
    int newest = cf.sample, old = newest, k, dt;
    for (k = 1; k < cf.samples; ++k) {
        int j = (newest - k + CF_SAMPLES) % CF_SAMPLES;
        if (cf.st[newest] - cf.st[j] > FLING_WINDOW) break;
        old = j;
    }
    dt = cf.st[newest] - cf.st[old];
    if (dt <= 0) return 0;
    return clamp_i((cf.sx[newest] - cf.sx[old]) * FLING_MS * h / (dt * drag_px()), -3 * h, 3 * h);
}

static int on_pointer(void *ctx, void *e) {
    int type, x, y, t;
    (void)ctx;
    if (!e || !shelf_up() || cf.screen != CF_COVERS) return RET_OK;
    type = pe(e, 0), t = pe(e, EV_TIME);
    where(e, &x, &y);
    if (type == EVT_POINTER_DOWN) {
        cf.interrupted = cf.snap_timer != 0; /* the shelf stops where the animation had it */
        snap_stop();
        cf.dragging = 1, cf.active = cf.reach = 0;
        cf.down_x = x, cf.down_y = y, cf.base_off = unrubber(offset(), stride());
        cf.sample = 0, cf.samples = 1, cf.sx[0] = x, cf.st[0] = t;
        widget_grab(cf.covers, cf.input); /* moves and the release come here wherever they go */
    } else if (type == EVT_POINTER_MOVE && cf.dragging) {
        track(x, y, t);
    } else if ((type == EVT_POINTER_UP || type == EVT_POINTER_ABORT) && cf.dragging) {
        int h = stride(), off;
        if (type == EVT_POINTER_UP) track(x, y, t); /* the release's own travel counts */
        cf.dragging = 0;
        widget_ungrab(cf.covers, cf.input);
        if (type == EVT_POINTER_UP && !cf.active && !cf.interrupted && cf.reach <= TAP_SLOP) {
            tap(x);
            return RET_OK;
        }
        off = offset() + (type == EVT_POINTER_UP && cf.active && h > 0 ? fling(h) : 0);
        snap(h > 0 ? (off >= 0 ? off + h / 2 : off - h / 2) / h : 0); /* the nearest cover to where it is going */
    }
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * Landscape. The Settings > Library > Landscape switch chooses the page's presentation, kept in
 * LANDSCAPE_FILE (like the Albums view's), and the page opens in it. The navbar stays as it is in both (Back, the
 * title, Now Playing); in landscape the covers view and the touch layer are the body under it, CFL_Y down and
 * CFL_W high, the caption labels are hidden (the frame carries the captions), and the frame bitmap is the
 * body-sized one. Without a depth frame the covers are flat and portrait, whatever the setting says.
 */
static int use_land(void) { return set_read(LANDSCAPE_FILE, 0) == '1'; }

/* The setting for the Landscape switch (patch/m1plus.c). */
int coverflow_landscape(void) { return use_land(); }

/* Flip it (atomic write, patch/home.c); the new state, or -1 when it could not be saved. */
int coverflow_landscape_toggle(void) {
    int next = !use_land();
    return home_set_digit(LANDSCAPE_FILE, next, 1);
}

/* The widgets for the current mode. */
static void layout(void) {
    int on = cf.land;
    widget_set_visible(cf.name, !on, 0); /* still insensitive: only the visibility changes */
    widget_set_visible(cf.artist, !on, 0);
    widget_move(cf.covers, 0, on ? CFL_Y : CF_COVER_Y);
    widget_resize(cf.covers, SCREEN_W, on ? CFL_W : CF_VIEW_H);
    widget_resize(cf.input, SCREEN_W, on ? CFL_W : CF_VIEW_H);
    if (cf.scrub) { /* the scrubber's band, turned: the body's left CFL_SCRUB_H px; a later sibling of view_covers, so it takes the touch there */
        widget_move(cf.scrub, 0, on ? CFL_Y : CF_SCRUB_Y);
        widget_resize(cf.scrub, on ? CFL_SCRUB_H : SCREEN_W, on ? CFL_W : CF_SCRUB_H);
    }
}

static void scrub_show(void);

/* The capsule's left cap at NAV_VIEW_X: the artist page's Songs button (as the Artists page's switch), the main page's "..." (its card). Shown, Now Playing becomes the
 * capsule's right cap (the asset has the disc, which a page without one keeps); the title ends before the slot. */
static void nav(void) {
    void *title = widget_lookup(cf.win, "label_title", 1), *np = widget_lookup(cf.win, "btn_backtoplayer", 1);
    int cap = cf.scoped ? has_songs() : cf.vs.card != (void *)0;
    m1_show(cf.songs, cf.scoped && cap);
    if (cf.more) m1_show(cf.more, !cf.scoped && cap);
    if (!cap) return;
    if (np) {
        widget_set_prop_str(np, "style:normal:icon", "ah_nav_play");
        widget_set_prop_str(np, "style:over:icon", "ah_nav_play");
        widget_set_prop_str(np, "style:pressed:icon", "ah_nav_play_down");
    }
    if (title)
        widget_resize(title, NAV_VIEW_X - widget_get_prop_int(title, "x", 0), widget_get_prop_int(title, "h", 0));
}

/* The covers screen: the depth frame over a touch layer, the shelf's position in cfpos; or, when the
 * frame could not be allocated, the flat fallback: a stock slide_menu with one stock image per album
 * (it commits an index; the touch layer drives it, bounded). */
static void to_covers(void) {
    cf.screen = CF_COVERS;
    m1_show(cf.status, 0);
    m1_show(cf.cancel, 0);
    m1_show(cf.covers, 1); /* the captions are never hidden, and stay insensitive (the asset): they
                         * lie over the frame's black bottom rows, so its touch layer gets the touch */
    nav();
    if (!cf.built) {
        unsigned n = album_count(), i;
        cf.built = 1;
        cf.land = use_land();
        if (!fx_open(shelf())) { /* no frame, no landscape: the flat covers */
            cf.land = 0;
            cf.slide =
                widget_factory_create_widget(widget_factory(), "slide_menu", cf.covers, 0, 0, CF_VIEW_W, ART_SIZE);
            if (!cf.slide) return;
            for (i = 0; i < n; ++i) {
                void *img = image_create(cf.slide, 0, 0, 0, 0);
                if (!img) break;
                image_set_draw_type(img, IMAGE_SCALE_AUTO);
            }
            widget_set_sensitive(cf.slide, 0); /* the input layer drives it; it takes no touch */
            widget_on(cf.slide, EVT_VALUE_CHANGED, on_changed, (void *)0);
        }
        cf.input = widget_factory_create_widget(widget_factory(), "view", cf.covers, 0, 0, CF_VIEW_W, CF_VIEW_H);
        if (cf.input) {
            /* fully transparent, in the string form the assets use */
            widget_set_prop_str(cf.input, "style:normal:bg_color", "#00000000");
            widget_set_prop_str(cf.input, "style:normal:border_color", "#00000000");
            widget_on(cf.input, EVT_POINTER_DOWN, on_pointer, (void *)0);
            widget_on(cf.input, EVT_POINTER_MOVE, on_pointer, (void *)0);
            widget_on(cf.input, EVT_POINTER_UP, on_pointer, (void *)0);
            widget_on(cf.input, EVT_POINTER_ABORT, on_pointer, (void *)0);
            widget_on(cf.input, EVT_AFTER_PAINT, on_paint, (void *)0); /* the frame, on top */
        }
        if (cf.land) layout();
        /* The stock slide_menu starts on item 1, not 0 (its constructor stores 1 in `value`,
         * @0x613970), so a page that wants the first album, or has only one, must set it: the
         * artist's Cover Flow opened on its second album and, with a single album, on item 1 of 1
         * whose captions were then never set. Depth mode starts where it is told too. */
        if (depth()) {
            cfpos.value = cf.album, cfpos.off = 0;
            cc_decode(cf.win, PLACEHOLDER, 0, ART_SIZE, 0, PLACE); /* the theme image */
            /* only the centre cover now (one decode in the open call); the ring and the next one ahead follow, one per
             * on_load tick. A refused timer is retried by the first paint (fx_ring finds covers missing). */
            if (fx_fill(1) && !fx.load_timer) fx.load_timer = timer_add(on_load, (void *)0, LOAD_MS);
        } else if (value() != cf.album) {
            set_value(cf.album);
        }
    }
    show_album();
    scrub_show();
    widget_invalidate_force(cf.win, (void *)0);
}

/* ---------------------------------------------------------------------------
 * The album view is our album page (patch/albumpage.c), or the plain stock albuminfo_page when it does not open. A tap on the
 * centre cover does what a stock Albums row does (cc_open_album, patch/covercache.c, which the Albums grid shares): the stock
 * list goes back into *pdeq_showlist, the cover-task list is rebuilt and the cover thread released, and the page opens on
 * the row. Both queries repeat on every open. An artist's All albums card is not an album: it opens our Songs page on
 * all the artist's songs, as the Songs button does.
 */
static void open_album(int index) {
    void *r = album_at((unsigned)index);
    if (!r) return;
    snap_stop();
    cf.album = index;
    if (is_card(r) && has_songs() && songs_open_artist(deque_at(cf.artist_row, 0), cf.scope) != -1) return;
    if (!cf.scoped) cf.saved_album = cc_album_key(r);
    na_note_albums(cf.albums, cf.order, album_count(), cf.scoped ? cf.scope : 0,
                   cf.scoped ? cf.artist_row : (void *)0); /* the order shown, for Continue with Next Album */
    cc_open_album(cf.scoped ? cf.artist_row : (void *)0, cf.scope,
                  (int)(cf.order ? cf.order[index] : (unsigned)index)); /* the stock row */
    na_note_drop();
}

/* The artist page's Songs button: our Songs page on all the artist's songs, so Back returns here. A page that did not open falls back to the stock page on the
 * All songs row, the last of the stock list (what the All albums card does when ours does not open). */
static int on_songs(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (cf.screen != CF_COVERS || !album_count() || !has_songs())
        return RET_OK; /* (no albums: the page shows no covers and no button) */
    snap_stop();
    if (songs_open_artist(deque_at(cf.artist_row, 0), cf.scope) == -1)
        cc_open_album(cf.artist_row, cf.scope, (int)deque_size(cf.albums) - 1);
    return RET_OK;
}

/* ---------------------------------------------------------------------------
 * Opening: the album list, then art for the albums with no cache file (q2-pod's first-run build;
 * later opens resume where a cancel left off).
 */
/* The centre album's key as 8 lowercase hex digits and a newline, in a file of the card's own (the keys belong to the card's
 * library, so the file stays on it), written by m1_card_write. Only with the card mounted. */
static void position_save(unsigned key) {
    char text[16];
    snprintf(text, sizeof text, "%08x\n", key);
    m1_card_write(CARD_DIR, POSITION_FILE, text, 9, (const void *)0, 0);
}

/* The saved key: exactly 8 hex digits and an optional newline; anything else, a missing file or the card not mounted is 0. */
static unsigned position_load(void) {
    char text[16];
    unsigned key = 0;
    int fd, n, i;
    if (!m1_card_mounted()) return 0;
    fd = open(POSITION_FILE, O_RDONLY, 0);
    if (fd < 0) return 0;
    n = read(fd, text, sizeof text);
    close(fd);
    if (n == 9 && text[8] == '\n') n = 8;
    if (n != 8) return 0;
    for (i = 0; i < 8; ++i) {
        int c = text[i];
        if (c >= '0' && c <= '9')
            c -= '0';
        else if (c >= 'a' && c <= 'f')
            c -= 'a' - 10;
        else if (c >= 'A' && c <= 'F')
            c -= 'A' - 10;
        else
            return 0;
        key = key << 4 | (unsigned)c;
    }
    return key;
}

static int on_poll(const void *unused) {
    char progress[96];
    (void)unused;
    cf.timer = 0;
    if (cc_build_done() >= cc_build_total()) {
        build_end(); /* the thread has finished: joined and freed */
        to_covers();
        return RET_OK;
    }
    snprintf(progress, sizeof progress, "%s %d/%d", TR("Preparing covers..."), cc_build_done(), cc_build_total());
    widget_set_text_utf8(cf.status, progress);
    cf.timer = timer_add(on_poll, (void *)0, POLL_MS);
    if (!cf.timer) { /* nothing would ever finish this screen: stop here and show what is cached */
        build_end();
        to_covers();
    }
    return RET_OK;
}

static int on_cancel(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (cf.screen != CF_PREPARING) return RET_OK;
    stop_timer();
    build_end(); /* what was written stays, the rest is left as it was */
    to_covers();
    return RET_OK;
}

/* The albums, exactly as the stock Albums page lists them, copied (cc_albums) so later stock queries (the
 * album page's) cannot pull them away. They are shown in the Settings > Library > Album Order order (patch/covercache.c;
 * the copy itself keeps the stock order, cf.order maps the shelf to it); a library over MAX_ALBUMS is not shown. */
static void order_load(void) {
    free(cf.order);
    free(cf.years);
    cf.order = cf.years = (unsigned *)0;
    if (!cf.count || cf.count > MAX_ALBUMS) return;
    cf.order = cf.sort == CC_SORT_YEAR ? cc_album_order_years(cf.albums, cf.rev, &cf.years)
                                       : cc_album_order_mode(cf.albums, cf.sort, cf.rev);
}

static int load_albums(void) {
    cf.albums = cc_albums();
    cf.count = cf.albums ? deque_size(cf.albums) : 0;
    cf.sort = cc_sort_both(&cf.rev); /* the Albums page's order, which the card changes for both */
    order_load();
    return (int)cf.count;
}

/* The album the shelf opens on: the playing track's album when something is queued, else the one last centred
 * (POSITION_FILE). Looked up once, at open (no polling). The track's album is its album key (cc_album_key, the FNV
 * of artist then album the cache files carry), else the album of that name: the library groups albums by name and
 * lists one artist for each, which a compilation's tracks do not all share. -1: no match (nothing playing, an
 * online or untagged track, an artist who does not have that album). */
static int find_playing(void) {
    void *t = cc_playing();
    const char *album = t ? cc_str(t, REC_ALBUM) : "";
    unsigned key, n = album_count(), i;
    if (!*album) return -1;
    key = cc_album_key(t);
    for (i = 0; i < n; ++i)
        if (key_at(i) == key) return (int)i;
    for (i = 0; i < n; ++i)
        if (!is_card(album_at(i)) && !cc_nocase(cc_str(album_at(i), REC_ALBUM), album)) return (int)i;
    return -1;
}

/* Settings > Library > Cover Flow > Start At (CFSTART_FILE), shared with the Pod's Cover Flow (patch/ipod_cf.c): CF_START_PLAYING (the default) opens on
 * the playing album, else the album last centred, else the first; CF_START_LAST on the album last centred, else the first; CF_START_FIRST on the first.
 * Reading never writes. */
int coverflow_start(void) {
    int c = set_read(CFSTART_FILE, '0');
    return c == '1' ? CF_START_LAST : c == '2' ? CF_START_FIRST : CF_START_PLAYING;
}

/* The picker's rows: saved atomically; the mode, or -1. */
int coverflow_start_set(int mode) { return home_set_digit(CFSTART_FILE, mode, CF_START_FIRST); }

/* The key of the album last centred on either shelf (POSITION_FILE; 0 none), and its save. */
unsigned coverflow_position(void) { return position_load(); }
void coverflow_position_save(unsigned key) {
    if (key) position_save(key);
}

/* An artist's shelf has no setting and no saved album: the playing album, else its first. */
static void pick_start(void) {
    unsigned n = album_count(), i;
    int mode = cf.scoped ? CF_START_PLAYING : coverflow_start();
    int playing = mode == CF_START_PLAYING ? find_playing() : -1;
    if (playing >= 0) {
        cf.album = playing;
        return;
    }
    for (i = 0; mode != CF_START_FIRST && cf.saved_album && i < n; ++i)
        if (key_at(i) == cf.saved_album) cf.album = (int)i;
}

/* ---------------------------------------------------------------------------
 * The main page's "..." card and scrubber (docs/modules/coverflow.md "Menu" and "Scrubber"); an artist's page has neither.
 * The card is the Albums page's (patch/viewsort.c): Search Albums, Playing Album, then the sort rows of the order both pages
 * share (cc_sort_mode): a sort row reorders the shelf in place and keeps the centre album. The scrubber is a row of evenly spaced ticks under the
 * captions spanning the shelf from its first album to its last; the ticks swell, mirrored, around the tick nearest the shelf's position. A finger on it jumps the
 * shelf to the album under it (no easing): the ticks grow, a needle marks the position and a dot the playing album, the bubble over
 * the centre cover shows the section (the title's or the artist's initial, the year; none in the Recently Added order) and the
 * counter the album's place. Portrait depth mode only, CF_SCRUB_MIN albums or more.
 */
static const unsigned char bell_tab[49] = {255, 226, 199, 176, 155, 137, 121, 107, 94, 83, 73, 65, 57, 50, 44, 39, 35,
                                           31,  27,  24,  21,  19,  16,  14,  13,  11, 10, 9,  8,  7,  6,  5,  5,  4,
                                           4,   3,   3,   3,   2,   2,   2,   2,   1,  1,  1,  1,  1,  1,  1};

/* exp(-(d / sigma)^2) of 256 (255 at the peak: the table is bytes), u = (d / sigma)^2 looked up in eighths */
static int bell(int d, int sigma) {
    int k = d * d * 8 / (sigma * sigma);
    return k < (int)sizeof bell_tab ? bell_tab[k] : 0;
}

/* The ticks' geometry in the band's own axes (x along the ticks, y across, down as the user sees it): portrait's view is the band, landscape's is the band turned a quarter (the
 * view is CFL_SCRUB_H px wide and CFL_W high at the body's left, band (x, y) is view (CFL_SCRUB_H - 1 - y, x)). */
#define TICK_X0 (cf.land ? CFL_TICK_X0 : CF_TICK_X0)
#define TICK_SPAN ((cf.land ? CFL_TICK_X1 : CF_TICK_X1) - TICK_X0)
#define TICK_Y (cf.land ? CFL_TICK_Y : CF_TICK_Y)
#define DOT_DY (cf.land ? CFL_DOT_DY : CF_DOT_DY)
#define TICK_PITCH (TICK_SPAN / (CF_TICKS - 1))
/* the ticks a whole number of px apart, so the ticks either side of one are at the same distances */
typedef char cf_tick_pitch_check
    [(CF_TICK_X1 - CF_TICK_X0) % (CF_TICKS - 1) == 0 && (CFL_TICK_X1 - CFL_TICK_X0) % (CF_TICKS - 1) == 0 ? 1 : -1];

/* Settings > Library > Cover Flow > Slider (CFBAR_FILE): on unless the file says "0". The page reads it when it shows its covers (scrub_show). */
int coverflow_bar(void) { return set_read(CFBAR_FILE, 0) != '0'; }

/* Flip it (atomic write, patch/home.c); the new state, or -1 when it could not be saved. */
int coverflow_bar_toggle(void) {
    int next = !coverflow_bar();
    return home_set_digit(CFBAR_FILE, next, 1);
}

static int scrub_on(void) {
    return cf.scrub && cf.bar && !cf.scoped && depth() && cf.screen == CF_COVERS && shelf_up() &&
           album_count() >= CF_SCRUB_MIN;
}

/* The scrubber's x (along the band) of shelf position p, of 256 albums. */
static int tick_x(int p256) {
    int n = count();
    return n < 2 ? TICK_X0 : TICK_X0 + clamp_i(p256 * TICK_SPAN / ((n - 1) * 256), 0, TICK_SPAN);
}

/* The shelf's position on the ticks: the visual one, so the swell follows a drag of the covers. */
static int scrub_x(void) {
    int c, frac;
    if (!visual(count(), &c, &frac)) return TICK_X0;
    return tick_x(c * 256 + (frac >> 8));
}

/* The swell's centre for position x: the nearest tick, so it is mirrored however the albums fall between the ticks. */
static int swell_x(int x) {
    return TICK_X0 + clamp_i((x - TICK_X0 + TICK_PITCH / 2) / TICK_PITCH, 0, CF_TICKS - 1) * TICK_PITCH;
}

/* The album under x. */
static int index_at(int x) {
    int n = count();
    return n < 2 ? 0 : clamp_i(((x - TICK_X0) * (n - 1) + TICK_SPAN / 2) / TICK_SPAN, 0, n - 1);
}

/* A rectangle of the band's axes (x, y, w, h) filled on the view's canvas: as it is in portrait, turned in landscape. */
static void band_fill(void *canvas, int x, int y, int w, int h) {
    if (cf.land)
        canvas_fill_rect(canvas, CFL_SCRUB_H - y - h, x, h, w);
    else
        canvas_fill_rect(canvas, x, y, w, h);
}

/* An opaque colour a of 255 of the way from bg to ink (the canvas fill is not blended). */
static unsigned blend(unsigned bg, unsigned ink, int a) {
    unsigned c = 0xff000000u;
    int s;
    for (s = 0; s < 24; s += 8) {
        int b = (int)(bg >> s & 0xff), i = (int)(ink >> s & 0xff);
        c |= (unsigned)(b + (i - b) * a / 255) << s;
    }
    return c;
}

/* The scrubber's EVT_AFTER_PAINT: the ticks over the page's own background (the shelf's colour), the needle and the playing album's dot while a finger is on it. Under an accent a
 * dragged swell turns from the ink to the accent by the same Gaussian (the peak tick is the accent); the needle stays the ink so it stands out of it. At rest the ticks are grey. */
static int on_scrub_paint(void *ctx, void *e) {
    void *canvas = e ? *(void **)((char *)e + EVENT_PAINT_CANVAS) : (void *)0;
    unsigned bg = pal_light() ? LIGHT_PAPER * 0x010101u : pal_map(0xff000000u) & 0xffffffu, ink, acc;
    int i, x0, xc, on = cf.scrubbing;
    (void)ctx;
    if (!canvas || !scrub_on()) return RET_OK;
    ink = ui_ink(0xffffffffu) & 0xffffffu;
    acc = on && pal_accent() ? pal_fill() & 0xffffffu : ink;
    x0 = scrub_x();
    xc = cf.scrub_px = swell_x(x0);
    for (i = 0; i < CF_TICKS; ++i) {
        int x = TICK_X0 + i * TICK_PITCH, g = bell(m1_abs(x - xc), on ? CF_DRAG_SIGMA : CF_REST_SIGMA);
        int h = (on ? CF_DRAG_H : CF_REST_H) + ((on ? CF_DRAG_BUMP : CF_REST_BUMP) * g + 128) / 256;
        canvas_set_fill_color(canvas,
                              blend(bg, blend(ink, acc, g) & 0xffffffu,
                                    (on ? CF_DRAG_A : CF_REST_A) + ((on ? CF_DRAG_DA : CF_REST_DA) * g + 128) / 256));
        band_fill(canvas, x - 1, TICK_Y - h / 2, CF_TICK_W, h);
    }
    if (on) {
        canvas_set_fill_color(canvas, 0xff000000u | ink);
        band_fill(canvas, x0 - 1, TICK_Y - CF_NEEDLE_H / 2, CF_NEEDLE_W, CF_NEEDLE_H);
        if (cf.play_at >= 0 &&
            cf.sort !=
                CC_SORT_RECENT) { /* a round dot of CF_DOT px: the cross of two bars cuts its corners (no dot in Recently Added) */
            int px = tick_x(cf.play_at * 256), y = TICK_Y - DOT_DY;
            canvas_set_fill_color(canvas, blend(bg, ink, CF_DOT_A));
            band_fill(canvas, px - CF_DOT / 2, y + 1, CF_DOT, CF_DOT - 2);
            band_fill(canvas, px - CF_DOT / 2 + 1, y, CF_DOT - 2, CF_DOT);
        }
    }
    return RET_OK;
}

/* The shelf moved: the ticks again when their swell moved (a finger on them: always). */
static void scrub_redraw(void) {
    if (scrub_on() && (cf.scrubbing || swell_x(scrub_x()) != cf.scrub_px)) widget_invalidate_force(cf.scrub, (void *)0);
}

/* The scrubber shown when the shelf has one. */
static void scrub_show(void) {
    cf.bar = coverflow_bar();
    if (cf.scrub) m1_show(cf.scrub, scrub_on());
}

/* The bubble's font: four digits are set smaller than a letter (patch/azlist.c az_bubble). */
static void bubble_font(int small) {
    static const char *const key[3] = {"normal:font_size", "disable:font_size", "focused:font_size"};
    unsigned v[4];
    int k;
    if (small == cf.bub_small) return;
    for (k = 0; k < 3; ++k) {
        memset(v, 0, sizeof v);
        value_set_uint32(v, small ? SG_BUBBLE_PX_YEAR : SG_BUBBLE_PX);
        widget_set_style(cf.bubble_letter, key[k], v);
    }
    cf.bub_small = small;
}

/* The bubble and the counter for the centre album (on), or gone. Portrait only changes their visibility (they stay insensitive, so they take no touch). Landscape keeps the widgets
 * hidden, sets their text and size all the same (the frame draws with the labels' styles) and draws the text itself (scrub_land): the frame is due again. */
static void scrub_labels(int on) {
    char s[32];
    int i = value();
    void *r = on ? album_at((unsigned)i) : (void *)0;
    s[0] = 0;
    if (r && cf.sort == CC_SORT_YEAR) {
        unsigned y = cf.years ? cf.years[cf.order ? cf.order[i] : (unsigned)i] : 0;
        if (y) snprintf(s, sizeof s, "%u", y);
    } else if (r && cf.sort != CC_SORT_RECENT) {
        int c = cc_name_initial(cc_str(r, cf.sort == CC_SORT_ARTIST ? REC_ARTIST : REC_ALBUM));
        s[0] = (char)(c >= 'a' && c <= 'z' ? c - 'a' + 'A' : c >= 'A' && c <= 'Z' ? c : '#'), s[1] = 0;
    }
    snprintf(cf.bub_txt, sizeof cf.bub_txt, "%s", s);
    if (*s) {
        bubble_font(s[1] != 0);
        widget_set_text_utf8(cf.bubble_letter, s);
    }
    if (!cf.land) widget_set_visible(cf.bubble, *s != 0, 0);
    cf.cnt_txt[0] = 0;
    if (r) {
        snprintf(s, sizeof s, TR("%d of %d"), i + 1, count());
        snprintf(cf.cnt_txt, sizeof cf.cnt_txt, "%s", s);
        widget_set_text_utf8(cf.count_lab, s);
    }
    if (!cf.land) widget_set_visible(cf.count_lab, r != (void *)0, 0);
    if (cf.land) {
        fx.drawn = 0; /* the text is part of the frame */
        redraw();
    }
}

/* The shelf on the album under x, where it is not already. */
static void scrub_seek(int x) {
    int i = index_at(x);
    if (offset()) set_offset(0);
    if (i != value()) {
        set_value(i);
        cf.scrub_at = (unsigned)time_now_ms();
    }
}

static void scrub_to(int x) {
    scrub_seek(x);
    scrub_labels(1);
    widget_invalidate_force(cf.scrub, (void *)0);
}

/* The finger left: the labels go. */
static void scrub_end(void) {
    if (!cf.scrubbing) return;
    cf.scrubbing = 0;
    m1_timer_stop(&cf.scrub_timer);
    widget_ungrab(cf.win, cf.scrub);
    scrub_labels(0);
    redraw();
    widget_invalidate_force(cf.scrub, (void *)0);
}

/* The last move's x applied: once per main-loop turn, however many moves the turn handed out. */
static int on_scrub_turn(const void *unused) {
    (void)unused;
    cf.scrub_timer = 0;
    if (!cf.scrubbing) return RET_OK;
    if (scrub_on())
        scrub_to(cf.scrub_want);
    else
        scrub_end();
    return RET_OK;
}

/* The finger's x along the band: portrait's pointer x, landscape's local y of the turned view (which starts at the frame's logical x 0, so that is the logical x). */
static int scrub_pos(void *e) {
    int p[2];
    p[0] = pe(e, PE_X), p[1] = pe(e, PE_Y);
    if (!cf.land) return p[0];
    widget_to_local(cf.scrub, p);
    return p[1];
}

/* The scrubber's touch. DOWN grabs the gesture and jumps at once. A MOVE only notes its x for on_scrub_turn: stock's event queue holds 20 events and drops what arrives
 * while it is full (event_queue_create(20) @0x693f58, event_queue_send 0x6a3e70), and a turn hands events out for 20 ms at most before its timers and its paint (0x6939d4),
 * so moves that each set the captions, the bubble and the counter can fall behind the finger, and the later ones and the release are then lost. UP leaves the shelf on the
 * album it shows and drops a move still waiting: a lifting finger's point slides a few px, and with many albums a few px are several of them.
 *
 * The screen's bottom 30 px are stock's swipe-up-to-Home zone, and the scrubber's lower half is in it (the window starts under the 30 px status bar: view y 36 is screen y
 * 450, two px under the ticks). Stock's handlers on the window manager run before any child: on_wm_before_tsdown_fun (0x4cd608, EVT_POINTER_DOWN_BEFORE_CHILDREN) stores
 * the press's y in beforechild_pressdown_y, on_wm_before_tsmove_fun (0x4cd5e0) answers RET_STOP to every move while that is 450 or more, so no child sees one, and
 * on_wm_before_tsup_fun (0x4cd65c) goes Home for a release 50 px or more above such a press. A press the scrubber takes is its own: it clears the stored y (as stock does
 * after going Home, @0x4cd6d0), so its moves come and its release is no Home swipe.
 *
 * Landscape's band runs down the screen from y 80 (window y 50), so a press at its very start has a pressdown_y (PRESSDOWN_Y, stored by on_wm_tsdown_fun, which runs after the
 * children) under 81, and on_wm_tsmove_fun (0x4cd788) opens the pull-down for such a press once the finger is 11 px further down: every move sets it out of reach, as the Control
 * Center's hold does (patch/pulldown.c). */
static int on_scrub(void *ctx, void *e) {
    int type, x;
    (void)ctx;
    if (!e) return RET_OK;
    type = pe(e, 0), x = scrub_pos(e);
    if (type == EVT_POINTER_DOWN && scrub_on()) {
        *(volatile int *)BEFORE_PRESS_Y = 0;
        snap_stop();
        if (!cf.scrubbing) widget_grab(cf.win, cf.scrub); /* moves and the release come here wherever they go */
        cf.scrubbing = 1;
        m1_timer_stop(&cf.scrub_timer);
        cf.play_at = find_playing();
        scrub_to(x);
    } else if (type == EVT_POINTER_MOVE && cf.scrubbing) {
        if (cf.land) *(volatile int *)PRESSDOWN_Y = 480;
        cf.scrub_want = x;
        if (!cf.scrub_timer && !(cf.scrub_timer = timer_add(on_scrub_turn, (void *)0, LOAD_MS)))
            on_scrub_turn((void *)0); /* no timer: now */
    } else if (type == EVT_POINTER_UP || type == EVT_POINTER_ABORT) {
        scrub_end();
    }
    return RET_OK;
}

/* The order changed (cf.sort, cf.rev): the shelf in it, on the same album; the textures are by position, so they load again. */
static void resort(void) {
    unsigned key = key_at((unsigned)value()), n, i;
    int at = 0;
    snap_stop();
    order_load();
    for (i = 0, n = album_count(); i < n; ++i)
        if (key_at(i) == key) {
            at = (int)i;
            break;
        }
    memset(fx.album, 0, sizeof fx.album);
    fx.drawn = fx.seen = 0;
    set_offset(0);
    if (at != value())
        set_value(at);
    else
        show_album();
    if (fx_fill(1) && !fx.load_timer) fx.load_timer = timer_add(on_load, (void *)0, LOAD_MS);
}

/* Playing Album: the shelf jumps to it; "Not Playing" when nothing queued is on the shelf. */
static void go_playing(void) {
    int i = find_playing();
    if (i < 0) {
        pod_toast(TR("Not Playing"));
        return;
    }
    snap_stop();
    set_offset(0);
    if (i != value())
        set_value(i);
    else
        show_album();
}

/* The card's rows (the Albums page's al_on_item): the ticked sort row reverses the order, another one sets it in its default direction (saved first: a save that
 * fails leaves the old order). The card closes. */
static int on_item(void *ctx, void *e) {
    int k = (int)(long)ctx;
    (void)e;
    if (!cf.vs.on) return RET_OK;
    vs_menu(&cf.vs, 0, cf.sort, cf.rev, 0);
    if (cf.screen != CF_COVERS || !shelf_up()) return RET_OK;
    if (k == VS_SEARCH) {
        if (search_open_in(SEARCH_ALBUMS) < 0) search_open();
    } else if (k == VS_SELECT) {
        go_playing();
    } else if (k >= 0 && k < VS_SORTS) {
        int rev = k == cf.sort ? !cf.rev : 0;
        if (cc_sort_mode_set(k, rev) == k) {
            cf.sort = k, cf.rev = rev;
            resort();
        }
    }
    return RET_OK;
}

static int on_scrim(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    vs_menu(&cf.vs, 0, cf.sort, cf.rev, 0);
    return RET_OK;
}

static int on_more(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (cf.vs.card && cf.screen == CF_COVERS && shelf_up() && !cf.scrubbing)
        vs_menu(&cf.vs, !cf.vs.on, cf.sort, cf.rev, 0);
    return RET_OK;
}

/* The main page's card and scrubber, found and bound at open (an asset without them: the page has neither). */
static void bind_extras(void) {
    cf.more = m1_bind(cf.win, "btn_more", on_more, (void *)0);
    if (!cf.more || vs_bind(&cf.vs, cf.win, on_item, on_scrim, VS_ALL_SORTS | VS_WITH_SEARCH | VS_WITH_SELECT))
        memset(&cf.vs, 0, sizeof cf.vs);
    cf.scrub = widget_lookup(cf.win, "cf_scrub", 1);
    cf.count_lab = widget_lookup(cf.win, "cf_count", 1);
    cf.bubble = widget_lookup(cf.win, "cf_bubble", 1);
    cf.bubble_letter = widget_lookup(cf.win, "cf_bubble_letter", 1);
    if (!cf.scrub || !cf.count_lab || !cf.bubble || !cf.bubble_letter) {
        cf.scrub = (void *)0;
        return;
    }
    widget_on(cf.scrub, EVT_POINTER_DOWN, on_scrub, (void *)0);
    widget_on(cf.scrub, EVT_POINTER_MOVE, on_scrub, (void *)0);
    widget_on(cf.scrub, EVT_POINTER_UP, on_scrub, (void *)0);
    widget_on(cf.scrub, EVT_POINTER_ABORT, on_scrub, (void *)0);
    widget_on(cf.scrub, EVT_AFTER_PAINT, on_scrub_paint, (void *)0);
}

/* One artist's albums, exactly as the stock artist page lists them (loadAlbumList(0xf004, artist),
 * album_page_init), the stock "All songs" row last: kept as the All albums card when there are two
 * albums or more (q2-pod's ARTIST_ALBUMS cards), dropped otherwise. Each album takes the cache key
 * of the library's album of the same name (getAllAlbum groups by name, ASCII case aside, as
 * strcasecmp compares), so the covers are the files the main Cover Flow built and nothing is
 * extracted twice; an album the library list lacks keys itself. */
/* The library's album-name index (case-insensitive, the first row of a name wins), used when an artist has enough
 * albums that one pass over the library to build it costs less than a scan per album (IDX_MIN: about a pass over the
 * library per 24 scans). Open addressing, at most half full: a slot holds a library row + 1. */
#define IDX_MIN 24
static unsigned nc_hash(const char *s) { /* FNV-1a over the ASCII-folded bytes (cc_nocase's equality) */
    return m1_fnv_fold(FNV_SEED, s);
}

static unsigned *name_index(void *all, unsigned m, unsigned *mask) {
    unsigned size = 16, i, *t;
    while (size < 2 * m) size <<= 1;
    t = calloc(size, sizeof *t);
    if (!t) return (unsigned *)0;
    *mask = size - 1;
    for (i = 0; i < m; ++i) {
        const char *s = cc_str(deque_at(all, i), REC_ALBUM);
        unsigned h = nc_hash(s) & *mask;
        while (t[h] && cc_nocase(cc_str(deque_at(all, t[h] - 1), REC_ALBUM), s)) h = (h + 1) & *mask;
        if (!t[h]) t[h] = i + 1; /* an equal name is already there from an earlier row: it stays */
    }
    return t;
}

static void *name_find(void *all, const unsigned *t, unsigned mask, const char *s) {
    unsigned h = nc_hash(s) & mask;
    for (; t[h]; h = (h + 1) & mask) {
        void *r = deque_at(all, t[h] - 1);
        if (!cc_nocase(cc_str(r, REC_ALBUM), s)) return r;
    }
    return (void *)0;
}

/* One artist's (or composer's) albums for any page: the rows of loadAlbumList(scope, the artist) copied into *albums (the stock All songs row last, kept
 * when keep_card and two albums or more, else dropped from the count), their cache keys into *keys (calloc, n entries; NULL when it cannot be made or
 * the list is over MAX_ALBUMS: each album then keys itself). Returns the count (0: none, *albums NULL). The caller frees both. The Cover Flow page and
 * the Albums page's scoped mode (patch/albums.c) share it. */
int coverflow_artist_albums(void *artist_row, unsigned scope, int keep_card, void **albums, unsigned **keys) {
    void *list, *all;
    unsigned n, i, j, m, mask = 0, *ix = (unsigned *)0;
    *albums = (void *)0, *keys = (unsigned *)0;
    if (scope == CLASS_ARTISTS && as_is_row(deque_at(artist_row, 0)))
        return as_albums(deque_at(artist_row, 0), keep_card, albums,
                         keys); /* the artist split's row (patch/artsplit.c) */
    loadAlbumList(scope, deque_at(artist_row, 0));
    list = *(void **)PDEQ_SHOWLIST;
    n = list ? deque_size(list) : 0;
    if (!n || !(*albums = cc_copy_list(list))) return 0;
    if (I(deque_at(*albums, n - 1), REC_ID) == ID_ALL_SONGS && (!keep_card || n - 1 < 2)) --n;
    if (!n || n > MAX_ALBUMS) return (int)n;
    *keys = calloc(n, sizeof **keys); /* none: each album keys itself */
    all = *keys && loadLocalClassList(CLASS_ALBUMS) > 0 ? *(void **)PDEQ_SHOWLIST : (void *)0;
    m = all ? deque_size(all) : 0;
    if (n >= IDX_MIN && m) ix = name_index(all, m, &mask); /* none (few albums, or no memory): the scan below */
    for (i = 0; *keys && i < n; ++i) {
        void *r = deque_at(*albums, i), *same = r, *hit;
        if (I(r, REC_ID) == ID_ALL_SONGS) continue; /* key 0: no art */
        if (ix) {
            hit = name_find(all, ix, mask, cc_str(r, REC_ALBUM));
            if (hit) same = hit;
        } else {
            for (j = 0; j < m; ++j)
                if (!strcasecmp(cc_str(deque_at(all, j), REC_ALBUM), cc_str(r, REC_ALBUM))) {
                    same = deque_at(all, j);
                    break;
                }
        }
        (*keys)[i] = cc_album_key(same);
    }
    free(ix);
    return (int)n;
}

static int load_artist(void) {
    cf.count = (unsigned)coverflow_artist_albums(cf.artist_row, cf.scope, 1, &cf.albums, &cf.keys);
    if (cf.count && cf.count <= MAX_ALBUMS)
        cf.order = cc_album_order_mode(cf.albums, cc_scoped_sort(),
                                       cc_sort_rev()); /* the Albums page's order for one artist */
    return (int)cf.count;
}

static int start_build(void);

static void show_preparing(void) {
    cf.screen = CF_PREPARING;
    m1_show(cf.covers, 0);
    m1_show(cf.status, 1);
    m1_show(cf.cancel, 1);
    widget_set_tr_text(cf.status, "Preparing covers...");
}

/* The worker of a page left a moment ago is still inside its last album (cc_build_stop orphans it): ask again. */
static int on_retry(const void *unused) {
    (void)unused;
    cf.timer = 0;
    if (cf.screen == CF_PREPARING && !start_build()) to_covers();
    return RET_OK;
}

/* Jobs for the albums with no cache file yet. 1 when a
 * build is running (or about to start, behind a stopped worker's last album) and the preparing screen is up, 0 when there is nothing to build (or no card, no space, no thread,
 * or the shared worker is busy with another page's set). */
static int start_build(void) {
    unsigned n = album_count(), i;
    if (!cc_build_open(n, CC_MISSING)) {
        if (!cc_build_orphan()) return 0;
        cf.timer = timer_add(on_retry, (void *)0, POLL_MS);
        if (!cf.timer) return 0;
        show_preparing();
        return 1;
    }
    cf.owns = 1;
    for (i = 0; i < n; ++i) {
        unsigned key = key_at(i);
        if (cc_build_add(cc_str(album_at(i), REC_PATH), key) < 0) break;
    }
    if (!cc_build_start()) { /* nothing to build, no card, no space, or no thread: show what is cached already */
        cf.owns = 0;
        return 0;
    }
    cf.timer = timer_add(on_poll, (void *)0, POLL_MS);
    if (!cf.timer) {
        build_end(); /* no completion callback possible: stop the worker, show what is cached */
        return 0;
    }
    show_preparing();
    return 1;
}

/* Back: preparing -> cancel and covers, covers -> leave the page. */
/* The artist's covers window (patch/songs.c: Back from the artist's songs list leaves the artist too), NULL when this is not an artist page. */
void *coverflow_artist_page(void) { return cf.win && cf.scoped ? cf.win : (void *)0; }

static int on_back(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    if (cf.screen == CF_PREPARING) return on_cancel((void *)0, (void *)0);
    if (cf.vs.on) return on_scrim((void *)0, (void *)0); /* an open card closes first */
    navigator_back();
    return RET_OK;
}

/* The window is going: stop the timer, join the worker, free everything we own. Nothing of ours
 * may outlive the page. */
static int on_destroy(void *ctx, void *e) {
    (void)ctx;
    (void)e;
    stop_timer();
    snap_stop();
    if (cf.dragging) widget_ungrab(cf.covers, cf.input);
    if (cf.scrubbing) widget_ungrab(cf.win, cf.scrub);
    m1_timer_stop(&cf.scrub_timer);
    cf.dragging = cf.vk_taken = cf.scrubbing = 0;
    cf.bub_txt[0] = cf.cnt_txt[0] = 0;
    build_end();
    fx_close();
    if (cf.saved_album && !cf.scoped) position_save(cf.saved_album);
    if (cf.albums) deque_destroy(cf.albums);
    if (cf.artist_row) deque_destroy(cf.artist_row);
    free(cf.keys);
    free(cf.order);
    free(cf.years);
    cf.albums = cf.artist_row = (void *)0;
    cf.keys = cf.order = cf.years = (unsigned *)0;
    cf.win = cf.covers = cf.slide = cf.input = cf.name = cf.artist = (void *)0;
    cf.status = cf.cancel = cf.songs = cf.more = (void *)0;
    cf.scrub = cf.count_lab = cf.bubble = cf.bubble_letter = (void *)0;
    memset(&cf.vs, 0, sizeof cf.vs);
    cf.screen = CF_COVERS;
    cf.album = cf.scoped = cf.land = cf.built = 0;
    cfpos.value = cfpos.off = 0;
    return RET_OK;
}

/* The hardware volume buttons (Settings > Library > Cover Flow > Volume Buttons, VOLKEYS_FILE; docs/modules/coverflow.md "Volume buttons").
 * Stock never changes the volume from the key handler: on_wm_keyup_fun (wm EVT_KEY_UP, 0x4cd9ac) only opens the volume dialog, and that
 * dialog's own window handler (0x47e330) is what steps the volume and returns RET_STOP. The same shape here: a window-level handler on the
 * page, so a taken key returns RET_STOP and the wm handler never runs. Taken only while the switch is on, the screen is lit, the covers screen
 * is up and no finger is down; everything else is RET_OK and stock runs unchanged. The step is on KEY_DOWN (auto-repeat, if the kernel sends
 * it, keeps stepping); the KEY_UP of a taken press is swallowed too, any other KEY_UP passes. ROTATEMODE 1 swaps the two keys as stock does
 * (0x4cd9f8, 0x47e340). Volume down is the next album (to the right), volume up the previous one. */
static int volkeys_on(void) { return set_read(VOLKEYS_FILE, 0) == '1'; }

int coverflow_volkeys(void) { return volkeys_on(); }

int coverflow_volkeys_toggle(void) {
    int next = !volkeys_on();
    return home_set_digit(VOLKEYS_FILE, next, 1);
}

static int on_volkey(void *ctx, void *e) {
    int type, key, h;
    (void)ctx;
    if (!e) return RET_OK;
    type = pe(e, 0), key = pe(e, EV_KEY);
    if (key != KEY_VOL_UP && key != KEY_VOL_DOWN) return RET_OK;
    if (type == EVT_KEY_UP) {
        if (!cf.vk_taken) return RET_OK;
        cf.vk_taken = 0;
        return RET_STOP;
    }
    if (type != EVT_KEY_DOWN) return RET_OK;
    if (*(volatile int *)ROTATEMODE == 1) key = key == KEY_VOL_UP ? KEY_VOL_DOWN : KEY_VOL_UP;
    h = stride();
    if (!m1_screen_lit() || cf.screen != CF_COVERS || !shelf_up() || cf.dragging || cf.scrubbing || cf.vs.on ||
        h <= 0 || !volkeys_on())
        return RET_OK;
    /* from the destination of a running snap (so quick presses add up), else from the committed album; bound() stops at the ends */
    snap((cf.snap_timer ? cf.snap_to / h : 0) + (key == KEY_VOL_DOWN ? -1 : 1));
    cf.vk_taken = 1;
    reset_poweroptions_timer(1, 1, 1); /* stock's key handler, which does this for the keys it handles, does not run */
    return RET_STOP;
}

/* The page and its widgets, everything hidden that waits for a screen; -1 if it did not open. */
static int open_page(void) {
    cf.win = window_open("m1plus_cover");
    if (!cf.win) return -1;
    widget_on(cf.win, EVT_DESTROY, on_destroy, (void *)0);
    widget_on(cf.win, EVT_KEY_DOWN, on_volkey, (void *)0);
    widget_on(cf.win, EVT_KEY_UP, on_volkey, (void *)0);
    m1_bind(cf.win, "btn_return", on_back, (void *)0);
    m1_bind(cf.win, "btn_backtoplayer", m1_on_player, (void *)0);
    cf.covers = widget_lookup(cf.win, "view_covers", 1);
    cf.name = widget_lookup(cf.win, "label_album", 1);
    cf.artist = widget_lookup(cf.win, "label_artist", 1);
    cf.status = widget_lookup(cf.win, "label_status", 1);
    cf.cancel = m1_bind(cf.win, "btn_cancel", on_cancel, (void *)0);
    cf.songs = m1_bind(cf.win, "btn_songs", on_songs, (void *)0); /* in the asset, hidden; the artist page shows it */
    if (!cf.covers || !cf.name || !cf.artist || !cf.status || !cf.cancel) {
        navigator_back(); /* an asset that is not ours: leave rather than work on half a page */
        return -1;
    }
    m1_show(cf.status, 0);
    m1_show(cf.cancel, 0);
    if (!cf.scoped) bind_extras();
    return 0;
}

/* n albums loaded: their covers (after building the missing art), else `empty` or "too large". */
static int open_covers(int n, const char *empty) {
    if (n <= 0 || n > MAX_ALBUMS) {
        m1_show(cf.covers, 0);
        m1_show(cf.status, 1);
        widget_set_text_utf8(cf.name, "");
        widget_set_text_utf8(cf.artist, "");
        widget_set_tr_text(cf.status, n > 0 ? "Library too large" : empty);
        cf.screen = CF_COVERS;
        return 0;
    }
    if (!cf.scoped) cf.saved_album = position_load(); /* the last album outlives a reboot */
    pick_start();
    if (!start_build()) to_covers();
    return 0;
}

/* The M1+ Music menu's Cover Flow row. 0 once the page is up, -1 if it could not open (the caller
 * then leaves the menu as it was). */
int coverflow_open(void) {
    if (cf.win) return -1;
    memset(&cf, 0, sizeof cf);
    if (open_page()) return -1;
    return open_covers(load_albums(), "Update Library first");
}

/* The Artists list's row `index` of `artists` (patch/artists.c; the caller keeps its list): the
 * same page on that artist's albums, titled with the artist (q2-pod's coverflow_artist). scope is the
 * list's stock class: CLASS_ARTISTS, or CLASS_COMPOSERS for a composer (loadAlbumList(0xf005, row) is
 * getAlbumByComposer with the same last "All songs" row; the album page is then class 0xff02 -> 0xff14).
 * Back leaves it for the list. 0 once the page is up, -1 if it could not open. */
int coverflow_artist(void *artists, unsigned index, unsigned scope) {
    void *row = artists && index < deque_size(artists) ? deque_at(artists, index) : (void *)0, *title;
    if (cf.win || !row) return -1;
    memset(&cf, 0, sizeof cf);
    cf.scoped = ARTIST_ALBUMS;
    cf.scope = scope == CLASS_COMPOSERS ? CLASS_COMPOSERS : CLASS_ARTISTS;
    cf.artist_row = _create_deque("stSongInfo");
    if (!cf.artist_row) return -1;
    deque_init(cf.artist_row);
    _deque_push_back(cf.artist_row, row); /* a copy, as the stock queries push rows */
    if (open_page()) {
        if (!cf.win) { /* else the window's on_destroy frees it */
            deque_destroy(cf.artist_row);
            cf.artist_row = (void *)0;
        }
        return -1;
    }
    title = widget_lookup(cf.win, "label_title", 1);
    if (title) {
        widget_set_text_utf8(title, cc_str(row, REC_TITLE));
        widget_resize(title, NAV_VIEW_X - widget_get_prop_int(title, "x", 0),
                      widget_get_prop_int(title, "h", 0)); /* ends before the button's slot */
    }
    return open_covers(load_artist(), "No albums");
}

static int cf_page_up(void) { return cf.win != (void *)0; }

static int cf_reopen_open(void *d, unsigned scope) { return d ? coverflow_artist(d, 0, scope) : coverflow_open(); }

int coverflow_reopen(void *artist_row, unsigned scope) {
    static const m1_reopen_t re = {"m1plus_cover_page", cf_page_up, cf_reopen_open};
    void *d = (void *)0;
    if (artist_row) {
        if (!deque_size(artist_row) || !(d = so_row_deque(deque_at(artist_row, 0)))) return -1;
    }
    return m1_reopen(&re, d, scope);
}
#endif /* CF_HOST */
