# Known addresses of stock V2.3 demo

**Sources:** stock V2.3 `demo`; pins in `tools/pod.py` and `tools/pod_pins.py`.

Payload `PT_LOAD`: `0xb00000`; `$gp`: `0xa08550`. The `*_PINS` tables in `tools/` are the
authoritative list and the build fails on a mismatch. Inspect the binary with `tools/stock.py` or
`tools/disasm.py`. Behaviour belongs to the feature docs; hook numbers and fallbacks are in
[payload](payload.md).

## Hook prologues

Every prologue hook pins `$gp` and three words: `0x3c1c....`, `0x279c....` and `0x0399e021`
(`lui $gp; addiu $gp; addu $gp,$gp,$t9`). The table gives the first two and the resume address.

| # | Function | Address | Words | Resume |
|---|---|---|---|---|
| 1 | Home icon dispatcher | `0x535780` | `0x3c1c004d, 0x279c2dd0` | `0x53578c` |
| 2 | `home_page_init` | `0x5368d4` | `0x3c1c004d, 0x279c1c7c` | `0x5368e0` |
| 3 | `playing_page_init` | `0x53ede4` | `0x3c1c004d, 0x279c976c` | `0x53edf0` |
| 4 | `get_id3info` | `0x4e05c4` | `0x3c1c0052, 0x279c7f8c` | call site `0x4e07b8` |
| 5 | folder lister | `0x5ee1b0` | `0x3c1c0042, 0x279ca3a0` | call site `0x5ee4f4` |
| 6 | `toolsQueryDbTable` / `...AndSort` | `0x5f29a4` / `0x5f2bd4` | `0x3c1c0041, 0x279c5bac` / `0x279c597c` | +12 |
| 7 | `dialog_playmore_dialog_init` | `0x47a2d4` | `0x3c1c0059, 0x279ce27c` | `0x47a2e0` |
| 8 | `show_sysbar_face` | `0x546748` | `0x3c1c004c, 0x279c1e08` | call site `0x546cf8` |
| 9 | `select_timezone` | `0x4d7424` | `0x3c1c0053, 0x279c112c` | `0x4d7430` |
| 10 | `style_get_color` | `0x65e1cc` | `0x3c1c003b, 0x279ca384` | `0x65e1d8` |
| 11 | `style_get_gradient` (leaf) | `0x65e19c` | `0x10800009, 0, 0x8c820000` | none |
| 12 | `image_manager_add` | `0x659838` | `0x3c1c003b, 0x279ced18` | `0x659844` |
| 13 | `mclSetPlayMode` | `0x5d5150` | `0x3c1c0043, 0x279c3400` | `0x5d515c` |
| 14 | `mclLoadPlayList` | `0x5d4798` | `0x3c1c0043, 0x279c3db8` | `0x5d47a4` |
| 15 | `dialog_dropdown_dialog_init` | `0x476514` | `0x3c1c0059, 0x279c203c` | `0x476520` |
| 16 | `mclStartPlayer` | `0x5d791c` | `0x3c1c0043, 0x279c0c34` | `0x5d7928` |
| 17 | `on_backtoplayer_onclick` | `0x4cd82c` | `0x3c1c0054, 0x279cad24` | `0x4cd838` |
| 18 | `save_stop_player` / `save_start_player` | `0x4e2b70` / `0x4e2c54` | `0x3c1c0052, 0x279c59e0` / `0x279c58fc` | +12 |
| 19 | `toolsGetFileCreateTime` | `0x5e85d4` | `0x3c1c0042, 0x279cff7c` | `0x5e85e0` |
| 21 | Wi-Fi hub row thunk | `0x4b1ea0` | `0x3c1c0055, 0x279c66b0` | call site `0x4b1ec0` |
| 23 | `bigcover_page_init` | `0x52b624` | `0x3c1c004e, 0x279ccf2c` | `0x52b630` |
| 24 | Now Playing timer callback | `0x53eb48` | `0x3c1c004d, 0x279c9a08` | call site `0x53ecec` |
| 25 | `screensaver_page_init` | `0x541944` | `0x3c1c004c, 0x279c6c0c` | `0x541950` |
| 29 | `loadLocalClassList` | `0x4eebcc` | `0x3c1c0052, 0x279c9984` | `0x4eebd8` |
| 30 | `on_wm_tsdown_fun` | `0x4cd988` | `0x3c1c0054, 0x279cabc8` | `0x4cd994` |
| 32 | Bluetooth hub row thunk | `0x4b1e68` | `0x3c1c0055, 0x279c66e8` | call site `0x4b1e88` |
| 41 | `check_cpumem` | `0x50bee0` | `0x3c1c0050, 0x279cc670` | `0x50beec` |
| 46 | `set_devicevolume` | `0x4d75f0` | `0x3c1c0053, 0x279c0f60` | `0x4d75fc`; callers by return address: key up `0x47e9c0`, down `0x47eb20`, slider `0x47ec8c`, connect `0x4d6630`, DLNA `0x50f5e4`, boot `0x4e6f54` |

