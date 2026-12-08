# Most Listened

**Sources:** `patch/mostlisten.c`, the Home menu asset's section widgets (`pod_shelf`, `pod_sh_head`; `tools/pod_ui.py`
`shelf()`), the Albums grid's cells (`patch/grid.c`), constants `ML_*`, `GRID_*`, `SH_*` in `offsets.inc`.
**Tests:** `test/pod/mostlisten.py`.

Home's section under the menu rows in the Retro redesign (it took the Recently Played shelf's place): the
`ML_TILES` (10) songs stock's Most Played list ranks first, two covers a row, the song's title and artist under each.

- **Start.** `home.c` calls `mostlisten_start(win)` for the Home instance. It sets the header to the translation of
  "Most Listened", binds the window's destroy / to-background / to-foreground and the section's paint and pointer
  events, and arms one `ML_FIRST_MS` one-shot. The first paint reads nothing.
- **The list.** The one-shot copies stock's Most Played list (`cc_often`: `loadLocalClassList(CLASS_OFTEN)`) and
  sizes the section (`SH_H(rows)`, rows = ceil(songs / 2)); no song played yet: no section, the menu as it was. A
  to-foreground reads it again at every to-foreground of the Home menu.
- **Covers.** The album's cache file (`cc_album_key`; for a compilation track, the album row's key,
  `cc_album_rep_key`, asked once), one decode per `ML_TICK_MS` tick and only near the viewport; the shared
  placeholder when there is no file. Paint never decodes.
- **Tap.** A press released close to where it began, on the same cell, plays that song: the list is read again, the
  row found by path (and CUE start), and `pod_open_player(list, row, CLASS_OFTEN)` opens Now Playing on the Most Played
  list. A song the list no longer has: nothing plays. A drag scrolls the menu and plays nothing.
- **Failure.** A missing widget, a failed registration or no timer: nothing starts, the menu is as it was.

## Covers made later

A tile drawn before its album's cover existed shows the placeholder. At every to-foreground of the Home menu such tiles are tried again
(`ml_retry`: art back to 0, the album row's key asked for once more), one cover a tick, so a cover built after the tile (a cover pass that
was still running, Rebuild Covers, Find Cover) shows the next time Home comes to the front.

