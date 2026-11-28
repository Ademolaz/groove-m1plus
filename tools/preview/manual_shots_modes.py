"""Manual shots, chapters 6-8 (display modes, Pod, Equalizer, Podcasts, Audiobooks): tools/preview/preview_manual.py.
The playing track is manual_sample.NOW; album covers, show art, book covers and station logos are the real ones (preview_manual.real_covers, manual_sample.art_image; a gradient if offline); podcasts and books are well-known names with invented episode titles."""
import os
import manual_sample as M

TITLE, ARTIST, ALBUM, RGB, LENGTH, POS = M.NOW


def _track_fmt(**kw):
    return dict(title=TITLE, artist=ARTIST, album=ALBUM, len=LENGTH, pos=POS, cover=RGB, fmt='FLAC 16/44.1', batt=86, charging=False, vol=42, clock='9:41', **kw)


def cassette(c):
    """Landscape 480 x 320, as the device paints it (the framebuffer is 320 x 480 turned a quarter)."""
    import preview_tape as T
    return T.frame(c.s, _track_fmt(theme='chrome', repeat=False, playing=True, ang_s=25, ang_t=50)).convert('RGB')


def vinyl(c):
    import preview_icons as PI, vinyl_art
    f = _track_fmt(playing=True, angle=120)
    f['cover'] = PI.sample_cover(RGB, 400).convert('RGB')
    return vinyl_art.design(c.s, f).convert('RGB')


def vu_meter(c):
    import vu_art
    f = dict(_track_fmt(playing=True, vu=(-2.4, 1.3), peak=(False, True)))
    im = vu_art.compose(f, vu_art.images()); vu_art.text(c.s, im, f)
    return im.convert('RGB')


def _pod_theme():
    import preview_ipod as P
    P.ALBUMS[:] = [(a[0], a[4]) for a in M.ALBUMS]
    return P, P.Theme(False)


def pod(c):
    P, th = _pod_theme()
    P.MENU[:] = ['Music', 'Cover Flow', 'Podcasts', 'Settings', 'Shuffle Songs', 'Now Playing']
    return P.frame(c.s, th, P.screen_main(c.s, th, 240, rgb=RGB), 240).convert('RGB')


def pod_music(c):
    """Pod's Music menu (Albums selected), the playing album's cover in the right pane."""
    from PIL import ImageDraw
    P, th = _pod_theme()
    im = P.screen_main(c.s, th, 240, rgb=RGB)   # as screen_music, with the playing album in the pane
    ImageDraw.Draw(im).rectangle((0, 0, 159, 239), fill=th.bg + (255,))
    P.title_bar(c.s, im, th, 'Music', width=160)
    P.rows(c.s, im, th, P.MUSIC, P.MUSIC.index('Albums'), x1=160)
    return P.frame(c.s, th, im, 240).convert('RGB')


def pod_albums(c):
    """Pod's Albums list: cover rows from the sample library by title, the third selected."""
    from PIL import Image
    import manual_shots_library as L
    P, th = _pod_theme()
    alb = L.albums_sorted()[:4]
    im = Image.new('RGBA', (P.W, 240), th.bg + (255,)); P.title_bar(c.s, im, th, 'Albums', clock=True)
    P.rich_rows(c.s, im, th, [(a[0], a[1]) for a in alb], 2, True, [a[4] for a in alb])
    return P.frame(c.s, th, im, 240).convert('RGB')


def pod_cf(c):
    """Pod's Cover Flow at rest on the playing album (screen_cf puts ALBUMS[3] in the centre)."""
    P, th = _pod_theme()
    order = [a for a in M.ALBUMS if a[0] != ALBUM]; order.insert(3, M.NOW_ALBUM)
    P.ALBUMS[:] = [(a[0], a[4]) for a in order]
    return P.frame(c.s, th, P.screen_cf(c.s, th, 240, caption=(ALBUM, ARTIST)), 240).convert('RGB')


