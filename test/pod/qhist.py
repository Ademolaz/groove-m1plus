"""Queue History's play log (patch/qhist.c and its writer in patch/scrobble.c, docs/modules/qhist.md): the file and its magic line, the cut-write repair, the tolerant loader (a bad line skipped, never the
file; newest first, a song once, at most QH_MAX, the fields cut for display), the compaction at QH_COMPACT lines, Clear; the writer (a local song heard QH_MIN_S seconds, skipped or not, with Scrobbling and
Listening Stats off and with the clock unset; never a podcast, a stream or a server track; a repeat writes again; what is not written is tried again); the tag reader's hook, which writes no file and
parks the play it ends for the next poll. Read back through tools/qhist_model.py. The compiled payload runs under Unicorn with the stock calls mocked (scrobble.py's machines)."""
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)
import qhist_model as QM

SC = sibling('scrobble')
podcasts = SC.podcasts
WALL = SC.WALL
FILE = '/mnt/mmc/.m1plus/queue-history'
PATH = '/mnt/mmc/Music/Kind of Blue/02 Freddie.flac'
MIN_S, MAX, COMPACT, DISP = O['QH_MIN_S'], O['QH_MAX'], O['QH_COMPACT'], O['QH_DISP']
ESZ = 12 + 3 * DISP   # qh_entry: ckey, cue, path, three fields
note, play, song, tick = SC.note, SC.play, SC.song, SC.tick
KEY = album_key('Miles Davis', 'Kind of Blue')
LINE = QM.line(KEY, 0, 'Freddie Freeloader', 'Miles Davis', 'Kind of Blue', PATH)


def machine(cls=None, scrobbling=False, history=False, read=True):
    """Scrobbling and Listening Stats off unless asked (Queue History has no switch); both settings read (as the first poll would) unless read is False."""
    m = SC.machine(cls, on=scrobbling, history=history)
    if read: m.call(PSYMS['scrobble_setting'], count=200000); m.calls = []
    return m


def data(m): return m.fs.get(FILE, b'')
def lines(m): return data(m).decode('utf-8').split('\n')[1:-1]
def heard(m, r, ln=300, upto=4):
    note(m, r, 0, ln); play(m, r, 1, upto, ln)


def L(s): return s.encode().decode('latin-1')   # (read_cstr shows bytes as latin-1)


def load(m):
    """qhist_load: the block, and its entries as (ckey, cue, path, title, artist, album)."""
    cnt = m.alloc(4); m.setword(cnt, 99)
    p = m.call(PSYMS['qhist_load'], a0=cnt, count=80000000)
    out = [(m.word(p + i * ESZ), m.s32(p + i * ESZ + 4), m.read_cstr(m.word(p + i * ESZ + 8)), m.read_cstr(p + i * ESZ + 12), m.read_cstr(p + i * ESZ + 12 + DISP), m.read_cstr(p + i * ESZ + 12 + 2 * DISP))
           for i in range(m.word(cnt))]
    assert (p == 0) == (not out), 'a block when there are entries, NULL when there are none'
    return p, out


def model(d, whole=True): return [(e.ckey, e.cue, L(e.path), L(e.title), L(e.artist), L(e.album)) for e in QM.load(d, whole)]


def add(m, ckey, cue, title, artist, album, path):
    """qhist_add called directly (the fifth and sixth arguments on the stack)."""
    m.setword(STACK + 16, m.cstr(album)); m.setword(STACK + 20, m.cstr(path))
    return m.call(PSYMS['qhist_add'], a0=ckey, a1=cue, a2=m.cstr(title), a3=m.cstr(artist), count=80000000)


def seed(n, paths=None, cue=0):
    """A file of n entries (the magic line first), the path of entry i paths[i % len(paths)] or a path of its own."""
    return (QM.MAGIC + '\n').encode() + b''.join(QM.line(0x1000 + i, cue, f'Title {i}', f'Artist {i % 7}', 'Album', paths[i % len(paths)] if paths else f'/mnt/mmc/Music/{i}.flac').encode() + b'\n' for i in range(n))


