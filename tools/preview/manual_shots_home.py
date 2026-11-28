"""Manual shots, chapters 2 and 3 (Home, Control Center, lock screen, Now Playing, lyrics, details, lookup, Volume, queue):
tools/preview/preview_manual.py. Drawn by the look previews' painters with the manual's sample library (manual_sample.py)."""
import os
from PIL import Image
import manual_sample as M

TITLE, ARTIST, ALBUM, RGB, LENGTH, POS = M.NOW
TRACK_NO = next(i + 1 for i, (t, _) in enumerate(M.NOW_ALBUM[5]) if t == TITLE)
SHELF = [(a[0], a[1], a[4]) for a in M.ALBUMS[1:7]]     # Recently Played: six albums other than the playing one


def _cover(size):
    import preview_icons as PI
    return PI.sample_cover(RGB, size)


def home_shelf(c):
    """Home as one long page: the menu rows, then a row of the Recently Played shelf, the mini player over the end
    (pieces of the list above the mini player at successive scrolls, then the page scrolled to its end)."""
    import preview as P
    from PIL import Image
    shelf = (SHELF[:2],)
    s = P.shelf_scroll(c.s, shelf)
    end = P.minibar_page(c.s, TITLE, ARTIST, RGB, scroll=s, shelf=shelf)
    im = Image.new('RGB', (320, 30 + end.height + s))
    for y in range(0, s, 300):   # content y .. y+300 sits at 10 .. 310 of the page scrolled by y, clear of the mini player
        part = P.minibar_page(c.s, TITLE, ARTIST, RGB, scroll=y, shelf=shelf)
        im.paste(part.crop((0, 10, 320, 10 + min(300, s - y))), (0, 30 + 10 + y))
    im.paste(end.crop((0, 10, 320, end.height)), (0, 30 + 10 + s))
    return c.bar(im)


home_shelf.tall = True


def home_pins(c):
    import preview_pins as PP, preview_dailymix as PD
    s = PD.side(c.work)
    PP.BAR = (TITLE, ARTIST, RGB)
    pins = [(a[0], a[4]) for a in (M.ALBUMS[1], M.ALBUMS[3], M.ALBUMS[5])]
    pins += [('Road Trip', (200, 120, 50)), ('Late Night', (40, 40, 48)), (M.ALBUMS[2][0], M.ALBUMS[2][4])]
    im = PP.home(s, pins, PD.section_image(s, PD.PALETTES[0][1]))
    return c.bar(im.crop((0, 10, 320, 450)))     # the page below the bar (the Home instance has no bar of its own)


