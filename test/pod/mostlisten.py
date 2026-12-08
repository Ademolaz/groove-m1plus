"""Home's Most Listened section (patch/mostlisten.c, docs/modules/mostlisten.md): the ML_TILES songs stock's Most Played list ranks first, in the shelf's place below the Home menu's rows,
two covers a row with the song's title and artist under each. On the Home menu built of real widget structs with demo's own layout, scroll and pointer code (test/pod/recent.py ST):
the list read only after the first paint, the section's height, the texts, the covers (one per tick, the album row's key for a compilation's track, the placeholder), a tap playing the
song on the Most Played list, the reload at every to-foreground, and every way of having nothing to show."""
from harness import *   # noqa: F401,F403

rc = sibling('recent')
ST, sy, cx, tile_x, cell_y, cut, SH_Hn = rc.ST, rc.sy, rc.cx, rc.tile_x, rc.cell_y, rc.cut, rc.SH_Hn
OFTEN, TILES = O['CLASS_OFTEN'], O['ML_TILES']
EVT_FG, EVT_BG = O['EVT_WINDOW_TO_FG'], O['EVT_WINDOW_TO_BG']
ROW_H = 52

SONGS = [(f'Song {i}', f'Artist {i}', f'Album {i}') for i in range(14)]


class MT(ST):
    def __init__(self, n=12, **kw):
        kw.setdefault('start', False)
        super().__init__(**kw)
        self.set_songs(n)

    def set_songs(self, n, order=None):
        order = list(range(n)) if order is None else order
        self.class_lists[OFTEN] = [self.record(title=SONGS[i][0], artist=SONGS[i][1], album=SONGS[i][2], path=f'/mnt/mmc/m/{i}.flac', name=f'{i}.flac', rid=i + 1) for i in order]

    def start(self, win=None):
        self.calls = []
        self.call(PSYMS['mostlisten_start'], a0=win or self.root, count=8000000)
        return list(self.calls)

    def first(self):
        r = self.call(PSYMS['ml_first'], count=80000000)
        if self.at_end and self.shelf_up(): self.setword(self.sv + 0x84, max(0, self.vh() - 430))
        return r

    def tick(self): return self.call(PSYMS['ml_tick'], count=40000000)

    def decode_all(self, limit=20):
        n = 0
        while self.tick() == O['RET_REPEAT'] and n < limit: n += 1
        return n

    def paint(self):
        e = self.alloc(0x40); self.u.mem_write(e, bytes(0x40)); self.setword(e + O['EVENT_PAINT_CANVAS'], 0x22220000)
        self.blits.clear(); self.texts.clear(); self.measures.clear(); self.text_styles.clear()
        self.call(PSYMS['ml_on_paint'], a0=0, a1=e, count=40000000)
        return list(self.blits), list(self.texts)

    def song_cover(self, i, rgb=(200, 40, 40)): return self.cover(SONGS[i][1], SONGS[i][2], rgb=rgb)

    def plays(self):
        return [(c[2], c[3]) for c in self.calls_all if c[0] == 'navigator_to_with_context' and c[1] == 'playing_page']


def see(m, i):
    """The list scrolled so that cell i is in view."""
    m.setword(m.sv + 0x84, max(0, min(m.y_of(m.shelf) + cell_y(i) - 40, m.vh() - 430)))


def tap_cell(m, i):
    see(m, i); rc.CUR[0] = m
    m.tap(cx(i), sy(cell_y(i) + 48))


def texts_of(m):
    """[(title, artist)] one paint draws, cell by cell (as recent.shown_texts, for ML_TILES cells)."""
    _, texts = m.paint()
    by = {(r[0], r[1]): s for s, r in texts}
    out = []
    for i in range(TILES):
        t = tuple(by[k] for k in ((tile_x(i), cell_y(i) + rc.TITLE_OFF), (tile_x(i), cell_y(i) + rc.SUB_OFF)) if k in by)
        if t: out.append(t)
    return out


