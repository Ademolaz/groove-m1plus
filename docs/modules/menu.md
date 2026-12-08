# Menu and Extras layout

**Sources:** `tools/pod_pages.py` (rows, actions), `tools/pod_ui.py` (assets), `patch/menu.c`
(runtime arrangement). User instructions: the
[guide](../guide.md#find-your-way-around).

The M1+ Music Home menu and Extras: which rows exist, their order, and what the user may hide.

## Retro Home

The Retro redesign (`REDESIGN.md` in the project notes) makes Home a short, fixed list of big text rows:

| Row | When | Opens |
|---|---|---|
| Now Playing | only while a song is queued (`cc_playing`; `mn_skip`) | the player |
| Music | always | `m1plus_music`: Albums, Artists, Songs, Playlists; Favorites, Recently Added, Recently Played, Most Played, Hi-Res, Daily Mix; Shuffle All, Search, Update Library |
| Extras | always | `m1plus_rextras` (cards): Download Lyrics; Listening Stats, Scrobbling; Cassette / Vinyl / VU Meter / Lyrics Mode (`ACT_DMODE` 0..3); Pod |
| Settings | always, after Extras | the eight groups ([settings](settings.md#page-tree)) |

- The saved list is `/mnt/data/m1plus/home-menu-v2` (an old customised `home-menu` is not read); its default is `0qj` (Now Playing, Music, Settings). Music is item 25, character `q`.
- `mn_arrange` places Settings after Extras, skips Now Playing while nothing is queued, and keeps the pins, the Daily Mix card and the Recently Played shelf hidden (`mn_section` forces them off). The mini player bar still shows at the bottom.
- Music > Daily Mix (`ACT_DMOPEN`, `dailymix_open_page`) opens the Daily Mix page, or shows "No Daily Mix yet". The mix is still made while Home is in front ([dailymix](dailymix.md)).
- Extras > Lyrics Mode with no lyrics shows "No Lyrics Found".
- Removed entry points: Tidal, Radio, Subsonic, Cover Flow, Podcasts, Audiobooks, Genres, Folders, Composers, CD Ripper (and Sleep Timer on the More sheet). Their code stays; nothing opens them.
- Not reachable any more, kept in the code for now: the old Extras page (`m1plus_extras`), Settings > Home Screen (`m1plus_homeset`) with Main Menu (`m1plus_mainmenu`) and Extras (`m1plus_extrascfg`). The sections below describe them. Their tests are out of `SECTIONS` (test/pod/menu.py).

## Menu instances

| Instance | Layout |
|---|---|
| Home | No navbar; list y 10–440. Home pins, Daily Mix, Recently Played and the mini player may be shown |
| Normal | 50 px navbar with Back, title and Now Playing; no Home-only sections or mini player |

Both use stock `list_view > scroll_view` with `scroll_bar_m`, 52 px `list_item` rows and the
stock row theme. The asset contains one row per `ITEMS` entry, then Extras. Never hard-code the
row count: Pod, Podcasts, Search, Radio and Audiobooks are items too. Item ids are frozen (`ITEM_IDS`, asserted at build): `home-menu` stores them, so a new item is appended, never inserted, removed or reordered.

Default shown IDs are `12345`: Cover Flow, Albums, Artists, Songs and Playlists. Extras is
always visible and last. Later items are hidden by default and live in Extras:

| ID | Char | Item |
|---|---|---|
| 18 | `j` | Settings (stays reachable from the Extras navbar; cannot be off) |
| 19 | `k` | Pod |
| 20 | `l` | Podcasts |
| 21 | `m` | Search (the library search page, else the stock `search_page`; Library group) |
| 22 | `n` | Radio ([radio](radio.md); Library group after Podcasts) |
| 23 | `o` | Subsonic (Streaming group; [subsonic](subsonic.md)) |
| 24 | `p` | Audiobooks ([audiobooks](audiobooks.md); Library group after Podcasts) |

Their actions and pages are defined once in `pod_pages.py`.

Hidden rows are invisible, insensitive, parked at y 0 and restacked after shown children.
`menu_arrange` sets positions, `virtual_h` and a clamped scroll offset, preserving the user's
place when a page returns to the foreground. The scroll bar and hit tests follow that layout.

## Home content

Child order is the Home pins, shown rows, Daily Mix section, Recently Played shelf, hidden rows,
spacer. The pins are first, so the rows sit below their height (`PIN_H`, 130 or 256 px; [pins](pins.md)).
`menu_pins`, `menu_daily` and `menu_shelf` share `mn_section` to show/resize/hide their section and
arrange again without losing scroll position. A hidden section contributes no height.

The mini player is hidden/insensitive `pod_minibar`, at (8, 384), 304 × 56, followed only by the
Home pins' long press sheet (`rm_scrim`, `rm_card`, [pins](pins.md)); it is the last child apart from those. A queued track shows it and the 64 px `pod_pad` spacer, letting the final list item
scroll above the floating pill. Details: [mini player](minibar.md), [Home pins](pins.md), [Daily Mix](dailymix.md),
[Recently Played](recent.md) and the [cover build line](homecover.md).

## Saved menu

`/mnt/data/m1plus/home-menu` contains `<shown IDs in order>[-<off IDs>]` with an optional final
newline. Characters are `ID_CHARS` (`0`–`8`, then `a`–`p`); total file length must be nonzero
and less than `MENU_FILE_MAX` (28 bytes: 25 item characters, the `-`, a newline and NUL).

- Each ID may appear once across both parts; at most one `-` is allowed.
- Settings cannot be off. Unknown characters, duplicates or oversized/missing data select
  the default menu with no off items.
- An empty body represented by a newline, or `-`, is valid: only Extras is shown.
- Showing an item clears its off flag; hiding it again returns it to Extras.

`parse_menu_full` and `mn_load` implement the same rules; tests compare a corpus and random
inputs. `format_menu`/`mn_save` serialize off IDs in Extras order. Saves are atomic; failures
restore the prior state.

## Extras and its settings

`EXTRAS_GROUPS` defines Play, Library, Collections, Streaming (Subsonic, Tidal) and Tools. Extras shows items absent from
the main menu unless they are off; empty groups have no header. Each `pod_hdr0..4` is a 40 px
insensitive view with the group caption (18 px secondary-grey #AAAAAA text ink at x 17, the left of the rows' glyph ink, label box x 14; `pod_roles.CAPTION_*`), not a clickable row. Shown headers/rows are restacked
in display order; hidden children follow. A missing header only removes that heading.

The navbar's `btn_settings` replaces the menu's Settings row on this page. It opens the
same Settings page, and failure to find it binds nothing. Existing names such as
`pod_rowN`, `pod_listview`, `pod_scrollview` and `scroll_bar_m` remain unchanged.

Settings → Extras lists only items hidden from the main menu, with switches for whether
they appear on Extras. Settings has no off switch. Rows stay in place while toggled; Extras
rereads the file when foregrounded. Both pages use `extras_display`/`extras_layout` and the C
equivalents; stock relayout is tested with headers and variable-height sections.

Stock destinations retain Home-dispatch fallback. Collection rows use the Songs page;
Genres/Composers use the Artists page; Update Library uses [our page](libupdate.md); Tidal and CD Ripper use stock pages.
See [Songs](songs.md), [Artists](artists.md) and [settings](settings.md).

## Other page assets

The navbar, icon slots and title widths follow [navbars](navbar.md). Cover Flow's
`view_covers`, caption/progress/cancel widgets must match `CF_*` in `offsets.inc`; landscape
rotates content inside the body without rotating the navbar. See [Cover Flow](coverflow.md).
Screenshot is a Developer action, not a menu item; its indicator/countdown is documented
in [Screenshot](screenshot.md).
