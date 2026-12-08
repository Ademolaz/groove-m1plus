# List gestures

**Sources:** `patch/scroll.c`, `tools/pod.py` (`patch_scroll`), `SCROLL_PINS` in `tools/pod_pins.py`.
A swipe on a list must never play the song under the finger, and a touch on a list that is still
coasting must stop it and press nothing. The fix is one data word in AWTK's input path, not a code
hook: nothing of the stock text is overwritten, and it runs only for touches inside a `scroll_view`.
That covers every stock list (`list_view > scroll_view > list_item`: Songs, the queue, Folders,
Artists, our menu and settings lists) and the Albums grid / list. Cover Flow has its own touch layer.
Our lyrics page has no slidable axis, so this does nothing there; its own listeners handle it
([lyrics](lyrics.md)).

## Edge swipe Back

**Source:** `patch/home.c` (`eb_*`). A finger that starts within 16 px of the left edge and moves right goes Back
(`navigator_back`), like iOS. Three window-manager handlers (pointer down / move / up "before", registered once per run by
`eb_boot` after `kp_seek_boot`):

- down at `x < EB_EDGE` (16) arms it;
- move: once `dx >= EB_CLAIM` (12) and more sideways than vertical, the gesture is ours (`RET_STOP`, the list under the
  finger never sees it); a vertical or leftward move disarms it;
- up: `dx >= EB_GO` (60) goes Back; a claimed gesture is stopped either way.

It does nothing on Home, the entry window, the lock screen (`LOCK_PAGEFLAG`), or while a dialog is on top. Swipe up from
the bottom for Home is stock's (a press at y >= 450 released 50 px higher).

## The stock paths

- Pointer events go to the window, which dispatches to each widget: an optional
  before-children slot (zero in stock), then the **children first**, then the widget's own handler.
- **A `list_item`** on DOWN becomes pressed, grabs its parent (every later event of the gesture
  reaches this row) and arms a 30 ms timer for the pressed look. On MOVE of 11 px or more it
  cancels. On UP it dispatches a click if it is still pressed, with no position check. The abort
  event (`EVT_POINTER_DOWN_ABORT`) clears the press, so the following UP is no click.
- **A `scroll_view`** tracks pressed, dragged, the press position and the running scroll animator
  `wa`. On MOVE it decides by the slidable axes only (10 px or more, always true for
  `snap_to_page`): it then sends the abort to the children, marks dragged and returns without
  scrolling; later MOVEs scroll, but not while `wa` is set. On UP it decides the fling (a 200 ms
  animator). **The abort is never sent from UP**, and the UP reaches the scroll_view after its rows.

## Holes in stock

1. The row cancels only on a MOVE of 11 px or more, the scroll_view on 10 px or more. A gesture
   without such a MOVE (sparse samples in a quick flick: DOWN, one MOVE of 5 to 9 px, UP 60 px away;
   or DOWN and UP only) reaches the row's UP still pressed, so the row **clicks** (a song starts)
   while the scroll_view flings.
2. Nothing in DOWN looks at `wa`: a touch on a coasting list presses the row under the finger and
   the tap clicks it. The drag that follows does not move the list until the animation ends.

## The fix

The scroll_view vtable's before-children slot (zero in stock) is set to `m1plus_scroll_event`
(`demo_diff` allows exactly this word). It sees the event before the children:

- **DOWN on a coasting list** (a live animator on this scroll_view, not `snap_to_page`): destroy the
  animator, run the stock end handler (clears `wa`, sends the end events), let the scroll_view take
  its own press and return stop. The rows never see this DOWN; a drag scrolls from the touch and a
  tap is no click.
- **UP after a late drag** (pressed, not dragged, released at least 10 px from the press along a
  slidable axis): send the same abort the stock MOVE path sends, before the rows see the UP. The row
  drops its press and the release is no click; the fling is unchanged.