Other hook sites (call-site words and two-word stubs):

| Site | Address | Note |
|---|---|---|
| 20 Line Out text | `0x546b90` (`show_sysbar_face`), `0x4760e8` (`dropdown_showface`) | `jalr widget_set_text_utf8(label_volume)` |
| 40 SyncLink shown | `0x546c68` (`show_sysbar_face`), `0x4761c0` (`dropdown_showface`) | `jalr widget_set_visible(img_synclink, 1)`, after the Bluetooth image is set |
| 22 pull-down page opens | `0x4cdb34`, `0x4cdb5c`; pull-down open `0x4cdb04` | `bal navigator_to` in `on_wm_tsmove_fun` |
| 26 `mclNextSong` end branch | `0x5d7fc8` | resumes `0x5d7fd0` or re-enters `0x5d7f90` |
| 27 Tidal search focus | `0x4c2618` (callback `0x4c24cc`) | `jalr edit_set_focus` |
| 28 play-history call | `0x4cec38` | `jalr add_playrecord` `0x4f01d0` |
| 43 Local .lrc open | `0x5d3adc` | `jalr fopen(path, "r")` in the .lrc reader `0x5d3598` (`mclLoadExLyric` `0x5d4b54` tail-calls it) |
| 44 Touch power (`disable_fb` / `enable_fb`) | `0x4e7620`, `0x4e7254` | `bal tp_power` (`0x4d70cc`) in `disable_fb` `0x4e7514` and `enable_fb` `0x4e7138` (Double Tap to Wake) |
| 45 Touch dispatch (`tslib_run`) | `0x63b84c` | `jalr t9` (`input_dispatch_to_main_loop` `0x63b270`) in `tslib_run` `0x63b5c0` (`/dev/input/event3` thread) |
| 33 Volume page open | `0x4cdc04` | `bal navigator_to_with_context("dialog/volume_dialog", 2)` in `on_wm_tsup_fun` `0x4cdb7c` |
| 46 Volume keys (Key HUD) | `0x4cdee0`; nops at `0x4cdebc`, `0x4cded4`, `0x4cdee4` | `bal navigator_to_with_context("dialog/volume_dialog", 1)` in `on_wm_keyup_fun` `0x4cdc4c`; its three loads of a0 (two `lw`, one `addiu`) become nops so a0 stays the key event |
| 31 play-status call | `0x4cec70` | `jalr mclGetPlayStatus` `0x5d6004` |
| 35 event1 key table load | `0x63bdc8` | `lw v0, (v0)`; `sw v0, 0x58(sp)` in the event1 thread `0x63ba70` (table `0x760054`); resumes `0x63bdd0` |
| 36 end-of-track call | `0x4ceb3c` | `jalr mclAutoChange` `0x5d8944` (its only caller) |
| 37 failure markers | `0x4cf8b8`, `0x4cfbd8` | `jalr access` of `/tmp/notfile`, `/tmp/notsupport` in `on_wm_timer_dialogresponse` `0x4cf480` |
| 38 USB poll call | `0x4cf210` | `bal check_usb_status` `0x4ce488` in `on_wm_idle_status` (its only caller) |
| 39 USB page request | `0x4cf55c` | `lbu v1, 0x41b1(v0)`; `beqz v1, 0x4cf5d4` in `on_wm_timer_dialogresponse` `0x4cf480`; resumes `0x4cf568` (open) or `0x4cf5d4` |
| 34 scan dialog finish refresh | `0x47c0fc` | `bal 0x47bc14` (refresh with `done = 1`) in the dialog's timer callback `0x47c0c0`; state word `0xa08150`, stop byte `0xa0f7f8`, Auto Update byte `0xa0a1c9` ([libupdate](libupdate.md)) |
| Display page Lock Screen row | `0x4a6708` (row handler `0x4a6670`) | resumes `0x4a66e8` or `0x4a66f4` |
| Equalizer row | `0x4a0c70` | resumes epilogue `0x4a0ad0` |
| Empty `scroll_view` event slot | `0x97e9c0` | data word |

hciplayer (`$gp` `0xb17950`, payload `0xe20000`): equalizer `af_info` `0x895058` (open slot
`0x89506c`), rate gates `0x42cf30` / `0x42fde4`, `mcl-seteq` flag parse `0x42ce18`, gains
`0xb1200c`, `mpctx` `0xafb030` (`audio_out` at +8, its `get_delay` at +0x1c: `playing_audio_pts` `0x430494`); see `PINS` in `tools/mod_player.py`. On demo's side:
`set_equalizer_value` `0x4d8d88`, `equalizer_flag` `0xa0a1e2`, `equalizer_mode` `0x98118c`.

## Stock functions and data the payload calls

