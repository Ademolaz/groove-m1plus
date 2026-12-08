/* M1+ Music list gestures: a swipe never plays a song, and a touch on a coasting list stops it.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * Every stock list is list_view > scroll_view > list_item rows. The stock code (docs/modules/gestures.md)
 * has two holes. (1) A row cancels its press (and the scroll_view cancels it for every child) only when a MOVE crosses
 * the 10 px threshold. The scroll_view sees the pointer-up after its rows: a release far from the press with no MOVE
 * past the threshold in between (sparse touch samples in a quick flick) reaches the row as a click while the list
 * flings. (2) A touch on a list that is still animating its fling presses and clicks the row under the finger, and the
 * drag that follows cannot move the list until the animation ends.
 *
 * One hook, and no code of the stock app is overwritten: the on_event_before_children slot of g_scroll_view_vtable
 * (0x97e9c0, zero in stock), which widget_on_event_before_children (0x66ae34) calls for every pointer event of a
 * scroll_view before the event goes down to its children. It runs only for touches inside a scroll_view; never at boot,
 * in paint or in the main loop. A MOVE costs three compares. No allocation, no syscall, no log: the kill switch
 * (/mnt/mmc/m1plus-off, or the flash one) is read once, at the first DOWN or UP, and the hook is a no-op for a session
 * that starts with it.
 *
 *  DOWN on a scroll_view whose scroll animator is running: the animator is destroyed and the stock end-of-animation
 *  handler runs (wa cleared, the end events), then the scroll_view takes the press itself (widget_dispatch: grab,
 *  velocity, press position) and the event is stopped, so the rows below never see this DOWN. The rest of the gesture
 *  is stock: a drag scrolls from here, a plain tap does nothing (the row was never pressed, so its UP is no click).
 *  UP after the finger moved the threshold from where it came down, without the stock MOVE path having noticed
 *  (dragged is still 0): the same EVT_POINTER_DOWN_ABORT the stock MOVE path sends, before the rows see the UP, so the
 *  row that was pressed drops its press and the release is no click.
 * The threshold is the stock one and the stock axes: slidable ones only, so a horizontal drag inside a vertical list (a
 * slider in a settings row) is left alone; a scroll_view that snaps to pages is left to stock.
 */
#include "offsets.inc"
#include "stock.h"
#include "scroll.h"
#include "home.h"

#define B(w, off) (*(unsigned char *)((char *)(w) + (off)))
#define I(w, off) (*(int *)((char *)(w) + (off)))
#define P(w, off) (*(void **)((char *)(w) + (off)))

static int sc_state __attribute__((section(".scratch"))); /* 0 not read yet, 1 on, 2 kill switch */

/* Slow-drag smoothing (docs/modules/gestures.md "Slow drags"). The chip sends a slow held drag as bursts: about 10 px in
 * three reports, then nothing for 0.3 - 0.5 s. Each MOVE of a dragging vertical list sets the target t (where stock would
 * put the list); what is drawn glides from s0 to t over the time the previous burst took (sm_shown), and the MOVE's y is
 * rewritten so stock draws (and measures the velocity of) the glide, not the step. A timer keeps the glide going between
 * bursts. MOVEs that keep coming for SM_RUN_MS (a real swipe) pass through untouched. One list at a time: sv is the list
 * of the drag in progress, 0 when none. The tick checks the window is still on top before it touches the list. */
static struct {
    void *sv, *win;
    unsigned timer;       /* the glide timer, 0 when none */
    int t, s0, pass;      /* target and glide start offsets; pass: reports keep coming, stock as is */
    unsigned t0, tend;    /* the glide: from t0 (at s0) to tend (at t) */
    unsigned tlast, run0; /* the last MOVE; the start of the run of MOVEs without a gap */
    int ylast;            /* the last MOVE's y, as the chip sent it */
} sm __attribute__((section(".scratch")));