def format_tests(ctx):
    """The file, the line, the magic line once; written at 3 s and not at 2; skipped tracks kept; a repeat writes again."""
    expect = ctx.expect
    expect((MIN_S, MAX, COMPACT) == (3, 100, 200), 'a play is kept after 3 s heard; 100 entries are kept, the file is rewritten past 200 lines')
    m = machine(); r = song(m)
    note(m, r, 0, 300); play(m, r, 1, 2, 300)
    expect(FILE not in m.fs, '2 s heard: nothing yet')
    note(m, r, 3, 300, 1000)
    expect(data(m).decode() == 'M1H1\n' + LINE + '\n', f'3 s heard: the magic line, then <cover key>, <CUE start>, title, artist, album, path ({data(m)!r})')
    play(m, r, 4, 300, 300)
    expect(len(lines(m)) == 1, 'the rest of the track: nothing more (once per play)')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next', album='Other'); heard(m, r2, 200, 20)
    r3 = song(m, path='/mnt/mmc/Music/c.flac', title='Third'); note(m, r3, 0, 200, 1000)
    expect(lines(m) == [LINE, QM.line(album_key('Miles Davis', 'Other'), 0, 'Next', 'Miles Davis', 'Other', '/mnt/mmc/Music/b.flac')], f'the next song after 20 s of 200 (skipped): appended, oldest first; the third not yet ({lines(m)})')
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 3, 300); r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 200, 1000)
    expect(len(lines(m)) == 1, 'skipped right after 3 s: kept')
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 2, 300); r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 200)
    expect(FILE not in m.fs, 'skipped right after 2 s heard: not kept (the next start counts no time since the last look)')
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 2, 300); m.status = 3; note(m, r, 2, 300, 600000); m.status = 2; note(m, r, 2, 300, 1000); note(m, r, 3, 300, 1000)
    expect(len(lines(m)) == 1, 'a pause between the seconds heard: they still add up')
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 30, 300); note(m, r, 120, 300, 1000)
    expect(len(lines(m)) == 1 and data(m).count(b'M1H1') == 1, 'a seek does not add anything and does not write again')
    # a play again of the same song: its own line
    m = machine(); r = song(m); heard(m, r, 300, 200)
    note(m, r, 0, 300, 1000); play(m, r, 1, 4, 300)
    expect(lines(m) == [LINE, LINE], 'repeat one (back to the start): written again')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next'); heard(m, r2, 200, 10)
    r = song(m); heard(m, r, 300, 10)
    expect(len(lines(m)) == 4 and lines(m)[3] == LINE, 'the same song later: another line')
    p, got = load(m)
    expect([e[3] for e in got] == ['Freddie Freeloader', 'Next'], f'the loader keeps the newest of a song: it moves to the front ({got})')
    # the CUE start and the tags
    m = machine(); r = song(m, cue=1234, title='A\tB', artist='X\nY', album=''); heard(m, r)
    expect(lines(m) == [QM.line(album_key('X\nY', ''), 1234, 'A B', 'X Y', '', PATH)], f'the CUE track\'s start; control bytes in the tags are spaces ({lines(m)})')
    m = machine(); r = song(m, path='/mnt/mmc/Music/a/x\ty.flac'); heard(m, r)
    expect(FILE not in m.fs, 'a path with a control byte (scrobble keeps it as ""): no entry, nothing to play')
    m = machine(); r = song(m, path='/mnt/mmc/' + 'd/' * 600 + 'x.flac'); heard(m, r)
    expect(FILE not in m.fs, 'a path over LS_PATH: no entry')
    # the cut writes: the next line stands alone
    m = machine(); m.dirs.update(('/mnt/mmc/.m1plus',)); m.fs[FILE] = b'M1H1\n0000000a\t0\tT\tA\tB\t/p'
    r = song(m); heard(m, r)
    expect(data(m) == b'M1H1\n0000000a\t0\tT\tA\tB\t/p\x18\n' + LINE.encode() + b'\n', f'a file without its last newline: closed with the mark and a newline first ({data(m)!r})')
    p, got = load(m)
    expect([e[3] for e in got] == ['Freddie Freeloader'], 'the cut line is dropped, the new one is read')
    m = machine(); m.dirs.update(('/mnt/mmc/.m1plus',)); m.fs[FILE] = b'M1H'
    r = song(m); heard(m, r)
    expect(data(m) == b'M1H\x18\n' + LINE.encode() + b'\n', 'a cut magic line: closed the same way')
    p, got = load(m)
    expect(len(got) == 1, 'and the lines after it are read')


