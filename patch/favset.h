/* The favourite songs as a set (patch/favset.c, docs/modules/favset.md): which songs are in stock's myfav table, for the small star after a favourite's title in the list rows.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * A song is in the set when stock's own check (checkFavExist) would find it: the file name, the path and the CUE start and end times. The set is read with one query
 * (the music favourites only: the Library filter drops the Podcasts and Audiobooks rows) and kept as hashes. Nothing here runs SQL per row or per paint.
 */
#pragma once
#include "grid.h"

/* 1 when (name, path, cue_start, cue_end) is a favourite: the fields of a stock song record (REC_NAME, REC_PATH, REC_CUE_START, REC_CUE_END). Reads the set first when it is dirty; 0 when
 * the query failed, there is no memory, or the set was full when the song's row came (FS_MAX). */
int fs_has(const char *name, const char *path, int cue_start, int cue_end);
/* The same for a stock song record. */
int fs_has_rec(void *rec);
/* A favourite was added or removed (or may have been: stock's own star changes the table without calling us): the next lookup reads the set again. */
void fs_dirty(void);
/* The star of a favourite's row, FS_STAR px square in FS_STAR_RGB, FS_STAR_GAP px after the end of the drawn title of tile t (grid_text fitted it to its room less FS_STAR_ROOM), its
 * centre FS_STAR_DY px from (below; negative: above) the middle of the title's box (x, y, h): the box grid_text was given. The canvas has the title's text style. Cut at the view's edges (view_h > 0). */
void fs_star_after(void *canvas, void *win, const grid_tile_t *t, int x, int y, int h, int view_h);
