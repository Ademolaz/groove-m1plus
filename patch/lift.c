/* A list row lifted by its handle in an Edit mode (patch/lift.h, docs/modules/selmode.md "Reorder").
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 */
#include "offsets.inc"
#include "stock.h"
#include "scroll.h"
#include "common.h"
#include "grid.h"
#include "lift.h"

static m1_lift_t *lf_cur __attribute__((section(".scratch"))); /* the one lift there can be, for the edge timer */

static int lf_off(const m1_lift_t *l) { return grid_sv_off(l->sv); }

int m1_lift_zone(void *view, void *e) {
    int pt[2];
    if (!view || !e) return 0;
    grid_ev_local(view, e, pt);
    return pt[0] >= SG_HANDLE_X && pt[0] < SG_HANDLE_X + SG_HANDLE_W;
}

int m1_lift_vrow(const m1_lift_t *l, int r) { return l->on ? r == l->on - 1 ? r : m1_moved(r, l->on - 1, l->slot) : r; }

int m1_lift_row_at(const m1_lift_t *l, int p) {
    int a = l->on - 1, s = l->slot;
    if (!l->on) return p;
    if (p == s) return -1;
    if (a < s && p >= a && p < s) return p + 1;
    if (s < a && p > s && p <= a) return p - 1;
    return p;
}

/* The slot the lifted row's middle is over (clamped to the list). */
static void lf_slot(m1_lift_t *l) {
    int s = l->fy - l->grab + lf_off(l) + l->row / 2 - l->top;
    s = s < 0 ? 0 : s / l->row;
    if (s > l->count - 1) s = l->count - 1;
    l->slot = s;
}

/* Which way the finger asks the list to scroll: -1 near the top, 1 near the select bar, 0 else; and where one tick takes the list (the offset when it is at an end). */
static int lf_edge_dir(const m1_lift_t *l) {
    return l->fy < SG_EDGE ? -1 : l->fy >= GRID_VIEW_H - SG_BAR_H - SG_EDGE ? 1 : 0;
}
static int lf_edge_to(const m1_lift_t *l, int d) {
    int to = lf_off(l) + d * SG_EDGE_STEP;
    return to < 0 ? 0 : to > l->max ? l->max : to;
}

static int lf_on_edge(const void *unused) {
    m1_lift_t *l = lf_cur;
    int d, to;
    (void)unused;
    if (!l) return RET_OK;
    d = l->on ? lf_edge_dir(l) : 0, to = lf_edge_to(l, d);
    if (!d ||
        to ==
            lf_off(
                l)) { /* not near an edge or at the end of the list: the timer ends (a move near the edge starts it again) */
        l->timer = 0;
        return RET_OK;
    }
    widget_set_prop_int(l->sv, "yoffset", to);
    lf_slot(l);
    grid_sv_redraw(l->sv);
    return RET_REPEAT;
}

static void lf_edge_arm(m1_lift_t *l) {
    int d = lf_edge_dir(l);
    if (l->timer || !l->on || !d || lf_edge_to(l, d) == lf_off(l)) return;
    l->timer = timer_add(lf_on_edge, (void *)0, SG_EDGE_MS);
}

void m1_lift_start(m1_lift_t *l, int a, void *e) {
    int pt[2];
    if (lf_cur && lf_cur != l) m1_lift_end(lf_cur, 0);
    grid_ev_local(l->view, e, pt);
    l->on = a + 1, l->slot = a, l->grab = pt[1] - (l->top + a * l->row), l->fy = pt[1] - lf_off(l);
    l->slide = widget_get_prop_int(l->sv, "yslidable", 1);
    widget_set_prop_int(l->sv, "yslidable", 0);
    lf_cur = l;
    m1_lift_sv = l->sv;
    widget_grab(l->sv,
                l->view); /* (stock refuses it when the list has another grab: the sliding is off all the same) */
    grid_sv_redraw(l->sv);
}

static void lf_follow(m1_lift_t *l, void *e) {
    int pt[2];
    grid_ev_local(l->view, e, pt);
    l->fy = pt[1] - lf_off(l);
    lf_slot(l);
    grid_sv_redraw(l->sv);
}

void m1_lift_follow(m1_lift_t *l, void *e) {
    if (!l->on || !e) return;
    lf_follow(l, e);
    lf_edge_arm(l);
}

void m1_lift_end(m1_lift_t *l, int repaint) {
    if (!l->on) return;
    l->on = 0;
    m1_timer_stop(&l->timer);
    if (lf_cur == l) lf_cur = (m1_lift_t *)0;
    if (m1_lift_sv == l->sv) m1_lift_sv = (void *)0;
    if (l->sv) {
        widget_ungrab(l->sv, l->view);
        widget_set_prop_int(l->sv, "yslidable", l->slide);
    }
    if (repaint) grid_sv_redraw(l->sv);
}

int m1_lift_drop(m1_lift_t *l, void *e, int *from, int *to) {
    if (!l->on) return 0;
    if (e && l->view) lf_follow(l, e);
    *from = l->on - 1, *to = l->slot;
    m1_lift_end(l, 1);
    return *to != *from;
}
