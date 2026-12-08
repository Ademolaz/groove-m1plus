"""Recently Played (patch/recent.c, tools/pod_recent.py, docs/modules/recent.md): the list of the albums played last, which Home's cover build
queues first (recent_rekey). The list file (round trip, malformed files, order, de-duplication, the cap of six, no write when nothing changed),
recording from the mini bar's tick and from Now Playing's, the album's identity, and the cover keys taken from the stock album rows.
The Home shelf that showed the list is gone (Home's Most Listened section, test/pod/mostlisten.py, took its place); ST, the Home menu built of
real widget structs with demo's own layout, scroll and pointer code, stays here for that section's tests."""
import os, struct
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)
import pod_recent
EX = len(pod_pages.ITEMS)   # the Extras row's index, the last of the menu's rows


pulldown, minibar, nowplaying = sibling('pulldown'), sibling('minibar'), sibling('nowplaying')

CARD = '/mnt/mmc/.m1plus'
RECENT, RECENT_TMP = '/mnt/mmc/.m1plus/recently-played', '/mnt/mmc/.m1plus/recently-played.tmp'
SHELF_SET, SHELF_TMP = '/mnt/data/m1plus/home-recent-albums', '/mnt/data/m1plus/home-recent-albums.tmp'
WIN = 0x24000000
EVT_DESTROY, EVT_AFTER_PAINT, EVT_CLICK = O['EVT_DESTROY'], O['EVT_AFTER_PAINT'], O['EVT_CLICK']
EVT_BG, EVT_FG = O['EVT_WINDOW_TO_BG'], O['EVT_WINDOW_TO_FG']
EVT_DOWN, EVT_UP, EVT_ABORT = O['EVT_POINTER_DOWN'], O['EVT_POINTER_UP'], O['EVT_POINTER_ABORT']
# the shelf is the Albums grid's cell geometry (GRID_* of patch/offsets.inc) in a view of its own: 2 columns, 1 or 2 rows
GRID_COVER, GRID_GAP, GRID_MARGIN, GRID_ROW_GAP, GRID_COLS = (O[k] for k in ('GRID_COVER', 'GRID_GAP', 'GRID_MARGIN', 'GRID_ROW_GAP', 'GRID_COLS'))
GRID_TITLE_GAP, GRID_TITLE_H, GRID_SUB_H = O['GRID_TITLE_GAP'], O['GRID_TITLE_H'], O['GRID_SUB_H']
CELL = GRID_COVER + GRID_TITLE_GAP + GRID_TITLE_H + GRID_SUB_H
PITCH = CELL + GRID_ROW_GAP
SH_TILES, SH_TOP, SH_R, SH_ROWS = O['SH_TILES'], O['SH_TOP'], O['GRID_R'], O['SH_ROWS']   # the shelf's corners are the Albums grid's
def SH_Hn(n): return SH_TOP + n * CELL + (n - 1) * GRID_ROW_GAP                      # n rows of covers
SH_H1, SH_H2, SH_H3 = SH_Hn(1), SH_Hn(2), SH_Hn(3)
SH_COVER = GRID_COVER
TITLE_OFF = GRID_COVER + GRID_TITLE_GAP             # the album line below a cell's top
SUB_OFF = TITLE_OFF + GRID_TITLE_H                  # and the artist line
def shh(n): return SH_Hn((n + GRID_COLS - 1) // GRID_COLS)     # the shelf's height for n albums: ceil(n / 2) rows
SH_H = SH_H2        # most tests show three albums: two rows
GREY = 0xff2b2b2b      # grid.h GRID_GREY (checked below)
assert '0xff2b2b2bu' in open(os.path.join(ROOT, 'patch', 'grid.h')).read()
ROW_H, MB_PAD = 52, O['MB_PAD']


SCROBBLE_SET = '/mnt/data/m1plus/scrobbling'   # patch/home.h SCROBBLE_FILE
HISTORY_SET = '/mnt/data/m1plus/listening-history'   # patch/home.h LISTENS_FILE


def quiet(m): return [c for c in m.calls if c[0] != 'get_playtimeandlength'] == []   # no call but the scrobble poll asking the player (patch/scrobble.c, through recent_note)


def tile_x(i): return GRID_MARGIN + i % GRID_COLS * (GRID_COVER + GRID_GAP)       # cell i's x
def cell_y(i): return SH_TOP + i // GRID_COLS * PITCH                                   # its top in the shelf


def u(s): return s.encode('utf-8').decode('latin-1')   # the model keeps a file's bytes as latin-1 characters


def entry(artist, album, path=None):
    """A list entry as the payload stores it (strings as the model reads them)."""
    return (pod_recent.identity(album), album_key(artist, album), 0, u(album), u(artist), u(path if path is not None else f'/mnt/mmc/{artist}/{album}/1.flac'))


ALBUMS = [('Miles Davis', 'Kind of Blue'), ('Nina Simone', 'Pastel Blues'), ('Boards of Canada', 'Music Has the Right to Children'),
          ('Björk', 'Homogenic'), ('Aphex Twin', 'Selected Ambient Works'), ('Portishead', 'Dummy'), ('Radiohead', 'Kid A'), ('Massive Attack', 'Mezzanine')]


def ents(n): return [entry(*ALBUMS[i]) for i in range(n)]


CUR = [None]    # the machine built last: sy() reads its scroll position


class ST(pulldown.SM):
    """The Home instance of the menu as real widget structs (window > list_view > scroll_view > [shelf, rows..., spacer]), demo's own pointer, layout and
    scroll_view code on top and the payload opened on it: the stock calls the shelf makes are mocked or the real ones, as the pulldown test has them."""
    DELIVER = True

    def __init__(self, entries=None, setting=None, bar=False, saved=b'123456j\n', hook=True, end=True, **_):
        super().__init__(True)
        self.at_end = end            # start() scrolls the list to its end (the shelf is at the bottom) so the tiles are in view
        CUR[0] = self
        self.u.mem_write(0x97e9c0, struct.pack('<I', PSYMS['m1plus_scroll_event'] if hook else 0))   # the list gesture hook, as built (patch/scroll.c)
        self.build(pad=True)
        self.zv = self.alloc(0x80); self.u.mem_write(self.zv, bytes(0x80))   # a view: no vtable entries (the stock defaults)
        sv = self.sv
        self.shelf = self.widget(self.zv, 0, 0, pod_ui.SH_W, SH_H3, sv, emitter=True)   # the asset's: three rows; the payload sets the real height
        self.u.mem_write(self.shelf + 0x24, struct.pack('<H', 0x1))          # enabled, not visible, not sensitive: the asset's
        self.head = self.widget(self.zv, pod_ui.SH_HEAD_X, pod_ui.SH_HEAD_TOP, pod_ui.SH_HEAD_W, pod_ui.SH_HEAD_H, self.shelf)   # the header: visible, insensitive
        self.u.mem_write(self.head + 0x24, struct.pack('<H', 0x5))
        self.lab = [self.widget(self.zv, 0, 0, 10, 10, self.shelf) for _ in range(2)]
        for lab in self.lab: self.u.mem_write(lab + 0x24, struct.pack('<H', 0x1))
        self.kids(self.shelf, [self.head] + self.lab)
        self.kids(sv, self.rows + [self.shelf, self.pad])
        self.widgets.update({'pod_shelf': self.shelf, 'pod_sh_head': self.head, 'pod_sh_title': self.lab[0], 'pod_sh_sub': self.lab[1]})
        self.props[(sv, 'h')] = 430
        self.window = self.root
        self.load_image = 0
        self.bar_w = self.widget(self.zv, O['MB_X'], O['MB_Y'], O['MB_W'], O['MB_H'], self.root)   # the mini player bar's pill, a later sibling of the list: hidden in the asset
        self.u.mem_write(self.bar_w + 0x24, struct.pack('<H', 0x1))
        self.kids(self.root, [self.lv, self.bar_w])
        self.widgets['pod_minibar'] = self.bar_w
        self.fs[pulldown.SAVED] = saved
        if entries is not None: self.fs[RECENT] = pod_recent.dump(entries) if not isinstance(entries, bytes) else entries
        if setting is not None: self.fs[SHELF_SET] = setting
        self.placeholder()
        self.fixed = True
        self.arrange(); self.relayout()    # the menu as it opens
        if bar: self.bar_on()

    # ---- the world
    def placeholder(self, rgb=(90, 90, 90)): self.images['p_default'] = (16, 16, bytes(rgb + (255,)) * 256)

    def cover(self, artist, album, rgb=(200, 40, 40), size=168):
        key = album_key(artist, album)
        path = art_file(key)
        self.present.add(path); self.files[path] = 4096
        self.images['file://' + path] = (size, size, bytes(rgb + (255,)) * (size * size))
        return key

    def bar_on(self):
        """The mini player bar's spacer row shown (minibar.c mb_pad: visible, virtual_h + MB_PAD)."""
        self.call(pod.FUNCTIONS['widget_set_visible'][2], a0=self.pad, a1=1, a2=0, count=400000)
        self.setword(self.sv + 0x7c, self.vh() + MB_PAD)
        self.u.mem_write(self.bar_w + 0x24, struct.pack('<H', 0xd))

    def bar_off(self):
        self.call(pod.FUNCTIONS['widget_set_visible'][2], a0=self.pad, a1=0, a2=0, count=400000)
        self.u.mem_write(self.bar_w + 0x24, struct.pack('<H', 0x1))
        self.setword(self.sv + 0x7c, self.vh() - MB_PAD)

    def flags(self, w): return struct.unpack('<H', self.u.mem_read(w + 0x24, 2))[0]
    def is_shown(self, w): return self.flags(w) & 12 == 12
    def is_visible(self, w): return bool(self.flags(w) & 4)
    def shelf_up(self): return self.is_shown(self.shelf)
    def y_of(self, w): return self.s32(w + 4)

    def stack(self):
        """The scroll view's children in order: 'shelf', the rows by index, 'pad'."""
        arr = self.word(self.sv + 0x58); elms = self.word(arr + 8)
        return ['shelf' if c == self.shelf else 'pad' if c == self.pad else self.rows.index(c) for c in (self.word(elms + 4 * i) for i in range(self.word(arr)))]

    def paint_list(self, d=None):
        """The children scroll_view_on_paint_children paints (its hook if set, else the plain painter), by name."""
        c = self.alloc(0x40); self.u.mem_write(c, bytes(0x40))
        self.setword(c, self.s32(self.lv) + self.s32(self.sv) - self.s32(self.sv + 0x80))
        self.setword(c + 4, 30 + self.s32(self.lv + 4) + self.s32(self.sv + 4) - (self.yoff() if d is None else d))
        self.painted = []
        self.call(self.word(self.sv + 0xf4) or pulldown.PAINT_DEFAULT, a0=self.sv, a1=c, count=4000000)
        names = {v: k for k, v in self.widgets.items()}
        return [names.get(w, hex(w)) for w in self.painted]
    def row_ys(self): return {i: self.y_of(r) for i, r in enumerate(self.rows) if self.is_visible(r)}

    def centre(self, bmp):
        """The word of the middle pixel of a bitmap the payload made."""
        data, w, h = self.bitmaps[bmp]
        return struct.unpack_from('<I', bytes(self.u.mem_read(data, w * h * 4)), 4 * (h // 2 * w + w // 2))[0]

    # ---- stock pointer events delivered to the handlers the payload bound
    def leaf(self, name, a0, a1, a2, a3, sp):
        if name == 'widget_invalidate_force': self.calls.append(('widget_invalidate_force', a0))
        return super().leaf(name, a0, a1, a2, a3, sp)

    def _hook(self, u, address, size, _):
        name = self.handlers.get(address)
        if name == 'widget_get_prop_int':   # the scroll view's own numbers are in its struct
            a0, a1, a2 = (u.reg_read(r) for r in (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2))
            prop = self.read_cstr(a1)
            if a0 == self.shelf and prop in ('y', 'h'):
                u.reg_write(UC_MIPS_REG_V0, self.word(self.shelf + {'y': 4, 'h': 0xc}[prop])); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
                return
            if a0 == self.sv and prop in ('virtual_h', 'yoffset', 'h'):
                u.reg_write(UC_MIPS_REG_V0, self.word(self.sv + {'virtual_h': 0x7c, 'yoffset': 0x84, 'h': 0xc}[prop]))
                u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
                return
        if name == 'widget_on' and u.reg_read(UC_MIPS_REG_A1) in self.on_fail:
            self.calls.append(('widget_on', u.reg_read(UC_MIPS_REG_A0), u.reg_read(UC_MIPS_REG_A1), u.reg_read(UC_MIPS_REG_A2), u.reg_read(UC_MIPS_REG_A3)))
            u.reg_write(UC_MIPS_REG_V0, 0); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
            return
        super()._hook(u, address, size, _)

    on_fail = frozenset()

    def gesture(self, steps):
        self.fired = []; self.calls_all = []
        for s in steps:
            if s[0] == 'a': self.pointer('u', s[1], s[2], *s[3:], abort=True)    # the abort window_base sends when a dialog opens over a pressed window
            else: self.pointer(s[0], s[1], s[2], *s[3:])
        return self.calls_all

    def tap(self, x, y): return self.gesture([('d', x, y, 0), ('u', x, y, 60)])

    # ---- hit tests with demo's own widget_find_target on the struct tree
    def target(self, x, y):
        w, path = self.root, ['window']
        names = {v: k for k, v in self.widgets.items()}
        while True:
            t = self.call(FIND_TARGET, a0=w, a1=x, a2=y, count=400000)
            if not t or self.flags(t) & 9 != 9: return path
            w = t; path.append(names.get(t, hex(t)))




def cut(s, maxw=SH_COVER):
    """The text as the shelf shows it with the mocked canvas (8 px a char, 16 for the ellipsis): the longest prefix that fits with an ellipsis."""
    w = lambda t: sum(16 if ord(c) >= 0x2e80 or c == '…' else 8 for c in t)
    if w(s) <= maxw: return s
    k = max(k for k in range(len(s)) if w(s[:k] + '…') <= maxw)
    return s[:k] + '…'


def plain_machine():
    """A machine with no page: the recording code alone."""
    m = Machine()
    m.dirs.add('/mnt/data')
    return m


LIB = [4, 0, 3, 1, 2, 5, 6]     # the stock album list (by title): the library's albums as indices into ALBUMS


def library(m, order=LIB, rows=None):
    """The stock album list loadLocalClassList leaves; {album index: its row} for order."""
    recs = rows if rows is not None else [(ALBUMS[i][1], ALBUMS[i][0], f'/mnt/mmc/{ALBUMS[i][0]}/{ALBUMS[i][1]}/1.flac') for i in order]
    m.showlist = [m.record(album=a, artist=r, path=p, rid=k + 1) for k, (a, r, p) in enumerate(recs)]
    return {order[k]: k for k in range(len(order))} if rows is None else {}


def cx(i): return tile_x(i) + SH_COVER // 2


def sy(c):
    """Shelf y -> window y: the list starts HOME_PAD down, the shelf is at the foot of the rows, the list is scrolled."""
    m_ = CUR[0]
    return O['HOME_PAD'] + m_.y_of(m_.shelf) - m_.yoff() + c


def record_tests(ctx):
    """The file, recording, the identity, recent_rekey."""
    expect = ctx.expect
    # ------------------------------------------------------------------ the file: the model
    e3 = ents(3)
    data = pod_recent.dump(e3)
    expect(data.startswith(b'M1R2\n') and data.count(b'\n') == 4 and pod_recent.parse(data) == e3, 'the model: dump and parse are inverses')
    bad = {'no file content': b'', 'only a newline': b'\n', 'the old magic M1R1 (no compatibility)': b'M1R1\n' + data[5:], 'wrong magic': b'M1R3\n' + data[5:], 'no magic': data[5:], 'magic without newline': b'M1R2',
           'no final newline': data[:-1], 'a 7th line': pod_recent.dump(ents(7)), 'a duplicate key': pod_recent.dump([e3[0], e3[0]]),
           'key zero': b'M1R2\n00000000\tAlbum\tArtist\t/a\n', 'upper case hex': b'M1R2\n0000ABCD\tAlbum\tArtist\t/a\n', 'a short key': b'M1R2\n0000abc\tAlbum\tArtist\t/a\n',
           'a non hex key': b'M1R2\n0000abcg\tAlbum\tArtist\t/a\n', 'an empty album': b'M1R2\n0000abcd\t0000abcd\t0\t\tArtist\t/a\n', 'three fields': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArtist\n',
           'five fields': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArtist\t/a\t/b\n', 'a control byte': b'M1R2\n0000abcd\t0000abcd\t0\tAl\x01bum\tArtist\t/a\n', 'a carriage return': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArtist\t/a\r\n',
           'DEL': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArtist\t/a\x7f\n', 'a NUL': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArt\x00ist\t/a\n', 'a blank line': data + b'\n',
           'an album of 96 bytes': b'M1R2\n0000abcd\t0000abcd\t0\t' + b'a' * 96 + b'\tArtist\t/a\n', 'a path of 256 bytes': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArtist\t/' + b'p' * 255 + b'\n',
           'more than the file size': b'M1R2\n' + b'0000abcd\t0000abcd\t0\tAlbum\tArtist\t/a\n' * 1 + b'#' * 4000, 'the key without fields': b'M1R2\n0000abcd\n',
           'a space before the key': b'M1R2\n 000abcd\tAlbum\tArtist\t/a\n', 'a tab inside the path': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArtist\t/a\tb\n'}
    good = {'only the magic': b'M1R2\n', 'one album': pod_recent.dump(e3[:1]), 'three albums': data, 'six albums': pod_recent.dump(ents(6)),
            'an empty artist and path': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\t\t\n', 'an album of 95 bytes': b'M1R2\n0000abcd\t0000abcd\t0\t' + b'a' * 95 + b'\tArtist\t/a\n',
            'a path of 255 bytes': b'M1R2\n0000abcd\t0000abcd\t0\tAlbum\tArtist\t/' + b'p' * 254 + b'\n', 'UTF-8 names': pod_recent.dump([entry('Björk', 'Homogénic')])}
    expect(all(pod_recent.parse(v) == [] for v in bad.values()), f'the model refuses every malformed file ({[k for k, v in bad.items() if pod_recent.parse(v)]})')
    expect(all(len(pod_recent.parse(v)) == v.count(b'\n') - 1 for v in good.values()), f'and accepts the valid ones ({[k for k, v in good.items() if len(pod_recent.parse(v)) != v.count(chr(10).encode()) - 1]})')
    # ------------------------------------------------------------------ recording: order, de-duplication, the cap, no write when nothing changed
    m = plain_machine()
    def track(album, artist, path=None, title='Song'):
        return m.record(album=album, artist=artist, path=path or f'/mnt/mmc/{artist}/{album}/1.flac', title=title, name='1.flac')
    def note(t):
        r = m.call(PSYMS['recent_note'], a0=t, count=3000000); return r
    tracks = [track(a, r) for r, a in ALBUMS]
    def writes(): return [c for c in m.calls if c[0] == 'rename']
    expect(note(tracks[0]) == 1 and m.fs.get(RECENT) == pod_recent.dump([entry(*ALBUMS[0])]), 'the first album is recorded: the file holds it')
    expect(writes() == [('rename', RECENT_TMP, RECENT)] and ('fsync', RECENT_TMP) in m.calls, 'written atomically (temp file, fsync, rename onto the file)')
    m.calls = []; r = note(tracks[0])
    expect(r == 0 and quiet(m), f'the same album again: nothing changes, nothing is opened, read or written ({m.calls})')
    m.calls = []; r = note(track(ALBUMS[0][1], ALBUMS[0][0], path='/mnt/mmc/other/2.flac', title='Another song'))
    expect(r == 0 and quiet(m) and m.fs[RECENT] == pod_recent.dump([entry(*ALBUMS[0])]), 'another track of the same album: still nothing')
    expect(note(tracks[1]) == 1 and pod_recent.parse(m.fs[RECENT]) == [entry(*ALBUMS[1]), entry(*ALBUMS[0])], 'a second album goes in front of the first')
    expect(note(tracks[0]) == 1 and [e[0] for e in pod_recent.parse(m.fs[RECENT])] == [entry(*ALBUMS[0])[0], entry(*ALBUMS[1])[0]],
           'an album already in the list moves to the front, it is not added twice')
    for i in (2, 3, 4, 5): note(tracks[i])
    want = [entry(*ALBUMS[i]) for i in (5, 4, 3, 2, 0, 1)]
    expect(pod_recent.parse(m.fs[RECENT]) == want, 'six albums are kept, the most recent first')
    note(tracks[6])
    expect([e[0] for e in pod_recent.parse(m.fs[RECENT])] == [entry(*ALBUMS[i])[0] for i in (6, 5, 4, 3, 2, 0)], 'a seventh pushes the oldest out: the list stays at six')
    note(tracks[3])
    expect([e[0] for e in pod_recent.parse(m.fs[RECENT])] == [entry(*ALBUMS[i])[0] for i in (3, 6, 5, 4, 2, 0)] and len(pod_recent.parse(m.fs[RECENT])) == 6,
           'an album from the middle of a full list moves to the front, nothing falls off')
    m.calls = []; before = m.fs[RECENT]
    expect(note(tracks[3]) == 0 and quiet(m) and m.fs[RECENT] == before, 'and the most recent again changes nothing')
    nowrites = len([c for c in m.calls if c[0] in ('open', 'write', 'rename', 'fsync')])
    expect(nowrites == 0, 'no file call')
    untagged = track('', 'Artist')
    m.calls = []
    expect(note(untagged) == 0 and quiet(m) and m.fs[RECENT] == before, 'an album with an empty album tag is not recorded')
    expect(m.call(PSYMS['recent_note'], a0=0, count=100000) == 0 and m.calls == [], 'no track (nothing is playing): nothing')
    # the stored fields: control bytes, cut names, paths
    m = plain_machine()
    t = m.record(album='Tab\tAlbum\nLine', artist='Arti\x01st', path='/mnt/mmc/a\tb/1.flac', title='T', name='1.flac')
    note(t)
    got = pod_recent.parse(m.fs[RECENT])
    expect(got == [(pod_recent.identity('Tab\tAlbum\nLine'), fnv(fnv(O['FNV_SEED'], 'Arti\x01st'), 'Tab\tAlbum\nLine') or 1, 0, 'Tab Album Line', 'Arti st', '/mnt/mmc/a b/1.flac')],
           f'control bytes in the tags become spaces, so the file stays valid and the key is still the album\'s ({got})')
    long_a = 'é' * 60                                    # 120 bytes: must be cut at 95 without splitting a sequence
    m = plain_machine(); t = m.record(album=long_a, artist='X', path='/p/' + 'ü' * 200, title='T', name='1.flac'); note(t)
    got = pod_recent.parse(m.fs[RECENT])
    want_a = pod_recent.field(long_a.encode('utf-8'), pod_recent.STR).decode('latin-1')
    want_p = pod_recent.field(('/p/' + 'ü' * 200).encode('utf-8'), pod_recent.PATH).decode('latin-1')
    expect(len(got) == 1 and got[0][3] == want_a and got[0][5] == want_p and len(want_a.encode('latin-1')) == 94 and utf8(want_a) == 'é' * 47,
           f'a long name is cut at 94 bytes (47 whole characters, never half of one), a long path at 255 ({len(got[0][3]) if got else None})')
    # an existing file is the start; a malformed one is replaced
    m = plain_machine(); m.fs[RECENT] = pod_recent.dump(e3); note(track('Dummy', 'Portishead'))
    expect([e[0] for e in pod_recent.parse(m.fs[RECENT])] == [entry('Portishead', 'Dummy')[0]] + [e[0] for e in e3], 'the first note reads the file: the new album joins the albums already in it')
    m = plain_machine(); m.fs[RECENT] = b'M1R2\ngarbage'; note(track('Dummy', 'Portishead'))
    expect(pod_recent.parse(m.fs[RECENT]) == [entry('Portishead', 'Dummy')], 'a malformed file reads as empty: the list starts again with this album')
    m = plain_machine(); m.fs[RECENT] = pod_recent.dump(e3); note(track(e3[0][3], e3[0][4]))
    expect(m.fs[RECENT] == pod_recent.dump(e3), 'the most recent album of a file is not written again')
    # a failed write: this entry is lost (the next change starts from the card), the file is as it was
    m = plain_machine(); m.fail.add(('write', RECENT_TMP))
    r = m.call(PSYMS['recent_note'], a0=m.record(album='A', artist='B', path='/p', title='t', name='n'), count=3000000)
    expect(r == 1 and RECENT not in m.fs and RECENT_TMP not in m.fs, 'a write that fails is no change on the card (and the temp file is gone)')
    m.fail.clear()
    m.call(PSYMS['recent_note'], a0=m.record(album='C', artist='D', path='/q', title='t', name='n'), count=3000000)
    expect([e[3] for e in pod_recent.parse(m.fs[RECENT])] == ['C'], 'the next album change writes the card\'s list with the new album')
    # the list lives on the card: every write is under CARD_DIR, nothing without a card, a swapped card's list is the new card's
    expect(RECENT.startswith(CARD) and RECENT_TMP.startswith(CARD) and ('mkdir', CARD) in m.calls, 'the file and its temp file are in the card folder, made first')
    m = plain_machine()
    r = m.call(PSYMS['recent_note'], a0=m.record(album='A', artist='B', path='http://nd.example:4533/rest/stream.view?u=x&t=y&s=z', title='t', name='n'), count=3000000)
    expect(r == 0 and RECENT not in m.fs, 'a streamed server track is never recorded (its path holds the credentials)')
    m = plain_machine(); m.card_mounted = False
    r = m.call(PSYMS['recent_note'], a0=m.record(album='A', artist='B', path='/p', title='t', name='n'), count=3000000)
    card_io = [c for c in m.calls if c[0] in ('open', 'write', 'rename', 'mkdir', 'fsync', 'unlink') and not {SCROBBLE_SET, HISTORY_SET} & set(c[1:2])]   # the scrobble poll's one read of its two flash settings is not the card
    expect(r == 0 and not card_io and not m.fs and CARD not in m.dirs, f'no card: nothing is recorded, opened or written ({card_io})')
    m = plain_machine(); m.fs['/mnt/data/m1plus/recently-played'] = pod_recent.dump(e3)
    m.call(PSYMS['recent_note'], a0=m.record(album='Dummy', artist='Portishead', path='/p', title='t', name='n'), count=3000000)
    expect(RECENT in m.fs and m.fs['/mnt/data/m1plus/recently-played'] == pod_recent.dump(e3) and len(pod_recent.parse(m.fs[RECENT])) == 1, 'the old flash file is neither read nor touched')
    m = plain_machine(); m.fs[RECENT] = pod_recent.dump(e3)
    t1 = m.record(album='Dummy', artist='Portishead', path='/p', title='t', name='n')
    m.call(PSYMS['recent_note'], a0=t1, count=3000000)
    other = [entry('Radiohead', 'Kid A')]
    m.fs[RECENT] = pod_recent.dump(other)            # the card in the slot is swapped for another one: it holds its own list
    m.call(PSYMS['recent_note'], a0=m.record(album='Mezzanine', artist='Massive Attack', path='/q', title='t', name='n'), count=3000000)
    got = [e[3] for e in pod_recent.parse(m.fs[RECENT])]
    expect(got == ['Mezzanine', 'Kid A'], f'a card swap: the new album joins the new card\'s list, nothing of the old card is written onto it ({got})')

    # ------------------------------------------------------------------ recording from the places that see the playing track
    m = minibar.BM(); m.screen(False)
    m.track(album='Dark A'); m.start(); m.first()
    m.track(album='Dark B', path='/mnt/mmc/b/1.flac'); m.tick()
    expect(('timer_modify', 0x777, 1000) in m.calls, 'dark minibar tick slows its timer')
    m.tick(); expect(not any(c[0] == 'timer_modify' for c in m.calls), 'unchanged dark minibar interval is not modified again')
    expect([e[0] for e in pod_recent.parse(m.fs.get(RECENT, b''))] == [pod_recent.identity('Dark B'), pod_recent.identity('Dark A')], 'minibar records both dark album transitions')
    expect(not any(c[0].startswith('widget_') for c in m.calls), 'dark minibar tick does no visual work')
    m.screen(True); m.tick()
    expect(('timer_modify', 0x777, 500) in m.calls, 'lit minibar tick restores its timer')
    m.screen(False); m.timer_modify_fail = True; m.tick(); m.tick()
    expect(('timer_modify', 0x777, 1000) in m.calls, 'failed minibar retime is retried')
    m.timer_modify_fail = False; m.tick(); m.tick()
    expect(not any(c[0] == 'timer_modify' for c in m.calls), 'successful minibar retry is remembered')
    m.start(); m.first(); m.tick()
    expect(('timer_modify', 0x777, 1000) in m.calls, 'a replacement minibar retimes its fresh timer')
    m.call(PSYMS['mb_on_destroy'], a0=minibar.WIN); m.screen(False); m.tick()
    expect(not m.calls, 'a stray dark minibar tick after destroy does nothing')
    m = minibar.BM()
    m.status = 2; m.track(title='Blue in Green', artist='Miles Davis', album='Kind of Blue'); m.cover('Miles Davis', 'Kind of Blue')
    m.start(); m.first()
    expect(pod_recent.parse(m.fs.get(RECENT, b'')) == [entry('Miles Davis', 'Kind of Blue', '/mnt/mmc/a/1.flac')],
           'the mini bar\'s first work records the playing album, ')
    m.calls = []; m.tick()
    expect(not [c for c in m.calls if c[0] in ('open', 'write', 'rename', 'read', 'fsync')], 'the next tick on the same album: no file call')
    m.track(title='So What', artist='Miles Davis', album='Kind of Blue', path='/mnt/mmc/a/2.flac', name='2.flac'); m.calls = []; m.tick()
    expect(not [c for c in m.calls if c[0] in ('open', 'write', 'rename')], 'another track of the same album: still nothing')
    m.track(title='Roygbiv', artist='Boards of Canada', album='Music Has the Right to Children', path='/mnt/mmc/b/1.flac', name='1.flac'); m.calls = []; m.tick()
    got = pod_recent.parse(m.fs[RECENT])
    expect([e[0] for e in got] == [pod_recent.identity('Music Has the Right to Children'), pod_recent.identity('Kind of Blue')],
           'another album: it goes in front, one write')
    m.track(title='x', artist='Y', album='', path='/mnt/mmc/c/x.flac', name='x.flac'); m.calls = []; m.tick()
    expect(len(pod_recent.parse(m.fs[RECENT])) == 2 and not [c for c in m.calls if c[0] in ('open', 'write', 'rename')], 'an untagged album is not recorded')
    m.play_pos = -1; m.calls = []; m.tick()
    expect(not [c for c in m.calls if c[0] in ('open', 'write', 'rename')], 'nothing playing: nothing recorded')
    m = minibar.BM(); m.status = 2; m.track(album='Kind of Blue', artist='Miles Davis'); m.start(); m.first()
    expect(RECENT in m.fs, 'a menu without a shelf (no shelf widgets) records all the same')
    # Now Playing's tick
    m = nowplaying.NowMachine(); m.page()
    t = m.record(album='Kind of Blue', artist='Miles Davis', path='/mnt/mmc/a/1.flac', title='Blue in Green', name='1.flac'); m.play([t], 0)
    m.init()
    expect(pod_recent.parse(m.fs.get(RECENT, b'')) == [entry('Miles Davis', 'Kind of Blue', '/mnt/mmc/a/1.flac')], 'Now Playing\'s start records the playing album')
    m.tick()
    expect(not [c for c in m.calls if c[0] in ('open', 'write', 'rename')], 'its next tick on the same album: no file call')
    t2 = m.record(album='Homogenic', artist='Björk', path='/mnt/mmc/b/1.flac', title='Hunter', name='1.flac'); m.play([t2], 0)
    m.screen(False)
    m.tick()
    expect([e[0] for e in pod_recent.parse(m.fs[RECENT])] == [pod_recent.identity('Homogenic'), pod_recent.identity('Kind of Blue')], 'a track of another album: recorded on the tick, in front')
    t3 = m.record(album='', artist='Björk', path='/mnt/mmc/b/2.flac', title='Untagged', name='2.flac'); m.play([t3], 0); m.tick()
    expect(len(pod_recent.parse(m.fs[RECENT])) == 2, 'an untagged album is not recorded')
    m.play([], 0); m.play_pos = -1; m.tick()
    expect(len(pod_recent.parse(m.fs[RECENT])) == 2, 'nothing playing: nothing recorded')

    # ------------------------------------------------------------------ the album's identity: the stock list's (getAllAlbum groups by album title alone, NOCASE)
    m = plain_machine()
    comp = [m.record(album='Now That\'s What I Call Music', artist=f'Artist {i}', path=f'/mnt/mmc/comp/{i}.flac', title=f'Song {i}', name=f'{i}.flac') for i in range(5)]
    n_ = []
    for t in comp: n_.append(m.call(PSYMS['recent_note'], a0=t, count=3000000)); n_.append(len([c for c in m.calls if c[0] == 'rename']))
    got = pod_recent.parse(m.fs[RECENT])
    expect(len(got) == 1 and n_ == [1, 1, 0, 0, 0, 0, 0, 0, 0, 0], f'a compilation: 5 tracks with 5 different artists are one shelf entry and ONE file write ({n_})')
    expect(got[0][0] == pod_recent.identity('Now That\'s What I Call Music') and got[0][4] == 'Artist 0', 'its identity is the title\'s, the first track gave the artist')
    m.calls = []
    t = m.record(album='NOW THAT\'S WHAT I CALL MUSIC', artist='Someone', path='/other/1.flac', title='x', name='1.flac')
    expect(m.call(PSYMS['recent_note'], a0=t, count=3000000) == 0 and quiet(m), 'the same title in another case is the same album (SQLite NOCASE, as the stock list groups it): nothing happens')
    other = m.record(album='Greatest Hits', artist='A', path='/a/gh/1.flac', title='x', name='1.flac'); same = m.record(album='Greatest Hits', artist='B', path='/b/gh/1.flac', title='x', name='1.flac')
    m.call(PSYMS['recent_note'], a0=other, count=3000000)
    expect(m.call(PSYMS['recent_note'], a0=same, count=3000000) == 0 and len(pod_recent.parse(m.fs[RECENT])) == 2,
           'two albums of one title in different folders: the stock list has ONE row for both (group by album), so the shelf has one entry too')
    m.call(PSYMS['recent_note'], a0=m.record(album='Greatest Hits 2', artist='A', path='/a/gh2/1.flac', title='x', name='1.flac'), count=3000000)
    expect(len(pod_recent.parse(m.fs[RECENT])) == 3, 'a different title is another album')
    # the old file format is not read
    m = plain_machine(); m.fs[RECENT] = b'M1R1\n' + b'0000abcd\tAlbum\tArtist\t/a\n'
    m.call(PSYMS['recent_note'], a0=m.record(album='X', artist='Y', path='/p', title='t', name='n'), count=3000000)
    expect(len(pod_recent.parse(m.fs[RECENT])) == 1, 'an M1R1 file reads as empty: the list starts again')
    # Now Playing's tick records the album and runs no stock query: the page under it (a stock song list: a playlist, Songs, Favourites) draws
    # its rows from *pdeq_showlist and plays from it, and the album list would replace it (folder icons, the albums played on a tap)
    m = nowplaying.NowMachine(); m.page()
    m.showlist = [m.record(album='Kind of Blue', artist='Various Artists', path='/mnt/mmc/v/1.flac', rid=1)]
    seen = []
    t = m.record(album='Kind of Blue', artist='Miles Davis', path='/mnt/mmc/a/1.flac', title='Blue in Green', name='1.flac'); m.play([t], 0)
    m.init(); seen += m.names()
    got = pod_recent.parse(m.fs[RECENT])
    expect(len(got) == 1 and got[0][2] == 0 and got[0][1] == album_key('Miles Davis', 'Kind of Blue') and got[0][4] == 'Miles Davis',
           'Now Playing\'s start records the album under the track\'s own key, unresolved')
    m.tick(); seen += m.names()
    t2 = m.record(album='Kind of Blue', artist='Somebody Else', path='/mnt/mmc/a/2.flac', title='So What', name='2.flac'); m.play([t2], 0); m.tick(); seen += m.names()
    expect(len(pod_recent.parse(m.fs[RECENT])) == 1, 'another track of the album (another artist): no new entry')
    t3 = m.record(album='Homogenic', artist='Björk', path='/mnt/mmc/b/1.flac', title='Hunter', name='1.flac'); m.play([t3], 0); m.tick(); seen += m.names()
    expect(len(pod_recent.parse(m.fs[RECENT])) == 2 and not {'loadLocalClassList', 'loadAlbumList', 'getAllAlbum'} & set(seen),
           'a new front album is recorded, and neither the start nor any tick loads a stock list')

    # ------------------------------------------------------------------ recent_rekey (the Home cover build's album list, patch/homecover.c)
    # a key recorded from the track (or resolved under an earlier row rule) names a file the build never makes; the list's rows give every
    # entry its key and artist again, the file is written once, and the albums' rows come back most recent first for the build to queue first
    stale = [(e[0], album_key('Old Row', ALBUMS[i][1]), 1) + e[3:] for i, e in enumerate(ents(3))]
    m = plain_machine(); m.fs[RECENT] = pod_recent.dump(stale)
    library(m, rows=[(ALBUMS[i][1], 'Various Artists', f'/mnt/mmc/v/{i}/1.flac') for i in (2, 0, 1)])
    rows = m.new_deque(m.showlist); out_ = m.alloc(4 * O['RC_MAX']); m.calls = []
    n = m.call(PSYMS['recent_rekey'], a0=rows, a1=out_, count=40000000)
    got = pod_recent.parse(m.fs[RECENT])
    idx = list(struct.unpack('<3I', bytes(m.u.mem_read(out_, 12))))
    expect([e[1] for e in got] == [album_key('Various Artists', ALBUMS[i][1]) for i in range(3)] and all(e[2] == 1 and e[4] == 'Various Artists' for e in got)
           and m.names().count('rename') == 1, f'recent_rekey: every entry takes its row\'s key and artist, one write ({[hex(e[1]) for e in got]})')
    expect(n == 3 and idx == [1, 2, 0], f'the rows of the recorded albums, most recent first ({n}, {idx})')
    m.calls = []; m.call(PSYMS['recent_rekey'], a0=rows, a1=0, count=40000000)
    expect('rename' not in m.names(), 'keys that already match: nothing written')
    expect(m.call(PSYMS['recent_rekey'], a0=0, a1=0, count=400000) == 0, 'no album list: nothing')
    m = plain_machine(); m.fs[RECENT] = pod_recent.dump(ents(2)); library(m, rows=[('Other', 'Y', '/o/1.flac')])
    m.calls = []
    expect(m.call(PSYMS['recent_rekey'], a0=m.new_deque(m.showlist), a1=0, count=40000000) == 0 and 'rename' not in m.names(), 'albums the library lacks keep their keys: nothing written')


SECTIONS = [record_tests]   # tools/check.py runs each as its own task