| Name | Address | Use |
|---|---|---|
| `widget_lookup` / `widget_on` / `widget_set_text_utf8` | `0x66ac74` / `0x66af20` / `0x673920` | widget access |
| `widget_set_visible` / `widget_set_sensitive` / `widget_set_opacity` | `0x670594` / `0x66ad9c` / `0x66d340` | hide, disable, dim |
| `window_open` / `navigator_back` / `navigator_to` | `0x67e1d4` / `0x4d2410` / `0x4d20b4` | `navigator_to` is `navigator_to_with_context(name, 0)` |
| `navigator_to_with_context` | `0x4d207c` | context is an integer, not a pointer |
| `window_manager` / `window_manager_get_top_main_window` / `window_manager_switch_to` | `0x67b6b4` / `0x67b6f0` / `0x67cb1c` | switch is `(wm, current, target, close)` |
| `widget_is_window_opened` / `slide_menu_set_value` | `0x66ec04` / `0x617b9c` | |
| `widget_to_local` / `widget_prepare_text_style` | `0x66dd88` / `0x66e414` | Albums grid |
| `canvas_draw_text_in_rect` / `canvas_measure_text` | `0x64d8a0` / `0x648744` | `canvas_measure_text` returns a float in `$f0` |
| `tk_utf8_to_utf16_ex` / `button_create` | `0x712d24` / `0x626cdc` | `wchar_t` is 32 bit |
| `widget_invalidate_force` / `widget_invalidate` | `0x66d3d0` / `0x66cf9c` | non-NULL `rect_t` is x, y, w, h in the widget's coordinates |
| `playpause_quick_click` / `next_quick_click` / `prev_quick_click` | `0x4cd3f0` / `0x4cd1a0` / `0x4ccf50` | the quick-click handlers; next and prev ignore a click within 1 s of the last |
| `mclGetPlayStatus` | `0x5d6004` | 2 = playing, 3 = paused |
| `get_playtime` | `0x4e0b50` | seconds; compared with each lyric row's `lrc_time` |
| `mclLoadExLyric` | `0x5d4b54` | no arguments: clears the lyric deque, reads the play position's `.lrc` (tail call `0x5d3598`); stock follows it with `force_refreshflag` = 1 (`0x5398bc`) |
| `loadAlbumdetailList(class, album record)` | `0x4ef160` | `0xf003` -> `0xff10`, `0xff01` -> `0xff11`, `0xff02` -> `0xff14` |
| `system_bar` (data) | `0xa0b700` | the status bar window |
| `backlight_status` (data) | `0x981170` | 1 once the framebuffer is on; page timers use it to defer visual work |
| `player_timer_start` / `player_timer_clear` / `show_player_face` | `0x53de10` / `0x53e358` / `0x53d6b4` | Now Playing 500 ms timer and immediate refresh on wake (`NP_IDLE_PINS`) |
| `hscroll_label_start` / `hscroll_label_stop` / `widget_add_timer` | `0x60d848` / `0x60d9e8` / `0x66ce78` | Now Playing marquee pause while dark; lock screen timer replacement |
| lock screen timer (`0x541868`), refresh (`0x541120`), cover (`0x5415b4`) | `0x981370` / `0xa0a180` / `0xa0a17c` | startup delay counter, track-dirty and cover-dirty flags (`LOCKSCREEN_PINS`) |
| `COVER_SRC` / `COVER_PARSED` (`savecover_path`) | `0x981164` / `0xa0935c` | timed cover page |
| `COVER_MODE` | `0xa0a1c5` | Cover mode byte; the Playback Settings row `0x4a0af8` toggles it with `write_int_config(v, "SYSSET", "COVERMODE")` `0x4d7298` |
| idle countdown | `0x981350` | reset to 20 at `0x53ecf4` |
| `sort_flag` | `0xa0a0f4` | Songs order of `0xf001`; saved by `write_int_config(.., "SORTSELECT")` |
| `*0xa08d00`, `select_recordinit` `0x4dac1c`, `set_selectindex` `0x4daca0` | | the stock multi-select (a `vector<int>` per `*pdeq_showlist` row) |
| `batch_delete_file` / `batch_add_file` | `0x4e1c74` / `0x4db048` | see "Deleting by class" |
| `stSongInfo + 0x54` | | the Initial byte (`*` digit, `A`..`Z`, `#`) |
| play queue deque | `*0xa08058` | `PLAY_QUEUE`; `mclGetPlayType` `0x5d601c` |
| `songerinfoflag` | `0xa08e57` | set by Look up artist; cleared by `album_page`'s window handler `0x524814` |
| More sheet handlers | `0x479bdc` (Look up album), `0x4799bc` (Look up artist), `0x479f00` (Add to playlist: `player_addplayList` `0x4f0494`, then `playlist_page` `0x2f001`) | binder `0x479154`; `patch/playmore.c` replaces the album one |

