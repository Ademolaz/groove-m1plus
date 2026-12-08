#!/usr/bin/env python3
"""Apple-Music-style Now Playing for the Shanling M1 Plus: ui + page theme + new images, and five pinned words of demo
(the A-B markers), re-fitted to the 320x450 portrait window (docs/modules/nowplaying.md):

   0   ====== (grabber pill, the Back button 120x44)
  28   +----------------------------+
       |   cover 264 x 264, r 12    |       slide page 1: the file is 264 px (1:1); the payload rounds the corners
 292   +----------------------------+
 305   Title                  (star)(...)   20 px white; star and More 44 px targets on 32 px translucent discs
 329   Artist                              18 px #AAAAAA
 348   ================---------------        6 px rounded progress bar (ink 360..366) in the stock 30 px seek target
 379   1:23      . o . / 5/10     -3:42    14 px #AAAAAA (digits 382..391); the right one is the remaining time, the middle holds the 4 px page dots or the optional track position (patch/nowplaying.c)
 392   [mode] [<<]   [ || ]   [>>]  [queue]   58 px transport row in the five stock slots (glyphs 407..435)
 450

The window is the cover's colour, darkened (patch/nowplaying.c writes bg_color per track; the asset's is the neutral
tone), under a static black gradient (np_tint.png, alpha 0.15 at the top to 0.92 at the bottom) that is the
first child of view_local. The album line and the quality line are not on the art page: label_album and label_info stay on
the info page. label_index ("3/12") is the track position centred in the times row, between the two 72 px time labels,
invisible and insensitive until the payload's Center Info setting shows it (Audio Quality); img_hr is hidden at 0x0.

What demo drives here, by name (disasm.py xref, docs/ui.md): scrlabel_title, scrlabel_artist, img_playcover,
label_index ("%d/%d"), label_info, label_album/genre/year/size/location ("%s:%s"), label_playtime, label_playlen,
slider_play, img_repeata/b (moved by code to x = 12 + pos*296/len, y = 364; five pinned immediates make it x =
28 + pos*264/len, y = 370: the bar's centre + 7), img_hr, img_mqa, btn_fav/more/playmode/prev/play/next/queue/
return, image_wait, slide_view, slide_indicator, view_lrc, scroll_lrc, label_lyricmsg, view_local/view_dlna,
app_gesture. Every one keeps its name; the new widgets are img_np_tint, np_remaining and np_elapsed.

Files (every image is new and referenced only from these two files):
  ui/playing_page.bin      geometry and inline styles
  styles/playing_page.bin  the page's own theme (searched before default.bin, see docs/ui.md): mode/fav icons -> np_*,
                           page-local btn_imgplay_style / btn_imgpause_style and lyric line styles
  images/xx/np_*.png       the glyphs (tools/mod_icons.py draws them; this step copies the committed PNGs) and the
                           gradient (drawn here)
  rootfs/release/bin/demo  five pinned immediates of the A-B marker position (getx_by_playtime)

Usage: mod_nowplaying.py SRC_WORKDIR OUT_WORKDIR
  OUT_WORKDIR == SRC_WORKDIR edits in place.
"""
import os, shutil, struct, sys
from math import erf, sqrt
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import awtk_ui, awtk_style, mod_icons
from modlib import clone_workdir, edit_ui, write_keep_mode

from awtk_ui import RAW
UI = f'{RAW}/ui/playing_page.bin'
STYLE = f'{RAW}/styles/playing_page.bin'
IMAGES = f'{RAW}/images/xx'
DEMO = 'rootfs/release/bin/demo'
IMG_MODE, IMG_MTIME = 0o755, 1750924035     # most stock images are 755; a stock asset mtime, fixed for determinism

W, H = 320, 450                  # normal window under the 30 px status bar
STATES = ('normal', 'disable', 'focused')
BTN_STATES = ('normal', 'disable', 'focused', 'over', 'pressed')
BG = '#202020'                   # the neutral tone: the window until a cover tints it (patch/offsets.inc NP_NEUTRAL)
FG = '#EEEEEC'                   # q2-pod MINIMAL_FILL: glyphs, selected lyric
DOWN = '#8C8C8C'                 # q2-pod SUDO_MUTED: pressed glyphs
LYR_DIM = '#C4C4C4'              # the other lines of the stock lyric list (shown only without the payload): lighter than DOWN, 2.5:1 or better under the lyrics scrim on every tone (test/pod/nowplaying.py)
TITLE_RGB, GREY = '#FFFFFF', '#AAAAAA'      # secondary text is one grey (V2.1lA)
TITLE_PX, META_PX, TIMES_PX = 20, 18, 14
TRACK, FILL = '#FFFFFF4D', '#FFFFFEEB'      # progress bar: white 30 % track (was 20 %: lost on dark tints), 92 % fill (over the tint; #FFFFFE not #FFFFFF: palette.ROLE_PROGRESS, the accent maps it, the page dots keep #FFFFFFEB)
DOT_OFF, DOT_ON = '#FFFFFF46', '#FFFFFFEB'
TINT_ALPHA = (38, 235)           # np_tint.png: black, alpha at the top .. at the bottom (0.15 .. 0.92)
# The lyrics and info pages put text over whatever the cover's tone is; a translucent black scrim (np_scrim.png, an asset-only
# image, the first child of view_lyrics and view_info, insensitive) darkens the band behind it, soft at its top and bottom
# edges. The art page keeps the full tint.
SCRIM = (0, 8, W, 364)            # x, y, w, h in the page: y 8 .. 372; the text lies in 36 .. 336, inside the full-strength middle
SCRIM_ALPHA, SCRIM_EDGE = 128, 36 # 50 % black; the edges ramp from 0 over SCRIM_EDGE rows (test/pod/nowplaying.py)
# The lyrics page has its own, lighter scrim (np_scrim_lyrics.png): Apple Music shows the cover's colour with no heavy black band. The bold white
# lines need less behind them than the info page's small grey text; 68 (27 %) is the lowest alpha that keeps the current line at 4.5:1 and the next at
# 2.3:1 on the worst tone (test/pod/lyrics.py). The edges ease in over LSCRIM_EDGE rows (smoothstep), so there is no visible band edge; the text area (28..336) is the full-strength middle (the image starts 14 rows above the page, clipped there).
LSCRIM = (0, -14, W, 392)
LSCRIM_ALPHA, LSCRIM_EDGE = 68, 42
IH = 480                         # the idle lyrics page is fullscreen (320 x 480, no status bar; patch/offsets.inc IL_H)
ISCRIM = (0, 0, W, IH)           # np_scrim_idle.png: the same scrim over the whole window of the idle lyrics page (patch/idlelyrics.c; its ramps at the window's top and bottom, as preview_idlelyrics); np_tint_idle.png is the tint over the same 480 rows
DOT = 10                         # the interlude dots' diameter (patch/offsets.inc LY_DOT): np_dot.png, white, anti-aliased; the payload makes three image widgets

# ---- the info page (page 3): header, then eight rows; text and hairlines only, all in one scroll_view (patch/offsets.inc NPI_*, patch/nowplaying.c np_header / np_quality / np_row / np_flow)
I_X, I_R, I_W = 16, 304, 288                       # the page's text column
I_TOP, I_BOTTOM = 36, 336                          # the scroll_view: the text area of the page (window y 36 .. 336); a child's y is its page y minus I_TOP minus the content offset
I_ART, I_ART_Y, I_ART_R = 64, 36, 8                # the cover thumbnail (patch/minibar.c mb_art_*)
I_TEXT_X, I_TEXT_W = 92, 212                       # title / artist / album column (the title has all of it)
I_TITLE_Y, I_TITLE_PX, I_ARTIST_Y, I_ALBUM_Y, I_META_PX = 38, 20, 62, 82, 16
I_TITLE_LH = 24                                    # a second title line is this far under the first, and the artist, album and rows move down by it
I_TAP_PX = 10                                      # a vertical drag of this much scrolls the info content (patch/offsets.inc NPI_TAP_PX)
I_FADE = 16                                        # rows of the soft edge at the top and bottom of the info view
I_PAGE = 2                                         # the info page's index in the slide_view (the page shows when its value is this)
I_PAD = 2                                          # an own label's box is its line plus this above and below
I_BADGE_H, I_BADGE_GAP = 18, 8                     # HI-RES / DSD badge: a picture on the Format row, I_BADGE_GAP left of the value
I_BADGE_W = {'HI-RES': 49, 'DSD': 35}              # the text's width in Inter 11 px + 12
GOLD = '#E3C16F'                                   # fixed: the Accent picker does not move it
QGOLD, QDIM, QLIT, Q_GAP = '#CDB98A', '#888888', '#E8E8E8', 6   # Center Info's Audio Quality: Hi-Res / DSD numbers, the codec, any other numbers; the gap = two spaces at 14 px (patch/offsets.inc NP_TGOLD, NP_TLIT, NP_QGAP; QDIM passes the 4.5:1 contrast scan on #202020)
I_ROW_Y, I_ROW_PITCH, I_ROW_TEXT, I_ROW_PX, I_KEY_GAP = 112, 33, 8, 16, 14
I_BARE_Y = 30                                      # a bare page's first row (spoken audio: the notes page has the header): its text at I_TITLE_Y
I_ROWS, I_LOC_ROW = 8, 7                           # Format, Sample Rate, Bit Depth, Bitrate, Genre, Year, File Size, Location
I_LOC_Y, I_LOC_LH, I_LOC_LINES, I_FOOT = 28, 20, 2, 8
I_KEYS = ('Format', 'Sample Rate', 'Bit Depth', 'Bitrate', 'Genre', 'Year', 'File Size', 'Location')
HAIR = '#FFFFFF26'                                 # 15 % white
HAIR_RGBA = (255, 255, 255, 0x26)
N_PAGE, N_GAP = 1, 12                               # the notes page (the lyrics slot while spoken audio plays): the slide view's page, and the air above and below the notes (patch/offsets.inc NPN_PAGE, NPN_GAP; N_NAMES: its widgets, patch/nowplaying.c np_nw_names)
N_NAMES = ('np_n_scroll', 'np_n_art', 'np_n_title', 'np_n_title2', 'np_n_artist', 'np_n_album', 'np_n_hair', 'np_n_hint', 'np_n_body', 'img_np_scrim_notes')
N_RGB, N_PX = '#DCDCDC', 16                         # the notes' colour and size (the episode page's description line; patch/pcdetail.h PD_PITCH 22, PD_PGAP 10 set the lines)
I_RELAY = 3                                        # ticks after the page starts that lay the info page out again (patch/offsets.inc NP_RELAY)
I_ROW_TAIL = 200                                   # bytes of a Location's end looked at
I_UNITS = ('', 'kHz', 'bit', 'kbps')