def switch_tests(ctx):
    """No setting, no clock check; what is not kept; what cannot be written is tried again."""
    expect = ctx.expect
    for what, kw in (('Scrobbling and Listening Stats off', {}), ('Scrobbling on, Listening Stats off', {'scrobbling': True}), ('Listening Stats on, Scrobbling off', {'history': True}), ('both on', {'scrobbling': True, 'history': True})):
        m = machine(**kw); r = song(m); heard(m, r, 300, 3)
        expect(lines(m) == [LINE], f'{what}: written at 3 s ({lines(m)})')
    m = machine(read=False); r = song(m); heard(m, r, 300, 3)
    expect(lines(m) == [LINE], 'the settings not read by anything before the first poll: that poll reads them and writes')
    m = machine(); m.wall = 1000000; r = song(m); heard(m, r)
    expect(lines(m) == [LINE], 'a clock that was never set: written (no timestamp, the file order is the order)')
    for what, path in (('a podcast', '/mnt/mmc/Podcasts/Show/ep.mp3'), ('an audiobook', '/mnt/mmc/Audiobooks/Book/01.mp3'), ('a stream address', 'http://host/rest/stream.view?id=1&t=x'),
                       ('a downloaded Subsonic song', '/mnt/mmc/Subsonic/Artist/Album/01 Song.flac')):
        m = machine(); r = song(m, path=path); heard(m, r, 300, 20)
        expect(FILE not in m.fs, f'{what}: not kept')
    m = machine(); r = song(m); heard(m, r, 300, 100); p = song(m, path='/mnt/mmc/Podcasts/Show/ep.mp3'); note(m, p, 0, 300, 1000)
    expect(len(lines(m)) == 1, 'music, then a podcast: the music was kept once')
    for what in ('the kill switch', 'no card', 'the file cannot be opened', 'nothing written'):
        m = machine()
        if what == 'the kill switch': m.present.add('/mnt/mmc/m1plus-off')
        if what == 'no card': m.card_mounted = False
        if what == 'the file cannot be opened': m.fail.add(('open', FILE))
        if what == 'nothing written': m.fail.add(('write', FILE))
        r = song(m); heard(m, r, 300, 5); tries = len([c for c in m.calls if c[0] == 'open' and c[1] == FILE])
        expect(not lines(m) and tries <= 1, f'{what}: nothing kept, nothing crashes, not tried at every look')
        m.present.discard('/mnt/mmc/m1plus-off'); m.card_mounted = True; m.fail.discard(('open', FILE)); m.fail.discard(('write', FILE))
        m.fs.pop(FILE, None)
        note(m, r, 6, 300, 11000); note(m, r, 7, 300, 1000)
        expect(lines(m) == [LINE], f'{what}, then fixed: written at the next look after LS_RETRY, once ({lines(m)})')
    m = machine(); m.fail.add(('write', FILE)); r = song(m); heard(m, r, 300, 5)
    m.fail.discard(('write', FILE)); r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 200, 1000)
    expect(lines(m) == [LINE], 'the play over before LS_RETRY has passed: a last try then')
    m = machine(); r = song(m); heard(m, r, 300, 5); m.calls = []
    play(m, r, 6, 20, 300)
    expect(not [c for c in m.calls if c[0] == 'open' and c[1] == FILE], 'written once: no more opens while the song plays')
    for what, sym in (('Scrobbling', 'scrobble_toggle'), ('Listening Stats', 'listens_toggle')):
        m = machine(); r = song(m); heard(m, r, 300, 5)
        m.call(PSYMS[sym], count=3000000); play(m, r, 6, 20, 300)
        expect(lines(m) == [LINE], f'{what} switched on (both were off) in the middle of a song that was kept already: no second line ({lines(m)})')
    m = machine(); m.calls = []; r = song(m); note(m, r, 0, 300); note(m, r, 1, 300, 1000)
    expect('get_playtimeandlength' in m.names(), 'both switches off: the poll asks the player (History needs the seconds heard)')