Pins by page: `LYRICS_PINS` (`scroll_lrc` `0x7564ec`, `lrc_time` `0x756530`, the online timer
`0x539bec` and the lyric deque `*0xa0aa08`), `IDLE_PINS`, `TAPE_PINS`, `PLAYLIST_PINS`
(`createPlayListItem` `0x4ef370`, `getPlayListMaxId` `0x4ee84c`, `checkPlayListExist` `0x4ee870`,
`addPlayList` `0x4ee894`, the name columns in `createPlayListItem` and `toolsInsertDbTable` `0x5f2524`, `nagvation_title` `0xa09a5c`, `navigation_status` `0xa0a144`, `*pdeq_playlist`
`0xa08cf0`), `SHUFFLE_PINS`, `NEXTALBUM_PINS`, `TSDOWN_PINS`, `LOCKSCREEN_PINS`, `RADIO_PINS`,
`JPEG_PINS`, `COVER_PINS`, `LIGHT_PINS`, `TEXTGAMMA_PINS`, `NP_IDLE_PINS`, `CHECK_CPUMEM_PINS`.

## Home icons and their conditions

`home_page_init` -> the page builder `0x535c64` -> the icon builder `0x53598c` walks a deque of
8-byte records `{int id; char shown; ...}` at `0xa08ce0`, six icons per slide page. Each icon's
widget name is its decimal id, which the dispatcher `0x535780` `atoi`s; `get_homemenu_showinfo`
`0x4da868` indexes the name table at `0x980fd0` (entries 0..17; the HiFi store, id 0, is no longer in `main_allmenu`).

| id | name | opens |
|---|---|---|
| 1 | `tidal` | `tidal/tidal_main` (`msg_notnetwork` offline) |
| 2 | `sset_updatemusic` | `systemset/updatemusic_page` (our page opens instead: [libupdate](libupdate.md)) |
| 3 | `mymusic` | `allmusic_page` `0xf001` |
| 4 | `folder` | `folder_page` |
| 5 | `album` | `album_page` `{0xf003, 0}` |
| 6 / 7 / 8 | `songer` / `genre` / `composer` | `localclass_page` `0xf004` / `0xf006` / `0xf005` |
| 9 | `hr` | `allmusic_page` `0xf002` |
| 10 / 11 / 12 / 13 | `fav` / `many` / `recent` / `recentadd` | `allmusic_page` `0xf00a` / `0xf008` / `0xf007` / `0xf009` |
| 14 | `playlist` | `playlist_page` |
| 15 | `cdripper` | `cdripper_page` (sets GPIO `PA11`; needs the CD drive) |
| 16 / 17 | `playset` / `sysset` | `playset/playset_page` / `systemset/sysset_page` |
| 42 saved play type | `0x4e37b4` | `jalr mclGetPlayType` in `save_memoryplay_info` `0x4e3770`; the result goes to `s2` (`0x4e37bc`) and `g_memory_info[0]` (`0x4e3870`) |

- `reset_homemenu_index(0)` `0x4d89f4` pushes every id of `main_allmenu` (`0x981118`, `1..17`).
- `reset_homemenu_index(non-zero)` loads `[MAIN] HOMEMENU`; if `change_lanflag` is set it moves ids
  0 and 1 to the front, so a language change puts Tidal first.
- `load_home_menu` `0x4d86c0` builds the customisation list from the saved list plus every other
  id with `shown = 0`.
- `switch_language` `0x4ccce0` maps `language` 0..12 to `zh_CN`, `zh_HK`, `en_US`, `ja_JP`,
  `ko_KR`, `fr_FR`, `ge_DE`, `sp_ES`, `it_IT`, `th_TH`, `po_PL`, `ru_RU`, `uk_UK`.

## The stock library flow

Browsing records are `stSongInfo` (`REC_SIZE` 0x58 bytes, `REC_*` in `offsets.inc`). The type's
copy function `0x5dddbc` duplicates every string at `+0x04..+0x2c`, so `deque_assign` and
`_deque_push_back` give a page its own copy. The state of a browse is the 0x390 byte record at
`0xa10ed8` (`classinfo`).