/* The list a tile or row is lifted in (a Home pin, patch/pins.c; a playlist row in Edit mode, patch/songs.c), for the hook below: yslidable off at the lift does not last, a layout turns it back on each
 * time (scroll_view_set_yslidable(sv, 1), 0x60f3e4), so the hook turns it off again before every pointer event of the lift reaches the list. */
void *m1_lift_sv __attribute__((section(".scratch")));

/* The length of every scroll animation (scroll_view_scroll_to @0x614724, tools/pod_pins.py FLING_EDITS): called with jal
 * in place of its `move a2, zero` (which moves into the delay slot), with the target in s1 (x), s2 (y) and the offset in
 * s4 (x), s5 (y). a1 = SC_DUR_PER_PX ms per px of the longer axis, within SC_DUR_MIN..SC_DUR_MAX, so a short glide (a
 * short list, the last bit to a list's end) is short instead of 1.2 s of creep. Uses v0 and v1 only: t9
 * (widget_animator_scroll_create, loaded before) and a3 (the easing) are live. */
#define SC_S_(x) #x
#define SC_S(x) SC_S_(x)
__asm__(".text\n.globl sc_dur\n.type sc_dur, @function\n.set push\n.set noreorder\nsc_dur:\n"
        " subu $a1, $s2, $s5\n sra $v0, $a1, 31\n xor $a1, $a1, $v0\n subu $a1, $a1, $v0\n"
        " subu $v1, $s1, $s4\n sra $v0, $v1, 31\n xor $v1, $v1, $v0\n subu $v1, $v1, $v0\n"
        " sltu $v0, $a1, $v1\n movn $a1, $v1, $v0\n"
        " addiu $v0, $zero, " SC_S(SC_DUR_PER_PX) "\n mul $a1, $a1, $v0\n"
        " sltiu $v0, $a1, " SC_S(SC_DUR_MIN) "\n beqz $v0, 1f\n nop\n jr $ra\n addiu $a1, $zero, " SC_S(SC_DUR_MIN) "\n"
        "1: sltiu $v0, $a1, " SC_S(SC_DUR_MAX) " + 1\n bnez $v0, 2f\n nop\n addiu $a1, $zero, " SC_S(SC_DUR_MAX) "\n"
        "2: jr $ra\n nop\n.size sc_dur, . - sc_dur\n.set pop\n");

static int sc_off(void) {
    if (!sc_state) sc_state = home_off() ? 2 : 1;
    return sc_state != 1;
}

/* |v| of a float's bits, whole px/s (no FPU code: the payload is built without one). */
static unsigned sc_abs_f(unsigned bits) {
    int e = (int)(bits >> 23 & 0xff) - 150;
    unsigned m = (bits & 0x7fffff) | 0x800000;
    if (e < -23) return 0;
    if (e > 7) return 0x7fffffff;
    return e >= 0 ? m << e : m >> -e;
}

/* The fling's distance, set at every release before the scroll_view's own UP reads it, the same on every vertical list whatever its asset says (stock's
 * scale makes a flick cover two seconds of the finger's speed in 200 ms, which the panel showed as a few big jumps). A release within SC_TAP_PX of the press
 * (a touch that stopped a glide, a tap) glides nowhere; a flick goes further the faster it is. Lists that snap to pages keep theirs. */
static inline void sc_fling(void *w, void *e) {
    int dy;
    unsigned v, s;
    if (!B(w, SC_YSLIDE) || B(w, SC_SNAP) || sc_off()) return;
    dy = I(e, PE_Y) - I(w, SC_DOWN_Y);
    if (dy < 0) dy = -dy;
    if (dy < SC_TAP_PX) {
        I(w, SC_YSCALE) = (int)SC_SCALE_TAP;
        return;
    }
    v = sc_abs_f(*(unsigned *)((char *)w + SC_VEL_Y) & 0x7fffffff);
    s = v < SC_SPEED_1 ? SC_SCALE_0 : v < SC_SPEED_2 ? SC_SCALE_1 : v < SC_SPEED_3 ? SC_SCALE_2 : SC_SCALE_3;
    I(w, SC_YSCALE) = (int)s;
}

