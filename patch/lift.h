/* A list row lifted by its handle in an Edit mode (patch/lift.c, docs/modules/selmode.md "Reorder"): a playlist's songs (patch/songs.c) and Radio's My Stations (patch/radiopage.c). The press in the
 * handle's zone lifts the row at once; it follows the finger, the others close up around its slot, a finger near the list's top or the select bar scrolls the list on a timer. The page paints the
 * rows (m1_lift_vrow / m1_lift_row_at, m1_lift_y) and writes the new order at the drop.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 */
#pragma once

typedef struct {
    void *sv, *view; /* the list and its content view */
    int row, top, count,
        max; /* the rows' pitch, row 0's content y, the rows, the list's largest offset: all set by the page before m1_lift_start */
    int on; /* the lifted row + 1 (0: none) */
    int slot, grab, fy,
        slide; /* the slot the row would land in, the finger's offset on the row's top, the finger's y in the window (the list's top 0), the list's yslidable before */
    unsigned timer; /* the auto-scroll near the list's top or the select bar */
} m1_lift_t;

/* Where row r is once row `from` has moved to `to` (the rows between shift by one). */
static inline int m1_moved(int r, int from, int to) {
    if (r == from) return to;
    if (from < to && r > from && r <= to) return r - 1;
    if (to < from && r >= to && r < from) return r + 1;
    return r;
}

/* The press or release e (in view) is in the handle's zone, x SG_HANDLE_X .. + SG_HANDLE_W. */
int m1_lift_zone(void *view, void *e);
/* The press e on row a's handle: the row lifts, the touch is grabbed at the list and the list's sliding goes off (m1_lift_sv keeps it off, patch/scroll.c). */
void m1_lift_start(m1_lift_t *l, int a, void *e);
/* A move: the row follows the finger, the slot under its middle, the edge timer when the finger is near an edge. */
void m1_lift_follow(m1_lift_t *l, void *e);
/* The release (e may be NULL): the slot under it, the lift over. 1 when the row landed in another slot: *from the row, *to the slot. */
int m1_lift_drop(m1_lift_t *l, void *e, int *from, int *to);
/* The lift is let go, nothing moved: the timer removed, the touch released, the list slides again. Safe at any time. */
void m1_lift_end(m1_lift_t *l, int repaint);
/* The position row r is shown at (the lifted row's own is the slot, drawn empty), and the row shown at position p (-1: the empty slot). */
int m1_lift_vrow(const m1_lift_t *l, int r);
int m1_lift_row_at(const m1_lift_t *l, int p);
/* The lifted row's top in the window. */
static inline int m1_lift_y(const m1_lift_t *l) { return l->fy - l->grab; }