def i_box(y, px): return y - I_PAD, px + 2 * I_PAD

N_PITCH, N_PGAP = 22, 10                           # the notes' line pitch and the extra air between paragraphs (patch/pcdetail.h PD_PITCH, PD_PGAP)

def notes_layout(text, wrap, sh=0):
    """The notes page's layout (patch/nowplaying.c np_notes_layout): the hairline's page y, the notes as [(line, page y of its top)] and the content's end. text: paragraphs split by newlines, wrap(paragraph) -> its lines;
    sh the title's second line shift. The notes start N_GAP under the hairline, N_GAP of air follows the last line; no text: the hint takes one line's room."""
    hair = I_ROW_Y + sh
    y, out, para = hair + N_GAP, [], False
    for par in text.split('\n'):
        if not par: continue
        if para: y += N_PGAP
        for t in wrap(par):
            out.append((t, y)); y += N_PITCH
        para = True
    if not out: y += N_PITCH
    return hair, out, y + N_GAP

def resampled(v, out):
    """patch/nowplaying.c np_resampled: the Sample Rate value v ("44.1 kHz") of a track the player converts to out Hz (the rate its output is kept at, Crossfade) as (full, alt): "44.1 \u2192 96 kHz", and
    "\u2192 96 kHz" for a row whose label leaves no room for both. None when out is 0 or the track's own rate."""
    if not out or not v: return None
    o = ('%d.%03d' % divmod(out, 1000)).rstrip('0').rstrip('.') + ' kHz'
    if v == o: return None
    return f'{v[:-4] if len(v) > 4 and v.endswith(" kHz") else v} \u2192 {o}', f'\u2192 {o}'

def qparse(s):
    """patch/nowplaying.c np_qparse: stock's "FLAC|44.1kHz|16bit|1021kbps" as {row: text} for rows 0..3 ("96 kHz": the unit after a space), a field with no value (or a zero one, except the format) left out."""
    out = {}
    for f, field in enumerate(s.split('|')[:4]):
        v = field.strip(' ')
        if f and v.endswith(I_UNITS[f]): v = v[:-len(I_UNITS[f])].rstrip(' -')
        v = v[:23]
        if not v or (f and not v.strip('0.')): continue
        out[f] = v + (' ' + I_UNITS[f] if f else '')
    return out

def flow(present, loc_lines=I_LOC_LINES, shift=0, bare=False):
    """np_flow: where the rows go (page y). present[r]: row r shows. shift: the second title line's I_TITLE_LH, or 0. bare: no header (spoken audio), the rows from I_BARE_Y and the first one without a hairline.
    Returns hair {r: y} (the rows with a hairline), text {r: y of its label (and value)}, loc [y of each path line], bottom (the content's end)."""
    y = I_BARE_Y if bare else I_ROW_Y + shift
    hair, text, loc, bottom = {}, {}, [], y
    for r in range(I_ROWS):
        if not present[r]: continue
        if not bare or text: hair[r] = y
        text[r] = y + I_ROW_TEXT
        if r == I_LOC_ROW:
            loc = [y + I_LOC_Y + k * I_LOC_LH for k in range(loc_lines)]
            bottom = loc[-1] + I_ROW_PX + I_FOOT if loc else y + I_ROW_TEXT + I_ROW_PX + I_FOOT
        else:
            y += I_ROW_PITCH; bottom = y
    return hair, text, loc, bottom

def badge_x(value_w, badge_w):
    """The badge's left edge: I_BADGE_GAP before the right aligned Format value (its text width value_w) that ends at I_R."""
    return I_R - value_w - I_BADGE_GAP - badge_w

def i_row_text_y(r): return flow([True] * I_ROWS)[1][r]

def end_fit(s, room, measure):
    """m1_fit (patch/common.c): s whole when it fits room px, else its longest start that fits with "..." after it (the spaces before the dots dropped). The page's labels are plain ones (no ellipsis of their own): stock's hscroll_label
    clips to its resting place on the screen, so its text was cut while the slide_view moved the page."""
    long = len(s.encode()) > I_ROW_TAIL             # only the first I_ROW_TAIL bytes are measured: a longer text is never shown whole
    if not long and measure(s) <= room: return s
    n = len(s)
    while long and len(s[:n].encode()) > I_ROW_TAIL: n -= 1
    while n and measure(s[:n] + '...') > room: n -= 1
    return s[:n].rstrip(' ') + '...'

def title_wrap(s, room, measure):
    """m1_wrap2 (patch/common.c): the title in up to two lines of room px. Returns ([lines], cut): one line when it fits; else the break is at the last space that leaves line 1 within room (the spaces round it dropped), always, even
    when line 2 then needs an end ellipsis (cut True; end_fit); only with no such space (CJK, a first word wider than room) at the last character that fits line 1."""
    if measure(s) <= room: return [s], False
    n1 = 0
    while n1 < len(s) and measure(s[:n1 + 1]) <= room: n1 += 1
    n1 = max(n1, 1)
    k = s.rfind(' ', 1, n1 + 1)
    a = s[:k].rstrip(' ') if k >= 1 else ''
    if not a: k, a = n1, s[:n1]
    b = s[k:].lstrip(' ')
    return [a, end_fit(b, room, measure)], measure(b) > room

def fade_alpha(k):
    """The edge fade's alpha (0..255) on row k (0 the edge row) of its I_FADE rows: a linear ramp, nearly opaque at the edge (patch/nowplaying.c np_on_info_fade)."""
    return 255 * (2 * (I_FADE - k) - 1) // (2 * I_FADE)

def fade_rows(off, ih):
    """The view rows (0..I_BOTTOM - I_TOP - 1) a fade covers at content offset off, content height ih: the top ones while scrolled, the bottom ones while more is under the view."""
    vh = I_BOTTOM - I_TOP
    return ([k for k in range(I_FADE)] if off > 0 else []) + ([vh - 1 - k for k in range(I_FADE)] if off < ih - vh else [])