/* Where the glide is at now: s0 at t0, the target at tend and after. */
static int sm_shown(unsigned now) {
    int span = (int)(sm.tend - sm.t0), el = (int)(now - sm.t0);
    if (span <= 0 || el >= span) return sm.t;
    if (el <= 0) return sm.s0;
    return sm.s0 + (sm.t - sm.s0) * el / span;
}

static void sm_stop(void) {
    if (sm.timer) timer_remove(sm.timer);
    sm.timer = 0;
    sm.sv = (void *)0;
}

/* The glide timer: draws the glide's position the way the stock MOVE path draws a drag (@0x614d9c: set the offset, the
 * scroll events, the redraw). Ends when the glide reached its target (the next burst starts a new one), and at once when
 * the list is no longer being dragged or its window is no longer on top (the list may be gone: it is not touched then). */
static int sm_tick(const void *info) {
    void *w = sm.sv;
    unsigned now;
    int s;
    (void)info;
    if (!w || window_manager_get_top_window(window_manager()) != sm.win || !B(w, SC_PRESSED) || !B(w, SC_DRAGGED) ||
        P(w, SC_WA)) {
        sm.timer = 0;
        sm.sv = (void *)0;
        return RET_REMOVE;
    }
    now = time_now_ms();
    s = sm_shown(now);
    if (s != I(w, SC_YOFF)) {
        stock_scroll_set_y(w, s);
        stock_scroll_moved(w);
        B(w, SC_MOVED) = 0;
        widget_invalidate_force(w, (void *)0);
    }
    if ((int)(now - sm.tend) >= 0) {
        sm.timer = 0;
        return RET_REMOVE;
    }
    return RET_REPEAT;
}

/* A MOVE on a pressed list, before the stock MOVE path sees it. Only a vertical-only list that is not snapping, not
 * coasting and not a lifted row's (patch/pins.c, patch/songs.c); only once the drag is past the stock threshold. */
__attribute__((noinline)) static void sm_move(void *w, void *e) {
    int dy;
    unsigned now, d;
    if (!B(w, SC_YSLIDE) || B(w, SC_XSLIDE) || B(w, SC_SNAP) || P(w, SC_WA) || w == m1_lift_sv) return;
    dy = I(e, PE_Y) - I(w, SC_DOWN_Y);
    if (!B(w, SC_DRAGGED) && dy < SC_DRAG_PX && dy > -SC_DRAG_PX) return; /* not dragging yet: stock */
    if (sc_off()) return;
    now = I(e, PE_TIME); /* the event's time: time_now_ms when the input thread read it (event_init), the tick's clock */
    if (sm.sv != w) { /* the drag's first move: the list is where the press left it */
        sm_stop();
        sm.sv = w;
        sm.win = widget_get_window(w);
        sm.s0 = I(w, SC_YOFF);
        sm.t0 = sm.run0 = now;
        sm.tend = now + SM_FIRST_MS;
        sm.ylast = I(e, PE_Y);
        sm.pass = 0;
    } else if (now - sm.tlast > SM_GAP_MS) { /* a new burst: glide on from where the list is drawn now */
        d = now - sm.t0;
        d = d < SM_MIN_MS ? SM_MIN_MS : d > SM_MAX_MS ? SM_MAX_MS : d;
        sm.s0 = sm_shown(now);
        sm.t0 = sm.run0 = now;
        sm.tend = now + d;
        sm.pass = 0;
    } else if (now - sm.run0 >= SM_RUN_MS)
        sm.pass = 1;
    d = (unsigned)(I(e, PE_Y) - sm.ylast + SM_FAST_PX - 1);
    if (d > 2 * SM_FAST_PX - 2) sm.pass = 1; /* a step of SM_FAST_PX or more: a swipe, not the chip's slow steps */
    sm.ylast = I(e, PE_Y);
    sm.tlast = now;
    sm.t = I(w, SC_YSAVE) - dy;
    if (sm.pass) { /* a swipe: stock as is; the next burst glides on from the finger */
        sm.t0 = sm.tend = now;
        if (sm.timer) timer_remove(sm.timer);
        sm.timer = 0;
        return;
    }
    if (B(w, SC_DRAGGED)) I(e, PE_Y) = I(w, SC_DOWN_Y) + I(w, SC_YSAVE) - sm_shown(now);
    if (!sm.timer) sm.timer = timer_add(sm_tick, (void *)0, SM_TICK_MS);
}

