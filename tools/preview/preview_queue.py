#!/usr/bin/env python3
"""Approximate PIL mock-up of the Queue page (patch/queuepage.c, docs/modules/queue.md) drawn from the built asset (ui/m1plus_queue.bin) and the payload's constants
(patch/offsets.inc QP_*, LIST_*): the playing track's rounded cover with its title and artist, the icon-only Shuffle and Repeat buttons (off, on, Repeat one), the "Queue" line with its Clear text button,
Up Next (the tracks after the playing one, the Songs page's rows) or the grey "No upcoming songs", the glass Back over the rows when scrolled. Folder playback: the folder's earlier tracks above the
header (scrolled out of view at open, pulled down to show them) and the position ("5 of 17") in Clear's slot. Any other local music queue: the same block holds History (the songs played before,
newest next to the header) under a "History" heading with its own "Clear".
Not pixel-exact AWTK (the text is the project's own text model, the covers are stand-in gradients); the pill and row geometry is the Songs page's (tools/preview/preview_songs.py).

  preview_queue.py WORKDIR OUT.png [--lang CODE] [--only TEXT]    (--only: the panels whose title holds TEXT, e.g. History)
"""
import argparse, os, sys
from PIL import Image, ImageDraw
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import awtk_ui
import preview_icons as PI
import preview_songs as PS

W, WIN, RAW = 320, 450, PI.RAW
O = PI.offsets()
GREY, MUTED = (0xAA, 0xAA, 0xAA), (0x9C, 0x9C, 0x9C)
ROW, ART, ART_X, ART_Y, TEXT_X = O['LIST_ROW_H'], O['LIST_ART'], O['LIST_ART_X'], O['LIST_ART_Y'], O['LIST_TEXT_X']
TOP, TEXT_END = O['QP_TOP'], O['QP_TEXT_END']
rgb4 = lambda w: (w & 255, (w >> 8) & 255, (w >> 16) & 255)    # 0xAABBGGRR of offsets.inc: the page's colour words (a color_t)
PILL_ON, PILL_ON_DOWN, PILL_OFF = (rgb4(O['QP_PILL_ON'])), rgb4(O['QP_PILL_ON_DOWN']), rgb4(O['QP_PILL_OFF'])

# title, artist, cover colour (index into PI.ALBUMS)
QUEUE = [('Chorus Complains', 'Driftless Pony Club', 3), ('When We Live In Circles and Other Long Titles', 'Driftless Pony Club', 3),
         ('House of 1982 Built Like a Ship', 'Driftless Pony Club', 3), ('He Plans Houses Like Trees', 'Driftless Pony Club', 3),
         ('So What', 'Miles Davis', 0), ('Freddie Freeloader', 'Miles Davis', 0), ('Blue in Green', 'Miles Davis', 0), ('All Blues', 'Miles Davis', 0),
         ('Come Together', 'The Beatles', 2), ('Something', 'The Beatles', 2), ('Hey Jude', 'The Beatles', 2), ('Let It Be', 'The Beatles', 2),
         ('春よ、来い', '松任谷由実', 10), ('夜に駆ける', 'YOASOBI', 10)]


FOLDER = ['01 Come Together', '02 Something', "03 Maxwell's Silver Hammer", '04 Oh! Darling', "05 Octopus's Garden", "06 I Want You (She's So Heavy)", '07 Here Comes the Sun', '08 Because',
          '09 You Never Give Me Your Money', '10 Sun King', '11 Mean Mr. Mustard', '12 Polythene Pam', '13 She Came In Through the Bathroom Window', '14 Golden Slumbers',
          '15 Carry That Weight', '16 The End', '17 Her Majesty']   # folder playback: one folder's files, in order (title only: the folder's tracks are tagged by one artist)