def fade_color(tone_rgb, view_y):
    """The colour the fade's row view_y is painted in: the tone under np_scrim (its alpha at that window row), then under the black gradient, as 0x00BBGGRR (np_fade_row)."""
    row = I_TOP + view_y; sy = row - SCRIM[1]
    keep = 255 - scrim_alpha(sy) if 0 < sy < SCRIM[3] else 255
    t = [c * keep // 255 for c in tone_rgb]; k2 = 255 - tint_alpha(row, 450)
    return (t[0] * k2 // 255) | (t[1] * k2 // 255) << 8 | (t[2] * k2 // 255) << 16

def loc_wrap(s, room, measure):
    """np_loc_fit: the Location in up to two lines of room px. 1 one line if it fits; 2 else break after the last '/' that fits line 1, if the rest fits line 2; 3 else at the last character that fits line 1, if the rest fits
    line 2; 4 else line 2 is the end (as much as fits) and line 1 is "..." and what fits just before it. Only the last I_ROW_TAIL bytes are looked at (then rule 4 at once)."""
    b = s.encode()
    cut = len(b) > I_ROW_TAIL
    if cut:
        b = b[-I_ROW_TAIL:]
        while b and b[0] & 0xc0 == 0x80: b = b[1:]
    t = b.decode()
    if not cut:
        if measure(t) <= room: return [t]
        n1 = 0
        while n1 < len(t) and measure(t[:n1 + 1]) <= room: n1 += 1
        n1 = max(n1, 1)
        k = t.rfind('/', 0, n1)
        if k >= 0 and measure(t[k + 1:]) <= room: return [t[:k + 1], t[k + 1:]]
        if measure(t[n1:]) <= room: return [t[:n1], t[n1:]]
    b2 = next((k for k in range(len(t) + 1) if measure(t[k:]) <= room), len(t))
    b1 = next((k for k in range(b2 + 1) if measure('...' + t[k:b2]) <= room), b2)
    return ['...' + t[b1:b2], t[b2:]]


M = 28                           # side margin: the cover, the text column and the bar share it
ART, ART_R = 264, 12             # cover = what demo writes (mod_lockscreen.COVER_SIZE, 1:1), corner radius
ART_X, ART_Y = M, 28
ART_SMALL = 212                  # paused: the payload springs the cover (and its shadow) to this side, centred (patch/nowplaying.c np_art_place)
SHADOW_DIM = 128                 # the shadow's opacity at ART_SMALL; full (255) from ART on, linear between


def shadow_opacity(side):
    """patch/nowplaying.c np_art_place: img_np_shadow's opacity for a cover of `side` px."""
    k = min(max(side - ART_SMALL, 0), ART - ART_SMALL)
    return SHADOW_DIM + (255 - SHADOW_DIM) * k // (ART - ART_SMALL)
# The soft shadow under the cover (np_shadow.png, an asset-only image, insensitive, a child of page 1 so it slides with the art): the
# art's rectangle shifted down SHADOW_DY, blurred by a Gaussian of SHADOW_SIGMA px, black, SHADOW_ALPHA (55 %) under the art, which makes the visible maximum (just under the bottom edge) 38 %, laid over the cover
# with a hole of the art's rounded rectangle (so the payload's corner fills are shadowed too). SHADOW_PAD px on every side hold the
# blur: 24 > 3 sigma, and the 312 px image (4 .. 316) stays inside the 320 px page.
SHADOW_PAD, SHADOW_SIGMA, SHADOW_DY, SHADOW_ALPHA = 24, 7.0, 4, 140
SHADOW_SIZE = ART + 2 * SHADOW_PAD
SLIDE_H = 378                    # slide pages 0..378 hold art, title, artist, star and More; lyrics and info end at 336
DOTS = (145, 384, 30, 4)         # 3 dots of size 4, 10 apart, centred in the window and on the times' digits (ink 382..391), where label_index sits: patch/nowplaying.c np_dots_* swaps the two
TITLE_Y, TITLE_H, ARTIST_Y, ARTIST_H, TEXT_W = 305, 24, 329, 22, 138   # the 46 px block is centred on the star / More discs (y 310..346, centre 328)
BTN, QUEUE_X, FAV_X, MORE_X, BTN_Y = 44, 166, 210, 254, 306       # star and More: 44 px targets right of the text, 32 px discs in the PNGs; the More disc ends at W - M (292), as the text starts at M
RETURN = (100, 0, 120, 44)       # the grabber pill is drawn in the button (np_grabber), over the art's top 16 px
# The close tip (patch/nowplaying.c np_tip_poll; docs/modules/nowplaying.md "Close tip"): np_tip, a window-sized button, hidden and insensitive, sits under btn_return (the grabber stays tappable) and is
# shown once by the payload. np_tip.png: PL_DIM black (alpha TIP_DIM, patch/common.h M1_SCRIM_COLOR) over the window but a capsule TIP_HOLE (clear) round the grabber pill, a TIP_RING
# white ring on the capsule's edge, a light card with an up tail that points at the pill. np_tip_text is a 18 px black label in the card (the payload sets its text and the wrap).
TIP = (0, 0, W, H)
TIP_HOLE, TIP_HOLE_R = (124, 0, 72, 28), 14          # x, y, w, h of the clear capsule and its corner radius
TIP_DIM = 0x82
TIP_RING, TIP_RING_W = 110, 1.5                       # the white ring's alpha and width (px, inside the capsule's edge)
TIP_CARD, TIP_CARD_R, TIP_CARD_RGB = (16, 38, 288, 72), 14, '#F2F2F2'
TIP_TAIL_W, TIP_TAIL_Y = 16, 30                       # the tail's base (on the card's top, centred on the capsule) and its apex's y
TIP_TEXT, TIP_TEXT_PX, TIP_TEXT_RGB = (32, 38, 256, 72), 18, '#000000'   # the label's box (x, y, w, h in the window) and its look
TIP_LINES = 2                                         # a long translation takes up to this many lines of TIP_TEXT[2] px (test/pod/i18n.py)
# The lower half's rhythm, measured on ink: artist ink bottom 344, then 16 px of air to the bar (ink 360..366), 16 to the
# times (digits 382..391), 16 to the transport glyphs (pause bars 407..435), and 15 from their bottom to the window's
# (stock-ish V2.1nL had 22 / 13 / 17 / 11). Each box is placed from its font's ink offset: the 14 px digits start 3 px under
# their label's top; the glyphs are centred in the row (ROW_Y + ROW_H / 2 = 421, the glyphs' centre).
SLIDER = (M, 348, W - 2 * M, 30)  # stock 30 px target; bar_size 6 centred at y 363
BAR = 6   # patch/offsets.inc NP_BAR; NP_BAR_SCRUB while a finger is on it (patch/nowplaying.c np_on_scrub)
TIMES_Y, TIMES_H, TIMES_W = 379, 18, 72   # 14 px: "-0:00:00" is 8 characters (test/pod/nowplaying.py measures it)
ROW_Y = 392                      # transport row 392..450, glyphs centred on 421
ROW_H = H - ROW_Y
SVV_H = TIMES_Y + TIMES_H        # slide_view_view ends under the times, which it parents (the row overlaps its last 5 px, on top)
# transport slots: x, w (sum 320 incl. 4 px edges); the image_wait spinner centres on play
# Shuffle (btn_np_shuffle, ours) and Repeat (stock's mode button, Repeat only: patch/nowplaying.c np_modes_look) flank the transport; Queue is beside the star and More
SLOTS = {'btn_np_shuffle': (4, 56), 'btn_prev': (64, 60), 'btn_play': (124, 72), 'btn_next': (196, 60), 'btn_playmode': (260, 56)}
LYR_FONT, LYR_LEFT = 30, 2   # patch/offsets.inc LY_FONT; text_align_h in this build: 0 none, 1 centre, 2 left, 3 right (the stock 'msg*_style' names)
LYR_SPACER = 4               # AWTK's row pitch inside a wrapped label is font_size + the style's `spacer` (label paint, 0x632bf8; default 2): LY_LINE_H = 30 + 4 = 34
LYR_WHITE = '#FFFFFF'        # every lyric line is white; the current one is only the most opaque (patch/lyrics.c ly_opacity)
LYR_FACE = 'lyrics'          # font_name of the bold face: assets/default/raw/fonts/lyrics.ttf (tools/mod_font.py lyric_face)
# patch/lyrics.c: a line of Latin, Greek and Cyrillic only is drawn in the bold file, any other line in the default font (AWTK has no per-glyph fallback)
LYRIC_LABEL_STYLES = {'np_lyric_style': LYR_FACE, 'np_lyric_cjk_style': None}
# Settings > Now Playing > Lyrics Text Size (patch/lyrics.c ly_sizes): one style pair per size, name suffix -> (font px, spacer): Large is the pair above, Medium is _m, Small is _s.
# The row pitch is the font + the spacer: 34, 29, 25 (patch/lyrics.c LYH).
LYR_SIZES = {'': (LYR_FONT, LYR_SPACER), '_m': (26, 3), '_s': (22, 3)}
# A wrapped label loses its last row unless the rows fit between the top and bottom margins: stock's label paint (0x632d4c) draws a row only while y + the font size is at most the content
# area's bottom, the first row is at the top margin and the content area (widget_get_content_area, 0x676b78) is the label less margin_top / margin_bottom (each defaults to `margin`, default 2).
# A label of n rows is n x (font + spacer) high, so the last row needs margin_top + margin_bottom <= spacer: 2 + 2 fits Large's 4 (the style sets none), Medium and Small (3) take 1 + 1.
# A one-row label is painted by another path (widget_draw_icon_text, 0x67655c: centred in its rect), which equal margins do not move. That path defaults `margin` to 0
# (0x6765d0), the wrapped one to 2, so with no side margins a one-row line started 2 px left of a wrapped one. The styles set both sides: text at x 0 in either path (the
# page's 28 px edge, like the progress bar), and the right margin keeps the 260 px content width (LY_FIT_W).
LYR_DEFAULT_MARGIN = 2
LYR_MARGIN_L, LYR_MARGIN_R = 0, 4
def lyr_vmargin(spacer): return min(LYR_DEFAULT_MARGIN, spacer // 2)
LYR_GAPS = {'': 12, '_m': 10, '_s': 9}   # the gap between lines (patch/lyrics.c ly_sizes: about 0.4 of the font; Large is LY_GAP)
LYR_BOLD_SIZES = ('', '_m')      # the sizes whose Latin lines use the bold face; Small (22 px) draws them in the default font like every other line
LYRIC_SIZE_STYLES = {n + suf: (face if suf in LYR_BOLD_SIZES else None, *LYR_SIZES[suf]) for suf in LYR_SIZES for n, face in (('np_lyric_style', LYR_FACE), ('np_lyric_cjk_style', None))}
LYR_Y, LYR_H = 28, 308           # our lyrics box (np_lyrics, from just under the grabber's pill; its top LY_FADE rows fade the lines out)
STOCK_LRC = (44, W - 2 * M, 292)  # y, w, h of stock's list (view_lrc); the info lines end at 336 too, just above the progress bar

# The A-B repeat markers: demo moves img_repeata/b to x = 12 + (pos - cue) * 296 / len, y = 364 (getx_by_playtime
# 0x53d424 and its caller 0x53d4f0, only from this page's timer): `addiu v0, zero, 0x128`, `addiu v0, v0, 0xc` and three
# `addiu a2, zero, 0x16c`. They are moved to the new bar: x from SLIDER's left over its width, y = bar centre + 7 (stock:
# 357 + 7 = 364, a dot under the 4 px bar). Every patched word and the two functions' PIC prologues are pinned.
MARKER_X_SCALE, MARKER_X_OFFSET, MARKER_Y = 0x53d4d4, 0x53d4ec, (0x53d5c4, 0x53d648, 0x53d664)
MARKER_WORDS = {MARKER_X_SCALE: 0x24020128, MARKER_X_OFFSET: 0x2442000c, **{a: 0x2406016c for a in MARKER_Y}}
MARKER_PINS = {0x53d424: 0x3c1c004d, 0x53d428: 0x279cb12c, 0x53d42c: 0x0399e021, 0x53d4f0: 0x3c1c004d,
               0x53d4f4: 0x279cb060, 0x53d4f8: 0x0399e021, 0x53d5bc: 0x0411ff99, 0x53d62c: 0x0411ff7d, 0x53d640: 0x0411ff78}

# ---------------------------------------------------------------------------------------------- the tone (patch/nowplaying.c)

# patch/offsets.inc NP_*: the cover's average colour becomes value NP_V_MIN + v * (NP_V_MAX - NP_V_MIN) / 255 (v = the
# brightest channel), every channel keeping 23/25 (0.92) of its distance from v (HSV saturation x 0.92; it was 4/5); black is the neutral tone. test/pod/nowplaying.py
# runs the compiled C against this reference.
NP_V_MIN, NP_V_MAX, NP_SAT_NUM, NP_SAT_DEN, NP_NEUTRAL = 32, 192, 23, 25, (0x20, 0x20, 0x20)

def tone(r, g, b):
    v = max(r, g, b)
    if not v: return NP_NEUTRAL
    vt = NP_V_MIN + v * (NP_V_MAX - NP_V_MIN) // 255
    return tuple(vt - vt * NP_SAT_NUM * (v - c) // (NP_SAT_DEN * v) for c in (r, g, b))

def corner_alpha(r=ART_R):
    """patch/nowplaying.c np_corner_init: the top left corner of the art, r x r pixels (ART_R; less while the paused cover is
    smaller), the coverage (0..255) of the area outside a quarter circle of radius r centred on the square's inner corner,
    8 x 8 samples a pixel."""
    c, out = 16 * r, []
    for y in range(r):
        for x in range(r):
            n = sum((2 * (x * 8 + i) + 1 - c) ** 2 + (2 * (y * 8 + j) + 1 - c) ** 2 > c * c for i in range(8) for j in range(8))
            out.append((n * 255 + 32) // 64)
    return out

_CORNER = []
def corner_table():
    """corner_alpha(), computed once."""
    if not _CORNER: _CORNER.append(corner_alpha())
    return _CORNER[0]

def tint_alpha(y, rows=H):
    """The gradient's alpha (0..255) on window row y of a window of `rows` rows (np_tint_idle.png: IH)."""
    return TINT_ALPHA[0] + ((TINT_ALPHA[1] - TINT_ALPHA[0]) * y + (rows - 1) // 2) // (rows - 1)

# ---------------------------------------------------------------------------------------------- images

# PIL is imported where it is used, so build.py (plain python3) can import added_rels() without pillow
def tip_image():
    """np_tip.png: TIP_DIM black over the whole window but the capsule TIP_HOLE (clear), a TIP_RING white ring TIP_RING_W px wide on the capsule's edge (inside it), the light card with the tail
    on top. Shapes are drawn 4 x and box-filtered, so their edges are anti-aliased; the layers are composited in 8 bits."""
    from PIL import Image, ImageDraw
    S = 4
    def shape(draw):
        m = Image.new('L', (W * S, H * S), 0); draw(ImageDraw.Draw(m)); return m.resize((W, H), Image.BOX)
    def rrect(d, box, r, fill):
        x, y, w, h = box; d.rounded_rectangle((x * S, y * S, (x + w) * S - 1, (y + h) * S - 1), radius=r * S, fill=fill)
    hole = shape(lambda d: rrect(d, TIP_HOLE, TIP_HOLE_R, 255))
    def ring_draw(d):
        x, y, w, h = TIP_HOLE; k = TIP_RING_W
        rrect(d, TIP_HOLE, TIP_HOLE_R, 255)
        d.rounded_rectangle((round((x + k) * S), round((y + k) * S), round((x + w - k) * S) - 1, round((y + h - k) * S) - 1), radius=round((TIP_HOLE_R - k) * S), fill=0)
    ring = shape(ring_draw)
    def card_draw(d):
        x, y, w, h = TIP_CARD; cx = TIP_HOLE[0] + TIP_HOLE[2] // 2
        rrect(d, TIP_CARD, TIP_CARD_R, 255)
        d.polygon([((cx - TIP_TAIL_W // 2) * S, (y + 1) * S), (cx * S, TIP_TAIL_Y * S), ((cx + TIP_TAIL_W // 2) * S, (y + 1) * S)], fill=255)   # the base reaches 1 px into the card: no seam
    card = shape(card_draw)
    rgb = lambda c: tuple(int(c[k:k + 2], 16) for k in (1, 3, 5))
    def layer(color, alpha): return Image.merge('RGBA', (*(Image.new('L', (W, H), v) for v in color), alpha))
    im = layer((0, 0, 0), hole.point(lambda v: TIP_DIM * (255 - v) // 255))
    im.alpha_composite(layer((255, 255, 255), ring.point(lambda v: TIP_RING * v // 255)))
    im.alpha_composite(layer(rgb(TIP_CARD_RGB), card))
    return im

def tint_gradient(rows=H):
    """Black, alpha rising down the window: the cover's colour fades to black."""
    from PIL import Image
    im = Image.new('RGBA', (W, rows), (0, 0, 0, 0))
    for y in range(rows): im.paste((0, 0, 0, tint_alpha(y, rows)), (0, y, W, y + 1))
    return im

def scrim_alpha(y):
    """np_scrim.png's alpha on row y of its SCRIM[3] rows: SCRIM_ALPHA in the middle, ramping linearly to 0 at the first and last row."""
    d = min(y, SCRIM[3] - 1 - y)
    return SCRIM_ALPHA if d >= SCRIM_EDGE else SCRIM_ALPHA * d // SCRIM_EDGE

def lscrim_alpha(y, rows=LSCRIM[3]):
    """np_scrim_lyrics.png's alpha on row y of its LSCRIM[3] rows (np_scrim_idle.png: ISCRIM[3]): LSCRIM_ALPHA in the middle, easing (smoothstep 3t^2 - 2t^3) to 0 over LSCRIM_EDGE rows at both ends."""
    d = min(y, rows - 1 - y)
    return LSCRIM_ALPHA if d >= LSCRIM_EDGE else LSCRIM_ALPHA * (3 * d * d * LSCRIM_EDGE - 2 * d ** 3) // LSCRIM_EDGE ** 3

def scrim_image(lyrics=False, idle=False):
    from PIL import Image
    box, alpha = (ISCRIM, lambda y: lscrim_alpha(y, ISCRIM[3])) if idle else (LSCRIM, lscrim_alpha) if lyrics else (SCRIM, scrim_alpha)
    im = Image.new('RGBA', box[2:], (0, 0, 0, 0))
    for y in range(box[3]): im.paste((0, 0, 0, alpha(y)), (0, y, box[2], y + 1))
    return im

def dot_alpha(x, y):
    """np_dot.png's alpha on pixel (x, y) of its DOT square: a white disc of diameter DOT, 8 x 8 samples a pixel (coverage 0..255)."""
    n, c = 8, DOT / 2
    hit = sum((x + (i + .5) / n - c) ** 2 + (y + (j + .5) / n - c) ** 2 <= c * c for i in range(n) for j in range(n))
    return round(255 * hit / (n * n))

def dot_image():
    from PIL import Image
    im = Image.new('RGBA', (DOT, DOT)); px = im.load()
    for y in range(DOT):
        for x in range(DOT): px[x, y] = (255, 255, 255, dot_alpha(x, y))
    return im

def shadow_alpha(x, y):
    """np_shadow.png's alpha on pixel (x, y) of its SHADOW_SIZE square (0..255): the Gaussian-blurred rectangle of the art (shifted
    down SHADOW_DY, maximum SHADOW_ALPHA), seen only where the art is not: the area outside the art's rounded rectangle. The
    image lies over the cover, so it also darkens the four corner squares the payload paints in the window colour, anti-aliased
    with the same coverage (corner_alpha); the art itself is untouched."""
    ax, ay = x - SHADOW_PAD, y - SHADOW_PAD
    def prof(p, a):      # the interval [a, a + ART) blurred by the Gaussian, at the pixel centre p
        k = SHADOW_SIGMA * sqrt(2)
        return 0.5 * (erf((p + 0.5 - a) / k) - erf((p + 0.5 - a - ART) / k))
    out = 255
    if 0 <= ax < ART and 0 <= ay < ART:
        cx, cy = ax if ax < ART_R else ART - 1 - ax, ay if ay < ART_R else ART - 1 - ay
        out = corner_table()[cy * ART_R + cx] if cx < ART_R and cy < ART_R else 0
    return round(SHADOW_ALPHA * prof(ax, 0) * prof(ay, SHADOW_DY) * out / 255)

def shadow_image():
    from PIL import Image
    im = Image.new('RGBA', (SHADOW_SIZE, SHADOW_SIZE), (0, 0, 0, 0)); px = im.load()
    for y in range(SHADOW_SIZE):
        for x in range(SHADOW_SIZE): px[x, y] = (0, 0, 0, shadow_alpha(x, y))
    return im

LIVE_W, LIVE_GAP = 44, 8                                      # the LIVE label's width and the gap either side of it
LIVE_BAR_W = (W - 2 * M - LIVE_W - 2 * LIVE_GAP) // 2          # each capsule's width
LIVE_BAR_H, LIVE_BAR_OUT, LIVE_BAR_IN = 4, 0.45, 0.05      # Radio Now Playing's LIVE capsules (rn_live_l / rn_live_r): height, white alpha at the outer end and next to LIVE

def live_bar_image(w, right):
    """rn_live_l.png / rn_live_r.png: a w x LIVE_BAR_H white capsule (fully rounded ends, 8 x 8 samples a pixel) whose alpha runs from LIVE_BAR_OUT at the
    outer end to LIVE_BAR_IN at the inner end along a smoothstep; the right bar is the left one mirrored."""
    from PIL import Image
    h, r, n = LIVE_BAR_H, LIVE_BAR_H / 2, 8
    im = Image.new('RGBA', (w, h)); px = im.load()
    for y in range(h):
        for x in range(w):
            cov = 0
            for sy in range(n):
                for sx in range(n):
                    fx, fy = x + (sx + .5) / n, y + (sy + .5) / n
                    dx = max(r - fx, fx - (w - r), 0); dy = fy - r
                    cov += dx * dx + dy * dy <= r * r
            t = (x + .5) / w; t = t * t * (3 - 2 * t)
            px[x, y] = (255, 255, 255, round(255 * cov / (n * n) * (LIVE_BAR_OUT + (LIVE_BAR_IN - LIVE_BAR_OUT) * t)))
    return im.transpose(Image.FLIP_LEFT_RIGHT) if right else im

def badge_image(text, w, ss=8):
    """The info page's HI-RES / DSD badge: GOLD text in a 1 px GOLD outline (radius 4), no fill, I_BADGE_H high; the text is Inter 11 px (not translated)."""
    from PIL import Image, ImageChops, ImageDraw, ImageFont
    h = I_BADGE_H
    big = Image.new('L', (w * ss, h * ss), 0); d = ImageDraw.Draw(big)
    d.rounded_rectangle((0, 0, w * ss - 1, h * ss - 1), radius=4 * ss, fill=255); d.rounded_rectangle((ss, ss, w * ss - 1 - ss, h * ss - 1 - ss), radius=3 * ss, fill=0)
    f = ImageFont.truetype(mod_icons.TILE_FONT, 11 * ss); bb = f.getbbox(text)
    t = Image.new('L', big.size, 0)
    ImageDraw.Draw(t).text(((w * ss - (bb[2] - bb[0])) // 2 - bb[0], (h * ss - (bb[3] - bb[1])) // 2 - bb[1]), text, font=f, fill=255)
    mask = ImageChops.lighter(big, t).resize((w, h), Image.BOX)
    im = Image.new('RGBA', (w, h), tuple(int(GOLD[k:k + 2], 16) for k in (1, 3, 5)) + (0,)); im.putalpha(mask); return im

def write_images(rootfs_xx):
    """The glyphs (committed PNGs of mod_icons.py), the corner mask and the gradient, as new files; returns the names."""
    for name in NP_IMAGES:
        p = os.path.join(rootfs_xx, name + '.png')
        assert not os.path.exists(p), p
        if name == 'np_tint': tint_gradient().save(p, optimize=True)     # PIL PNG output has no timestamp
        elif name == 'np_tint_idle': tint_gradient(IH).save(p, optimize=True)
        elif name == 'np_scrim': scrim_image().save(p, optimize=True)
        elif name == 'np_scrim_lyrics': scrim_image(True).save(p, optimize=True)
        elif name == 'np_scrim_idle': scrim_image(idle=True).save(p, optimize=True)
        elif name == 'np_dot': dot_image().save(p, optimize=True)
        elif name.startswith('np_i_badge_'): badge_image(*(('HI-RES', I_BADGE_W['HI-RES']) if name.endswith('hires') else ('DSD', I_BADGE_W['DSD']))).save(p, optimize=True)
        elif name == 'np_shadow': shadow_image().save(p, optimize=True)
        elif name == 'np_tip': tip_image().save(p, optimize=True)
        elif name in ('rn_live_l', 'rn_live_r'): live_bar_image(LIVE_BAR_W, name.endswith('r')).save(p, optimize=True)
        else: shutil.copyfile(os.path.join(mod_icons.PNG, name + '.png'), p)
        os.chmod(p, IMG_MODE); os.utime(p, (IMG_MTIME, IMG_MTIME))
    return list(NP_IMAGES)

NP_IMAGES = sorted(mod_icons.np_names() + ['np_tint', 'np_tint_idle', 'np_scrim', 'np_scrim_lyrics', 'np_scrim_idle', 'np_dot', 'np_shadow', 'rn_live_l', 'rn_live_r', 'np_i_badge_hires', 'np_i_badge_dsd', 'np_tip'])

def added_rels(stock_rootfs=None):
    """Rootfs-relative paths of the added images (for fwtool --allow-added; all new in any tree)."""
    return [f'{IMAGES.removeprefix("rootfs/")}/{n}.png' for n in NP_IMAGES]

# ---------------------------------------------------------------------------------------------- ui

def each(w, states, prop, value):
    for st in states: w.set(f'style:{st}:{prop}', value)

def text_style(w, px, rgb, align):
    """Font, colour and alignment in every state: some labels on this page paint in the disable state
    (q2-pod found the same on the Q2), so a lone normal value would not apply."""
    each(w, STATES, 'font_size', str(px)); each(w, STATES, 'text_color', rgb); each(w, STATES, 'text_align_h', align)

def img_button(w, normal, pressed):
    w.set('style', 'img_btn_style')
    for st in BTN_STATES: w.set(f'style:{st}:bg_image', pressed if st == 'pressed' else normal)

def move(w, x, y, ww, hh): w.x, w.y, w.w, w.h = x, y, ww, hh

def hide(w):
    """Kept in the tree (the app looks it up), shown by nobody: visible=false does not stop hit testing, so it is also insensitive."""
    move(w, 0, 0, 0, 0); w.set('visible', 'false'); w.set('sensitive', 'false')

def find(root, name):
    w = root.find(name); assert w is not None, f'playing_page: no widget {name!r}'; return w

def parent_of(root, child):
    for w in root.walk():
        if child in w.children: return w

def apply_ui(root):
    names = [w.name for w in root.walk() if w.name]
    gesture, local = find(root, 'app_gesture'), find(root, 'view_local')
    svv, sv = find(root, 'slide_view_view'), find(root, 'slide_view')
    page1, lyr, info = (find(root, n) for n in ('view', 'view_lyrics', 'view_info'))
    assert sv.children == [page1, lyr, info] and parent_of(root, sv) is svv and parent_of(root, svv) is local, 'unexpected playing_page layout'

    root.set('style:normal:bg_color', BG)
    # the gesture/content area fills the 450 px window (stock: 438, centred)
    gesture.set('self_layout', f'default(x=c,y=m,w={W},h={H})'); move(gesture, 0, 0, W, H)
    move(local, 0, 0, W, H)
    # the gradient first: it is painted before everything else of the page and never takes a touch
    tint = awtk_ui.Widget('image', 0, 0, W, H, [('name', 'img_np_tint'), ('image', 'np_tint'), ('draw_type', 'default'),
                          ('clickable', 'false'), ('sensitive', 'false')])
    local.children.insert(0, tint)

    # the scrim behind the text of the lyrics and info pages (the first child: painted under the lines, never takes a touch)
    for page, box, img in ((lyr, LSCRIM, 'np_scrim_lyrics'), (info, SCRIM, 'np_scrim')):
        page.children.insert(0, awtk_ui.Widget('image', *box, [('name', 'img_np_scrim_' + page.name.removeprefix('view_')), ('image', img), ('draw_type', 'default'),
                                                       ('clickable', 'false'), ('sensitive', 'false')]))

    # slide_view_view spans the window down to the times row so the controls it parents (times, dots) stay
    # inside it; later siblings (btn_return, slider, buttons) sit on top for touch
    move(svv, 0, 0, W, SVV_H)
    sv.set('self_layout', f'default(x=0,y=0,w=100%,h={SLIDE_H})'); move(sv, 0, 0, W, SLIDE_H)

    # ---- the grabber is Back; the index, the Hi-Res tag and the album line are not on the art page
    ret = find(root, 'btn_return'); move(ret, *RETURN); img_button(ret, 'np_grabber', 'np_grabber_down')
    # the close tip: hidden and insensitive, in btn_return's parent just under btn_return, which becomes that parent's last child (the grabber takes the tap above the tip). Stock finds its widgets by name.
    rp = parent_of(root, ret); assert rp is local and root.find('np_tip') is None
    tip = awtk_ui.Widget('button', *TIP, [('name', 'np_tip'), ('enable', 'true'), ('visible', 'false'), ('sensitive', 'false')], [   # a button: a view never turns a tap into EVT_CLICK (pod_ui.modal_scrim)
        awtk_ui.Widget('image', *TIP, [('name', 'img_np_tip'), ('image', 'np_tip'), ('draw_type', 'default'), ('clickable', 'false'), ('sensitive', 'false')]),
        awtk_ui.Widget('label', *TIP_TEXT, [('name', 'np_tip_text'), ('sensitive', 'false')])])
    for k, v in (('bg_color', '#00000000'), ('border_width', '0'), ('border_color', '#00000000')): each(tip, ('normal', 'pressed', 'over', 'focused', 'disable', 'selected'), k, v)   # every button state (pod_ui.modal_scrim)
    text_style(tip.children[1], TIP_TEXT_PX, TIP_TEXT_RGB, 'center'); each(tip.children[1], STATES, 'text_align_v', 'middle')
    each(tip.children[1], STATES, 'bg_color', TIP_CARD_RGB)   # the card's own colour behind the black text (the contrast audit needs an opaque light ground; the box lies inside the card, so nothing shows)
    rp.children.remove(ret); rp.children += [tip, ret]
    hide(find(root, 'img_hr'))
    fav = find(root, 'btn_fav'); move(fav, FAV_X, BTN_Y, BTN, BTN); fav.set('style:pressed:icon', 'np_unfav_down')
    more = find(root, 'btn_more'); move(more, MORE_X, BTN_Y, BTN, BTN); img_button(more, 'np_more', 'np_more_down')
    queue = find(root, 'btn_queue'); parent_of(root, queue).children.remove(queue)   # from the transport row to the left of the star, in the star's parent (stock finds it by name)
    fp = parent_of(root, fav); fp.children.insert(fp.children.index(fav), queue); queue.set('self_layout', ''); move(queue, QUEUE_X, BTN_Y, BTN, BTN)

    # ---- page 1: cover, mask, title and artist under it
    cover = find(root, 'img_playcover'); move(cover, ART_X, ART_Y, ART, ART)
    title, artist = find(root, 'scrlabel_title'), find(root, 'scrlabel_artist')
    for w in (title, artist): parent_of(root, w).children.remove(w)
    move(title, M, TITLE_Y, TEXT_W, TITLE_H); text_style(title, TITLE_PX, TITLE_RGB, 'left')
    move(artist, M, ARTIST_Y, TEXT_W, ARTIST_H); text_style(artist, META_PX, GREY, 'left')
    page1.children += [title, artist]
    # the star and More sit on page 1 too (same place: the page starts at the window's origin), so they slide away with the title; on top of the text for touch
    for w in (fav, more): parent_of(root, w).children.remove(w)
    page1.children += [fav, more]
    # the cover's shadow: right over the cover (its hole is the art), under the title and artist; a child of page 1, so it slides away with the art.
    # Drawn scaled to its box (1:1 here): the payload shrinks it with the cover while paused (patch/nowplaying.c np_art_place)
    shadow = awtk_ui.Widget('image', ART_X - SHADOW_PAD, ART_Y - SHADOW_PAD, SHADOW_SIZE, SHADOW_SIZE, [('name', 'img_np_shadow'), ('image', 'np_shadow'),
                            ('draw_type', 'scale'), ('clickable', 'false'), ('sensitive', 'false')])
    assert cover in page1.children, 'the cover is not on page 1'
    page1.children.insert(page1.children.index(cover) + 1, shadow)

    # ---- page 2: lyrics (below the grabber, above the progress bar); page 3: info (album, genre, year, size, location)
    lrc = find(root, 'view_lrc'); move(lrc, M, *STOCK_LRC)   # the stock list (shown only without the payload) keeps its place under the grabber's touch area
    # our own lyrics (patch/lyrics.c, docs/modules/lyrics.md): a scroll_view (it clips its children) on the stock list's rectangle, empty in the asset, sensitive (it takes the touches: patch/lyrics.c listeners; neither axis slidable, so it never scrolls itself); the
    # payload fills it with a pool of labels and hides view_lrc. Without the payload the stock list shows and this box is empty.
    assert lrc in lyr.children and root.find('np_lyrics') is None
    lyr.children.insert(lyr.children.index(lrc) + 1, awtk_ui.Widget('scroll_view', M, LYR_Y, W - 2 * M, LYR_H, [('name', 'np_lyrics'), ('floating', 'false')]))
    # the full-screen button (patch/lyrics.c): where the cover page's More sits, over the lines for touch (right after np_lyrics: np_n_scroll stays the last child); hidden and insensitive in the asset, the payload shows it while the track has lyric rows
    full = awtk_ui.Widget('button', MORE_X, BTN_Y, BTN, BTN, [('name', 'np_lyrics_full'), ('visible', 'false'), ('sensitive', 'false')]); img_button(full, 'np_lyrfull', 'np_lyrfull_down')
    lyr.children.insert(lyr.children.index(root.find('np_lyrics')) + 1, full)
    msg = find(root, 'label_lyricmsg'); move(msg, 0, LYR_Y + (LYR_H - 28) // 2, W, 28); text_style(msg, META_PX, GREY, 'center')
    mqa = find(root, 'img_mqa'); move(mqa, mqa.x, 22, mqa.w, mqa.h)
    # ---- the info page (patch/nowplaying.c np_header / np_quality / np_row): stock's six labels stay as the data source, at the place their line has, 16 / 17 px, left aligned, so the page
    # without the payload still reads; the payload hides them (hidden and insensitive) and shows its own labels, moved by measured text. Text and hairlines only, no card.
    cy = lambda y: y - I_TOP                       # page y -> the scroll_view's
    ty = lambda r: i_row_text_y(r)
    li = find(root, 'label_info'); move(li, I_X, cy(ty(0) - I_PAD), I_W, I_ROW_PX + 2 * I_PAD); text_style(li, I_ROW_PX, TITLE_RGB, 'left'); li.set('sensitive', 'false')
    album = find(root, 'label_album'); move(album, I_TEXT_X, cy(I_ALBUM_Y - I_PAD), I_TEXT_W, I_META_PX + 2 * I_PAD); text_style(album, I_META_PX, GREY, 'left')
    for r, n in ((4, 'label_genre'), (5, 'label_year'), (6, 'label_size'), (7, 'label_location')):
        w = find(root, n); move(w, I_X, cy(ty(r) - I_PAD), I_W, I_ROW_PX + 2 * I_PAD); text_style(w, I_ROW_PX, GREY, 'left')
    own = []
    def label(name, x, y, w, px, rgb, align, to=None):       # a plain label: the payload cuts a long text itself (m1_fit, np_loc_fit), an hscroll_label's clip does not follow the sliding page
        y0, h = i_box(cy(y), px)
        wd = awtk_ui.Widget('label', x, y0, w, h, [('name', name), ('visible', 'false'), ('sensitive', 'false')])
        text_style(wd, px, rgb, align); each(wd, STATES, 'margin_left', '0'); each(wd, STATES, 'margin_right', '0'); (own if to is None else to).append(wd)
    def solid(name, x, y, w, h, rgb, shown, to=None):
        wd = awtk_ui.Widget('view', x, cy(y), w, h, [('name', name), ('sensitive', 'false')] + ([] if shown else [('visible', 'false')])); each(wd, STATES, 'bg_color', rgb); (own if to is None else to).append(wd)
    hairs, _, _, _ = flow([True] * I_ROWS)
    for r in range(I_ROWS): solid(f'np_i_h{r}', I_X, hairs[r], I_W, 1, HAIR, True)
    art = awtk_ui.Widget('view', I_X, cy(I_ART_Y), I_ART, I_ART, [('name', 'np_i_art'), ('sensitive', 'false')]); each(art, STATES, 'bg_color', '#00000000'); own.append(art)
    label('np_i_title', I_TEXT_X, I_TITLE_Y, I_TEXT_W, I_TITLE_PX, TITLE_RGB, 'left')
    label('np_i_title2', I_TEXT_X, I_TITLE_Y + I_TITLE_LH, I_TEXT_W, I_TITLE_PX, TITLE_RGB, 'left')
    label('np_i_artist', I_TEXT_X, I_ARTIST_Y, I_TEXT_W, I_META_PX, GREY, 'left')
    label('np_i_album', I_TEXT_X, I_ALBUM_Y, I_TEXT_W, I_META_PX, GREY, 'left')
    for text, name in (('HI-RES', 'np_i_badge_hires'), ('DSD', 'np_i_badge_dsd')):
        own.append(awtk_ui.Widget('image', I_R - I_BADGE_W[text], cy(ty(0) - 1), I_BADGE_W[text], I_BADGE_H, [('name', name), ('image', name), ('draw_type', 'default'), ('visible', 'false'), ('sensitive', 'false')]))
    for r in range(I_ROWS): label(f'np_i_k{r}', I_X, ty(r), 100, I_ROW_PX, GREY, 'left')
    for r in range(I_ROWS):
        if r == I_LOC_ROW: label(f'np_i_v{r}', I_X, ty(r) + I_LOC_Y - I_ROW_TEXT, I_W, I_ROW_PX, TITLE_RGB, 'left')
        else: label(f'np_i_v{r}', I_X + 100, ty(r), I_W - 100, I_ROW_PX, TITLE_RGB, 'right')
    label(f'np_i_v{I_ROWS}', I_X, ty(I_LOC_ROW) + I_LOC_Y - I_ROW_TEXT + I_LOC_LH, I_W, I_ROW_PX, TITLE_RGB, 'left')
    # all of it in one scroll_view over the text area (it clips its children; not slidable, sensitive: it takes the touches, the payload moves the children and scrolls on a vertical drag, patch/nowplaying.c np_on_info_touch): the page's children but the scrim
    scrim = info.children[0]; assert scrim.name == 'img_np_scrim_info'
    kids = info.children[1:] + own
    info.children[1:] = [awtk_ui.Widget('scroll_view', 0, I_TOP, W, I_BOTTOM - I_TOP, [('name', 'np_i_scroll'), ('floating', 'false')], kids)]

    # ---- the notes page (patch/nowplaying.c np_notes_layout): while an episode or a book part plays it replaces the lyrics page; in the asset it is hidden and insensitive, so without the payload the lyrics page is as ever.
    # The info page's scrim and header over one scroll_view of the same rectangle (the payload scrolls it as the info page's); the notes are one painted label np_n_body, the hint a label.
    nk = []
    lyr.children.insert(1, awtk_ui.Widget('image', *SCRIM, [('name', 'img_np_scrim_notes'), ('image', 'np_scrim'), ('draw_type', 'default'), ('clickable', 'false'), ('sensitive', 'false'), ('visible', 'false')]))
    nart = awtk_ui.Widget('view', I_X, cy(I_ART_Y), I_ART, I_ART, [('name', 'np_n_art'), ('sensitive', 'false')]); each(nart, STATES, 'bg_color', '#00000000'); nk.append(nart)
    label('np_n_title', I_TEXT_X, I_TITLE_Y, I_TEXT_W, I_TITLE_PX, TITLE_RGB, 'left', nk)
    label('np_n_title2', I_TEXT_X, I_TITLE_Y + I_TITLE_LH, I_TEXT_W, I_TITLE_PX, TITLE_RGB, 'left', nk)
    label('np_n_artist', I_TEXT_X, I_ARTIST_Y, I_TEXT_W, I_META_PX, GREY, 'left', nk)
    label('np_n_album', I_TEXT_X, I_ALBUM_Y, I_TEXT_W, I_META_PX, GREY, 'left', nk)
    solid('np_n_hair', I_X, I_ROW_Y, I_W, 1, HAIR, True, nk)
    label('np_n_hint', I_X, I_ROW_Y + N_GAP, I_W, N_PX, GREY, 'left', nk)
    nbody = awtk_ui.Widget('label', 0, 0, W, I_BOTTOM - I_TOP, [('name', 'np_n_body'), ('sensitive', 'false')])
    text_style(nbody, N_PX, N_RGB, 'left'); each(nbody, STATES, 'margin_left', '0'); each(nbody, STATES, 'margin_right', '0'); nk.append(nbody)
    lyr.children.append(awtk_ui.Widget('scroll_view', 0, I_TOP, W, I_BOTTOM - I_TOP, [('name', 'np_n_scroll'), ('floating', 'false'), ('visible', 'false'), ('sensitive', 'false')], nk))

    # ---- progress bar, times, page dots
    sl = find(root, 'slider_play'); move(sl, *SLIDER); sl.set('bar_size', str(BAR))
    each(sl, BTN_STATES, 'bg_color', TRACK); each(sl, BTN_STATES, 'fg_color', FILL)
    each(sl, BTN_STATES, 'round_radius', str(BAR // 2 + 1))   # the slider paint reads it for both bars; if this build ignores it the bar is square (device)
    each(sl, BTN_STATES, 'icon', '')                          # no thumb (drag works anywhere on the bar)
    pt, pl = find(root, 'label_playtime'), find(root, 'label_playlen')
    move(pt, M, TIMES_Y, TIMES_W, TIMES_H); text_style(pt, TIMES_PX, GREY, 'left')
    move(pl, W - M - TIMES_W, TIMES_Y, TIMES_W, TIMES_H); text_style(pl, TIMES_PX, GREY, 'right')
    rem = awtk_ui.Widget('label', pl.x, pl.y, pl.w, pl.h, [('name', 'np_remaining'), ('visible', 'false')])
    text_style(rem, TIMES_PX, GREY, 'right')
    el = awtk_ui.Widget('label', pt.x, pt.y, pt.w, pt.h, [('name', 'np_elapsed'), ('visible', 'false')])
    text_style(el, TIMES_PX, GREY, 'left')
    svv.children += [rem, el]
    idx = find(root, 'label_index'); parent_of(root, idx).children.remove(idx)   # stock's "%d/%d": stays hidden so stock's track-change write never flashes over Center Info
    move(idx, M + TIMES_W, TIMES_Y, W - 2 * (M + TIMES_W), TIMES_H); text_style(idx, TIMES_PX, GREY, 'center')
    idx.set('visible', 'false'); idx.set('sensitive', 'false'); svv.children.append(idx)
    ctr = awtk_ui.Widget('label', idx.x, idx.y, idx.w, idx.h, [('name', 'np_center'), ('visible', 'false'), ('sensitive', 'false')])   # Center Info (Track Position or Audio Quality's numbers), ours alone
    text_style(ctr, TIMES_PX, GREY, 'center'); svv.children.append(ctr)
    qc = awtk_ui.Widget('label', idx.x, idx.y, idx.w, idx.h, [('name', 'label_qcodec'), ('visible', 'false'), ('sensitive', 'false')])   # Audio Quality's codec, dim, left of the numbers (np_center)
    text_style(qc, TIMES_PX, QDIM, 'left'); svv.children.append(qc)
    for w in (pt, pl, rem, el): w.set('sensitive', 'false')   # decoration; patch/nowplaying.c swaps the stock times and ours
    dots = find(root, 'slide_indicator'); move(dots, *DOTS)
    dots.set('size', str(DOTS[3])); dots.set('spacing', '10')
    dots.set('style:normal:selected_fg_color', DOT_ON); dots.set('style:normal:fg_color', DOT_OFF)

    # ---- transport row
    vb = find(root, 'view_buttons'); move(vb, 0, ROW_Y, W, ROW_H)
    mb = find(root, 'btn_playmode'); shuf = awtk_ui.Widget('button', 0, 0, 0, 0, [('name', 'btn_np_shuffle')]); vb.children.insert(vb.children.index(mb), shuf)
    img_button(shuf, 'np_shuffle_off', 'np_shuffle_off_down')
    for n, (x, w) in SLOTS.items():
        b = find(root, n); b.set('self_layout', f'default(x={x},y=0,w={w},h=100%)'); move(b, x, 0, w, ROW_H)
    img_button(find(root, 'btn_prev'), 'np_prev', 'np_prev_down')
    img_button(find(root, 'btn_next'), 'np_next', 'np_next_down')
    img_button(find(root, 'btn_queue'), 'np_playqueue', 'np_playqueue_down')
    wait = find(root, 'image_wait'); x, w = SLOTS['btn_play']; move(wait, x + (w - 50) // 2, (ROW_H - 50) // 2, 50, 50)
    # decorative widgets on top of controls: this AWTK hit-tests hidden widgets too, so they must not take
    # touches (stock: the spinner covers the play button's centre, the A-B markers lie over the slider)
    for n in ('image_wait', 'img_repeata', 'img_repeatb'): find(root, n).set('sensitive', 'false')
    for n in ('img_repeata', 'img_repeatb'): w = find(root, n); move(w, SLIDER[0], SLIDER[1] + SLIDER[3] // 2 + 7, w.w, w.h)

    after = [w.name for w in root.walk() if w.name]
    assert sorted(set(names)) == sorted(set(after) - {'img_np_tint', 'np_remaining', 'np_elapsed', 'img_np_scrim_lyrics', 'img_np_scrim_info', 'img_np_shadow', 'np_lyrics', 'np_lyrics_full', 'np_i_scroll', 'np_tip', 'img_np_tip', 'np_tip_text', 'np_center', 'label_qcodec', 'btn_np_shuffle'} - set(N_NAMES) - {w.name for w in own}), 'a widget name was lost'
    assert album in find(root, 'np_i_scroll').children
    return root

# ---------------------------------------------------------------------------------------------- the A-B markers (demo)

def marker_edits():
    """address -> (stock word, new word)."""
    bar_centre = SLIDER[1] + SLIDER[3] // 2
    new = {MARKER_X_SCALE: (MARKER_WORDS[MARKER_X_SCALE] & 0xffff0000) | SLIDER[2],
           MARKER_X_OFFSET: (MARKER_WORDS[MARKER_X_OFFSET] & 0xffff0000) | SLIDER[0],
           **{a: (MARKER_WORDS[a] & 0xffff0000) | (bar_centre + 7) for a in MARKER_Y}}
    return {a: (MARKER_WORDS[a], w) for a, w in new.items()}

def patch_markers(out):
    from mod_lockscreen import va_to_off
    path = os.path.join(out, DEMO); b = bytearray(open(path, 'rb').read())
    for va, want in {**MARKER_PINS, **MARKER_WORDS}.items():
        got = struct.unpack_from('<I', b, va_to_off(b, va))[0]
        if got != want: raise SystemExit(f'{DEMO}: {va:#x} = {got:#010x}, expected the stock {want:#010x} (A-B marker code)')
    for va, (_, new) in marker_edits().items():
        assert new & 0xffff0000 == MARKER_WORDS[va] & 0xffff0000 and 0 < new & 0xffff < 0x8000
        struct.pack_into('<I', b, va_to_off(b, va), new)
    write_keep_mode(path, bytes(b))

# ---------------------------------------------------------------------------------------------- touch check

# view_dlna (full-size, last child) is shown/hidden *and* enabled/disabled by playing_choiceshowpage; in local
# playback it is disabled, so the model leaves it out as the device does.
RUNTIME_DISABLED = {'view_dlna'}
PROBES = ['btn_return', 'btn_more', 'btn_fav', 'slider_play', *SLOTS]

def _rect(w, parent_rect, dx=0):
    px, py, pw, ph = parent_rect
    sl = w.get('self_layout', '')
    ww = pw if 'w=100%' in sl else w.w
    hh = ph if 'h=100%' in sl else w.h
    return (px + w.x + dx, py + w.y, ww, hh)

def hit(w, rect, x, y):
    """demo's widget_find_target_default (docs/architecture.md): children from the top, the first with enable and
    sensitive set that contains the point; `visible` is not looked at."""
    for i, c in reversed(list(enumerate(w.children))):
        if c.get('sensitive') == 'false' or c.get('enable') == 'false' or c.name in RUNTIME_DISABLED: continue
        r = _rect(c, rect, i * rect[2] if w.type == 'slide_view' else 0)      # slide_view: page i at x = i * width
        if r[0] <= x < r[0] + r[2] and r[1] <= y < r[1] + r[3]:
            return hit(c, r, x, y)
    return w

def check_touch(root):
    """Every control's centre must reach that control; the cover and the title rows must reach the slide_view (swipe)."""
    rects = {}
    def collect(w, rect):
        for i, c in enumerate(w.children):
            r = _rect(c, rect, i * rect[2] if w.type == 'slide_view' else 0); rects[c.name] = r; collect(c, r)
    collect(root, (0, 0, W, H))
    sv = find(root, 'slide_view')
    def inside(t, anc): return t is anc or any(inside(t, c) for c in anc.children)
    for n in PROBES:
        x, y, w, h = rects[n]; t = hit(root, (0, 0, W, H), x + w // 2, y + h // 2)
        assert inside(t, find(root, n)), f'touch at the centre of {n} lands on {t.name or t.type}'
        assert w >= 44 and h >= 30 and (n == 'slider_play' or h >= 44), f'{n}: touch target {w}x{h} too small'
    hr = find(root, 'img_hr'); assert hr.w == 0 and hr.h == 0 and hr.get('sensitive') == 'false' and hr.get('visible') == 'false', 'img_hr must stay out of the way'
    li = find(root, 'label_index'); assert (li.x, li.y, li.w, li.h) == (M + TIMES_W, TIMES_Y, W - 2 * (M + TIMES_W), TIMES_H) and li.get('sensitive') == 'false' and li.get('visible') == 'false', 'label_index sits between the times, invisible and insensitive'
    ct = find(root, 'np_center'); assert (ct.x, ct.y, ct.w, ct.h) == (li.x, li.y, li.w, li.h) and ct.get('sensitive') == 'false' and ct.get('visible') == 'false', 'np_center has label_index\'s box, invisible and insensitive'
    qc = find(root, 'label_qcodec'); assert (qc.x, qc.y, qc.w, qc.h) == (li.x, li.y, li.w, li.h) and qc.get('sensitive') == 'false' and qc.get('visible') == 'false', 'label_qcodec has label_index\'s box, invisible and insensitive'
    for x, y in ((W // 2, ART_Y + ART // 2), (ART_X + 8, ART_Y + ART - 8), (M + 20, TITLE_Y + TITLE_H // 2), (M + 20, ARTIST_Y + ARTIST_H // 2)):
        t = hit(root, (0, 0, W, H), x, y)
        assert inside(t, sv), f'touch at ({x},{y}) on the cover page lands on {t.name or t.type}, not the slide_view'
    # the decoration never takes a touch
    tip = find(root, 'np_tip'); kids = parent_of(root, tip).children
    assert tip.get('visible') == 'false' and tip.get('sensitive') == 'false' and kids[-2:] == [tip, find(root, 'btn_return')], 'np_tip is hidden and insensitive, just under btn_return, the last child: the grabber takes the tap above the tip'
    for n in ('img_np_tint', 'img_np_tip', 'np_tip_text', 'img_np_scrim_lyrics', 'img_np_scrim_info', 'img_np_shadow', 'np_remaining', 'np_elapsed', 'label_info', 'label_playtime', 'label_playlen', 'img_repeata', 'img_repeatb', 'image_wait'):
        assert find(root, n).get('sensitive') == 'false', f'{n} must be insensitive'
    for w in find(root, 'view_info').walk():
        if w.name and w.name.startswith(('np_i_', 'img_np_hair')) and w.name != 'np_i_scroll': assert w.get('sensitive') == 'false', f'{w.name} must be insensitive'
    for n in N_NAMES: assert find(root, n).get('sensitive') == 'false', f'{n} must be insensitive in the asset (the payload makes the scroll_view sensitive while the notes page shows)'
    for n in ('np_n_scroll', 'img_np_scrim_notes'): assert find(root, n).get('visible') == 'false', f'{n} is hidden in the asset: without the payload the lyrics page is as ever'
    assert find(root, 'view_lyrics').children[0].name == 'img_np_scrim_lyrics' and find(root, 'view_lyrics').children[1].name == 'img_np_scrim_notes' and find(root, 'view_lyrics').children[-1].name == 'np_n_scroll', 'the notes page lies over the lyrics page'
    sc = find(root, 'np_i_scroll'); assert sc.get('sensitive') != 'false', 'np_i_scroll takes the touches'
    assert all(sc.get(k, 'false') == 'false' for k in ('xslidable', 'yslidable')), 'np_i_scroll never scrolls itself'
    assert [c.name for c in sv.children].index('view_info') == I_PAGE, 'the info page is the third page of the slide_view'
    for x, y in ((W // 2, I_TOP + 10), (W // 2, I_BOTTOM - 10), (I_X + 4, I_TOP + 120)):
        t = hit(find(root, 'view_info'), (0, 0, W, H), x, y)      # (the page alone: hit() reaches the slide_view's first page only from the root)
        assert inside(t, sc), f'touch at ({x},{y}) on the info page lands on {t.name or t.type}, not np_i_scroll'
    return [(n, rects[n]) for n in PROBES]

# ---------------------------------------------------------------------------------------------- page theme

ICONS = {'btn_imgrandom_style': 'np_random', 'btn_imgcycle_style': 'np_cycle', 'btn_imgcycle1_style': 'np_cycle1',
         'btn_imgorder_style': 'np_order', 'btn_imgfav_style': 'np_fav', 'btn_imgunfav_style': 'np_unfav'}
# The page theme's styles btn_imgsave_style / btn_imgunsave_style are the fav / unfav ones with the bookmark icons (patch/nowplaying.c np_fav_sync swaps them in while an episode plays, and the widget's
# own pressed icon, stock's inline style:pressed:icon which the page sets above, to np_unsave_down).
SAVE = {'btn_imgfav_style': ('btn_imgsave_style', 'np_save'), 'btn_imgunfav_style': ('btn_imgunsave_style', 'np_unsave')}
# play/pause: the app swaps btn_play between these default.bin styles; page-local copies win (the window
# theme is searched first) and leave default.bin, and every other page's play button, untouched.
SPEED_STYLES = 4   # PC_SPEEDS (patch/offsets.inc): btn_imgspeed0_style .. 3, icons np_speed0 .. 3
PLAY = {'btn_imgplay_style': ('np_play', 'np_play_down'), 'btn_imgpause_style': ('np_pause', 'np_pause_down')}

def apply_style(th):
    for name, icon in ICONS.items():
        ss = th.find('button', name); assert len(ss) == 5, name
        for s in ss: s.set('icon', icon)
    for name, (new, icon) in SAVE.items():
        assert not th.find(style=new), f'{new} already in the page theme'
        for t in th.find('button', name):
            s = awtk_style.Item('button', new, t.state, list(t.props))
            s.set('icon', icon); th.items.append(s)
    template = th.find('button', 'btn_imgrandom_style')
    for i in range(SPEED_STYLES):   # the play mode button as an episode's or a book's speed button (patch/nowplaying.c np_mode_sync): the mode styles with the speed's text image
        name = f'btn_imgspeed{i}_style'; assert not th.find(style=name), f'{name} already in the page theme'
        for t in template:
            s = awtk_style.Item('button', name, t.state, list(t.props)); s.set('icon', f'np_speed{i}'); th.items.append(s)
    for name, (icon, down) in PLAY.items():
        assert not th.find(style=name), f'{name} already in the page theme'
        for t in template:
            s = awtk_style.Item('button', name, t.state, list(t.props))
            s.set('icon', down if t.state == 'pressed' else icon); th.items.append(s)
    # lyrics: other lines quiet grey, the current one off-white (stock: white / orange #FE7E40)
    for name, rgb in (('listitem_lyric_style', LYR_DIM), ('listitem_sellyric_style', FG)):
        assert not th.find(style=name)
        for st in BTN_STATES:
            s = awtk_style.Item('list_item', name, st)
            s.set('text_align_h', 1, awtk_style.T_INT32)       # as default.bin (centre)
            s.set_color('bg_color', '#00000000'); s.set_color('border_color', '#00000000')
            s.set('font_size', 18); s.set_color('text_color', rgb); th.items.append(s)
    # our lyrics page's labels (patch/lyrics.c np_lyric_style, bold face / np_lyric_cjk_style, default font): white, as label styles (a style is found by widget type and name)
    for name, (face, px, spacer) in LYRIC_SIZE_STYLES.items():
        assert not th.find(style=name)
        for st in BTN_STATES:
            s = awtk_style.Item('label', name, st)
            s.set('text_align_h', LYR_LEFT, awtk_style.T_INT32)       # left, the Apple Music lyrics look (the hidden stock list_item styles stay centred)
            s.set_color('bg_color', '#00000000'); s.set_color('border_color', '#00000000')
            s.set('font_size', px); s.set('spacer', spacer, awtk_style.T_INT32); s.set_color('text_color', LYR_WHITE)
            if face: s.set('font_name', face)
            s.set('margin_left', LYR_MARGIN_L, awtk_style.T_INT32); s.set('margin_right', LYR_MARGIN_R, awtk_style.T_INT32)
            if lyr_vmargin(spacer) != LYR_DEFAULT_MARGIN:
                s.set('margin_top', lyr_vmargin(spacer), awtk_style.T_INT32); s.set('margin_bottom', lyr_vmargin(spacer), awtk_style.T_INT32)
            th.items.append(s)
    return th

def edit_style(path):
    old = open(path, 'rb').read()
    th = awtk_style.parse(old)
    assert awtk_style.serialize(th) == old, f'{path}: style round trip is not byte-exact'
    new = awtk_style.serialize(apply_style(th))
    write_keep_mode(path, new)
    return old, new

# ---------------------------------------------------------------------------------------------- main

def main():
    if len(sys.argv) != 3: sys.exit(__doc__)
    src, out = sys.argv[1:]
    import mod_lockscreen
    assert ART == mod_lockscreen.COVER_SIZE, 'the art is drawn 1:1 only if it is the size demo writes the cover at'
    clone_workdir(src, out)
    xx = os.path.join(out, IMAGES)
    clash = [n for n in added_rels() if os.path.exists(os.path.join(out, 'rootfs', n))]
    assert not clash, f'np_* images already present (tree already modded?): {clash}'
    old, new, root = edit_ui(os.path.join(out, UI), lambda r: check_touch(apply_ui(r)))
    sold, snew = edit_style(os.path.join(out, STYLE))
    imgs = write_images(xx)
    patch_markers(out)
    size = sum(os.path.getsize(os.path.join(xx, n + '.png')) for n in imgs)
    print(f'nowplaying: {UI} {len(old)} -> {len(new)} bytes; {STYLE} {len(sold)} -> {len(snew)} bytes; '
          f'{len(imgs)} images added ({size} bytes); {DEMO}: A-B markers x {SLIDER[0]} + pos * {SLIDER[2]} / len, y '
          f'{SLIDER[1] + SLIDER[3] // 2 + 7} ({len(marker_edits())} immediates)')

if __name__ == '__main__': main()