| Step | Call | Address and use |
|---|---|---|
| albums | `loadLocalClassList(0xf003)` -> `getAllAlbum` | `0x4eaa04`, into `*pdeq_showlist` |
| songs | `loadLocalClassList(0xf001)` -> `getAllMusic` | `allmusic_page_init` `0x52a64c` |
| artists | `0xf004`: `GetAllAlbumArtist` `0x4ead24` if `artist_type` (`0xa0a134`) = 1, else `getAllArtist` `0x4eb018` | jump table `0x750be8` |
| an artist's albums | `loadAlbumList(0xf004, row)` `0x4eefa0` -> `0xff01` | `getAlbumByAlbumArtist` `0x4eb724` / `getAlbumByArtist` `0x4eb30c`; the last row is "All songs" (`REC_ID` -2, type 4) |
| an album's tracks | `loadAlbumdetailList(0xf003, row)` -> `0xff10` -> `getMusicByAlbum` | `albuminfo_page_init` `0x52846c`; the second argument is the album record pointer |
| open the album page | `navigator_to_with_context("albuminfo_page", class \| row << 16)` | Albums row handler `0x525944`, Search handler `0x542188`; `albuminfo_page_init` `0x5283d8` |
| Play all | button handler `0x5278f8` | `loadSongList` then `start_player` `0x4e4a78` |
| play a row | `loadSongList(queue, name, cue, cls)` `0x4e354c` (a wrapper over the static copier `0x4d6b90`; the record layout is unchanged) -> `navigator_to_with_context("playing_page", ...)` | row handler `0x52724c`; fills `g_memory_info` `0xa11268` |
| art | `toolsGetAlbumCover` `0x5eed2c` (embedded), then `toolsGetExternCover` `0x5ef2d0` (folder image) | `parse_albumcovertask_thd` `0x4ddef8`; stock album header cover is 100 px (`0x4ddedc`) |
| Most / Recent / Favourites | `0xf008` `getAllOftenRecord` `0x4eccd0`, `0xf007` `getAllRecentRecord` `0x4ecbb8`, `0xf00a` `getAllFav` `0x4eca9c` | jump table `0x750be8` |
| playlist headers | `0xf00b` -> `getAllPlayList` `0x4ecb28` into `*pdeq_playlist` | `playlist_page_init` `0x540724` |
| a playlist's songs | `0xff13` -> `getMusicByPlayList(classinfo[1])` `0x4ee474`; stock calls `get_sorted_playlist_music` `0x4ee3ec` (`ORDER BY id DESC`), and `tools/plorder.py` points the callers `0x4eee10` and `0x4e3b80` back | no ORDER BY: insertion order |
| a genre row | tap `0x53784c`: `classinfo[0]` = `0xff09`, then `allmusic_page` `0xff09` | `getAllGenre` `0x4ec71c`, row callback `0x4ea1c0` |
| an artist / composer row | tap branch `0x537904` -> `album_page` | |
| a composer's albums | `loadAlbumList(0xf005, row)` -> `0xff02` -> `getAlbumByComposer` `0x4ebb54` | tracks: `loadAlbumdetailList(0xff02, row)` `0x4ef238` -> `0xff14`, `getMusicByAlbumAndComposer` `0x4ed914` |
| Add button of `allmusic_page` | `0x529cc8`: `dialog/batchadd_dialog`, then `playlist_page` | `batch_add_file` takes the generic path for rows of type 8 |
| the playlist table | `playlist` in `/mnt/data/database.db`, `songtable` columns | header: `id <= 100`, type 4, `cd_num` = its id; song: `id > 100`, `cd_num` = header id |
| stock import | `importPlayList` `0x4efa5c`, reads only `/mnt/mmc/_explaylist_data` | `toolsGetDirectoryM3u8` `0x5ed5e0` |
| libjpeg | decoder `0x5dfcc4`, encoder `0x5e1008`, `error_exit` `0x5de7d0` | `JPEG_PINS`; `toolsGetExternCover` refuses JPEG above 1,048,576 pixels |
| cover extraction | `taglib_album_picture` `(track, dst, 0x100000, 0x604200)`: 2 JPEG, 1 PNG, 0 none | `COVER_PINS`; loaders `0x5e12a8` (JPEG), `0x5e0c5c` (PNG), resize `0x5e15d8`, quality 90 |

The browse record `classinfo` (`0xa10ed8`) keeps `classinfo[0]` = the class, `classinfo[1]` = a
playlist's id, `classinfo[8]` = 1 for an artist's All songs row, the artist or composer name at
`+0x20d` (0x100 bytes), the genre name at `+0x30d`, and the flag bytes `+0xb` (composer) / `+0xc`
(genre) = (row id == -1). A genre row's tap fills it for `allmusic_page` `0xff09` (`0x53784c`);
`loadAlbumList(0xf005, row)` fills it for a composer (`0xff02`, branch `0x4ef088`).

The Memory Playback record `g_memory_info` (`0xa11268`, `0xd94` bytes) is saved by
`save_memoryplay_info` `0x4e3770`. The boot resume `memeory_startplayer` `0x4e390c` re-runs the
saved class's query and matches name and path; no match resumes nothing. The payload only avoids
it: `so_play_own` queues as class `0xf001` ([artists](artists.md)).

## Deleting by class

`batch_delete_file(class, list, selection, 0, delete_file)` (`0x4e1c74`) is what every stock
list's Delete runs, after one confirm dialog (handler `0x529b50`). It dispatches on class through
jump tables `0x74fda0` (`0xf003..0xf00b`) and `0x74fdc4` (`0xff01..0xff14`); anything below
`0xf003` takes the generic loop. With `delete_file` set, each row also runs `remove_file`
`0x4e1ad0`.

| Class | Loop | Per row |
|---|---|---|
| `0xf001`, `0xf002`, `0xf009`, `0xff09`, `0xff10..0xff12`, `0xff14` | `0x4e1ed0` | `deleteMusicFromMusicDb` `0x4ee50c` |
| `0xf00a` Favourites | `0x4e1f7c` | `0x4ee550` (`myfav`) |
| `0xf008` Most played | `0x4e2020` | `0x4ee5d8` (`oftenplay`) |
| `0xf007` Recently played | `0x4e20c4` | `0x4ee594` (`recentplay`) |
| `0xff13` a playlist's songs | `0x4e2168` | `deleteMusicFromPlaylist` `0x4ee61c` |
| `0xff04..0xff08`, `0xff0a..0xff0f` | none | nothing |

