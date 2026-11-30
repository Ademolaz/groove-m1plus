/* The Albums page (patch/albums.c) for callers that open it on a library source (patch/libsrc.h).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 */
#pragma once
#include "libsrc.h"

/* The page on src's albums: artist NULL every album, else src's artist record (the caller keeps it) and that artist's. NULL or &lib_stock is the stock page. 0 once up, -1 window did not open, -2 asset not ours. */
int albums_open_src(const lib_src_t *src, void *artist);

int albums_open(void); /* Albums, our page in the mode used last (grid or list) */
int albums_page_up(void); /* the window is not destroyed yet */
/* albums_open_artist, but an Albums page in the stack is closed first and the open follows its destroy (m1_reopen): 0 up, 1 pending, -1 immediate failure. */
int albums_reopen_artist(void *artists, unsigned index, unsigned scope);
int albums_open_artist(void *artists, unsigned index, unsigned scope); /* 0 once up, -1 when the window will not open */
