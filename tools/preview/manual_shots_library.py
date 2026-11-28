"""Manual shots, chapters 4 and 5 (Browse Your Music, Playlists): Cover Flow, Albums, Artists, Genres, Songs, Recently Added, Folders,
Search, Split Artists / Genres settings, multi-select, the Playlists grid, a playlist in Edit and the Playlist Cover page
(tools/preview/preview_manual.py). Each calls the look previews' painters with manual_sample's library."""
import manual_sample as M

LIB = M.ALBUMS + M.PINK_FLOYD_MORE + M.COLDPLAY_MORE   # (album, artist, year, genre, rgb, tracks)


def key(title):
    t = title[4:] if title.lower().startswith('the ') else title
    return t.lower()


def albums_sorted():
    return sorted(LIB, key=lambda a: key(a[0]))


def set_albums(order=None):
    """preview_icons.ALBUMS (name, artist, rgb) in the given album order (default: by title); returns the index of an album by title."""
    import preview_icons as PI
    order = order or albums_sorted()
    PI.ALBUMS[:] = [(a[0], a[1], a[4]) for a in order]
    return {a[0]: i for i, a in enumerate(order)}


def grid_albums(c):
    import preview_icons as PI
    set_albums()
    PI.ARTIST_NAME = 'Pink Floyd'
    return PI


def albums_grid(c):
    PI = grid_albums(c)
    return c.bar(PI.albums_grid(c.s))


def albums_wall(c):
    """The grid at 4 covers a row: the wall, covers alone."""
    PI = grid_albums(c)
    class Once(list):   # albums_grid repeats its sample list to fill the page; the manual's library is these albums once
        def __mul__(self, n): return self
    saved, PI.ALBUMS = PI.ALBUMS, Once(PI.ALBUMS)
    try:
        return c.bar(PI.albums_grid(c.s, cols=4))
    finally:
        PI.ALBUMS = saved


