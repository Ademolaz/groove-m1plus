"""Manual shots, Daily Mix (chapter 2): the Home section and the Daily Mix page (tools/preview/preview_manual.py). Drawn by
preview_dailymix.py / preview_dmpage.py with the manual's sample library (manual_sample.py); the mix is a hand-picked set of sample songs."""
import manual_sample as M

ALB = {a[0]: a for a in M.ALBUMS}
ARTISTS = ['Miles Davis', 'Radiohead', 'Fleetwood Mac']
TONES = [ALB['Kind of Blue'][4], ALB['OK Computer'][4], ALB['Rumours'][4]]
# (album, track index, favourite): the mix's songs in play order
PICKS = [('Kind of Blue', 2, True), ('OK Computer', 2, False), ('Rumours', 0, True), ('Blue', 4, False), ('Abbey Road', 2, False),
         ('Random Access Memories', 2, True), ('The Dark Side of the Moon', 1, False), ('Nevermind', 2, False), ("What's Going On", 0, False),
         ('Pet Sounds', 1, True)]
SONGS = [(ALB[al][5][i][0], ALB[al][1], ALB[al][4], fav) for al, i, fav in PICKS]


def _bar_track():
    title, artist, _album, rgb, _len, _pos = M.NOW
    return title, artist, rgb


def daily_mix_home(c):
    """Home scrolled down to the Made for You card, the Recently Played shelf below it, the mini player over the page."""
    import preview as P, preview_dailymix as PD
    s = PD.side(c.work)
    shelf = [(a[0], a[1], a[4]) for a in (ALB['Blue'], ALB['Thriller'], ALB['Nevermind'], ALB['Pet Sounds'], ALB['The Dark Side of the Moon'], ALB['Abbey Road'])]
    page = P.minibar_page(s, *_bar_track(), shelf=(shelf,), daily=PD.section_image(s, TONES, names=ARTISTS), scroll=300)
    return c.bar(page)


def daily_mix(c):
    """The Daily Mix page scrolled so the buttons and the song list are in view."""
    import preview_dailymix as PD, preview_dmpage as DP, pod_dailymix as D
    s = PD.side(c.work)
    page = DP.page_image(s, TONES, songs=SONGS, off=D.DP_ROWS_Y - 190, updated='Updated today')
    return c.bar(page.crop((0, 30, 320, 480)))


SHOTS = {'daily-mix-home': daily_mix_home, 'daily-mix': daily_mix}