def load_tests(ctx):
    """The loader: tolerant, newest first, a song once, at most QH_MAX; the model agrees."""
    expect = ctx.expect
    m = machine()
    expect(load(m) == (0, []), 'no file: no entries')
    for what, d in (('an empty file', b''), ('a file of the magic line only', b'M1H1\n'), ('another magic line', b'M1H2\n' + LINE.encode() + b'\n'), ('no magic line', LINE.encode() + b'\n'), ('a lone magic line, cut', b'M1H1')):
        m = machine(); m.fs[FILE] = d
        expect(load(m)[1] == [] and model(d) == [], f'{what}: no entries')
    good = [QM.line(0xa0 + i, i, f'T{i}', f'A{i}', f'B{i}', f'/mnt/mmc/Music/{i}.flac') for i in range(6)]
    bad = ['', 'x', '\t\t\t\t\t', QM.line(1, 0, 't', 'a', 'b', 'relative/path.flac'), QM.line(1, 0, 't', 'a', 'b', ''), '0000000g\t0\tt\ta\tb\t/p', '1\t0\tt\ta\tb\t/p', '0000000a\tx\tt\ta\tb\t/p', '0000000a\t\tt\ta\tb\t/p', '0000000a\t1234567890\tt\ta\tb\t/p',
           '0000000a\t0\tt\ta\tb', '0000000a\t0\tt\ta\tb\x18\t/p', '0000000a\t0\tt\ta\tb\t/p\r', '0000000a\t0\tt\ta\tb\t/p\x7f', QM.line(1, 0, 't' * 2300, 'a', 'b', '/p'), '0000000a\t0\tt\ta\x01\tb\t/p', '\x18']
    d = ('M1H1\n' + '\n'.join(good[:3] + bad + good[3:])).encode() + b'\n' + QM.line(9, 0, 'cut', 'a', 'b', '/mnt/mmc/Music/cut.flac').encode()
    m = machine(); m.fs[FILE] = d; p, got = load(m)
    expect(got == model(d) and [e[3] for e in got] == ['T5', 'T4', 'T3', 'T2', 'T1', 'T0'],
           f'broken lines (no path, a bad key or number, a control byte, too few fields, too long) and a cut last line are skipped, the six good ones kept newest first ({[e[3] for e in got]})')
    m = machine(); m.fs[FILE] = d + b'\n'; p, got = load(m)
    expect([e[3] for e in got][0] == 'cut', 'the last line, once its newline is there, is read')
    d = ('M1H1\n' + good[0] + '\tlater\tfields\n').encode(); m = machine(); m.fs[FILE] = d
    expect(load(m)[1] == model(d) and len(model(d)) == 1 and model(d)[0][2] == '/mnt/mmc/Music/0.flac', 'seven fields or more: the later ones are ignored')
    d = ('M1H1\n' + good[0] + '\n' + QM.line(0xb0, 0, 'AAA', 'x', 'y', '/mnt/mmc/Music/0.flac') + '\n' + QM.line(0xb1, 5, 'CUE', 'x', 'y', '/mnt/mmc/Music/0.flac') + '\n' + QM.line(0xb2, 0, 'AAA again', 'x', 'y', '/mnt/mmc/Music/0.flac') + '\n').encode()
    m = machine(); m.fs[FILE] = d; p, got = load(m)
    expect(got == model(d) and [e[3] for e in got] == ['AAA again', 'CUE'], f'a song (path and CUE start) once, its newest line: the same path with another CUE start is another song ({[e[3] for e in got]})')
    d = ('M1H1\n' + '\n'.join(QM.line(0x100 + i, 0, f'T{i}', 'A', 'B', f'/mnt/mmc/Music/{i}.flac') for i in range(150)) + '\n').encode()
    m = machine(); m.fs[FILE] = d; p, got = load(m)
    expect(got == model(d) and len(got) == MAX and got[0][3] == 'T149' and got[-1][3] == 'T50', 'at most QH_MAX, the newest 100')
    expect(m.call(PSYMS['qhist_free'], a0=p) is not None and ('free', p) in m.calls, 'qhist_free gives the one block back')
    long = 'é' * 100
    d = ('M1H1\n' + QM.line(0x200, -3, long, long + 'x', '日本語' * 60, '/mnt/mmc/Music/' + 'd' * 900 + '/x.flac') + '\n').encode()
    m = machine(); m.fs[FILE] = d; p, got = load(m)
    expect(got == model(d) and len(got[0][3].encode('latin-1')) == 126 and len(got[0][4].encode('latin-1')) == 126 and len(got[0][2]) == 15 + 900 + 7 and got[0][1] == -3,
           f'title and artist cut under QH_DISP bytes before a UTF-8 continuation byte, the path whole, a negative CUE start read ({[len(x) for x in got[0][2:]]})')
    expect(len(got[0][5].encode('latin-1')) == 126 and got[0][5].encode('latin-1').decode('utf-8') == '日本語' * 14, 'a CJK album cut on a character')
    big = ('M1H1\n' + ''.join(QM.line(0x300 + i, 0, 'T' * 1500, 'A', 'B', f'/mnt/mmc/Music/{i}.flac') + '\n' for i in range(200))).encode()
    m = machine(); m.fs[FILE] = big; p, got = load(m)
    expect(len(big) > O['QH_READ'] and got == model(big[-O['QH_READ']:], whole=False) and got[0][2].endswith('/199.flac') and len(got) == MAX, f'a file over QH_READ bytes: read from its tail, the newest lines ({len(got)} entries)')
    m = machine(); m.fs[FILE] = d; m.card_mounted = False
    expect(load(m)[1] == [], 'no card: no entries')
    m = machine(); m.fs[FILE] = d; m.fail.add(('read', FILE))
    expect(load(m)[1] == [], 'a read that fails: no entries, nothing crashes')
    m = machine(); m.fs[FILE] = d; m.calloc_fail = True
    expect(load(m) == (0, []), 'no memory: no entries')