/* The release of a smoothed drag: stock reads the release from where the glide is drawn, so it does not jump to the
 * finger or fling from the step. A swipe (pass) releases as stock. */
static void sm_up(void *w, void *e) {
    int d = I(e, PE_Y) - sm.ylast;
    if (!sm.pass && d < SM_FAST_PX && d > -SM_FAST_PX && B(w, SC_DRAGGED) && B(w, SC_PRESSED))
        I(e, PE_Y) = I(w, SC_DOWN_Y) + I(w, SC_YSAVE) - sm_shown((unsigned)I(e, PE_TIME));
    sm_stop();
}

__attribute__((noinline)) static int sc_down(void *w,
                                             void *e) { /* noinline: a MOVE (the common event) stays frameless */
    void *wa = P(w, SC_WA);
    if (!wa || B(w, SC_SNAP) || sc_off()) return RET_OK;
    if (I(wa, SC_AN_STATE) != SC_AN_RUNNING || P(wa, SC_AN_WIDGET) != w)
        return RET_OK; /* not a live animator of this list: stock */
    widget_animator_destroy(wa);
    stock_scroll_done(w, (void *)0);
    widget_dispatch(w, e);
    return SC_RET_STOP;
}

__attribute__((noinline)) static int sc_up(void *w, void *e) {
    unsigned ev[12];
    int dx, dy, d, i;
    if (!B(w, SC_PRESSED)) return RET_OK; /* not a touch of this list: nothing to fling */
    sc_fling(w, e);
    if (B(w, SC_DRAGGED) || B(w, SC_SNAP)) return RET_OK;
    dx = I(e, PE_X) - I(w, SC_DOWN_X);
    dy = I(e, PE_Y) - I(w, SC_DOWN_Y);
    if (dx < 0) dx = -dx;
    if (dy < 0) dy = -dy;
    d = B(w, SC_YSLIDE) ? dy : 0;
    if (B(w, SC_XSLIDE) && dx > d) d = dx;
    if (d < SC_DRAG_PX || sc_off()) return RET_OK;
    for (i = 0; i < 12; i++)
        ev[i] = ((unsigned *)e)[i]; /* the stock MOVE path's copy of the pointer event (0x30 bytes) */
    ev[0] = EVT_POINTER_ABORT;
    widget_dispatch_event_to_target_recursive(w, ev);
    return RET_OK;
}

/* g_scroll_view_vtable.on_event_before_children (tools/pod.py patch_scroll): widget_on_event_before_children passes the
 * widget and the event, both non-null. Anything but a pointer DOWN or UP is stock. */
int m1plus_scroll_event(void *w, void *e) {
    unsigned type = *(unsigned *)e & 0xffff;
    if (w == m1_lift_sv)
        B(w, SC_YSLIDE) =
            0; /* a Home pin or a playlist row is lifted (patch/pins.c, patch/songs.c): the list does not slide with its drag or fling at its drop, whatever a layout set since the hold; no late-drag abort either */
    if (type == EVT_POINTER_MOVE) {
        if (B(w, SC_PRESSED)) sm_move(w, e);
        return RET_OK;
    }
    if (sm.sv) {
        if (type == EVT_POINTER_UP && sm.sv == w)
            sm_up(w, e);
        else if (type == EVT_POINTER_DOWN || sm.sv == w)
            sm_stop(); /* a new press, or the list's touch ended some other way (an abort) */
    }
    if (type == EVT_POINTER_DOWN) return sc_down(w, e);
    if (type == EVT_POINTER_UP) return sc_up(w, e);
    return RET_OK;
}