## Library scan and queries

| Name | Address | Use |
|---|---|---|
| `toolsLoadAllFile` | `0x5f3fc0` | recursive scan walk; callers `scanAllMusicFile` `0x4ea49c`, `scanSpecFolder` `0x4ea5b4` |
| folder lister | `0x5ee1b0` | readdir loop `0x5ee44c`; the folder test at `0x5ee4f4` is hook 5 (delay slot `0x24a581a4` loads `"."` at `0x7481a4`) |
| `toolsQueryDbTable` | `0x5f29a4` | `(db, sql, row cb, sort)`; `sqlite3_exec` at `0x5f2a24`; db string `0x749db4`; song row callback `0x4e9698` pushes into `*tools_pdeq_directory` `0xa08070` |
| `toolsQueryDbTableAndSort` | `0x5f2bd4` | callers `sort_filename` `0x4ea7cc`, `sort_format` `0x4ea858` |
| `getAllFav`, `checkFavExist`, `addMyFav`, `deleteMusicFromFav` | `0x4eca9c`, `0x4ee8d8`, `0x4ee8fc`, `0x4ee550` | `myfav`; star handler `manage_myfav` `0x4eff4c` |
| `utf8_to_pinyin` | `0x73e7f0` | `(in, out)`: one pinyin initial per CJK character |
| SQL texts | `0x75003c`.. | `"songtable"`, `"myfav"`, the `select * from %s ...` formats to `0x750b40` |
| `toolsCheckItemExist` | `0x5f37a0` | the scan's duplicate check |
| scan stop | stop byte `0xa0f7f8` | a scan stops with byte 2 when `/mnt/data` has under 1 MiB free; stock has no track-count cap |

## Status bar and battery

| Name | Address | Use |
|---|---|---|
| `show_sysbar_face` | `0x546748` | the status bar refresh, 1 s timer `0x546f94`; hook site `0x546cf8` |
| `get_battery_capacity` | `0x4e7264` | voltage buckets, or +10 per call while charging; callers `platform_init` `0x50c5d0`, the poweroff timer `0x5408d8` |
| `power_capacity` | `0xa0a10c` | read by `show_sysbar_face`, `dropdown_showface` `0x47626c`, the battery refresh helper `0x541120`, the poweroff page |
| `widget_t` fields | `+8` w, `+0xc` h, `+0x44` parent | pinned in `widget_resize` / `widget_set_visible` |
| gauge | `/sys/class/power_supply/battery/capacity` | AXP2101, integer 0..100; stock never opens it |

## Library list hand-over

| Name | Address | Use |
|---|---|---|
| `loadLocalClassList(cls)` | `0x4eebcc` (size `0x3d4`) | jump tables `0x750be8` (`0xf002..0xf00b`) and `0x750c10` (`0xff01..0xff24`) |
| the tail | `0x4eed00`..`0x4eed4c` | `deque_assign` call at `0x4eed18` is hook 29 |
| destinations | `0xa08cf8` (`pdeq_showlist`), `0xa08cf0` (`pdeq_playlist`), `0xa0a6d4` | `LCL_PINS`, `LCL_TABLES` |
| libcstl `deque_swap` | lib `0x3ac1c` | the layout proof (`CSTL_SWAP`); the allocator has no pool or state |

## Song dates

| Name | Address | Use |
|---|---|---|
| `toolsGetFileCreateTime(path)` | `0x5e85d4` (size `0x9c`) | callers `0x5eb768`, `0x5ec2d8`, `0x5eecd0` in the stock directory loader; stores `time_create` (`stSongInfo + 0x50`) |
| `st_atime` / `st_ctime` choice | `0x5e8648`..`0x5e8668` | exFAT / NTFS return the access time |
| `statx` | syscall 4366 | not imported by `demo`; `stx_btime.tv_sec` at 80 (`STATX_BTIME` `0x800`) |

## Podcasts

| Name | Address | Use |
|---|---|---|
| `seek_time(sec)` | `0x4e0db0` | q2-pod's `player_seek_time` |
| `reset_poweroptions_timer(standby, auto_off, screen)` | `0x4d816c` | a non-zero argument restarts that countdown; the download page timer calls `(1, 1, 0)` |
| `mclSetSeek(sec)` | `0x5d50a0` | sends `{mcl-seek\%d}` (absolute s, CUE start included); no wait, no resume; -1 when hciplayer is not connected |
| `mclSetPlaySpeed(mode)` | `0x5d51e0` | `{mcl-playspeed\%d}` string `0x75adbc` |
| `playspeed_mode` (data) | `0xa0a1ec` | 0..3 = 1x, 1.25x, 1.5x, 2x |
| `get_id3info` | `0x4e05c4` | fills `playsong_id3info` from `toolsGetMusicInfo` `0x5f0828`; tag-copy hook site `0x4e07b8` |
| `playsong_id3info` (data) | `0xa11ffc` | `0xa9c` bytes: path `+0`, CUE start `+0x400`, album `+0x404`, artist `+0x504`, composer `+0x604`, title `+0x684` |
| `song_name` / `song_artist` (data) | `0xa0985c` / `0xa0975c` | built by `get_id3info` after the site |