def compact_tests(ctx):
    """Past QH_COMPACT lines: the newest QH_MAX, a song once, the oldest first, atomically; Clear."""
    expect = ctx.expect
    m = machine(); m.fs[FILE] = seed(COMPACT - 1); m.dirs.add('/mnt/mmc/.m1plus')
    r = song(m); heard(m, r)
    expect(data(m) == seed(COMPACT - 1) + LINE.encode() + b'\n', f'{COMPACT} entries: not rewritten ({len(lines(m))} lines)')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next'); m.calls = []; heard(m, r2, 200, 3)
    before = seed(COMPACT - 1) + LINE.encode() + b'\n' + QM.line(album_key('Miles Davis', 'Kind of Blue'), 0, 'Next', 'Miles Davis', 'Kind of Blue', '/mnt/mmc/Music/b.flac').encode() + b'\n'
    expect(len(lines(m)) == MAX and data(m) == QM.compact(before) and lines(m)[-1].split('\t')[2] == 'Next' and lines(m)[0].split('\t')[2] == f'Title {COMPACT - MAX + 1}',
           f'the {COMPACT + 1}st entry: the file is rewritten with the newest {MAX}, the oldest first, the lines as they were ({len(lines(m))} lines, first {lines(m)[0][:30]!r})')
    expect(('rename', FILE + '.tmp', FILE) in m.calls or any(c[0] == 'rename' and c[2] == FILE for c in m.calls), 'rewritten atomically (a temporary file renamed over it)')
    r3 = song(m, path='/mnt/mmc/Music/c.flac', title='Third'); heard(m, r3, 200, 5)
    expect(len(lines(m)) == MAX + 1, 'after the rewrite: appended again')
    # duplicates dropped, newest kept
    m = machine(); paths = [f'/mnt/mmc/Music/dup{i}.flac' for i in range(7)]; m.fs[FILE] = seed(COMPACT, paths); m.dirs.add('/mnt/mmc/.m1plus')
    r = song(m); heard(m, r)
    before = seed(COMPACT, paths) + LINE.encode() + b'\n'
    expect(data(m) == QM.compact(before) and len(lines(m)) == 8, f'200 lines of seven songs and a new one: eight entries, each song\'s newest line ({len(lines(m))} lines)')
    expect([e[3] for e in load(m)[1]][1:3] == ['Title 199', 'Title 198'], 'and the loader reads the same order')
    # bad lines in the file are dropped by the rewrite, a cut last line too
    d = seed(COMPACT) + b'junk\n' * 5
    m = machine(); m.fs[FILE] = d + b'0000000a\t0\tcut'; m.dirs.add('/mnt/mmc/.m1plus')
    r = song(m); heard(m, r)
    expect(len(lines(m)) == MAX and all(l.count('\t') == 5 for l in lines(m)) and data(m)[-len(LINE) - 1:] == LINE.encode() + b'\n', 'a rewrite drops junk lines and the cut line, never the entries')
    # a rewrite that fails loses nothing
    m = machine(); m.fs[FILE] = seed(COMPACT); m.dirs.add('/mnt/mmc/.m1plus'); m.fail.add(('rename', FILE))
    r = song(m); heard(m, r)
    expect(data(m) == seed(COMPACT) + LINE.encode() + b'\n', 'a rewrite that cannot be finished: the file stays as it was, with the new line')
    # Clear
    m = machine(); r = song(m); heard(m, r)
    expect(m.call(PSYMS['qhist_clear'], count=2000000) == 0 and data(m) == b'M1H1\n', f'Clear: the file holds the magic line only ({data(m)!r})')
    expect(load(m) == (0, []), 'and the loader finds nothing')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next'); heard(m, r2, 200, 5)
    expect(lines(m) == [QM.line(album_key('Miles Davis', 'Kind of Blue'), 0, 'Next', 'Miles Davis', 'Kind of Blue', '/mnt/mmc/Music/b.flac')] and data(m).count(b'M1H1') == 1, 'a song after Clear: one line under the one magic line')
    m = machine(); m.fs[FILE] = seed(3); m.card_mounted = False
    expect(m.call(PSYMS['qhist_clear'], count=2000000) == 0xffffffff and data(m) == seed(3), 'Clear without the card: -1, nothing touched')
    m = machine(); m.fs[FILE] = seed(3); m.present.add('/mnt/mmc/m1plus-off')
    expect(m.call(PSYMS['qhist_clear'], count=2000000) == 0xffffffff and data(m) == seed(3), 'Clear with the kill switch: -1, nothing touched')
    m = machine(); m.fs[FILE] = seed(3); m.fail.add(('rename', FILE))
    expect(m.call(PSYMS['qhist_clear'], count=2000000) == 0xffffffff and data(m) == seed(3), 'Clear that cannot be written: -1, the old file kept')
    # direct calls: a field of any text, the path last
    m = machine(); expect(add(m, 0xabc, -5, 'T', 'A', 'B', '/p') == 0 and data(m) == b'M1H1\n00000abc\t-5\tT\tA\tB\t/p\n', 'qhist_add: the key in 8 hex digits, a CUE start as a decimal')
    m = machine(); m.card_mounted = False
    expect(add(m, 1, 0, 'T', 'A', 'B', '/p') == 0xffffffff and FILE not in m.fs, 'qhist_add without the card: -1, nothing written')