- **A lifted Home pin or playlist row** (`m1_lift_sv` is this scroll_view, set by [pins](pins.md) and by Edit mode's reorder, [select mode](selmode.md) "Reorder": playlists and My Stations): the `yslidable` byte is
  cleared before anything else, on every event, so the list neither slides with the drag nor sends
  the late-drag abort at the drop. One load and one compare for every other list.
- MOVE, key and wheel events: three compares and out. Only slidable axes count, so a horizontal drag
  in a vertical list (a slider in a settings row) is not aborted.

## Safety

- The pinned words (`SCROLL_PINS`: the vtable words, the dispatcher's call, the call sites and the
  field accesses) must all match or the build refuses, and the slot must be zero.
- The hook runs on the UI thread in the input path only: never at boot, in paint or in a timer. No
  allocation, no log, no syscall on the hot path.
- The kill switch (`home_off()`, both files) is read once, the first time a late-drag UP or a DOWN
  on a coasting list needs it, and the hook is then a no-op for the session. Creating the file
  mid-session takes effect at the next start.

## Limits

- Any scroll animation counts as a coast: a touch within the 200 ms of a programmatic scroll (a list
  scrolled to the playing song) stops it and is not a tap; tap again.
- A swipe starting on a button inside a row (the Main Menu's up arrow) is aborted like any swipe. A
  plain tap on that button still clicks it.
- The abort threshold is the stock 10 px. Scrolling on the first MOVE (the other half of the "not
  following" feeling) is a separate change.

## The fling

Stock's fling was a 200 ms `EASING_SIN_INOUT` animator over `yv * yspeed_scale` pixels (the scale 2.0 by default,
1.0 on our pod lists): a flick covered one to two seconds of the finger's speed in four frames of this panel (about
20 frames a second), so the list jumped and stopped dead. Two pinned words in `scroll_view_scroll_to`
(`tools/pod_pins.py FLING_EDITS`, checked by `test/demo_diff.py`) make every scroll animation 1200 ms of
`EASING_QUADRATIC_OUT`. `sc_fling` (`patch/scroll.c`) sets `yspeed_scale` at every release on a vertical list that
does not snap to pages, before the scroll_view's own UP reads it:

- a release within 10 px of the press (a tap, or a touch that stopped a glide): 1e6, so the UP's `yv / scale` is 0
  and the list stays where the finger stopped it (with a small scale that division made a new, faster glide);
- a flick, by the velocity the UP reads (`velocity.yv`, offset 0xdc): under 1500 px/s 0.6, under 3000 0.7, under
  4500 0.85, else 1.0. The list starts at `2 * scale / 1.2` of the finger's speed (the same speed for a slow flick,
  1.67 times it for a hard throw) and glides to a stop over `scale` seconds' worth of it.

A touch during the glide stops it and presses nothing (above). The kill switch leaves the scale alone; the two
words are data and stay.

## Slow drags

The touch chip reports a slow, held drag in bursts: about 10 px in three reports, then nothing for 0.3 - 0.5 s, so a
list followed the finger in steps. `patch/scroll.c` smooths it on vertical lists: each MOVE sets the target (where
stock would put the list), what is drawn glides from the shown offset to the target over the time the previous burst
took, and the MOVE's y is rewritten so stock draws (and measures the velocity of) the glide, not the step. A timer keeps
the glide going between bursts. MOVEs that keep coming for `SM_RUN_MS` (a real swipe) pass through untouched; one list
at a time, and the timer checks the window is still on top. The release is read from where the glide is drawn, so the
list does not jump at the UP.

## Glide length

Every scroll animation's length is `sc_dur` (`scroll_view_scroll_to`, call site 0x614728, pinned in `DUR_PINS`):
`SC_DUR_PER_PX` (3) ms per px of the move, within `SC_DUR_MIN`..`SC_DUR_MAX` (200..1200 ms). Before retro9 every glide
took 1.2 s, so a short one (a short list, the last bit to a list's end) crept in slow motion; now it is as long as its
distance.