def albums_year(c):
    """The grid in Year order at 3 a row (docs/modules/albums.md "Year grid"): a header per decade ("2010s"), newest first,
    each section starting a row of its own, the wall's geometry."""
    from PIL import Image
    import preview_songs as PS
    PI = grid_albums(c)
    o = PI.offsets(); W_, H_, cols = 320, 450, 3
    im = Image.new('RGBA', (W_, H_), (0, 0, 0, 255))
    PI.albums_big_title(c.s, im, 0, 'Albums'); PI.albums_navbar(c.s, im, 'list', 0)
    gap = o['GRID_WALL_GAP3']; cover = (W_ - 2 * o['GRID_WALL_EDGE'] - (cols - 1) * gap) // cols
    m = (W_ - cols * cover - (cols - 1) * gap) // 2
    order = sorted(LIB, key=lambda a: -a[2])
    secs = []
    for a in order:
        dec = a[2] // 10 * 10
        if not secs or secs[-1][0] != dec: secs.append((dec, []))
        secs[-1][1].append(a)
    y = 50 + o['SG_TITLE_H']
    for dec, albums in secs:
        if y >= H_: break
        PS.header(c.s, im, f'{dec}s', y); y += PS.HDR_H
        for k, a in enumerate(albums):
            x, top = m + (k % cols) * (cover + gap), y + (k // cols) * (cover + gap)
            if top >= H_: continue
            tile = PI.rounded(PI.sample_cover(a[4], cover), o['GRID_WALL_R'])
            im.alpha_composite(tile.crop((0, 0, cover, min(cover, H_ - top))), (x, top))   # the last row cut by the window
        y += (len(albums) + cols - 1) // cols * (cover + gap)
    return c.bar(im)


def albums_card(c):
    """The "..." card over the grid: Search Albums, Grid (2 Columns) / List, the sorts with Title ticked."""
    PI = grid_albums(c)
    return c.bar(PI.albums_card(c.s, current=0))


def albums_list(c):
    PI = grid_albums(c)
    return c.bar(PI.albums_list(c.s, pressed=-1))


def _gradient_texture(rgb, mark=0):
    """preview_cover's shelf texture as the previews' stand-in cover (a gradient of the album's colour) instead of the renderer test card."""
    import ctypes
    import preview_cover as PC, preview_icons as PI
    hc = PC.hostcf
    im = PI.sample_cover(rgb, hc.ART).convert('RGB')
    buf = (ctypes.c_uint * hc.TEXELS)()
    px = im.load()
    for y in range(hc.ART):
        for x in range(hc.ART):
            r, g, b = px[x, y]
            buf[y * hc.ART + x] = 0xff000000 | r | g << 8 | b << 16
    return buf


def _cf(c, name, ring=None):
    """Cover Flow centred on album `name` (real covers; `ring` overrides the seven covers), and its scrubber position."""
    import preview_cover as PC, preview_cfmenu as CF
    alb = albums_sorted()
    names = [a[0] for a in alb]; i = names.index(name)
    ring = ring or [(alb[j][4], 0) if 0 <= j < len(alb) else None for j in range(i - 3, i + 4)]
    PC.hostcf.texture = _gradient_texture
    return CF, CF.shot(c.s, c.work, alb[i][0], alb[i][1], ring), i, len(alb)


def coverflow(c):
    CF, im, i, n = _cf(c, 'The Dark Side of the Moon')
    CF.scrubber(im, i / (n - 1))
    return c.bar(im)


def cf_menu(c):
    """The "..." card over Cover Flow: Search Albums, Playing Album and the shared Albums sort (Title, A–Z)."""
    CF, im, i, n = _cf(c, 'The Dark Side of the Moon')
    CF.scrubber(im, i / (n - 1)); CF.menu(c.s, im)
    return c.bar(im)


def cf_scrub(c):
    """Dragging the scrubber: the swell under the finger, the letter bubble and the counter (covers grey until the finger rests)."""
    CF, im, i, n = _cf(c, 'Random Access Memories', ring=CF_GREY)
    CF.scrubber(im, i / (n - 1), True, 0.5); CF.bubble(c.s, im, 'R'); CF.counter(c.s, im, f'{i + 1} of {n}')
    return c.bar(im)


CF_GREY = [((0x3A, 0x3A, 0x3A), 0)] * 7   # preview_cfmenu.GREY_SHELF: covers not decoded yet while the finger moves


def _artist_data():
    """The library's artists by name with their real photos (manual_sample.artist_photo; the gradient disc if offline).
    An ARTISTS photo value is the artist's name, which the patched painter turns into the photo."""
    import preview_artists_photo as PA
    from PIL import Image
    names = sorted({a[1] for a in LIB}, key=key)
    if not getattr(PA, '_manual', False):
        gradient = PA.photo
        def photo(name, d):
            im = M.artist_photo(name)
            if im is None: return gradient(((90, 70, 150), (22, 17, 37)), d)
            return PA.circle(d, lambda S: im.resize((S, S), Image.LANCZOS))
        PA.photo, PA._manual = photo, True
    letter = lambda n: (n[4:] if n.startswith('The ') else n)[0].upper()
    PA.ARTISTS[:] = [(n, n) for n in names]
    PA.LETTERS.clear(); PA.LETTERS.update({n: letter(n) for n in names})
    return PA, 'Coldplay'


def artists(c):
    PA, _ = _artist_data(); set_albums()
    return c.bar(PA.artists_page(c.s, scroll=0))


def artist_albums(c):
    PA, ph = _artist_data(); idx = set_albums()
    pf = sorted((a for a in LIB if a[1] == 'Coldplay'), key=lambda a: a[2])
    PA.ALBUMS[:] = [(a[0], str(a[2]), idx[a[0]]) for a in pf] + [('All Songs', '', None)]
    return c.bar(PA.artist_page(c.s, 'Coldplay', ph))


def genres(c):
    import preview as P
    P.AR_SAMPLE['Genres'] = sorted({a[3] for a in LIB})
    return c.bar(P.artists_page(c.s, other='Genres'))


def _songs(order=None, albums=None):
    """preview_songs.SONGS from the library: (title, artist, cover index into preview_icons.ALBUMS)."""
    import preview_songs as PS
    idx = set_albums(albums)
    rows = [(t, ar, idx[al]) for al, ar, y, g, rgb, tl in (albums or albums_sorted()) for t, s in tl]
    PS.SONGS[:] = sorted(rows, key=lambda r: r[0]) if order is None else order(rows)
    return PS


def songs(c):
    PS = _songs()
    return c.bar(PS.page(c.s, scroll=0))


def recent_songs(c):
    import preview_recent_albums as RA
    by = {a[0]: a for a in LIB}
    recent = [by[n] for n in ('Animals', 'The Wall', 'Wish You Were Here', 'Rumours')]
    _songs(order=lambda rows: rows, albums=recent + [a for a in albums_sorted() if a not in recent])
    return c.bar(RA.songs_view(c.s))


def recent_albums(c):
    import preview_recent_albums as RA
    idx = set_albums()
    names = ['Animals', 'The Wall', 'Wish You Were Here', 'Rumours', 'Blue', 'Kind of Blue', 'Nevermind', 'OK Computer']
    by = {a[0]: a for a in LIB}
    RA.ALBUMS[:] = [(n, by[n][1], idx[n]) for n in names]
    return c.bar(RA.album_view(c.s))


def folders_browser(c):
    import preview_folders as PF
    s = c.s
    rows = [(PF.T_FILE, f'{i:02d} {t}.flac') for i, (t, _) in enumerate(M.DSOTM[5], 1)]
    import preview_manual as PM
    PF.cover_swatch = lambda rgb: PM.rounded_cover(rgb, PF.F['FO_COVER'], PF.O['LIST_R'])
    PF.COVER_RGB.clear()
    for _, name in rows: PF.COVER_RGB[name] = M.DSOTM[4]
    return c.bar(PF.page(s, 'The Dark Side of the Moon', [(PF.T_DIR, 'Artwork')] + rows, covers=True, playing={rows[5][1]}))


def search(c):
    import preview_search as SE, preview_keyboard as PKV
    t, kb = SE.Tree(c.s), PKV.Page(c.s)
    rgb = lambda a: tuple(min(255, v) for v in a)
    by = {a[0]: a for a in LIB}
    pf = M.DSOTM[4]
    rows = [('artist', 'Pink Floyd', 'Artist', (0x59, 0x4B, 0x4B)),
            ('album', 'The Dark Side of the Moon', 'Album · Pink Floyd', rgb(by['The Dark Side of the Moon'][4])),
            ('album', 'Wish You Were Here', 'Album · Pink Floyd', rgb(by['Wish You Were Here'][4])),
            ('album', 'Animals', 'Album · Pink Floyd', rgb(by['Animals'][4])),
            ('song', 'Money', 'Song · Pink Floyd', pf), ('song', 'Time', 'Song · Pink Floyd', pf)]
    im = SE.screen(c.s, t, kb, 'pink', rows, 0, True, page='abc', held=None).convert('RGBA')
    import preview_manual as PM
    D = SE.D
    for i, (kind, _t, _s, col) in enumerate(rows):   # the album rows above the keyboard: their real covers over the swatches
        y = SE.BAR + D['SE_LIST_Y'] + i * D['SE_ROW_H'] + D['SE_ART_Y']
        if kind == 'album' and y + D['SE_ART'] < 296: im.alpha_composite(PM.rounded_cover(col, D['SE_ART'], D['SE_ART_R']), (D['SE_ART_X'], y))
    return c.bar(im)


def split_artists(c):
    import preview_split as SP, preview_settings as PS
    return c.bar(PS.draw_page(c.s, SP.SPL, state=SP.page_state(True, 0x17)))


def split_genres(c):
    import preview_split as SP, preview_settings as PS, pod_pages as P
    return c.bar(PS.draw_page(c.s, P.GSPLIT_PAGE.key, state=SP.genre_state(True, 1)))


def multiselect(c):
    import preview_selmode as SM, preview_rowmenu as RM
    RM.TRACKS[:] = [t for t, _ in M.DSOTM[5]]
    RM.TONE = (0x1E, 0x1A, 0x34)
    SM.TONE = RM.TONE
    SM.TRACKS = RM.TRACKS
    rows0 = SM.rows
    SM.rows = lambda s, im, marked, scroll, playing=5: rows0(s, im, marked, scroll, playing)
    return c.bar(SM.album_bar(c.s, {3, 5}, scroll=SM.O['AH_HDR_H'] - 44))


def _playlist_setup(c, name):
    pl = dict(M.PLAYLISTS)[name]
    order = [M.ALBUMS[i] for i in pl] + [a for a in albums_sorted() if a not in [M.ALBUMS[i] for i in pl]]
    return order


def playlists_grid(c):
    import preview_icons as PI
    idx = set_albums()
    PI.PLAYLISTS[:] = [(n, sum(len(M.ALBUMS[i][5]) for i in al), tuple(idx[M.ALBUMS[i][0]] for i in al)) for n, al in M.PLAYLISTS]
    return c.bar(PI.playlists_grid(c.s, pressed=-1))


def playlist_edit(c):
    import preview_songs as PS
    order = _playlist_setup(c, 'Road Trip')
    set_albums(order)
    picks = ['Come Together', 'Dreams', 'Get Lucky', 'Smells Like Teen Spirit', 'Here Comes the Sun', 'Go Your Own Way', 'Instant Crush']
    cover = {a[0]: i for i, a in enumerate(order)}
    tr = {t: (a[0], a[1]) for a in order for t, _ in a[5]}
    PS.SONGS[:] = [(t, tr[t][1], cover[tr[t][0]]) for t in picks]
    return c.bar(PS.page(c.s, title='Road Trip', head=True, search=False, direct=True, select={'Dreams'}, edit=True))


def playlist_cover(c):
    import preview_settings as ST
    set_albums()
    return c.bar(ST.draw_page(c.s, 'm1plus_plcover', full=True, state={'cover': 3, 'switches': {'pod_switch0': True}}))


SHOTS = {'coverflow': coverflow, 'cf-menu': cf_menu, 'cf-scrub': cf_scrub,'albums-grid': albums_grid, 'albums-list': albums_list, 'albums-wall': albums_wall, 'albums-year': albums_year, 'albums-card': albums_card, 'artists': artists, 'artist-albums': artist_albums,
         'genres': genres, 'songs': songs, 'recent-songs': recent_songs, 'recent-albums': recent_albums, 'folders-browser': folders_browser,
         'search': search, 'split-artists': split_artists, 'split-genres': split_genres, 'multiselect': multiselect,
         'playlists-grid': playlists_grid, 'playlist-edit': playlist_edit, 'playlist-cover': playlist_cover}