def pod_now(c):
    """Pod's Now Playing: the tilted cover, title / artist / album, the place in the album and the progress bar."""
    import preview_icons as PI
    P, th = _pod_theme()
    n = len(M.NOW_ALBUM[5]); no = next(i + 1 for i, (t, _) in enumerate(M.NOW_ALBUM[5]) if t == TITLE)
    meta = (TITLE, ARTIST, ALBUM, f'{no} / {n}', M.mmss(POS), '-' + M.mmss(LENGTH - POS))
    return P.frame(c.s, th, P.screen_now(c.s, th, 240, meta=meta, art=PI.sample_cover(RGB, 300)), 240).convert('RGB')


def lyrics_mode(c):
    import preview_idlelyrics as IL
    from awtk_text import Ttf
    from stb_raster import StbFont
    d, b = (os.path.join(c.raw, 'fonts', n) for n in ('default.ttf', 'lyrics.ttf'))
    fonts = {'default': (StbFont(d), Ttf(d)), 'bold': (StbFont(b), Ttf(b))}
    return IL.page(fonts, TITLE, ARTIST, RGB, M.LYRICS, 2).convert('RGB')


def pod_coverflow(c):
    """The settled Cover Flow, then the card flipped over mid-turn (the host build of patch/coverflow.c turns the card's own face)."""
    import tempfile
    import preview_ipod_card as K
    P, th = _pod_theme()
    order = [a for a in M.ALBUMS if a[0] != ALBUM]; order.insert(3, M.NOW_ALBUM)   # the playing album centred
    P.ALBUMS[:] = [(a[0], a[4]) for a in order]
    with tempfile.TemporaryDirectory() as tmp:
        lib = K.host.build(tmp)
        texs = [K.host.texture(rgb) for _, rgb in P.ALBUMS[:K.host.RING]]
        al = M.NOW_ALBUM
        face = K.face(c.s, 0xd4cec8, al[0], al[1], [t for t, _ in al[5]])
        frame = K.flip_frame(lib, texs, 190, face)
    return P.frame(c.s, th, K.screen(c.s, th, frame), 240).convert('RGB')


# ---- Equalizer ----------------------------------------------------------------------------------------------------------

def eq_page(c):
    import preview_peq as PQ
    s = c.s
    return c.bar(PQ.peq_page(s, ['Sennheiser HD 600.txt', 'Moondrop Blessing 2.txt', 'AKG K371.txt'], 2, True, curve='Rock'))


def eq_10band(c):
    import preview_tenband as T
    s = c.s
    return c.bar(T.screen(s, '10-Band EQ', T.editor(s, T.ROCK, 'Rock', 'Auto · −5.0 dB')))


def eq_autoeq(c):
    import preview_autoeq as A
    s = c.s
    root = A.PR.field_tree(s, 'm1plus_autoeq'); kb = A.PKV.Page(s)
    keys = ('AutoEq', 'Search', 'Downloading…', 'Saved to EQ · Tap to use', 'In use', 'Try Again')
    strings = {k: s.strings.get(k, k) for k in keys}
    rows = [(r[0], r[1], 1 if i == 0 else r[2]) for i, r in enumerate(A.ROWS)]
    return c.bar(A.screen(s, root, kb, 'hd 6', rows, False, strings))   # (the painter's own bar is replaced by the tree's)