def run(ctx):
    expect = ctx.expect
    # ---- start: nothing read in the first paint, the header named
    m = MT(12)
    calls = m.start()
    expect(m.timers == [(PSYMS['ml_first'], O['ML_FIRST_MS'])] and 'loadLocalClassList' not in [c[0] for c in calls],
           f'start arms one short one-shot and reads no list ({m.timers})')
    expect(('widget_set_tr_text', m.head, 'Most Listened') in calls, 'the section\'s header says Most Listened (translated)')
    expect(not m.shelf_up(), 'nothing shown before the list is read')
    m.calls = []; m.first()
    expect(('loadLocalClassList', OFTEN) in m.calls, 'the one-shot reads stock\'s Most Played list (by plays)')
    # ---- ten songs, five rows of two
    expect(m.shelf_up() and m.word(m.shelf + 0xc) == SH_Hn(5) and m.y_of(m.shelf) == 8 * ROW_H and m.vh() == 8 * ROW_H + SH_Hn(5),
           f'12 songs played: the section shows the first {TILES} in five rows below the rows ({m.word(m.shelf + 0xc)} px)')
    t = texts_of(m)
    expect(t == [(SONGS[i][0], SONGS[i][1]) for i in range(TILES)], f'each cell: the song\'s title, then its artist ({len(t)}: {t[-2:]})')
    # ---- covers: one per tick, the album's cache file, the placeholder for one without
    for i in range(TILES):
        if i != 3: m.song_cover(i, rgb=(10 * i, 40, 40))
    m.decode_all()
    blits, _ = m.paint()
    expect([b[2] for b in blits] == [(tile_x(i), cell_y(i), O['GRID_COVER'], O['GRID_COVER']) for i in range(TILES)], f'ten covers, two a row ({len(blits)} drawn)')
    loads = [u for u in m.loads if u.startswith('file://')]
    expect(loads[:2] == ['file://' + art_file(album_key(SONGS[i][1], SONGS[i][2])) for i in range(2)] and len(m.bitmaps) == TILES,
           f'the covers are the albums\' cache files, made one per tick (nine covers and one shared placeholder: {len(m.bitmaps)} bitmaps)')
    # ---- a placeholder tile is tried again at the next to-foreground: the cover made since shows (a cover pass that ran after the tile)
    m.song_cover(3, rgb=(90, 40, 40)); n0 = len([u for u in m.loads if u.endswith(art_file(album_key(SONGS[3][1], SONGS[3][2])))])
    m.fire(EVT_BG); m.fire(EVT_FG); m.decode_all()
    blits, _ = m.paint()
    k3 = [u for u in m.loads if u.endswith(art_file(album_key(SONGS[3][1], SONGS[3][2])))]
    expect(len(k3) > n0 and len(m.bitmaps) == TILES + 1, f'back in front: the fourth tile (the placeholder) is tried again and its new cover decoded ({len(k3)} loads, {len(m.bitmaps)} bitmaps)')
    n1 = len(m.loads); m.fire(EVT_BG); m.fire(EVT_FG); m.decode_all()
    expect(len(m.loads) == n1, 'a tile with its cover is not decoded again')
    # ---- a compilation's track: its own artist names no file, the album row's key does
    m2 = MT(1); m2.class_lists[OFTEN] = [m2.record(title='Track', artist='Guest', album='Hits', path='/mnt/mmc/h/1.flac', rid=1)]
    m2.class_lists[O['CLASS_ALBUMS']] = [m2.record(title='Hits', artist='Various Artists', album='Hits', path='/mnt/mmc/h/1.flac', rid=9)]
    m2.cover('Various Artists', 'Hits'); m2.start(); m2.first(); m2.decode_all()
    expect('file://' + art_file(album_key('Various Artists', 'Hits')) in m2.loads, 'a compilation\'s track: the cover of the album row (Various Artists)')
    # ---- a tap plays the song on the Most Played list
    m = MT(6, end=True); m.start(); m.first(); m.decode_all()
    rc.CUR[0] = m
    tap_cell(m, 3)
    expect(m.plays() == [(3, OFTEN)], f'a tap on the fourth cell: Now Playing on the Most Played list from that song ({m.plays()})')
    tap_cell(m, 0)
    expect(m.plays() == [(0, OFTEN)], 'the first cell: from the first song')
    m.set_songs(6, order=[5, 0, 1, 2, 3, 4])   # played meanwhile: the list moved, the tile has not been redone yet
    tap_cell(m, 0)
    expect(m.plays() == [(1, OFTEN)], 'the list changed under the section: the tapped song is found by its path (row 1 now)')
    m.set_songs(2, order=[4, 5])
    tap_cell(m, 0)
    expect(m.plays() == [], 'a song the list no longer has: nothing plays')
    m.set_songs(6); see(m, 0)
    m.gesture([('d', cx(0), sy(cell_y(0) + 48), 0), ('m', cx(0), sy(cell_y(0) + 48) - 40, 30), ('u', cx(0), sy(cell_y(0) + 48) - 80, 60)])
    expect(m.plays() == [], 'a drag over a cell scrolls: nothing plays')
    # ---- the reload at every to-foreground
    m = MT(4); m.start(); m.first()
    m.set_songs(5, order=[4, 0, 1, 2, 3])
    m.calls = []; m.fire(EVT_BG); m.fire(EVT_FG)
    t = texts_of(m)
    expect([x[0] for x in t] == [SONGS[i][0] for i in (4, 0, 1, 2, 3)] and m.word(m.shelf + 0xc) == SH_Hn(3),
           f'back in front: read again at once, the new order, three rows for five songs ({[x[0] for x in t]}, {m.word(m.shelf + 0xc)} of {SH_Hn(3)})')
    # ---- nothing to show
    m = MT(0); m.start(); m.first()
    expect(not m.shelf_up() and m.vh() == 8 * ROW_H, 'no song played yet: no section, the menu as it was')
    m = MT(1); m.start(); m.first()
    expect(m.shelf_up() and m.word(m.shelf + 0xc) == SH_Hn(1), 'one song: one row')
    m = MT(3, start=False); m.widgets.pop('pod_sh_head'); m.start()
    expect(not m.timers and not m.shelf_up(), 'an asset without the header: nothing starts, the menu as it was')
    m = MT(3); m.timer_fail = True; m.start()
    expect(not m.shelf_up() and not m.timers, 'no timer: nothing starts')
    m = MT(3); m.start(); m.first(); m.decode_all(); bm = len(m.bitmaps)
    m.calls = []; m.call(PSYMS['ml_on_destroy'], a0=m.root, a1=0)
    freed = len([c for c in m.calls if c[0] == 'bitmap_destroy'])
    expect(freed == bm >= 1, f'destroy frees every cover ({freed} of {len(m.bitmaps)})')
