# Cover Flow

**Sources:** `patch/coverflow.c`, `patch/coverflow.h`.
A cover carousel over the stock Local Music albums, after q2-pod's Cover Flow design, for the
320x480 touchscreen (wheel-only parts left out). Opened from the menu's Cover Flow row, and per
artist from the artist's Albums page button. No hook: everything runs from the page's own widgets,
one timer and one worker thread. The cover files and their builder are in
[covercache](covercache.md).

The first open builds the missing thumbnails (`CC_MISSING`) on a "Preparing covers... n/m" screen
with Cancel (a cancelled build resumes). A 250 ms timer polls the counters; Cancel, Back and closing
stop it (`cc_build_stop`), and `EVT_DESTROY` removes the timer and stops the worker. Rebuild Covers
is not this page's: it is Home's job ([homecover](homecover.md#rebuild-covers)).

Not ported from q2-pod: the Refresh card, the rated scope, the album split by album-artist/folder,
the audiobook filter, the ffmpeg WebP fallback, wheel/ringnav. The sort and the jump are this page's
own: the "..." card and the scrubber below.

## Shelf

- One cover per album; every shelf has ends, nothing wraps. The centre cover faces you at 168 px
  (`ART_SIZE`); the neighbours turn 60 degrees inward, step back and dim (`CF_BRIGHT1` 192,
  `CF_BRIGHT2` 128 of 256, gone three out), each with a 26 px reflection. Geometry is in
  `offsets.inc` (`CF_*`, `DRAG_PX`): change the constants together and re-run `test/coverflow.py`.
- **Renderer:** `coverflow_render` (after Rockbox PictureFlow via q2-pod), all integer, declared in
  `coverflow.h`; the iPod page's screen uses it too ([ipod-coverflow](ipod-coverflow.md)). `bg` is
  the page background (black, the washed black on Tinted with an accent, paper in Light): 0
  composites over black, nonzero blends faded covers towards it so the frame never shows as a block.
- One 320x276 RGBA frame, 9 textures of 168^2 and a placeholder: about 1.48 MB of heap while open.
  The frame is drawn from the touch layer's `EVT_AFTER_PAINT`; an unchanged position reuses it.
- **Flat fallback:** if an allocation fails the page shows flat covers in a stock `slide_menu`
  (`ART_NEAR` 3 either side), driven through its public properties. It has no rubber band (the drag
  is clamped) and no landscape.
- **Position:** depth mode owns it (`cfpos`: committed album, offset) and has no widget per album.
  Stock's `slide_menu` re-lays out every child on each change, O(albums) per drag step with up to
  4000 children, so it is only the fallback. Both modes read through one set of accessors in stock's
  units (`CF_VIEW_H` per cover). Ends, captions and the last-album memory follow `set_value`.
- **Start:** the page always sets its start album (stock's `slide_menu` starts on item 1), where
  **Settings > Library > Cover Flow > Start At** says (`coverflow_start`, file
  `/mnt/data/m1plus/coverflow-start`): `0` or missing **Playing Album** (the playing track's album,
  else the last position, else the first), `1` **Last Position** (else the first), `2` **First
  Album**. The Pod's Cover Flow opens by the same setting ([ipod-coverflow](ipod-coverflow.md)). An
  artist's shelf always opens on the playing album, else its first.
- **Last position:** `/mnt/mmc/.m1plus/coverflow-position`, the centre key as 8 hex digits and a
  newline, written when the main page or the Pod's shelf closes (`coverflow_position_save`,
  `m1_card_write`, card mounted only). A missing, short, junk or all-zero file means none. It lives
  outside the cover cache so a cache wipe keeps it.
- **Captions:** `label_album` / `label_artist` are `hscroll_label`s set up like Now Playing's info
  lines (22 px white, 18 px `#AAAAAA`, centred, back-and-forth scroll for long titles). They are
  insensitive and never hidden, and lie over the frame's black rows, so a tap on the name reaches
  the touch layer.
- **Repaint:** AWTK paints dirty rectangles only and the stock `slide_menu` invalidates just its
  own rectangle, so every offset or album change calls `widget_invalidate_force` on the touch layer
  (`redraw()`, always the frame's rectangle).

## Touch

A transparent full-size touch layer takes pointer down, move, up and abort, and grabs the pointer.

- A horizontal drag starts after `DRAG_START` 5 px along the carousel and no more across; a mostly
  vertical gesture moves nothing.
- A release is a tap only if no drag started, no animation was interrupted and the excursion stayed
  within `TAP_SLOP` 12 px. The centre cover (`|x - 160| < 84`) opens the album; a side cover comes
  to the centre.
- **Fling:** velocity from the oldest sample in the last `FLING_WINDOW` 80 ms, coasting
  `FLING_MS` 120, at most 3 albums; a finger that rested has none.
- **Snap:** eases `1 - (1 - p)^3` by elapsed time (`SNAP_BASE_MS` 120 + 60 ms per album, at most
  360) on a 16 ms one-shot timer, exactly on target when time is up. A refused timer commits at
  once. A press during the snap stops the shelf where it is.
- **End stops, rubber band:** the shelf stops at the first and last album, as Apple's does. Past an
  end only the finger goes: the shelf follows at half speed and saturates at 2/5 of a cover
  (`rubber()`), and the release eases back to the end cover. A press on a stretched shelf takes the
  drag up from where it is, no jump (`unrubber()`). Fling and tap are clamped by `bound()`. A
  one-album shelf is both ends.
- The thresholds and times are trials to tune.

## Textures

- Paint never touches a file: it renders from resident textures, a placeholder standing in for a
  cover not decoded yet.
- A one-shot page timer (`on_load`, `LOAD_MS` 1) decodes one wanted cover per callback on the UI
  thread (`widget_load_image` is not known to be thread-safe, so the worker never decodes).
- **Nearest first:** the centre, then the ring alternately ahead of and behind the travel, then the
  next cover ahead. A slot is reused from the cover farthest from the centre that is not wanted, so
  the one just left behind survives a reversal. Nothing past the ends is wanted.
- Building the shelf decodes only the centre cover; the ring follows one per tick.
- A decode blocks the UI thread for its length.

## Landscape

**Settings > Library > Landscape** (a switch in `m1plus_library`; the file
`/mnt/data/m1plus/coverflow-landscape`, `1` = landscape, written atomically, read when the covers
screen is first built) turns the page, main or per artist, into a landscape presentation in the
320x400 body under the navbar. The presentation does not change while the page is open, and no
global LCD orientation changes.

- The content is turned 90 degrees clockwise (the player held turned counter-clockwise). The
  renderer writes the logical frame through a column stride, so the turn costs no copy and no second
  bitmap. `cfg_t` (`cf_portrait`, `cf_land`) holds each shelf's geometry (`CFL_*`).
- The centre cover stays 168 px, two covers show either side, the outer ones cut by the edge. A tap
  beyond the first side cover's outer edge brings the second in.
- The frame is the body (500 KB); the new one is made before the old goes, so a refusal leaves the
  page as it was. Textures are shared.
- `view_covers` and the touch layer move to the body, the caption labels are hidden, and the frame
  draws the captions itself in the page's font.
- The scrubber's band is the logical rows 280..319 ([Scrubber](#scrubber)); the covers start
  at `CFL_TOP` (14) and the album and artist lines at `CFL_ALBUM_Y` and `CFL_ARTIST_Y`, above the band.
- `where()` turns the pointer back, so drags and flings along the long side behave as in portrait.
- A tap on the centre cover (`|x - 200| < 84`) opens the album; a side tap brings that cover in.

## Menu

The main page's navbar is one capsule, **... | Now Playing** (`btn_more`, the left cap on the
214 slot; the title ends there). The "..." card is the Albums page's ([albums](albums.md) "View sort
card", `patch/viewsort.c`) with six rows:

- **Search Albums** (slot 6) opens the Search page scoped to albums, else the library search.
- **Playing Album** (slot 7, `pod_ic_vslocate`) jumps the shelf to the playing album
  (`find_playing`); with nothing on the shelf playing, the toast "Not Playing".
- **Title, Artist, Recently Added, Year** are the shared order (`cc_sort_mode`, `albums-sort`): the
  ticked row reverses it, another sets its default direction. The shelf is reordered in place on
  the same album (`resort`: the textures are by position, so they load again). The Albums page
  follows on return (`al_on_fg`), and the Pod's shelf reads the same file.

Back closes an open card first; the volume buttons pass to stock while it is open. An artist's
page has no card (its left cap is Songs).

## Scrubber

`cf_scrub`, a transparent view under the captions (`CF_SCRUB_Y`, to the client's bottom), spans the
shelf from its first album to its last. Depth mode and `CF_SCRUB_MIN` (10) albums or more only,
portrait or landscape; never on an artist's page. **Settings > Library > Cover Flow > Slider** turns it off
(`coverflow_bar`, `/mnt/data/m1plus/coverflow-slider`: `0` off, anything else or missing on);
the page reads the switch when it shows its covers (`scrub_show`), and with it off the view is
hidden and takes no touch.

- **Landscape:** the band is the frame's logical rows `CFL_SCRUB_Y` .. + `CFL_SCRUB_H` (280..319),
  its full width, which on the screen is the body's left 40 px. `layout()` moves and resizes the
  view over it (0, `CFL_Y`, `CFL_SCRUB_H` x `CFL_W`; portrait keeps the asset's place), and the view,
  a later sibling of `view_covers`, takes the touch there.
  The ticks run `CFL_TICK_X0` .. `CFL_TICK_X1` on the line `CFL_TICK_Y`, with the same count, heights,
  alphas, sigmas, needle and dot as portrait (the dot `CFL_DOT_DY` above the line, to fit the band).
  `band_fill` turns each rectangle (band (x, y) is view (`CFL_SCRUB_H` - 1 - y, x)). A pointer's x
  along the band is the local y of the view (`widget_to_local`, as `where()`), so a press maps by the
  same `index_at`; the finger's distance across the band does not matter.
- **Paint:** its own `EVT_AFTER_PAINT` draws `CF_TICKS` (46) ticks, 2 px wide, as opaque blends of
  the page background and the ink (Light and Tinted included). The ticks are a whole number of px
  apart (6 portrait, 8 landscape; a compile-time check holds `CF_TICKS - 1` dividing each span) and
  centred in the band. A tick's height and brightness follow a Gaussian of its distance from the
  tick nearest the shelf's position (`swell_x`; `bell`, a byte table of exp(-u) in eighths), so the
  swell is mirrored wherever the albums fall between ticks and steps tick by tick: at rest a low
  swell (`CF_REST_*`), with a finger on it a taller, brighter one (`CF_DRAG_*`), a 2 x 32 px needle
  on the exact position in the ink (as wide as a tick, drawn the same way, so it covers a tick it is
  on) and (outside Recently Added) a 4 px dot over the playing album. Under an accent the dragged
  swell turns from the ink to the accent by the same Gaussian, so its peak tick is the accent and
  the white needle stands out of it; the resting ticks stay grey ([accent](accent.md)). The position is the visual one, so
  the swell follows a drag of the covers; `redraw()` repaints the ticks only when the swell's tick
  changes.
- **Touch:** down grabs the gesture (`widget_grab` on the window) and jumps the shelf to the album
  under the finger (`index_at`, no easing). The playing album is looked up once, at down.
- **Moves are applied once per main-loop turn.** A move only notes its x and arms a one-shot timer
  (`on_scrub_turn`), which puts the shelf under the last one and sets the captions, the bubble and
  the counter. Stock's event queue holds 20 events and drops what arrives while it is full
  (`event_queue_create(20)` `0x698158`, `event_queue_send` `0x6a8070`), and a turn hands events
  out for at most 20 ms before its timers and its paint (`0x697bd4`), so a handler that does that
  work per move can fall behind the finger, and the later moves and the release are then dropped. A refused
  timer applies the move as it comes.
- **Up** leaves the shelf on the album it shows and drops a move still waiting, then the gesture
  ends; an abort ends it the same way. A lifting finger's point slides a few px, and with many
  albums a few px are several of them, so the release's own x is not applied.
- **Stock's bottom zone.** The screen's bottom 30 px are stock's swipe-up-to-Home zone, and the
  scrubber's lower half is in it: the window starts under the 30 px status bar, so view y 36 is
  screen y 450, two px under the ticks. Stock's handlers on the window manager run before any
  child: `on_wm_before_tsdown_fun` (`0x4cd8a8`) stores the press's y in
  `beforechild_pressdown_y` (`0xa0a148`, `BEFORE_PRESS_Y`); while that is 450 or more
  `on_wm_before_tsmove_fun` (`0x4cd880`) answers `RET_STOP` to every move, so no child sees one;
  `on_wm_before_tsup_fun` (`0x4cd8fc`) goes Home for a release 50 px or more above such a press.
  A press the scrubber takes clears the stored y (as stock does after going Home, @`0x4cd970`), so
  its moves come and its release is no Home swipe. Without that, a press on or under the ticks gets
  its jump and its release and no move between. A page with no scrubber shown takes no press, and
  the Home swipe works there as in stock. In landscape the band's logical x from 370 is in that zone.
- **Stock's pull-down.** The landscape band starts at screen y 80, so a press at its first row
  stores a `pressdown_y` (`PRESSDOWN_Y`, `0xa0a150`, kept by `on_wm_tsdown_fun`, which runs after
  the children) under 81, and `on_wm_tsmove_fun` (`0x4cda28`) opens the pull-down for such a press once the
  finger is 11 px further down. Every landscape move sets `PRESSDOWN_Y` to 480, as the Control Center's
  hold does (`patch/pulldown.c`).
- **Covers load when the shelf rests.** A decode stalls the UI thread, and the next move waits
  for it, usually for a cover the shelf has already left. While a finger is down, `on_load` waits
  until the shelf has stayed on one album `CF_SCRUB_SETTLE_MS` (60), then decodes one wanted cover
  per turn as at any other time.
- **Bubble and counter:** while a finger is down, `cf_bubble` (the A-Z rail's bubble, 110 px, over
  the centre cover) shows the section of the current order: the title's or the artist's initial
  (`cc_name_initial`, `#` for a non-letter), or the year (from `cc_album_order_years`, set
  smaller); none in the Recently Added order. `cf_count` under the ticks shows "%d of %d". Both
  only change visibility and stay insensitive.
  In landscape the widgets stay hidden; `scrub_labels` keeps their text in `cf.bub_txt` /
  `cf.cnt_txt` (and the bubble's font size on the label) and the frame draws them like the
  captions (`scrub_land`, from `on_paint`, `fx.drawn` cleared when they change). The bubble is the
  same `SG_BUBBLE` square (fill #262626, rim #3A3A3A through the palette, corners `CFL_BUBBLE_R`,
  edge coverage by `round_cover`) centred on the centre cover, the letter or year centred in it in the
  label's size; the counter is the line `CFL_COUNT_Y`, centred, `CF_COUNT_PX` px #AAAAAA, under the
  centre cover.

## Volume buttons

**Settings > Library > Cover Flow > Volume Buttons** (off by default; file
`/mnt/data/m1plus/coverflow-volume-keys`, `1` = on). On the main and artist shelves, volume down
steps one album right and volume up one left, also in landscape. Quick presses accumulate from the
running snap's destination; the ends stop.

- No hook: the window binds `EVT_KEY_DOWN` / `EVT_KEY_UP` (`0x10f` / `0x113`). `0x110` is long
  press, not key down (evidence: `VOLKEYS_PINS` in `tools/pod_pins.py`).
- The window's `RET_STOP` keeps the wm from opening the volume dialog. `ROTATEMODE == 1` swaps the
  keys as stock does.
- Keys are taken only with the switch on, the backlight lit, the covers screen built and no finger
  down. A taken down resets the power timers; its release is swallowed. Everything else goes to
  stock. The Pod's Cover Flow and the Preparing screen keep stock volume behaviour.

## Artist page

The page is a singleton (`cf.win` until its destroy has run). `coverflow_reopen` (the Albums page's Cover Flow button) closes a Cover Flow page already in the stack and opens after its destroy through `m1_reopen` (patch/common.c: 30 ms timer, 40 tries, dropped when another window is on top).

- **Order:** the artist's shelf follows the Albums "..." card's order ([albums](albums.md)), with
  Artist read as Title, and the saved direction. The All albums card stays last; cache keys are
  indexed through `cf.order`.
- **Navbar:** one glass capsule, **Songs | Now Playing**, for one album or many. On a composer's page
  too. Not shown while preparing or for "No albums".
- **Songs toggle:** Songs opens our Songs page on all the artist's songs (`songs_open_artist`; see
  [songs](songs.md)). The covers and the list are two views of the artist: the list stays its own
  window over the covers, and its capsule's left cap closes it again. One list window at a time, so
  toggling never stacks pages. Back from either view leaves the artist, to the scoped Albums page it
  came from, or to Now Playing from Look up artist.
- The All albums card on the shelf is not an album: it opens the same Songs page, and falls back to
  the stock page on the All songs row if ours will not open.
- The title ends at x 214 on both pages (the capsule's left cap).

## Album open

Tapping the centre cover opens our album page ([album-page](album-page.md)), else the stock
`albuminfo_page` as a stock Albums row does (`cc_open_album`, the same call the Albums grid makes).
The queries repeat on every tap, since anything may have reused the list or the browsing record in
between: `loadAlbumList` puts the stock list back, `albumcoverinfo_init` rebuilds the cover-task
list, `batchadd_albumcover_task(0, 0)` releases the cover thread, then the page opens. Back
returns to the covers.