def hook_tests(ctx):
    """The tag reader's start writes no file: a play it ends is parked for the next poll."""
    expect = ctx.expect
    pa, pb = '/mnt/mmc/Music/a/1.flac', '/mnt/mmc/Music/a/2.flac'
    def start(m):
        ra = song(m, path=pa); m.parse(pa, record=ra, title='A', artist='Art', album='Alb')
        return ra
    # a poll saw it playing at 1 s; no poll for 300 s; the next track's start ends it, heard to its end (the rest extrapolated): the hook parks it
    m = machine(podcasts.ID3); ra = start(m)
    expect(FILE not in m.fs and not [c for c in m.calls if c[0] == 'open' and c[1] == FILE], 'a start: nothing written')
    note(m, ra, 1, 300, 1000)
    expect(FILE not in m.fs, '1 s heard: nothing yet')
    rb = song(m, path=pb); tick(m, 300000); m.parse(pb, record=rb, title='B', artist='Art', album='Alb')
    expect(FILE not in m.fs and not [c for c in m.calls if c[0] in ('open', 'write', 'fsync', 'rename') and FILE in str(c)], 'the play ended by the hook after its first poll: parked, no file opened or written under the hook')
    note(m, rb, 0, 200, 1000)
    expect(lines(m) == [QM.line(album_key('Miles Davis', 'Kind of Blue'), 0, 'A', 'Art', 'Alb', pa)],
           f'the next poll writes it: the tags the hook had parsed, the cover key and path of that play ({lines(m)})')
    play(m, rb, 1, 4, 200)
    expect(len(lines(m)) == 2 and lines(m)[1].split('\t')[2] == 'B' and lines(m)[0].split('\t')[2] == 'A', f'then the next play\'s own line at 3 s: in order ({[l.split(chr(9))[2] for l in lines(m)]})')
    note(m, rb, 5, 200, 1000)
    expect(len(lines(m)) == 2, 'the parked line is written once')
    # a play the hook ends under 3 s heard: nothing
    m = machine(podcasts.ID3); ra = start(m); note(m, ra, 1, 300, 1000)
    rb = song(m, path=pb); tick(m, 1000); m.parse(pb, record=rb, title='B', artist='Art', album='Alb'); note(m, rb, 0, 200, 1000)
    expect(FILE not in m.fs, '2 s heard when the hook ends it: nothing parked, nothing written')
    # a play no poll ever saw playing has no seconds heard: the hook adds none
    m = machine(podcasts.ID3); ra = start(m)
    rb = song(m, path=pb); tick(m, 300000); m.parse(pb, record=rb, title='B', artist='Art', album='Alb'); note(m, rb, 0, 200, 1000)
    expect(FILE not in m.fs, 'a play no poll saw: not heard, not kept')
    # a podcast after it: the poll ends the play itself, a direct write
    m = machine(podcasts.ID3); ra = start(m); note(m, ra, 1, 300, 1000); note(m, ra, 5, 300, 4000)
    expect(len(lines(m)) == 1, 'the poll writes at 3 s as ever; the hook\'s later start of the next track adds no second line')
    rb = song(m, path=pb); tick(m, 300000); m.parse(pb, record=rb, title='B', artist='Art', album='Alb'); note(m, rb, 0, 200, 1000)
    expect(len(lines(m)) == 1, 'the play was written already: nothing parked')
    # a stream or a downloaded song the hook ends: not parked
    m = machine(podcasts.ID3); p1 = '/mnt/mmc/Subsonic/Artist/Album/01 Song.flac'
    ra = song(m, path=p1); m.parse(p1, record=ra, title='A', artist='Art', album='Alb'); note(m, ra, 1, 300, 1000)
    rb = song(m, path=pb); tick(m, 300000); m.parse(pb, record=rb, title='B', artist='Art', album='Alb'); note(m, rb, 0, 200, 1000)
    expect(FILE not in m.fs, 'a downloaded server song the hook ends: not kept')
    # the settings not read yet (boot): the hook does nothing at all
    m = machine(podcasts.ID3, read=False); ra = song(m, path=pa)
    m.parse(pa, record=ra, title='A', artist='Art', album='Alb')
    expect(not [c for c in m.calls if c[0] == 'open' and c[1] in (FILE, SC.SETTING, SC.HISTORY)] and FILE not in m.fs, 'the tag reader\'s hook before any poll reads no file and writes nothing (it runs at boot)')
    m = machine(podcasts.ID3, read=False); ra = song(m, path=pa); m.parse(pa, record=ra, title='A', artist='Art', album='Alb'); note(m, ra, 1, 300, 1000)
    rb = song(m, path=pb); tick(m, 300000); m.parse(pb, record=rb, title='B', artist='Art', album='Alb'); note(m, rb, 0, 200, 1000)
    expect(len(lines(m)) == 1 and lines(m)[0].split('\t')[2] == 'A', 'the first poll reads the settings and takes the play from there (its own look at 1 s, then the extrapolation to the end)')


