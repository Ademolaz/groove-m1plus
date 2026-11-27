# Add to Playlist picker

**Sources:** `patch/picker.c`, `patch/picker.h` (the add and the copies), `patch/playlists.c` (pick mode),
`patch/songops.c` (`so_add`, `so_song_key`), `patch/rowmenu.c` (`rowmenu_make_glyph`), `patch/playmore.c` (`pm_on_addpl`), `PICKER_PINS` in `tools/pod.py`.
Our own picker replaces the stock one. Add on the Songs page and the album page (`so_add`) opens it,
and so does Add to playlist on Now Playing's More sheet (`picker_open_rec`, [More menu](playmore.md));
the stock `playlist_page` in picker mode is only the fallback.

## Choice: a page, not a sheet

Our Playlists page in list mode, titled "Add to Playlist". A glass sheet (the Playlists "..." card, the Songs Sort card) is for a handful of fixed rows; the picker
lists up to 100 playlists with mosaics and counts, so it needs the scrolling list, the mosaic loader and the row painter the Playlists page already has. One
code path, the same rows the user knows, nothing new to keep in step. The design is the page's: neutral greys, 64 px rows (52 px mosaic, name, count), the
pressed row `#333334`.

- Navbar: Back (glass chevron `ah_nav_back`) and the title "Add to Playlist" (the Songs pill's text, short in all 13 languages; its label is widened to `SG_SELALL_X`, as
  in select mode). Once any row has a pending change, Back switches to the glass `×` (`ah_nav_close`) and `btn_backtoplayer` appears as the glass `✓` (`ah_nav_done`). The "..." and list-plus buttons are hidden and insensitive; the page is always the list (the saved grid / list choice is
  the Playlists page's own and is not written). The playlists after the two pinned rows follow the Playlists page's saved order (`playlists-sort`: Title A–Z by default, or any of its orders); the picker has no card to change it. A playlist that changes is stamped as updated (`plm_updated`, [playlists](playlists.md) "Order").
- Row 0: "New playlist" (the stock key `playlist_create`, the New playlist keyboard's title), a white plus on a dark rounded square (`pl_plus`), no count and no checkbox. A tap opens our keyboard
  (`keyboard_open`, as the Playlists New); its Done creates the playlist (`createPlayListItem`: -1 full and -2 exists say the stock message and leave the picker
  open), reloads the picker keeping existing pending marks, and auto-checks the new playlist so the user can still adjust other rows before tapping `✓`.
- Row 1: "Favorites" (our own key, the Favorites row of the Extras page, translated in all 13 languages), a white filled star (24 px alpha bitmap made at open by `pl_make_star`, 4 x 4 samples a pixel; the same glyph as the Favorites icon, which the repo draws as a star everywhere, not a heart) on the New row's dark rounded square, no count, with a right-side checkbox. `pl_v()` is 2 in pick mode (the rows before the playlists).
- Rows 2..n: the playlists, the name, "N tracks" once read (the page's loader, one playlist a tick), and a right-side checkbox.
- Back: closes directly when no changes are pending; when changes are pending (`×`), asks "Discard changes?" (`pod_confirm`) before closing.

## Multi-select and membership

Every row after "New playlist" (Favourites and each playlist) shows a right-side 26 px circle (`PL_PICK_MARK_X`, text clipped to `PL_PICK_TEXT_W`) once its membership scan has run (or while it has a pending edit, or when `picker_count() == 0`); unscanned rows leave the circle blank until scanned:

- **Checked (`selected`):** holds every song being added, or pending add (`want > 0`).
- **Unchecked (`unselect`):** holds none of them, or pending remove (`want < 0`).
- **Partial (`pick.part`, grey `#8E8E93` circle with a centred black minus bar):** holds some of the songs being added (`0 < has < picker_count()`) with `want == 0`.

Tapping an unscanned row scans it synchronously first; if it already holds some or all of the songs, its real mark is revealed without queueing a removal (a second tap toggles it). Otherwise a tap updates `want` (`0` unchanged, `+1` add, `-1` remove) without closing the picker:

- Unchecked (none there) toggles `0 <-> +1`.
- Checked (all there) toggles `0 <-> -1` (unchecking removes the songs from that playlist or Favourites on `✓`).
- Partial cycles `0 (partial) -> +1 (checked, add remaining) -> -1 (unchecked, remove existing) -> 0 (partial)`.

- **Which songs.** `picker_open` keys the marked rows of its copy with `so_song_key` (path and CUE span, two FNV words: what stock's duplicate check
  compares; the Add Songs page keys a playlist the same way), sorted, each once (`pk_make_keys`). `picker_count` is how many.
  A marked row that is not a song (`REC_TYPE` 8) makes none: the Folders page's folders, playlist files and storages, which
  `batch_add_file` turns into a folder's direct audio files or nothing. Then every row starts unchecked and toggles `0 <-> +1` only.
- **Which rows.** The loader's scan of a playlist already reads all its songs (`pl_scan`, for the count). In pick mode it also counts the keys that
  list holds (`picker_in`: a binary search a song, a bit a key so a song the playlist has twice counts once) into `info_t.has`. Favourites (row 1) is
  scanned too: `picker_in_fav` runs the stock query `loadLocalClassList(0xf00a)` (music only, hook 6) and puts the browsing record back.
- `pl_load` keeps the scans while the database is unchanged and preserves pending `want` edits by playlist id across reloads (such as after New playlist).

## What it does on Done (`✓`)

Tapping `✓` (`pl_on_done`) commits every row with `want != 0`, shows one summary toast, and closes the picker's window:

- **Add (`want > 0`):** `picker_add(id, name)` runs stock's `batch_add_file` on the copy and marks (`CLASS_PLAYLISTS` with playlist id, or `CLASS_FAV` with id 0 for Favourites; duplicates skipped by stock) and stamps a playlist as updated (`plm_updated`). The prologue of `batch_add_file` and the handler's class, call and 5th-argument words are pinned (`PICKER_PINS`).
- **Remove (`want < 0`):** `picker_remove(id, name)` calls `deleteMusicFromFav` per marked row for Favourites; for a playlist, it loads that playlist's songs, matches rows by `so_song_key` (`REC_ID > PL_MAX`), and removes only those row ids through `so_remove_ids` (never stock's `deleteMusicFromPlaylist`, which deletes from every playlist), stamping the playlist as updated.
- **Toast & failures:** when every edit succeeds, a single add keeps the stock message (`msg_addplaylistsuccess` / `msg_addfavsuccess`, or `"Added N of M songs"` when partial), a single remove toasts `"Removed from Playlist"` / `"Removed from Favorites"`, multiple changes toast `"Playlists updated"`, and the window closes. If any operation fails, succeeded rows clear their pending state while failed edits stay pending, the picker stays open for retry, and a failure toast (`"Can't remove from playlist"` or `msg_addfailed`) is shown.

**The copies.** The Playlists page reads every playlist to show its count and mosaic (`loadLocalClassList(0xff13)`), and each read replaces `*pdeq_showlist`, the list
the add needs. So `picker_open` copies the list (`cc_copy_list`: the page's `count` rows must be the stock list's, else -1) and the marks (the page's bitset)
when it opens; `picker_add` fills the stock selection vector from the copy of the marks (`so_selection`, as the stock-picker path did) and passes the copy to
`batch_add_file`. The call writes the new ids into the copy's records (stock writes them into the shown list's); the caller reads its list again anyway.

**One record.** `picker_open_rec(class, rec)` is the picker for a record that is in no shown list (the playing row of the queue): the list is a one-row copy
of it (`so_row_deque`) with its one mark, and `*pdeq_showlist` is not read. Everything after the open is the same.

**The browsing record.** Those queries also set the browsing class, `classinfo[0..1]` and the navigation title. The picker saves them at open and puts them back
after every query it runs (`picker_restore`: after each playlist scan, the playlist list, the creating query) and when the page is gone (`picker_release`, from
the page's destroy), so the caller's own restore on its to-foreground (which `so_add` still sets up: `title_save`, `*picker`) finds them as they were, and its
reload of the list uses them. The stock picker's side effects (class `0xf00b`, the saved title) do not happen: stock's page never runs.

**Over our Playlists page.** The Playlists page keeps its state in one struct (`pl`). When the picker opens while the Playlists page exists (Playlists >
a playlist's Songs page > Add, or the Playlists page's own long press sheet > Add to Playlist), the state is copied aside (`calloc`) and `pl` is the picker's; the
page's destroy puts the copy back. A Playlists page still in front is sent to the background first (`pl_on_bg`: its loader stopped, its sheet closed), and its
window's to-foreground and to-background handlers act only for their own window (`ctx` is the window), so the original window's events never touch the
picker's state. Its to-foreground, once the picker has gone, reads it again.

**Over an embedded keyboard.** A page that keeps our keyboard embedded (Search, [keyboard](keyboard.md)) holds the one keyboard, so New playlist's
`keyboard_open` would refuse. `pk_open` sets the embedded keyboard aside (`keyboard_park`) before the page opens and `picker_release` gives it back
(`keyboard_unpark`): the field's text, the layer and the pad's shown state come back; a pinyin composition in progress is dropped.

**Fallback.** `picker_open` returns -1 and `so_add` runs the stock path exactly as before (the selection into the stock vector, `playlist_page` with `PICKER_ADD |
class`) when: the stock list is not the one the marks are of, the copies cannot be made, the window `m1plus_playlists` does not open, the asset lacks a widget,
or a picker is already open. The SD file `/mnt/mmc/m1plus-off` disables the whole payload (then stock's page is the only one).
