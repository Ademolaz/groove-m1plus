# Favourite star: the favourites set and the star after a title

A favourite song shows a small grey star right after its title in the list rows. The pages ask one shared set, which holds stock's `myfav` table as hashes.

**Sources:** `patch/favset.c` / `favset.h` (the set, the star's painter), `patch/songs.c` (`sg_star_w`, `sg_title_room`, `sg_paint_rows`, `sg_paint_float`, `sg_on_fg`), `patch/albumpage.c` (`ab_paint`, `ab_on_fg`), `patch/queuepage.c` (`qp_star_w`, `qp_paint`, `qp_on_fg`), `patch/folders.c` (`fo_paint_rows`, `fo_on_fg`), `patch/search.c` (`se_star_w`, `se_paint_rows`, `se_on_fg`),
`patch/grid.h` (`grid_tile_t.favw`), `patch/rowmenu.c` (`rm_favorite`), `patch/picker.c`, `patch/pulldown.c` (the writers that mark the set dirty), `patch/offsets.inc` (`FS_*`),
`tools/mod_icons.py` (`SG_STAR`), `patch/pcmodel.c` (`pq_filter`, the music-only Favourites statement).

## What the user sees

- **The star**: Lucide `star` filled solid, `FS_STAR` 10 px square, `#8E8E93` (`FS_STAR_RGB`). It is always this grey and never takes the accent.
- **Where**: `FS_STAR_GAP` 6 px after the last drawn pixel of the title (after the ellipsis when the title is cut). Its centre is `FS_STAR_DY` -1 px from the middle of the title's text box (1 px above it): on the middle of the capitals and digits, which sit 2 px above it, within half a pixel.
- **Room**: a favourite's title has `FS_STAR_ROOM` 16 px (star plus gap) less room, so only favourite rows are cut earlier. Other rows are unchanged, pixel for pixel.
- **Where it shows**: every list of the Songs page (the library, playlists, genre and artist songs, Recently Added / Played, Most Played, Hi-Res) the album page, the Queue page (Up Next and the earlier tracks of folder playback, never the playing track's header), Folders (audio files only: no folder, playlist file or storage) and Search (song rows). Not in the Favorites list itself (every
  row would have it), stock's or a source's. A source's row (Subsonic) shows it from `ls_row_t.fav`, the server's star, not from the set; the Queue page has no such flag, so a server track there has none.
- **Which songs**: music favourites only (the Queue page also skips a server track by `qp_srv`). Podcast episodes and audiobook parts saved in the same table are not favourites here.
- **When it changes**: a star toggled from the row sheet (`rm_favorite`) appears or disappears on that row when the sheet closes. A star toggled elsewhere (Now Playing's own star, the pull-down card, the picker's Favourites) shows when the page is in front again.

## The set (`patch/favset.c`)

- **Key**: what stock's `checkFavExist` (0x4ee210) matches: file name (`REC_NAME`), path (`REC_PATH`) and both CUE times (`REC_CUE_START`, `REC_CUE_END`). `select * from myfav where filename=... and fileurl=... and time=... and time_end=...`
  is exact (BINARY, case sensitive), so the hash is over the raw strings. A CUE track and its image are different songs.
- **Load**: one `toolsQueryDbTable` call with stock's own `getAllFav` text `select * from myfav` and our row callback. The Library filter (`pq_filter`) rewrites that text to the music-only statement, so no episode or book row is read.
  The callback reads columns 1, 2, 12 and 13 of the table's 18 (the ones the song row callback 0x4e9058 takes as name, path, `time`, `time_end`); no record is built. The call clears `*tools_pdeq_directory`, which nothing of ours keeps;
  `*pdeq_showlist`, which the open page may be showing, is not touched (`loadLocalClassList(0xf00a)` would replace it, so it is never used here).
- **Storage**: an open-addressing table of `FS_SLOTS` 8192 entries of two words (64 KB, from the heap on the first read, kept). Each song is two independent 32-bit hashes of its key (FNV-1a, and a rotate-xor-multiply of its own),
  so a wrong star needs two different songs with the same 64-bit pair. Lookups are O(1)-ish and run no SQL.
- **Cap**: `FS_MAX` 4096 songs. Rows past that, in the table's order, have no star. A failed query, or no memory, leaves the set empty (no stars) and is not asked again until the next `fs_dirty`.
- **Freshness**: `fs_dirty()` marks the set stale; the next `fs_has` reads it again (once). It is called after each of our writers (`rm_favorite`, the pull-down card's star `cc2_on_fav`, the picker's Favourites add and remove) and in
  each page's open and foreground handlers (Songs, album page, Queue, Folders, Search), which covers stock's Now Playing star: the set outlives the pages, and a newly opened window gets no foreground event. Nothing reads the set per paint: a paint after the read is a hash lookup per visible row.
- **Interface**: `fs_has(name, path, cue_start, cue_end)` (needs only those four values), `fs_has_rec(rec)` for a stock record, `fs_dirty()`, and `fs_star_after(canvas, win, tile, x, y, h, view_h)` which draws the star
  (`sg_star` as a bitmap whose alpha is the image's coverage and whose colour is `FS_STAR_RGB`, the handle's way; made once at the first paint).

## How a row is cut

The page asks for each visible row's room before it fits the title: `fw = FS_STAR_ROOM` for a favourite, else 0. The tile keeps the last `fw` in `grid_tile_t.favw`; when the answer differs the title is cut again from the record
(`sg_title_room`, or `grid_set` and `fit = 0` on the album, Queue and Search pages; Folders uses `fo_prep`, which its narrow-row test already did), then `grid_text` gets `room - fw` and `fs_star_after` draws the star after the fitted title (it measures the drawn text with the canvas's title style).
The pages that have a stock record call `fs_has_rec(rec)` on the row's record: Folders' rows are the folder's stock records (REC_NAME, REC_PATH, CUE times), the same record stock's own star is called on, so the key is the song's. Search asks a source's `row` reader for `ls_row_t.fav`. The tile comparison is what makes a toggle take effect at once; there is no generation number.

## Geometry per page

The star is at `x = title_x + width(drawn title) + FS_STAR_GAP`, `top = box_y + box_h // 2 - FS_STAR // 2 + FS_STAR_DY`; a favourite's title is cut for `room - FS_STAR_ROOM`. Per page (row top `y`):

| Page | title x | title box y | h | room |
|---|---|---|---|---|
| Songs | `LIST_TEXT_X` (+ `SG_SEL_COL` in select mode) | `y + LIST_TITLE_Y` | `LIST_TITLE_H` | `sg_text_end() - tx` (the "..." zone or the rail edge) |
| Album page | `AB_NUM_X` + number width + `AB_NUM_GAP` | `y + AB_TEXT_Y` | `AB_TEXT_H` | `AB_TEXT_END` (or the "..." edge) `- title_x` less the marks |
| Queue | `LIST_TEXT_X` | `y + LIST_TITLE_Y` | `LIST_TITLE_H` | `QP_TEXT_END - LIST_TEXT_X` (the "..." edge in edit mode) |
| Folders | `FO_TEXT_X` (folders.c, 56) | `y + (row_h - LIST_TITLE_H) // 2` | `LIST_TITLE_H` | `FO_TEXT_END - FO_TEXT_X` (folders.c; 256 for a file row) |
| Search | `SE_TEXT_LEFT` (search.h) | `y + SE_TITLE_Y` (search.h) | `LIST_TITLE_H` | `SE_END_PLAIN - SE_TEXT_LEFT` (search.h) |

Folders' key is the row's stock record (`REC_NAME`, `REC_PATH`, `REC_CUE_START`, `REC_CUE_END`) via `fs_has_rec`, the same record stock's favourite call takes on a file of that list.

## Limits

- The set holds `FS_MAX` 4096 songs; rows past the cap have no star.
- A server track in the Queue page has no star (no flag there); a source's own rows (Subsonic) show the server's star.
- A star toggled from the row sheet appears or disappears when the sheet closes, not while it is open.

## Previews

`tools/preview/preview_icons.py` `fav_star` draws the star for the shared previews (Songs, album page, Queue, Folders, Search), from the same geometry.