## Fonts and locale

| Name | Address | Use |
|---|---|---|
| `font_stb_create_ex` | `0x683074` | `font_t` is 0xd4 bytes; `stbtt_fontinfo` at `+0x38`, glyph cache `+0xb4` |
| `glyph_cache_lookup` / `glyph_cache_add` | `0x6a8404` / `0x6a82bc` | `TEXTGAMMA_PINS`; `font_stb_get_glyph` calls the lookup first |
| `stbtt_FindGlyphIndex` | `0x6805b4` | reads data and `index_map` on every lookup |
| `font_manager()` / `font_manager_get_font` | `0x654cd0` / `0x654fc4` | global `0xa105a0`; one stb object serves every size |
| `font_manager_shrink_cache` / `font_manager_unload_all` | `0x6552b8` / `0x655174` | a language or theme change recreates the font |
| `image_manager_lookup` / `image_manager_get_bitmap` | `0x659a50` / `0x659ecc` | lookup is cache only; a hit sets the entry's last access to now |
| `image_manager_unload_unused` / `image_manager_unload_all` | `0x65a158` / `0x65a1dc` | age eviction (`LIGHT_PINS`, callback `0x6595e0`) / clear |
| `locale_info()` / `locale_info_on` | `0x65cab0` / `0x65cda8` | `EVT_LOCALE_CHANGED` `0x122` |
| `font_manager_get_font` retry | `0x6550bc` | an unloadable font name is retried once with the default |
| label paint row pitch | `0x632bf8` / `0x632c04` / `0x632c24` | `"spacer"` (default 2) + font size |
| `EVT_THEME_CHANGED` | `0x14a` | dispatched by `widget_set_theme` `0x671644` |

## Pinyin engine

AOSP's PinyinIME (`ime_pinyin::*`, `0x5c1460`..`0x5d05f0`) over one global `MatrixSearch*` at
`0xa0eac0`, NULL until `im_open_decoder`. The C entry points are `.dynsym` names with PIC
prologues pinned in `PINYIN_PINS`.

| Name | Address |
|---|---|
| `im_open_decoder` / `im_close_decoder` | `0x5c8e00` / `0x5c8fe4` |
| `im_search` / `im_delsearch` / `im_reset_search` | `0x5c90bc` / `0x5c9128` / `0x5c9198` |
| `im_get_candidate` / `im_get_sps_str` | `0x5c9204` / `0x5c91d0` |
| `im_get_spl_start_pos` / `im_choose` / `im_cancel_last_choice` / `im_get_fixed_len` | `0x5c923c` / `0x5c9270` / `0x5c92a4` / `0x5c92d4` |
| `MatrixSearch::get_predicts` | `0x5c82e4` |
| `DictList::get_splids_for_hanzi` / `get_lemma_id`, `SpellingTrie::get_spelling_str` | `0x5c1a84` / `0x5c1c54`, `0x5cacdc` |
| `inputmethod_module` object | `0xa10a2c` |
| `keyboard_init` | `0x5b4084` |

- `im_search` clamps the length to 39; stock's wrapper sets the max lengths 9 / 12.
  `im_get_candidate` returns UTF-16 in `buf` (or NULL). `im_get_spl_start_pos` returns the syllable
  count and sets `*out` to the start offsets (one more than the count).
- `get_splids_for_hanzi` crashes for a character not in the dictionary: test
  `get_lemma_id(&ch, 1) != 0` first.
- Stock's init opens `/usr/dict_pinyin.dat`, which is absent from the rootfs; the dictionary asset
  is `/release/assets/default/raw/data/gpinyin.dat`.

## Settings