def rows(im, d, s, items, y0, text_end, edit):
    """Rows of (title, artist, cover index) from content y y0: cover, texts, hairline and, with edit, the "..." (the page's own rows, Up Next and earlier)."""
    more = PS.dots(s)
    for i, (t, a, k) in enumerate(items):
        y = y0 + i * ROW
        d.rectangle((TEXT_X, y + ROW - 1, TEXT_END - 1, y + ROW - 1), fill=PS.HAIR)
        im.alpha_composite(PI.rounded(PI.sample_cover(PI.ALBUMS[k][2], ART), O['LIST_R']), (ART_X, y + ART_Y))
        fav = i % 3 == 1   # sample favourites
        shown = s.clip(t, 20, text_end - TEXT_X - (O['FS_STAR_ROOM'] if fav else 0))
        s.text(im, TEXT_X, y + O['LIST_TITLE_Y'] + O['LIST_TITLE_H'] / 2, shown, 20)
        if fav: PI.fav_star(s, im, TEXT_X, shown, 20, y + O['LIST_TITLE_Y'], O['LIST_TITLE_H'])
        s.text(im, TEXT_X, y + O['LIST_SUB_Y'] + O['LIST_SUB_H'] / 2, s.clip(a, 18, text_end - TEXT_X), 18, GREY)
        if edit: im.alpha_composite(more, (PS.dots_x(PS.more_right(False), False), y + (ROW - 1 - PS.DOTS_PX) // 2))


def block(s, name, earlier, clear=False):
    """The block above the header: QP_HIST_TOP of air (the glass Back), the folder's name or "History" (20 px white at SG_HDR_X), the earlier tracks as plain rows; History's own Clear on the heading (the Queue line's Clear style, centred on the heading)."""
    y0 = O['QP_HIST_TOP'] + O['QP_HIST_HEAD']
    im = Image.new('RGBA', (W, y0 + len(earlier) * ROW), (0, 0, 0, 255)); d = ImageDraw.Draw(im)
    s.text(im, O['SG_HDR_X'], O['QP_HIST_TOP'] + O['QP_HEAD_H'] / 2, s.clip(name, 20, 310 - O['SG_HDR_X']), 20)
    if clear: s.text(im, O['QP_CLEAR_X'] + O['QP_CLEAR_W'], O['QP_HIST_TOP'] + O['QP_CLEAR_Y'] - O['QP_HEAD_Y'] + O['QP_CLEAR_H'] / 2, PS.tr(s, 'Clear'), 17, MUTED, 'r')
    rows(im, d, s, earlier, y0, TEXT_END, False)
    return im


def content(s, playing=1, shuffle=False, repeat=None, edit=True, folder=None, history=None):
    """folder: (name, titles): folder playback of those files, `playing` the playing one; the block of earlier tracks is on top, there is no Clear and no "..."; the position is in Clear's slot.
    history: [(title, artist, cover)], oldest first: a list queue with History in the block on top (Up Next and its Clear and "..." as without it)."""
    queue = [(t, 'The Beatles', 2) for t in folder[1]] if folder else QUEUE
    n = len(queue) - playing - 1    # Up Next: the tracks after the playing one (the queue's own order, shuffled or not)
    im = Image.new('RGBA', (W, max(WIN, TOP + n * ROW + O['QP_BOTTOM'])), (0, 0, 0, 255)); d = ImageDraw.Draw(im)
    title, artist, ci = queue[playing]
    cx, cy, c, r = O['QP_COVER_X'], O['QP_COVER_Y'], O['QP_COVER'], O['QP_COVER_R']
    im.alpha_composite(PI.rounded(PI.sample_cover(PI.ALBUMS[ci][2], c), r), (cx, cy))
    room = O['QP_TEXT_W']
    s.text(im, O['QP_TEXT_X'], O['QP_TITLE_Y'] + O['QP_TITLE_H'] / 2, s.clip(title, 20, room), 20)
    s.text(im, O['QP_TEXT_X'], O['QP_ARTIST_Y'] + O['QP_ARTIST_H'] / 2, s.clip(artist, 16, room), 16, GREY)
    for glyph, on, x in (('sg_shuffle', shuffle, O['QP_PILL_X0']), ('sg_repeat1' if repeat == 'one' else 'sg_repeat', repeat is not None, O['QP_PILL_X1'])):    # icon only, centred
        PS.round_rect(im, x, O['QP_PILL_Y'], O['QP_PILL_W'], PS.PILL_H, PS.PILL_R, PILL_ON if on else PILL_OFF)
        g = s.img(glyph + '_on' if on else glyph); im.alpha_composite(g, (x + (O['QP_PILL_W'] - g.width) // 2, O['QP_PILL_Y'] + (PS.PILL_H - g.height) // 2))
    s.text(im, O['SG_HDR_X'], O['QP_HEAD_Y'] + O['QP_HEAD_H'] / 2, PS.tr(s, 'Queue'), 20)
    if folder: s.text(im, O['QP_CLEAR_X'] + O['QP_CLEAR_W'], O['QP_CLEAR_Y'] + O['QP_CLEAR_H'] / 2, PS.tr(s, '%d of %d') % (playing + 1, len(queue)), 17, MUTED, 'r')    # folder playback: the position in Clear's slot
    elif n: s.text(im, O['QP_CLEAR_X'] + O['QP_CLEAR_W'], O['QP_CLEAR_Y'] + O['QP_CLEAR_H'] / 2, PS.tr(s, 'Clear'), 17, MUTED, 'r')    # Clear: right aligned to x 310, centred on the line, only while songs follow
    if not n: s.text(im, O['SG_HDR_X'], TOP + O['QP_EMPTY_Y'] + O['QP_EMPTY_H'] / 2, PS.tr(s, 'No upcoming songs'), 16, MUTED)
    text_end = PS.dots_x(PS.more_right(False), False) + PS.INK_X - PS.INK_GAP if edit else TEXT_END   # the "..." while the page offers the edit (patch/queuepage.c qp_edit_on); the texts end RM_INK_GAP before its ink
    rows(im, d, s, queue[playing + 1:], TOP, text_end, edit)
    if not (folder and playing) and not history: return im, 0
    top = block(s, 'History', history, True) if history else block(s, folder[0], queue[:playing])
    tall = Image.new('RGBA', (W, top.height + im.height), (0, 0, 0, 255)); tall.alpha_composite(top, (0, 0)); tall.alpha_composite(im, (0, top.height))
    return tall, top.height


def page(s, scroll=0, sheet=False, pulled=None, **kw):
    """scroll: the offset from the top of the content; pulled (folder playback): px of the block shown above the header, the page's own offset otherwise (it opens with none)."""
    tall, hdr = content(s, **kw)
    im = Image.new('RGBA', (W, WIN), (0, 0, 0, 255))
    if pulled is not None: scroll = hdr - pulled    # folder playback opens at the header: the block's height
    scroll = max(0, min(scroll, tall.height - WIN))
    im.alpha_composite(tall.crop((0, scroll, W, scroll + WIN)), (0, 0))
    PS.glass(s, im, 'ah_nav_back', 7, 44)    # the glass Back floats over the rows
    if sheet: PS.row_menu(s, im, keys=('Play Next', 'Play After', 'Remove from Queue'), glyphs=('rm_ic_next', 'rm_ic_after', 'pod_ic_remove_red'))    # the "..." sheet (three rows, the three-row glass)
    return im


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('workdir'); ap.add_argument('out'); ap.add_argument('--lang', default='en_US'); ap.add_argument('--only', default='')
    a = ap.parse_args()
    s = PI.Side(a.workdir, True, a.lang)
    asset = awtk_ui.parse(open(os.path.join(a.workdir, RAW, 'ui', 'm1plus_queue.bin'), 'rb').read())
    assert asset.find('btn_repeat') is not None and asset.find('view_queue') is not None, 'not the Queue asset'
    FOLD = ('Abbey Road', FOLDER)
    PLAYED = [('Kind of Blue', 'Miles Davis', 0), ('Giant Steps', 'John Coltrane', 1), ('Naima', 'John Coltrane', 1), ('Blue in Green', 'Miles Davis', 0), ('Hey Jude', 'The Beatles', 2), ('夜に駆ける', 'YOASOBI', 10)]   # History: oldest first
    panels = [('Playing the 2nd track, modes off', page(s, playing=1)),
              ('Shuffle on, Repeat all: independent', page(s, playing=1, shuffle=True, repeat='all')),
              ('Repeat one', page(s, playing=1, repeat='one')),
              ('Repeat all, scrolled', page(s, playing=1, repeat='all', scroll=300)),
              ('The last track playing: nothing follows', page(s, playing=len(QUEUE) - 1)),
              ('A row\'s "..." tapped: the sheet', page(s, playing=1, sheet=True)),
              ('Folder playback or DLNA: no "..."', page(s, playing=1, edit=False)),
              ('Folder playback: opens at the header, "5 of 17"', page(s, playing=4, folder=FOLD, edit=False, pulled=0)),
              ('Folder playback: pulled down, the earlier tracks', page(s, playing=4, folder=FOLD, edit=False, pulled=10 ** 4)),
              ('History: opens as today (pull down for History)', page(s, playing=1, history=PLAYED, pulled=0)),
              ('History: pulled down, the newest next to the playing', page(s, playing=1, history=PLAYED, pulled=190)),
              ('History: top, its own Clear', page(s, playing=1, history=PLAYED, pulled=10 ** 4))]
    panels = [p for p in panels if a.only in p[0]]
    pad, lab = 12, 20
    sheet = Image.new('RGB', (len(panels) * (320 + pad) + pad, 450 + lab + 2 * pad), (0x2A, 0x2A, 0x2A)); d = ImageDraw.Draw(sheet)
    for i, (title, im) in enumerate(panels):
        x = pad + i * (320 + pad)
        d.text((x, pad), title, fill=(0xAA,) * 3, font=PI.ANN); sheet.paste(im.convert('RGB'), (x, pad + lab))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    PI.save_compact(sheet, a.out)
    print('wrote', a.out, sheet.size)


if __name__ == '__main__': main()