# ---- Podcasts and Audiobooks --------------------------------------------------------------------------------------------
# (key, show, author, genre, cover rgb, grey line under the cover, description)
PODCASTS = [
    ('radiolab', 'Radiolab', 'WNYC Studios', 'Science', (60, 110, 150), '3 new',
     'Investigating a strange question, with sound, stories and big ideas from science, philosophy and the world around us.'),
    ('99pi', '99% Invisible', 'Roman Mars', 'Design', (200, 150, 50), 'Updated today', 'A show about all the thought that goes into the things we do not think about.'),
    ('hardcore', 'Hardcore History', 'Dan Carlin', 'History', (150, 50, 50), '1 new', 'Long, immersive tellings of the great events of the past.'),
    ('planetmoney', 'Planet Money', 'NPR', 'Business', (60, 140, 100), 'Updated today', 'The economy explained, one story at a time.'),
    ('sysk', 'Stuff You Should Know', 'iHeartPodcasts', 'Society & Culture', (120, 80, 150), '2 new', 'Everyday things, explained in depth by two friends.'),
    ('tal', 'This American Life', 'This American Life', 'Society & Culture', (180, 60, 90), 'Updated 2d ago', 'Weekly stories on a theme, told by ordinary people.'),
    ('freak', 'Freakonomics Radio', 'Freakonomics', 'Business', (70, 100, 110), 'Updated 3d ago', 'The hidden side of everything.'),
]
RADIOLAB_EPS = [   # (date, title, description, state, label, played, pct)
    ('2d ago', 'The Sound of the Deep', 'A listener asks what the ocean floor sounds like, and the answer takes us from a whale pod to a research ship.', 'card', '48m', False, 0),
    ('Nov 14', 'Why the Moon Looks Bigger', 'A short walk through an old illusion and the people who still argue about it.', 'card', '34m', True, 0),
    ('5d ago', 'The Last Lighthouse Keeper', 'The final keeper of a remote light tells what the job was really like.', 'partial', '22m left', False, 0),
    ('6d ago', 'Counting Birds', 'Every winter, thousands of volunteers count the birds in their yards. What do they find?', 'remote', '45 MB', False, 0),
    ('1w ago', 'A Very Small Earthquake', 'The tremor nobody felt, and the instrument that did.', 'dl', '42%', False, 42),
    ('1w ago', 'The Memory Garden', 'A botanist plants a garden to hold what her father forgot.', 'paused', 'Paused', False, 0),
    ('2w ago', 'Smoke Signals', 'How a puff of smoke carries a message across a valley.', 'failed', 'Retry', False, 0),
]
SHELF = [('radiolab', 'The Last Lighthouse Keeper', '22m left'), ('hardcore', 'The Fall of Carthage, Part 2', '1h 5m left'), ('99pi', 'The Case of the Missing Bridge', '14m left')]
KIND_RGB = {}   # cover kind -> rgb (the books')


def _podcast_setup(c):
    import pod_show, mod_icons
    import preview_podcasts_revamp as R
    R.FONT, R.IMGS = pod_show.Font(pod_show.font_path(c.work)), mod_icons.podcast_images()
    return R


def _shows(c):
    import preview_icons as PI
    R = _podcast_setup(c)
    out = {}
    generic = [('2d ago', 'The week in review', 'A look back at the stories of the week and what they mean next.', 'card', '31m', False, 0),
               ('Nov 14', 'A conversation about the long term', 'An interview with a guest who has spent twenty years on the subject.', 'card', '52m', True, 0)]
    for key, title, author, genre, rgb, sub, desc in PODCASTS:
        eps = [R.ep(*e) for e in (RADIOLAB_EPS if key == 'radiolab' else generic)]
        R.DESCS[key] = desc
        art = M.art_image('podcast', key) or PI.sample_cover(rgb, 400).convert('RGB')
        out[key] = R.Show(key, title, art, author, genre, sub, eps)
    return R, out


def podcasts_home(c):
    R, sh = _shows(c)
    R.SHELF = [(sh[k], t, left) for k, t, left in SHELF]
    return c.bar(R.shows_frame(c.s, list(sh.values()), shelf_n=3)[0])


def podcasts_show(c):
    R, sh = _shows(c)
    show = sh['radiolab']
    info = R.build_show(c.s, show)[1]
    im = c.bar(R.show_frame(c.s, show, info['episodes_y'] - 215)[0])
    bar = R.bar_color(show.tone)[0]   # the page's tinted status bar (patch/common.c m1_bar_color): the tree's bar drawn on it
    px = im.load()
    for y in range(30):
        for x in range(im.width):
            if px[x, y][:3] == (0, 0, 0): px[x, y] = bar + (255,)
    return im


def podcasts_downloads(c):
    R, sh = _shows(c)
    rl, pi, hh, pm = sh['radiolab'], sh['99pi'], sh['hardcore'], sh['planetmoney']
    ip = [(rl, 'A Very Small Earthquake', 'Downloading 42%'), (hh, 'The Fall of Carthage, Part 2', 'Waiting')]
    dl = [(rl, 'The Sound of the Deep', ' · 2d ago · 48 MB', False), (pi, 'The Case of the Missing Bridge', ' · 3d ago · 31 MB', False),
          (rl, 'The Last Lighthouse Keeper', ' · 22m left · 36 MB', False), (pm, 'The Price of a Cup of Coffee', ' · Nov 14 · 24 MB', True),
          (pi, 'Doors Without Handles', ' · Nov 9 · 28 MB', True)]
    return c.bar(R.downloads_page(c.s, ip, dl, line='5 episodes · 167 MB · 18 GB free'))