| Name | Address | Use |
|---|---|---|
| stock pages the rows open | `0x74d29c` `systemset/wifi_page`, `0x74d280` `bluetooth_page`, `0x74ce34` `display_page`, `0x74cdb4` `language_page`, `0x74b854` `equalizer_page` | plain `navigator_to`; hub row thunks `0x4b1ea0` (hook 21) / `0x4b1e68` (hook 32), the Settings list's row handler (shared call `0x4ae290`) |
| About values | model `0x74ba98`, firmware `0x74babc`, `product_sncode` `0xa09c5c`, `wifi_mac` `0xa0a8c8`, card floats `0xa08584` / `0xa08580`, `getDiskMemoryInfo` `0x5b4b90`, `networkGetConnectStatus` `0x5da3ec`, `networkGetIPAddr` `0x5d9c7c` | stock About walk `0x4a1ca0..0x4a216c` |
| `get_equalizer_preset_name` | `0x49e54c` | preset key table `0x980e30` |
| EQ switch handler | `0x49e1b0` | flips `equalizer_flag`, saves `[PLAYSET] EQFLAG` |
| `setsavepower_time(step)` | `0x4d8134` (14 words) | Auto-Shutdown's seconds for `savepowermode` `0xa0a1a4`; rewritten for steps 1..7 by `tools/savepower.py`; countdown word `0xa0a1a0`; clamp `0x4e64c0` |
| `wififlag` / `bluetoothflag` / `language` | `0x981184` / `0xa0a1e0` / `0xa0a1d8` | `wifi_switch` `0x50815c` toggles Wi-Fi and saves `[SYSSET] WIFI` |
| play mode | `mclSetPlayMode` `0x5d5150` (mode word `0xa0f350`), `mclSetPlayPos` `0x5d60ac`, position `0xa0f34c`, gapless state `0xa0f340` | `SHUFFLE_PINS`; raw mode readers `0x5d7f3c`, `0x5d7d88`, `0x5d2ad4` |
| play mode keys | `0x47aa64`, `0x47aae4`, `0x47aaf8`, `0x47ab10` | the More dialog's `playmode_*` labels |
| lock screen | `screensaver_mode` `0xa0a1c3`, `screensaver_timeshow` `0xa0a1c2`, `screensaver_picture` `0xa08e5c`, `pdeq_screensaverlist` `0xa08cec` | `LOCKSCREEN_PINS`; wallpaper helpers `get_screensaver_image` `0x4d7e1c`, `toolsGetScreenSaverPic` `0x5e8670` |
| pull-down state | `syssetinto_flag` / `playsetinto_flag` `0xa0a168` / `0xa0a16c`; `lockscreen_pageflag` `0xa0a11c`; `dropdown_menu_state` `0xa0a14c`; `pressdown_y` `0xa0a150`; `usblink_status` `0xa0a114`, USB page pending byte `0xa088d1` | `TSDOWN_PINS`, `USBPOLL_PINS`, `USBTAKE_PINS`; `on_wm_tsmove_fun` `0x4cda28`, slide timer callback `0x47596c`, close handler `0x4756fc`; `check_usb_status` `0x4ce488`, `usbmode_exit` state 3 `0x5473f8` |

## Theme setting

`tools/themeoff.py` `EDITS`; [theme](theme.md) "theme1 is off".

| Name | Address | Use |
|---|---|---|
| theme flag | `0xa0a1b8` | read by `awtk_configinit` `0x4cce28`; `[SYSSET] THEME` `0x74cf0c` |
| `config_init` clamp | `0x4e6864` / `0x4e6868` | `sltiu v1, v0, 2` becomes `, 1` |
| System page row table / count | `0x980f50` / `0x4ae57c` | read by `systemset_sysset_page_init` `0x4ae56c` and the click handler `0x4ae250` |

## Wi-Fi and Bluetooth together

`tools/coex.py` `EDITS`, `PINS`; [overlays](overlays.md).

| Name | Address | Use |
|---|---|---|
| `msg_bt_open` / `msg_wifi_open` | `0x748878` / `0x7488ac` | the confirm dialogs at `0x47537c`, `0x4a4598` / `0x4755c0`, `0x4b15d4` |
| patched words | `0x4753a8`, `0x4a45c4` (`beqz v0` -> `b`); `0x4755e8`, `0x4b15fc` (`lw` -> `b`) | skip the other radio's switch-off after the dialog returned 10 |
| `wifi_switch` / `switchBluetooth` | `0x50815c` / `0x4d549c` | the skipped calls; stock handlers: Control Center tile `0x4754d8`, Wi-Fi row `0x4b14e8` |

## Automatic time

[datetime](datetime.md); `tools/autotime.py` `EDITS`.

| Name | Address | Use |
|---|---|---|
| `AUTOSYNCTIME` key / byte / need-sync byte | `0x74bdac` / `0xa0a1d1` / `0xa0a186` | `config_init` `0x4e69e4`; `network_checkstatus` `0x506fb0` |
| `networktime_adjust_thd` | `0x4d9b28` | 1 s loop; stock ntp servers at `0x74f028`.. |
| `toolsGetNetworkTime` | `0x5e6cd8` | `ntpdate` command slot `0x75ba14` |
| `toolsGetRtcTime` / `toolsSetRtcTime` | `0x5e6edc` / `0x5e6ef8` | `hwclock -s` slot `0x75ba58` and `hwclock -w` slot `0x75ba80`, both patched to `-su` / `-wu` |
| `select_timezone` / `toolsSetTimeZone` | `0x4d7424` / `0x5e6c8c` | `setenv("TZ")` |

## Time zones

[datetime](datetime.md); `tools/timezones.py` `PINS`.

| Name | Address | Use |
|---|---|---|
| `time_zone` | `0xa0a1d4` | saved zone index |
| picker | page builder `0x4a2e84`, row builder `0x4a2c28`, click `0x4a3018` | |
| patched sites | clamp `0x4e6a68`, row count `0x4a2ecc`, click limit `0x4a3064`, row call `0x4a3008`, label `0x4a2ca8` / `0x4a2cac` | |
| label key array | `0x980ea0` | 27 pointers; strings from `0x74bbb4` |