def model_tests(ctx):
    """tools/qhist_model.py reads whole lines only."""
    expect = ctx.expect
    good = QM.line(0xa, 7, 'T', 'A', 'B', '/p')
    expect(QM.load('') == [] and QM.load('M1H2\n' + good + '\n') == [] and QM.load(good + '\n') == [], 'no magic line: nothing')
    expect([e.title for e in QM.load('M1H\x18\n' + good + '\n')] == ['T'], 'a cut magic line: the lines after it still stand')
    expect([e.path for e in QM.load('M1H1\n' + good[:-3] + '\x18\n' + good + '\n' + good[:-1])] == ['/p'] and len(QM.load('M1H1\n' + good + '\n' + good[:-1])) == 1, 'a line closed with the mark and a cut last line are skipped')
    expect([e.path for e in QM.load('M1H1\n' + good + '\n' + good.replace('/p', '/q') + '\n' + good.replace('T', 'U') + '\n')] == ['/p', '/q'], 'a song once, the newest line, newest first')
    expect(QM.cut(('é' * 100).encode()) == 'é' * 63 and QM.cut(b'abc') == 'abc', 'cut before a UTF-8 continuation byte')


SECTIONS = [format_tests, switch_tests, load_tests, compact_tests, hook_tests, model_tests]