def _dimmed_home(c):
    """Home under a pull-down: the page, dimmed."""
    import preview as P
    home = P.minibar_page(c.s, TITLE, ARTIST, RGB, scroll=0, shelf=(SHELF,))
    return Image.eval(c.bar(home).convert('RGB'), lambda v: v * 35 // 100).convert('RGBA')


def _control_center(c, page, kind=0, sample=None):
    import preview as P
    cc = P.controls(c.s, c.work, page=page, kind=kind, sample=sample).crop((0, 0, 320, 340))
    im = _dimmed_home(c)
    top = Image.new('RGBA', (320, 30), (0, 0, 0, 255))
    cc.alpha_composite(top, (0, 0))
    im.alpha_composite(cc, (0, 0))
    return c.bar(im)


def control_center(c):
    return _control_center(c, 0)


def cc_music(c):
    return _control_center(c, 1, 0, dict(art=_cover(96), cover=(RGB, tuple(v // 3 for v in RGB)), texts=(TITLE, ARTIST), clock=(M.mmss(POS), '-' + M.mmss(LENGTH - POS), POS / LENGTH)))


def cc_page2_podcast(c):
    return _control_center(c, 1, 1, dict(cover=((30, 90, 120), (10, 30, 45)), texts=('The Fall of the Western Empire, Part 2', 'Hardcore History'), art=M.art_image('podcast', 'hardcore'), clock=('23:41', '-1:12:08', 0.25)))


def cc_page2_radio(c):
    return _control_center(c, 1, 3, dict(cover=((225, 220, 205), (120, 115, 105)), texts=('FIP', 'Live stream'), art=M.art_image('station', 'FIP')))


def _lock(c, mini):
    import awtk_ui, mod_lockscreen
    import preview_lockscreen as L
    L.TITLE, L.ARTIST = TITLE, ARTIST
    L.synthetic_cover = lambda w, h: _cover(w).resize((w, h))
    p = L.Painter(c.raw, 'stock')
    root = awtk_ui.parse(open(os.path.join(c.raw, 'ui/screensaver_page.bin'), 'rb').read())
    if mini: mod_lockscreen.apply_mini(root)
    return p.render(root, 86, False, False, mini)


def lock_large(c): return _lock(c, False)
def lock_mini(c): return _lock(c, True)


def _np(c, **kw):
    import awtk_ui
    import preview_nowplaying as N
    N.PROGRESS = POS * 100 // LENGTH
    p = N.Painter(c.raw)
    p.cover_img = _cover(300); p.playing = True
    p.sample = dict(p.sample, scrlabel_title=TITLE, scrlabel_artist=ARTIST, label_album='Album: ' + ALBUM, label_index=f'{TRACK_NO}/{len(M.NOW_ALBUM[5])}',
                    np_elapsed=M.mmss(POS), np_remaining='-' + M.mmss(LENGTH - POS), label_lyricmsg='')
    for k, v in kw.items(): setattr(p, k, v)
    return p, awtk_ui.parse(open(os.path.join(c.raw, 'ui/playing_page.bin'), 'rb').read())


def now_playing(c):
    p, root = _np(c)
    return c.bar(p.render(root, 0).crop((0, 30, 320, 480)))


def lyrics(c):
    import preview_lyrics as L
    from awtk_text import Ttf
    from stb_raster import StbFont
    import mod_nowplaying as mn
    p, root = _np(c)
    im = p.render(root, 1).convert('RGBA')
    dp, bp = os.path.join(c.raw, 'fonts/default.ttf'), os.path.join(c.raw, 'fonts/lyrics.ttf')
    fonts = {'default': (StbFont(dp), Ttf(dp)), 'bold': (StbFont(bp), Ttf(bp))}
    scrim = mn.scrim_image(lyrics=True).convert('RGBA').crop((0, -mn.LSCRIM[1], 320, mn.LSCRIM[3]))   # the image starts 14 rows above the window
    im.alpha_composite(scrim, (0, 30))
    layer = L.render(None, M.LYRICS, 2, L.sized(''), fonts)
    im.alpha_composite(layer, (L.VIEW_X, 30 + L.VIEW_Y))
    return c.bar(im.crop((0, 30, 320, 480)))


def np_details(c):
    p, root = _np(c, info=dict(
        title=TITLE, artist=ARTIST, album=ALBUM, quality='FLAC|44.1kHz|16bit|1021kbps', genre=M.NOW_ALBUM[3], year=str(M.NOW_ALBUM[2]), size='54.37MB',
        location=f'SD:/Music/{ARTIST}/{ALBUM}/{TRACK_NO:02d} {TITLE}.flac', badge=''))
    return c.bar(p.render(root, 2).crop((0, 30, 320, 480)))


def cover_lookup(c):
    import preview_onlineart as O, preview_manual as PM
    by = {a[0]: a[4] for a in M.ALBUMS + M.PINK_FLOYD_MORE}
    picks = [by[n] for n in ('Wish You Were Here', 'A Head Full of Dreams', 'Animals', 'The Wall', 'Abbey Road', 'Rumours', 'Kind of Blue')]
    O.cover = lambda i, side=O.TILE, r=8: PM.rounded_cover(picks[i % len(picks)], side, r)   # the candidates: real covers, the album's own current
    page = O.Page(c.work, 'en_US')
    return c.bar(page.panel(dict(tab=0, covers=7, current=1)))


def volume_page(c):
    import preview_settings as S
    s = c.s
    tr = lambda k: s.strings.get(k, k)
    return c.bar(S.draw_page(s, 'm1plus_volume', full=True, state=S.VOLUME_STATES(tr)[0]))


def queue(c):
    import preview_icons as PI, preview_queue as Q
    PI.ALBUMS[:] = [(a[0], a[1], a[4]) for a in M.ALBUMS]
    idx = {a[0]: i for i, a in enumerate(M.ALBUMS)}
    rows = [(t, a[1], idx[a[0]]) for a in (M.NOW_ALBUM,) for t, _ in a[5]]
    rows += [(t, a[1], idx[a[0]]) for a in (M.ALBUMS[5],) for t, _ in a[5]]
    Q.QUEUE[:] = rows
    return c.bar(Q.page(c.s, playing=TRACK_NO - 1))


SHOTS = {'home-shelf': home_shelf, 'home-pins': home_pins, 'control-center': control_center, 'cc-music': cc_music,
         'cc-page2-podcast': cc_page2_podcast, 'cc-page2-radio': cc_page2_radio, 'lock-large': lock_large, 'lock-mini': lock_mini,
         'now-playing': now_playing, 'lyrics': lyrics, 'np-details': np_details, 'cover-lookup': cover_lookup,
         'volume-page': volume_page, 'queue': queue}


def queue_history(c):
    """Up Next pulled down: History (songs heard before, oldest first) above the playing track, with its own Clear."""
    import preview_queue as Q
    queue(c)
    idx = {a[0]: i for i, a in enumerate(M.ALBUMS)}
    played = [(t, a[1], idx[a[0]]) for a, k in ((M.ALBUMS[1], 2), (M.ALBUMS[2], 0), (M.ALBUMS[3], 2), (M.ALBUMS[4], 2)) for t in [a[5][k][0]]]
    return c.bar(Q.page(c.s, playing=TRACK_NO - 1, history=played, pulled=190))


SHOTS['queue-history'] = queue_history