BOOKS = [   # (title, author, cover rgb, parts, state: 0 not started 1 in progress 2 finished, permille, current part, minutes left in it)
    ('Pride and Prejudice', 'Jane Austen', (150, 90, 110), 61, 1, 230, 13, 22), ("Alice's Adventures in Wonderland", 'Lewis Carroll', (70, 140, 130), 12, 0, 0, 0, 0),
    ('Moby-Dick', 'Herman Melville', (50, 80, 130), 135, 0, 0, 0, 0), ('Treasure Island', 'Robert Louis Stevenson', (170, 130, 60), 34, 2, 1000, 34, 0),
    ('Frankenstein', 'Mary Shelley', (90, 100, 90), 24, 0, 0, 0, 0),
]
POPULAR = [('The Adventures of Sherlock Holmes', 'Sir Arthur Conan Doyle', 'a'), ('Pride and Prejudice', 'Jane Austen', 'b'), ("Alice's Adventures in Wonderland", 'Lewis Carroll', 'c'),
           ('Moby-Dick', 'Herman Melville', 'd'), ('Frankenstein', 'Mary Shelley', 'e'), ('Treasure Island', 'Robert Louis Stevenson', 'f'), ('The Odyssey (Butler translation)', 'Homer', 'g')]
POPULAR_RGB = dict(zip('abcdefg', [(110, 70, 60), (150, 90, 110), (70, 140, 130), (50, 80, 130), (90, 100, 90), (170, 130, 60), (120, 100, 150)]))


def _books(c):
    import pod_show, mod_icons
    import preview_icons as PI
    import preview_books as B
    import preview_podcasts_revamp as R
    R.FONT = B.FONT = pod_show.Font(pod_show.font_path(c.work)); R.IMGS = mod_icons.podcast_images()
    titles = {k: t for (t, _a, k) in POPULAR}
    R.synth_cover = lambda s, kind, n=400: M.art_image('book', titles[kind]) or PI.sample_cover(POPULAR_RGB[kind], n).convert('RGB')   # the LibriVox covers
    out = []
    for title, _author, rgb, parts, state, permille, cur, left in BOOKS:
        b = B.Book(title, 'a', parts, 100_000, state, permille, cur, set(range(cur if state == 1 else parts if state == 2 else 0)), left or None)
        b.cover = M.art_image('book', title) or PI.sample_cover(rgb, 400).convert('RGB'); out.append(b)
    return B, out


def audiobooks_home(c):
    B, bs = _books(c)
    return c.bar(B.library(c.s, sorted(bs, key=lambda b: b.title), cont=bs[0]))


def audiobooks_book(c):
    B, bs = _books(c)
    b = bs[0]
    f = B.book_page(c.s, b)
    return c.bar(B.book_page(c.s, b, scroll=f[1]['row'](b.cur - 2) - 6)[0])


def audiobooks_librivox(c):
    B, bs = _books(c)
    return c.bar(B.librivox_page(c.s, POPULAR))


SHOTS = {'cassette': cassette, 'vinyl': vinyl, 'vu-meter': vu_meter, 'pod': pod, 'pod-music': pod_music, 'pod-albums': pod_albums, 'pod-cf': pod_cf, 'pod-now': pod_now, 'lyrics-mode': lyrics_mode, 'pod-coverflow': pod_coverflow,
         'eq-page': eq_page, 'eq-10band': eq_10band, 'eq-autoeq': eq_autoeq,
         'podcasts-home': podcasts_home, 'podcasts-show': podcasts_show, 'podcasts-downloads': podcasts_downloads,
         'audiobooks-home': audiobooks_home, 'audiobooks-book': audiobooks_book, 'audiobooks-librivox': audiobooks_librivox}
