"""Navidrome downloads (patch/sbdl.c, docs/modules/subsonic.md "Cache and requests"): the queue and its guards, the worker (one detached thread, one file at a time), progress and the
generation counter, the .part file and the Range resume, the stall limit and the free-space floor (sbnet's options), a file that is on the card already (never overwritten), the
manifest dl.idx (written atomically, read back offline, dropped when a file was deleted by hand), delete, the folder layout (artist/album/file), the waiting queue the card keeps
(dlq.idx: a reboot, the stop at a lost Wi-Fi, the resume), and the library scan of a finished album's folder. The compiled payload runs
under Unicorn against a scripted libcurl (no network); the card is a dict of paths. sbapi.c's real guard and login run (the conf file, Wi-Fi level and card state are set up, not a forced answer)."""
import os, struct
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)

HERE = os.path.dirname(os.path.abspath(__file__))


PCN = sibling('pcnet')
SA = sibling('sbapi')
SBA = dict(OK=0, NOCONF=1, NOWIFI=2, NOCLOCK=3, NOCERT=4, CERT=5, NET=6, AUTH=7, NOTFOUND=8, HTTP=9, PARSE=10, STORAGE=11, MEM=12, QFULL=13, CARDFULL=14, NOTAUDIO=15, WRITE=16, CANCELLED=17)
DL = dict(NONE=0, WAIT=1, ACTIVE=2, DONE=3, FAILED=4)
MUSIC, IDX, QUEUE = '/mnt/mmc/Subsonic', '/mnt/mmc/.m1plus/subsonic/dl.idx', '/mnt/mmc/.m1plus/subsonic/dlq.idx'
ALBUM_DIR = MUSIC + '/An Artist/An Album'
TRACK = struct.Struct('<64s192s192s192s64s64s12s9IB3x')
SIZE = TRACK.size
assert SIZE == 820


DATA = body(1300000)


def name_of(t, variant=0, artist=None):
    """The file of a track under MUSIC: <artist>/<album>/<nn> <title>.<suffix> (patch/sbdl.c sbd_file_name)."""
    num = (f'{t["disc"]}-' if t['disc'] > 1 else '') + f'{t["track"]:02d} ' if t['track'] else ''
    return f'{artist or t["artist"]}/{t["album"]}/{num}{t["title"].replace("/", "_")}' + (f' ({variant + 1})' if variant else '') + '.' + t['suffix']


def queued(m):
    """The track ids dlq.idx holds, in order."""
    return [line.split('\t')[0][2:] for line in m.fs.get(QUEUE, b'').decode().split('\n') if line.startswith('i=')]


def resume(m):
    """sba_dl_resume on the UI thread: (the number waiting, the thread it started)."""
    m.thread = None
    r = m.call(PSYMS['sba_dl_resume'], count=1 << 40)
    return r, m.thread


def reboot(m, site=None):
    """A new machine with the same card: nothing of the queue or the manifest is in memory."""
    n = machine(site)
    n.fs.update(m.fs); n.dirs.update(m.dirs); n.present.update(m.present)
    if site is None: n.curl_site = server(n)
    return n


def track(i='tr-1', title='Song One', suffix='flac', size=len(DATA), **kw):
    return dict(id=i, title=title, artist='An Artist', album='An Album', album_id='al-1', cover='cv-1', suffix=suffix, seconds=245, track=3, disc=1, year=2020, size=size,
                bitrate=900, sample_rate=44100, bit_depth=16, created=1700000000, starred=1, **kw)


def pack(t):
    return TRACK.pack(t['id'].encode(), t['title'].encode(), t['artist'].encode(), t['album'].encode(), t['album_id'].encode(), t['cover'].encode(), t['suffix'].encode(),
                      t['seconds'], t['track'], t['disc'], t['year'], t['size'], t['bitrate'], t['sample_rate'], t['bit_depth'], t['created'], t['starred'])


def unpack(raw):
    f = TRACK.unpack(raw)
    z = lambda b: b.split(b'\0')[0].decode()
    keys = ('seconds', 'track', 'disc', 'year', 'size', 'bitrate', 'sample_rate', 'bit_depth', 'created', 'starred')
    return dict(id=z(f[0]), title=z(f[1]), artist=z(f[2]), album=z(f[3]), album_id=z(f[4]), cover=z(f[5]), suffix=z(f[6]), **dict(zip(keys, f[7:])))


class DM(PCN.NM):
    """The card machine plus stock's library scan (scanSpecFolder), which the worker calls after a DSD file."""
    scans = ()
    on_step = None   # sweep_tests: called with the name before each card call of STEP_CALLS (a place where the UI thread may run between two steps of the worker)
    STEP_CALLS = frozenset(('open', 'write', 'rename', 'unlink', 'statfs', 'fsync', 'scanSpecFolder'))

    def _hook(self, u, address, size, _):
        if self.on_step and self.handlers.get(address, '') in self.STEP_CALLS: self.on_step(self.handlers[address])
        if self.handlers.get(address, '') == 'scanSpecFolder':
            a0, a1 = (u.reg_read(r) for r in (UC_MIPS_REG_A0, UC_MIPS_REG_A1))
            self.scans = (*self.scans, (self.read_cstr(a0), a1))
            if getattr(self, 'on_scan', None): self.on_scan()   # a test's way to act after a transfer's answer, before the worker has handled it (the scan before a pause)
            u.reg_write(UC_MIPS_REG_V0, 1); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
            return
        if self.handlers.get(address, '') == 'snprintf' and self.read_cstr(u.reg_read(UC_MIPS_REG_A2)) == '%lld-':   # sbnet's Range text: the 64-bit offset is in the stack words after a3's padding
            sp = u.reg_read(UC_MIPS_REG_SP)
            lo, hi = struct.unpack('<II', bytes(u.mem_read(sp + 16, 8)))
            text = f'{lo | hi << 32}-'.encode()
            u.mem_write(u.reg_read(UC_MIPS_REG_A0), text + b'\0')
            u.reg_write(UC_MIPS_REG_V0, len(text)); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
            return
        return super()._hook(u, address, size, _)


ETAG = '"v1"'


def reply_head(m, o, code, ctype=None, etag=None, lines=()):
    """The header lines libcurl hands the payload for one response: the status line, Content-Type, ETag, the extra lines and the blank line that ends them."""
    def head(text):
        buf = m.alloc(len(text) + 1)
        m.u.mem_write(buf, text.encode())
        m.nested(o[20079], buf, 1, len(text), o[10029])
    head(f'HTTP/1.1 {code} X\r\n')
    if ctype: head(f'Content-Type: {ctype}\r\n')
    if etag: head(f'ETag: {etag}\r\n')
    for line in lines: head(line + '\r\n')
    head('\r\n')


def server(m, data=DATA, log=None, honour=True, ctype='audio/mpeg', chunk=65536, etag=ETAG, range_etag=None, bad_range=None, **extra):
    """A scripted download server: Range answered with 206 and a Content-Range header (honour) or ignored with 200; an If-Range that is not the ETag gets the whole file (200). log gets
    (url, start, options + 'if_range'); etag is sent on every answer (None: none); range_etag the ETag of a 206 when it differs; bad_range replaces the Content-Range value."""
    def site(url, o):
        rng = o.get(10007)
        start = int(rng.rstrip('-')) if rng else 0
        if_range = m.read_cstr(m.word(o[10023])) if o.get(10023) else None
        if log is not None: log.append((url, start, dict(o, if_range=if_range)))
        if start and honour and (if_range is None or if_range == f'If-Range: {etag}'):
            reply_head(m, o, 206, ctype, range_etag or etag, [f'Content-Range: bytes {bad_range or f"{start}-{len(data) - 1}/{len(data)}"}'])
            return {'chunk': chunk, 'ctype': ctype, 'code': 206, 'body': data[start:], 'length': len(data) - start, **extra}
        reply_head(m, o, 200, ctype, etag)
        return {'chunk': chunk, 'ctype': ctype, 'code': 200, 'body': data, 'length': len(data), **extra}
    return site


def part_record(m, final, etag=ETAG, track_id='tr-1'):
    """The resume record sbnet saves next to a .part file (<part>.etag): magic, the identity (server, user, track) and the ETag."""
    ident = f'http://nd.example:4533\nalice\n{track_id}'.encode()
    m.put(f'{final}.part.etag', b'SBRES1\0\0' + ident.ljust(544, b'\0') + etag.encode().ljust(128, b'\0'))


def machine(site=None, **kw):
    m = DM()
    m.dirs.update({'/mnt/mmc', '/mnt/mmc/.m1plus'})
    m.present.add(PCN.CA)
    m.fs['/dev/urandom'] = bytes(range(1, 65))
    m.put('/mnt/mmc/.m1plus/subsonic.conf', b'http://nd.example:4533|alice|secret')
    m.curl_site = site or (lambda url, o: {'rc': 6})
    for k, v in kw.items(): setattr(m, k, v)
    return m


def guard(m, code):
    """Put the conditions sbapi.c's real sba_guard checks into the state it answers `code` for (0, NOWIFI or NOCONF; a missing card is set by the caller)."""
    m.card_mounted = True
    m.wifi = -1 if code == SBA['NOWIFI'] else 4
    configured = m.call(PSYMS['sba_configured'], count=2000000)
    if code == SBA['NOCONF']:
        if configured: m.call(PSYMS['sba_conf_clear'], count=1 << 40)
    elif not configured:
        for fnm, v in (('sba_conf_url_set', 'http://nd.example:4533'), ('sba_conf_user_set', 'alice'), ('sba_conf_password_set', 'secret')):
            assert m.call(PSYMS[fnm], a0=m.cstr(v), count=2000000) == 0


def add(m, t):
    """sba_dl_add on the UI thread: (result, the thread it started)."""
    m.thread = None
    buf = m.alloc(SIZE)
    m.u.mem_write(buf, pack(t))
    r = m.call(PSYMS['sba_dl_add'], a0=buf, count=1 << 40)
    return r, m.thread


def state(m, i='tr-1', inside=False):
    """(state, code, got, total); inside: from a libcurl callback (the payload is mid-call there: nested, not a new call)."""
    code, got, total = m.alloc(4), m.alloc(4), m.alloc(4)
    args = (m.cstr(i), code, got, total)
    st = m.nested(PSYMS['sba_dl_state'], *args) if inside else m.call(PSYMS['sba_dl_state'], a0=args[0], a1=code, a2=got, a3=total, count=2000000)
    return st, m.word(code), m.word(got), m.word(total)


def take(m):
    """The worker takes the messages the UI thread posted, as it does at the top of its loop and inside a transfer (patch/sbdl.c sbd_drain). For a worker that was started and has not run yet."""
    m.call(PSYMS['sbd_drain'], count=1 << 40)


def failure(m):
    """sba_dl_failure: (the code nobody was told of yet, its HTTP status). Taking it clears it."""
    status = m.alloc(4)
    code = m.call(PSYMS['sba_dl_failure'], a0=status, count=2000000)
    return code, m.word(status)


def fn(m, name, **kw): return m.call(PSYMS[name], count=2000000, **kw)


def cancel(m, i):
    """sba_dl_cancel on the UI thread: (result, the thread it started: none while a worker runs)."""
    m.thread = None
    r = m.call(PSYMS['sba_dl_cancel'], a0=m.cstr(i), count=2000000)
    return r, m.thread


def path_of(m, i='tr-1'):
    buf = m.alloc(256)
    r = m.call(PSYMS['sba_dl_path'], a0=m.cstr(i), a1=buf, a2=256, count=2000000)
    return m.read_cstr(buf) if r else None


def listing(m):
    out = m.alloc(8)
    n = m.call(PSYMS['sba_downloaded'], a0=out, count=1 << 40)
    v = m.word(out + 4)
    assert n == m.word(out)
    return [unpack(bytes(m.u.mem_read(v + i * SIZE, SIZE))) for i in range(n)]


def waiting(m):
    """sba_dl_queue: the tracks still to come, as rows."""
    out = m.alloc(8)
    n = m.call(PSYMS['sba_dl_queue'], a0=out, count=1 << 40)
    v = m.word(out + 4)
    assert n == m.word(out)
    return [unpack(bytes(m.u.mem_read(v + i * SIZE, SIZE))) for i in range(n)]


def sleeps(calls): return [c for c in calls if c[0] == 'sleep']


def queue_tests(ctx):
    """sba_dl_add: guards, free space, duplicates, the order, the cap, one worker."""
    expect = ctx.expect
    m = machine()
    m.curl_site = server(m)
    for msg, setup, want in (('no Wi-Fi', lambda: guard(m, SBA['NOWIFI']), 'NOWIFI'), ('no server saved', lambda: guard(m, SBA['NOCONF']), 'NOCONF'),
                             ('no card', lambda: setattr(m, 'card_mounted', False), 'STORAGE')):
        guard(m, 0); m.card_mounted = True
        setup()
        r, th = add(m, track())
        expect(r == SBA[want] and th is None and state(m)[0] == DL['NONE'] and not fn(m, 'sba_dl_busy'), f'{msg}: sba_dl_add says {want}, nothing queued, no thread')
    guard(m, 0); m.card_mounted = True
    m.free_mb = 32
    r, th = add(m, track('c1', size=0))
    expect(r == SBA['CARDFULL'] and th is None, 'a card with only the 32 MB reserve free takes no download: SBA_CARDFULL')
    m.free_mb = 36
    r, th = add(m, track('c2', size=5 << 20))
    expect(r == SBA['CARDFULL'] and th is None, 'a 5 MB track on a card with 36 MB free would eat into the 32 MB reserve: SBA_CARDFULL')
    m.free_mb = 1024
    r, th = add(m, track())
    names = [c[0] for c in m.calls]
    expect(r == 0 and th and names.count('pthread_create') == 1 and names.count('pthread_detach') == 1, 'a download starts one detached worker')
    expect(state(m)[0] == DL['WAIT'] and fn(m, 'sba_dl_busy') == 1, 'queued and waiting; the worker is marked busy')
    g0 = fn(m, 'sba_dl_gen')
    r2, th2 = add(m, track())
    expect(r2 == 0 and th2 is None, 'the same track again: left as it is, no second worker')
    r3, th3 = add(m, track('tr-2', 'Song Two'))
    expect(r3 == 0 and th3 is None and state(m, 'tr-2')[0] == DL['WAIT'], 'another track while the worker is busy: queued, no second thread')
    expect(fn(m, 'sba_dl_gen') != g0, 'the generation moved when the queue changed')
    calls = work(m, th)
    reqs = [c[1] for c in calls if c[0] == 'curl_perform']
    expect(len(reqs) == 2 and 'id=tr-1' in reqs[0] and 'id=tr-2' in reqs[1] and all('/rest/download.view?' in u for u in reqs), f'one file at a time, in the order asked ({reqs})')
    expect(state(m)[0] == DL['DONE'] and state(m, 'tr-2')[0] == DL['DONE'] and not fn(m, 'sba_dl_busy'), 'both done; the worker ended')
    m.thread = None
    r, th = add(m, track())
    expect(r == 0 and th is None and state(m)[0] == DL['DONE'], 'a track already on the card: SBA_OK and DONE, no worker')
    # the cap: 1024 waiting or running (1022 come from the card's queue file, as after a reboot)
    m = machine(); m.curl_site = server(m)
    m.dirs.add('/mnt/mmc/.m1plus/subsonic')
    m.put(QUEUE, ''.join(f'i=q{k}\tt=q{k}\tx=flac\tp=\n' for k in range(1022)).encode())
    r, th = add(m, track('t0', 't0'))
    expect(r == 0 and th and state(m, 'q0')[0] == DL['WAIT'] and state(m, 'q1021')[0] == DL['WAIT'], 'the rows the card kept wait again; an add starts the worker for all of them')
    r, _ = add(m, track('t1', 't1'))
    expect(r == 0, 'the queue holds 1024')
    r, _ = add(m, track('t2', 't2'))
    expect(r == SBA['QFULL'] and state(m, 't2')[0] == DL['NONE'] and 't2' not in queued(m), 'the 1025th: SBA_QFULL, nothing written')
    # a thread that cannot be made
    m = machine(thread_ok=False)
    r, th = add(m, track())
    expect(r == SBA['MEM'] and state(m)[0] == DL['NONE'] and not fn(m, 'sba_dl_busy'), 'no thread: SBA_MEM, not queued, not busy')
    # the card refuses the queue file
    m = machine(); m.fail.add(('open', QUEUE))
    r, th = add(m, track())
    shown = state(m)[0]
    calls = work(m, th)
    expect(r == 0 and shown == DL['WAIT'] and state(m)[0] == DL['NONE'] and failure(m) == (SBA['STORAGE'], 0) and 'curl_perform' not in [c[0] for c in calls] and not fn(m, 'sba_dl_busy'),
           f'a queue row the card does not take: the add is posted, the worker finds out, the track is not queued and the page is told SBA_STORAGE ({r}, {shown})')
    # a track without an id
    r, th = add(m, track(''))
    expect(r == SBA['PARSE'] and th is None, 'a track with no id is refused')


def cap_tests(ctx):
    """A full queue (1024) with messages in the box: what the UI thread answers by itself and what it leaves to the worker (patch/sbdl.c sbd_room). PERF only (stress scale): a queue file of 1024 rows is rewritten twice."""
    expect = ctx.expect
    if not PERF: return
    # a track that has its slot and a message in the box at once (asked twice; or the worker is at its row) is one track, not two
    m = machine(); m.curl_site = server(m)
    m.dirs.add('/mnt/mmc/.m1plus/subsonic')
    m.put(QUEUE, ''.join(f'i=q{k}\tt=q{k}\tx=flac\tp=\n' for k in range(1022)).encode())
    add(m, track('t0', 't0')); take(m)
    r0, _ = add(m, track('t0', 't0')); ra, _ = add(m, track('t1', 't1')); rb, _ = add(m, track('t1', 't1')); r2, _ = add(m, track('t2', 't2'))
    expect((r0, ra, rb, r2) == (0, 0, 0, SBA['QFULL']), f'1023 queued, one of them asked again: the 1024th still fits (also asked twice), the 1025th does not ({r0}, {ra}, {rb}, {r2})')
    # full, one cancelled and added again before the worker has taken the cancel: it needs no new place
    take(m)
    rc, _ = cancel(m, 'q5'); r5, _ = add(m, track('q5', 'q5'))
    expect((rc, r5) == (0, 0) and state(m, 'q5')[0] == DL['WAIT'], f'a full queue, a track cancelled and asked again at once: taken ({rc}, {r5})')
    take(m)
    expect(state(m, 'q5')[0] == DL['WAIT'] and state(m, 't1')[0] == DL['WAIT'] and failure(m) == (0, 0) and fn(m, 'sba_dl_pending') == 1024, 'and it waits, with the other 1023')
    # with a cancel in the box the UI thread cannot count: the add is posted and the worker says what did not fit
    cancel(m, 'q6'); r8, _ = add(m, track('t8', 't8')); r9, _ = add(m, track('t9', 't9'))
    take(m)
    expect((r8, r9) == (0, 0) and state(m, 't8')[0] == DL['WAIT'] and state(m, 't9')[0] == DL['NONE'] and failure(m) == (SBA['QFULL'], 0) and 't9' not in queued(m),
           f'one place freed, two tracks asked: the first has it, the second is refused by the worker (SBA_QFULL through sba_dl_failure) ({r8}, {r9})')


def transfer_tests(ctx):
    """One download: the request, the file, the manifest, progress, the generation."""
    expect = ctx.expect
    m = machine(); log = []
    m.curl_site = server(m, log=log)
    t = track()
    final = f'{MUSIC}/{name_of(t)}'
    states, gens = [], []

    def tick(url, sent, total):
        st, _, got, tot = state(m, inside=True)
        states.append((sent, st, got, tot)); gens.append(m.nested(PSYMS['sba_dl_gen']))
    # the callback runs before the payload's own, so a state read at call k shows call k-1's numbers
    site = m.curl_site
    m.curl_site = lambda url, o: dict(site(url, o), xfer=tick)
    r, th = add(m, t)
    calls = work(m, th)
    o = log[0][2]
    expect(o[10002].startswith('http://nd.example:4533/rest/download.view?u=alice&t=') and '&id=tr-1&' in o[10002] + '&' or '&id=tr-1' in o[10002], 'the request is the authenticated download.view of the track id')
    expect('secret' not in o[10002], 'the password is not in the URL')
    expect(not o.get(10007), 'no Range on a fresh download')
    expect(o.get(19) == 512 and o.get(20) == 45 and o.get(10065) == PCN.CA and o.get(64, 1) == 1 and o.get(81, 2) == 2, 'sbnet\'s stall limit (512 B/s for 45 s), CA bundle and verification are on')
    expect(64 not in o and 81 not in o and o[99] == 1 and o[52] == 1 and o[68] == 5 and o[181] == 3 and o[182] == 3 and o[45] == 1 and o[78] == 12 and o[10018].startswith("Groove/") and o.get(10102) is None,
           'the request is made by the shared layer (patch/net.c): verification left at libcurl\'s defaults, no signals, 5 hops to http(s), an HTTP error fails, the app\'s user agent, no Accept-Encoding')
    expect(m.fs.get(final) == DATA and f'{final}.part' not in m.fs, 'the file is complete under its name (<artist>/<album>/<nn> <title>.<suffix>) and the .part file is gone')
    expect(final == ALBUM_DIR + '/03 Song One.flac' and [c[1] for c in calls if c[0] == 'mkdir' and c[1].startswith(MUSIC)] == [MUSIC, MUSIC + '/An Artist', ALBUM_DIR],
           f'the artist and album folders are made for it ({final})')
    expect(('rename', f'{final}.part', final) in calls, 'finished by a rename of the .part file')
    seen = [s for s in states if s[1] == DL['ACTIVE']]
    expect(seen and seen[-1][3] == len(DATA) and all(s[2] <= s[0] for s in seen), 'while it runs the state is ACTIVE with the bytes got and the size the server gave')
    expect(len(set(gens)) > 10 and len(set(gens)) <= 60, f'the generation moves about every 2 % ({len(set(gens))} values over 1.3 MB)')
    st, code, got, total = state(m)
    expect((st, got, total) == (DL['DONE'], len(DATA), len(DATA)), 'afterwards DONE with the file size')
    expect(path_of(m) == final, 'sba_dl_path is the file')
    text = m.fs[IDX].decode()
    expect(text.startswith('M1PLUS-DL 1\n') and text.count('\n') == 2 and f'p={name_of(t)}' in text and f'w={len(DATA)}' in text, 'dl.idx has the head line and one row with the file name and size')
    expect(not [p for p in m.fs if p.endswith('.tmp')], 'no temp file is left')
    rows = listing(m)
    expect(rows == [t], f'sba_downloaded returns the whole track row ({rows})')
    # offline: a fresh start (the memory copy forgotten) reads the same
    fs, dirs = dict(m.fs), set(m.dirs)
    m = machine(); m.fs.update(fs); m.dirs.update(dirs)   # (a new machine: nothing of dl.idx is in memory)
    m.wifi = -1; guard(m, SBA['NOWIFI'])
    expect(state(m)[0] == DL['DONE'] and listing(m) == [t] and path_of(m) == final, 'with Wi-Fi off and a fresh read of dl.idx: still Downloaded, listed and playable')
    # the length unknown: the size is 0 until the end
    m = machine()
    st = []
    s0 = server(m)
    m.curl_site = lambda url, o: dict(s0(url, o), length=0, clen=-1, xfer=lambda u, s, tt: st.append(state(m, inside=True)[2:]))
    r, th = add(m, t); work(m, th)
    expect(st and all(x[1] == 0 for x in st[:-1]), 'a server that gives no length: total 0 (unknown) while it runs')
    expect(m.fs.get(final) == DATA, 'and the file is still complete')


def resume_tests(ctx):
    """A .part file is continued with a Range request; a server that ignores Range starts over."""
    expect = ctx.expect
    t = track()
    final = f'{MUSIC}/{name_of(t)}'
    m = machine(); log = []
    m.curl_site = server(m, log=log)
    m.put(f'{final}.part', DATA[:400000]); part_record(m, final)
    firsts = []
    s0 = m.curl_site
    m.curl_site = lambda url, o: dict(s0(url, o), xfer=lambda u, s, tt: firsts.append(state(m, inside=True)[2]) if len(firsts) < 3 else None)
    r, th = add(m, t); work(m, th)
    expect(log and log[0][1] == 400000 and log[0][2][10007] == '400000-', 'the request resumes at the size of the .part file (Range: 400000-)')
    expect(m.fs.get(final) == DATA, 'the finished file is the whole thing, no byte repeated or lost')
    expect(firsts[-1] >= 400000, f'progress counts the bytes already on the card ({firsts})')
    # the server answers 200 to the Range: the file starts again
    m = machine(); log = []
    m.curl_site = server(m, log=log, honour=False)
    m.put(f'{final}.part', DATA[:400000]); part_record(m, final)
    r, th = add(m, t); work(m, th)
    expect(len(log) == 2 and log[0][1] == 400000 and log[1][1] == 0 and m.fs.get(final) == DATA, 'a server that ignores Range (200): the request is repeated from the start and the file is whole')
    # a failure part-way keeps the .part for the next try
    m = machine()
    base = server(m)
    m.curl_site = lambda url, o: dict(base(url, o), body=DATA[:300000], partial=True, rc=28, code=200)
    r, th = add(m, t); work(m, th)
    st, code, _, _ = state(m)
    expect(st == DL['FAILED'] and code == SBA['NET'] and len(m.fs.get(f'{final}.part', b'')) == 300000 and final not in m.fs, 'a time-out after 300 KB: FAILED (network), the .part file kept')
    m.curl_site = server(m)
    r, th = add(m, t)
    expect(r == 0 and th and state(m)[0] == DL['WAIT'], 'asked again, a failed track is queued again (not stuck failed)')
    log = []
    m.curl_site = server(m, log=log); work(m, th)
    expect(log[0][1] == 300000 and m.fs.get(final) == DATA and state(m)[0] == DL['DONE'], 'and it continues at 300000')
    # a resume answered 503 (no body written) keeps the .part and its record; the next try resumes at the same offset
    m = machine()
    m.put(f'{final}.part', DATA[:400000]); part_record(m, final)
    rec = m.fs[f'{final}.part.etag']
    m.curl_site = lambda url, o: (reply_head(m, o, 503), dict(rc=22, code=503, body=b'', length=0))[1]
    r, th = add(m, t); work(m, th)
    expect(state(m)[0] == DL['FAILED'] and m.fs.get(f'{final}.part') == DATA[:400000] and m.fs.get(f'{final}.part.etag') == rec, 'a resume answered 503: FAILED, the .part and its record stay as they were')
    log = []
    m.curl_site = server(m, log=log)
    r, th = add(m, t); work(m, th)
    expect(log and log[0][1] == 400000 and m.fs.get(final) == DATA, 'the next attempt resumes at the same offset and finishes')


def validator_tests(ctx):
    """Safe resume: a Range only with a strong ETag recorded for this track (If-Range), a 206 accepted only for exactly the missing bytes with the same ETag, else the file starts again."""
    expect = ctx.expect
    t = track()
    final = f'{MUSIC}/{name_of(t)}'

    def run(setup=None, **kw):
        m = machine(); log = []
        m.curl_site = server(m, log=log, **kw)
        m.put(f'{final}.part', DATA[:400000])
        if setup: setup(m)
        r, th = add(m, t); work(m, th)
        return m, log

    m, log = run(lambda m: part_record(m, final))
    expect(log[0][1] == 400000 and log[0][2]['if_range'] == f'If-Range: {ETAG}' and m.fs.get(final) == DATA and f'{final}.part.etag' not in m.fs,
           f'a strong ETag on record: Range 400000- with If-Range {ETAG}, the file whole, the record gone ({[(x[1], x[2]["if_range"]) for x in log]})')
    expect(len(log) == 1, 'and one request is enough')
    m, log = run()
    expect(log[0][1] == 0 and log[0][2]['if_range'] is None and len(log) == 1 and m.fs.get(final) == DATA, 'a .part file with no record: no Range, the file starts again')
    m, log = run(lambda m: part_record(m, final, track_id='other'))
    expect(log[0][1] == 0 and m.fs.get(final) == DATA, 'a record for another track: no Range, the file starts again')
    m, log = run(lambda m: part_record(m, final, etag='W/"v1"'))
    expect(log[0][1] == 0 and m.fs.get(final) == DATA, 'a weak ETag in the record is not a validator: no Range')
    m, log = run(lambda m: part_record(m, final, etag='"v0"'))
    expect(len(log) == 2 and log[0][1] == 400000 and log[0][2]['if_range'] == 'If-Range: "v0"' and log[1][1] == 0 and m.fs.get(final) == DATA and f'{final}.part.etag' not in m.fs,
           'the file changed on the server (If-Range not matched, 200): asked again from the start, the file whole')
    # a 206 that does not fit the saved bytes starts the file again
    for msg, kw in (('another start', dict(bad_range=f'1000-{len(DATA) - 1}/{len(DATA)}')), ('an end short of the file', dict(bad_range=f'400000-{len(DATA) - 2}/{len(DATA)}')),
                    ('no total', dict(bad_range='400000-1299999/*')), ('another ETag', dict(range_etag='"v2"')), ('no ETag', dict(range_etag='W/"x"'))):
        m, log = run(lambda m: part_record(m, final), **kw)
        expect(len(log) == 2 and log[0][1] == 400000 and log[1][1] == 0 and m.fs.get(final) == DATA, f'a 206 with {msg}: not appended, asked again from the start, the file whole ({[x[1] for x in log]})')
    # a text type is never audio, whatever the status
    m, log = run(lambda m: part_record(m, final), ctype='text/html')
    st, code, _, _ = state(m)
    expect((st, code) == (DL['FAILED'], SBA['NOTAUDIO']) and final not in m.fs and f'{final}.part' not in m.fs and f'{final}.part.etag' not in m.fs, 'a resumed answer of text/html: FAILED (not audio), no file, no .part, no record')
    m, log = run(ctype='application/json; charset=utf-8')
    expect(state(m)[:2] == (DL['FAILED'], SBA['NOTAUDIO']) and final not in m.fs, 'application/json with a charset is text too')
    # the record is saved with the first body byte; a failure after it keeps the .part for a resume
    m = machine(); log = []
    base = server(m, log=log)
    m.curl_site = lambda url, o: dict(base(url, o), body=DATA[:300000], partial=True, rc=28, code=200)
    r, th = add(m, t); work(m, th)
    rec = m.fs.get(f'{final}.part.etag', b'')
    expect(len(m.fs.get(f'{final}.part', b'')) == 300000 and rec[:8] == b'SBRES1\0\0' and rec[8:8 + len(b'http://nd.example:4533\nalice\ntr-1')] == b'http://nd.example:4533\nalice\ntr-1' and rec[552:552 + 4] == b'"v1"',
           'a time-out after 300 KB: the .part file and a record (identity, ETag) are kept')
    m.curl_site = server(m, log=(log := []))
    r, th = add(m, t); work(m, th)
    expect(log[0][1] == 300000 and log[0][2]['if_range'] == f'If-Range: {ETAG}' and m.fs.get(final) == DATA, 'and the next try continues at 300000 under If-Range')
    # no usable ETag: nothing is kept after a failure
    for msg, etag in (('a weak ETag', 'W/"v1"'), ('no ETag', None), ('an unquoted ETag', 'v1')):
        m = machine()
        base = server(m, etag=etag)
        m.curl_site = lambda url, o: dict(base(url, o), body=DATA[:300000], partial=True, rc=28, code=200)
        r, th = add(m, t); work(m, th)
        expect(state(m)[:2] == (DL['FAILED'], SBA['NET']) and f'{final}.part' not in m.fs and f'{final}.part.etag' not in m.fs, f'{msg}: a failure part-way keeps no .part (it could not be resumed safely)')
    m = machine()
    m.curl_site = server(m, etag=None)
    r, th = add(m, t); work(m, th)
    expect(m.fs.get(final) == DATA, 'a server without ETags still delivers the whole file')
    # deleting the track removes its leftovers
    m = machine(); m.curl_site = server(m)
    r, th = add(m, t); work(m, th)
    m.put(f'{final}.part', b'x'); part_record(m, final)
    m.call(PSYMS['sba_dl_delete'], a0=m.cstr('tr-1'), count=1 << 40)
    expect(final not in m.fs and f'{final}.part' not in m.fs and f'{final}.part.etag' not in m.fs, 'Remove Download drops the .part file and its record too')


def report_tests(ctx):
    """The failure codes the card side and the server give, and sba_dl_failure (what a page is told once)."""
    expect = ctx.expect
    t = track()
    final = f'{MUSIC}/{name_of(t)}'

    m = machine(); m.curl_site = server(m); m.fail.add(('write', f'{final}.part'))
    r, th = add(m, t); work(m, th)
    expect(state(m)[:2] == (DL['FAILED'], SBA['WRITE']) and f'{final}.part' not in m.fs, 'a write the card refuses: FAILED, SBA_WRITE (not "storage" or "network"), no .part')
    expect(failure(m) == (SBA['WRITE'], 0) and failure(m)[0] == 0, 'sba_dl_failure tells it once, then nothing')
    m = machine(); m.curl_site = lambda url, o: (reply_head(m, o, 503), dict(rc=22, code=503, body=b'', length=0))[1]
    r, th = add(m, t); work(m, th)
    expect(failure(m) == (SBA['HTTP'], 503), 'an HTTP 503: SBA_HTTP with the status 503')
    m = machine(); m.curl_site = lambda url, o: (reply_head(m, o, 404), dict(rc=22, code=404, body=b'', length=0))[1]
    r, th = add(m, t); work(m, th)
    expect(failure(m) == (SBA['NOTFOUND'], 0), 'HTTP 404: SBA_NOTFOUND')
    m = machine(); m.curl_site = server(m, ctype='text/html')
    r, th = add(m, t); work(m, th)
    expect(failure(m)[0] == SBA['NOTAUDIO'], 'a page instead of the file: SBA_NOTAUDIO')
    m = machine(); m.curl_site = server(m, length=1000)   # (announced length that the body does not match)
    base = m.curl_site
    m.curl_site = lambda url, o: dict(base(url, o), body=DATA[:1000], length=len(DATA))
    r, th = add(m, t); work(m, th)
    expect(failure(m)[0] == SBA['NOTAUDIO'] and final not in m.fs, 'fewer bytes than announced, no error from libcurl: SBA_NOTAUDIO (an unreadable answer), nothing kept as the file')
    m = machine(); m.curl_site = server(m)
    r, th = add(m, t); work(m, th)
    expect(failure(m)[0] == 0, 'a download that worked leaves nothing to tell')
    m = machine(); m.curl_site = lambda url, o: dict(rc=7, code=0, body=b'', length=0)
    r, th = add(m, t); work(m, th)
    m.wall += 100
    expect(failure(m)[0] == 0, 'a failure nobody asked about for over 30 s is not news')


def failure_tests(ctx):
    """What goes wrong, and the words the page shows."""
    expect = ctx.expect
    t = track()
    final = f'{MUSIC}/{name_of(t)}'
    cases = (('HTTP 404', dict(rc=22, code=404, body=b''), 'NOTFOUND'), ('HTTP 401', dict(rc=22, code=401, body=b''), 'AUTH'), ('HTTP 500', dict(rc=22, code=500, body=b''), 'HTTP'),
             ('a refused certificate', dict(rc=60, code=0, body=b''), 'CERT'), ('no connection', dict(rc=7, code=0, body=b''), 'NET'),
             ('a web page', dict(ctype='text/html', code=200, body=b'<html>login</html>', rc=0), 'NOTAUDIO'),
             ('a JSON error answer', dict(ctype='application/json', code=200, body=b'{"subsonic-response":{"status":"failed"}}', rc=0), 'NOTAUDIO'))
    for msg, kw, want in cases:
        m = machine(); m.curl_site = lambda url, o, kw=kw: (reply_head(m, o, kw['code'], kw.get('ctype', 'audio/mpeg'), ETAG), {'chunk': 65536, 'ctype': 'audio/mpeg', 'length': len(kw['body']), **kw})[1]
        r, th = add(m, t); work(m, th)
        st, code, _, _ = state(m)
        expect((st, code) == (DL['FAILED'], SBA[want]) and final not in m.fs and f'{final}.part' not in m.fs, f'{msg}: FAILED with SBA_{want}, no file and no .part')
    m = machine(); m.curl_site = server(m)
    guard(m, 0)
    r, th = add(m, t)
    guard(m, SBA['NOWIFI'])
    calls = work(m, th)
    expect(state(m)[:2] == (DL['FAILED'], SBA['NOWIFI']) and 'curl_perform' not in [c[0] for c in calls], 'Wi-Fi lost before the worker got to it: FAILED with the guard\'s words, no request')
    expect(queued(m) == ['tr-1'] and not fn(m, 'sba_dl_busy'), 'its row stays on the card for a later start')
    m = machine(); m.curl_site = server(m)
    r, th = add(m, t)
    m.free_mb = 20
    calls = work(m, th)
    expect(state(m)[:2] == (DL['FAILED'], SBA['CARDFULL']) and 'curl_perform' not in [c[0] for c in calls], 'the card filled up before the worker started: FAILED, SBA_CARDFULL, no request')
    # the card full during the transfer (sbnet\'s 32 MB floor stops the write)
    m = machine(); base = server(m)
    m.curl_site = lambda url, o: dict(base(url, o), rc=23, body=DATA[:100000], partial=True)
    r, th = add(m, t)
    m.free_mb = 1024

    def low(*_):
        m.free_mb = 20
    m.curl_site = lambda url, o: (low(), dict(base(url, o), rc=23, body=DATA[:100000], partial=True))[1]
    work(m, th)
    expect(state(m)[:2] == (DL['FAILED'], SBA['CARDFULL']), 'a write refused with the card under its reserve: SBA_CARDFULL')
    # the failed row stays until it is cancelled
    m = machine(); m.curl_site = lambda url, o: dict(rc=22, code=404, body=b'', length=0)
    r, th = add(m, t); work(m, th)
    expect(state(m)[0] == DL['FAILED'], 'a failure stays visible')
    cancel(m, 'tr-1')
    expect(state(m)[0] == DL['NONE'], 'sba_dl_cancel clears a failed entry')


def cancel_in(m, i):
    m.nested(PSYMS['sba_dl_cancel'], m.cstr(i))


def add_in(m, t):
    buf = m.alloc(SIZE); m.u.mem_write(buf, pack(t))
    return m.nested(PSYMS['sba_dl_add'], buf)


def sweep_runner():
    """The page's actions at every step of the download worker (as pcdl/sweep_tests does for the episode queue). Two tracks are asked for; the first transfer of tr-1 breaks in the middle
    (the worker stops there and the queue waits), then the page resumes, as it does when the network is back. A run's steps are the worker's card calls of DM.STEP_CALLS
    and the transfer-info calls of its transfers (the message box's spin lock is inline and held over no call, so every such place is outside it); sweep_tests runs it for every step with each
    action there, sweep_pair_tests for pairs of steps with one action at each. An action is the UI thread's whole call (sba_dl_add, _cancel, _cancel_all, _resume, _delete of tr-1); while the worker holds
    the file lock (sbd.mf) a Delete is left out, since the UI thread would wait there for the lock (the later steps are that case). Nothing is said about how a run goes: only what must hold
    when the worker has stopped for the fault (the card's queue is the memory's) and when it has ended after the resume. Returns run(plan)
    -> (the steps' kinds, the actions done, why the end is wrong or None); plan is {step: the actions there}."""
    T = {'tr-1': track(), 'tr-2': track('tr-2', 'Song Two')}
    F = {i: f'{MUSIC}/{name_of(t)}' for i, t in T.items()}
    CH, MF, HEAD = 524288, PSYMS['sbd'] + 24, PSYMS['sbd'] + 8   # (patch/sbdl.c sbd: job {lock, busy, head, tail}, all {next, op}, mf)

    def on_card(m):
        """The tracks dlq.idx holds: the last line of a track counts (a row, or a cancel's "-=<id>")."""
        ids = {}
        for line in m.fs.get(QUEUE, b'').decode().split('\n'):
            if line.startswith('i='): ids[line.split('\t')[0][2:]] = True
            elif line.startswith('-='): ids[line[2:]] = False
        return sorted(i for i, v in ids.items() if v)

    def run(plan):
        m = machine(); good = server(m, chunk=CH)
        st = dict(busy=True, kinds=[], done=[], broke=False, ret=0, last={i: 'add' for i in T}, was_done=False, after={i: [0, 0] for i in T})   # after: the requests started and the transfer-info calls made for a track since the last action on it

        def act(name):
            if name == 'delete' and m.word(MF): return
            if name == 'cancel': cancel_in(m, 'tr-1')
            elif name == 'all': m.nested(PSYMS['sba_dl_cancel_all'])
            elif name == 'resume': m.nested(PSYMS['sba_dl_resume'])
            elif name == 'add': st['ret'] = st['ret'] or add_in(m, T['tr-1'])
            else:
                st['was_done'] = state(m, inside=True)[0] == DL['DONE']
                m.nested(PSYMS['sba_dl_delete'], m.cstr('tr-1'))
            if name != 'resume':
                for i in (T if name == 'all' else ('tr-1',)): st['last'][i], st['after'][i] = 'cancel' if name == 'all' else name, [0, 0]
            st['done'].append(name)

        def tick(kind):
            if st['busy']: return   # (a step of the action itself, or of the test's own calls)
            i = len(st['kinds']); st['kinds'].append(kind + ('+mf' if m.word(MF) else ''))
            st['busy'] = True
            for name in plan.get(i, ()): act(name)
            st['busy'] = False

        def site(url, o):
            tid = url.split('id=')[1].split('&')[0]

            def xfer(*a):   # (the step first: a cancel made at this call is taken by it, so the call counts after the cancel; the counters are looked up each time, an action replaces them)
                tick('xfer')
                st['after'][tid][1] += 1
            st['after'][tid][0] += 1
            out = dict(good(url, o), xfer=xfer)
            if 'id=tr-1' in url and not st['broke']:
                st['broke'] = True
                out.update(rc=28, partial=True, body=out['body'][:2 * CH])
            return out
        m.curl_site = site
        m.on_step = tick
        r, th = add(m, T['tr-1']); add(m, T['tr-2'])
        why = None

        def drive(th):
            while th:
                st['busy'] = False
                m.thread = None
                work(m, th)
                st['busy'] = True
                th = m.thread
        drive(th)
        # the worker has stopped (at the fault, or with nothing left): what waits on the card is what waits in memory, and a restart would find the same
        mem = sorted(i for i in T if state(m, i)[0] in (DL['WAIT'], DL['FAILED']))
        if m.word(HEAD) or fn(m, 'sba_dl_busy') or m.word(MF): why = 'at the stop: a message, a worker or the file lock is left'
        elif on_card(m) != mem or fn(m, 'sba_dl_pending') != len(mem): why = f'at the stop: the card\'s queue {on_card(m)} is not the memory\'s {mem} ({fn(m, "sba_dl_pending")} pending)'
        elif not plan and sorted(t['id'] for t in waiting(reboot(m))) != mem: why = f'at the stop: a restart would queue {[t["id"] for t in waiting(reboot(m))]}, not {mem}'   # (the plain run only: on_card reads the file as the loader does, persist_tests)
        left = [i for i in mem if st['last'][i] != 'add']
        if not why and left: why = f'at the stop: {left} still wait after a cancel'
        for _ in range(3):   # the network is back: the page resumes (a second time when an action left a track stopped behind the first resume)
            n, th = resume(m)
            if not th: break
            drive(th)
        m.on_step = None
        idx = m.fs.get(IDX, b'').decode()
        for i in T:
            if why: break
            file, part, s, last = m.fs.get(F[i]), m.fs.get(F[i] + '.part'), state(m, i)[0], st['last'][i]
            if s not in (DL['NONE'], DL['DONE']): why = f'{i} is left in the queue (state {s})'
            elif file is not None and file != DATA: why = f'the file of {i} is not the track ({len(file)} bytes)'
            elif part is not None and (file is not None or not DATA.startswith(part)): why = f'the .part of {i} is not a start of the track, or is beside the file ({len(part)} bytes)'
            elif (file is not None) != (f'i={i}\t' in idx) or (file is not None) != (s == DL['DONE']): why = f'{i}: file {file is not None}, manifest row {f"i={i}" in idx}, state {s}'
            elif last == 'add' and file is None: why = f'{i} was asked for last and is not downloaded'
            elif last == 'delete' and st['was_done'] and file is not None: why = f'{i} was deleted when it was downloaded and is on the card'
            elif last != 'add' and st['after'][i][1] and file is not None: why = f'{i} is downloaded though a transfer-info call of its transfer came after its cancel'
            elif last != 'add' and (st['after'][i][0] > 1 or st['after'][i][1] > 1):   # (the one call is the one that takes the cancel and stops the transfer, the one request that of a track taken up
                why = f'{i} went on after its cancel ({st["after"][i][0]} requests, {st["after"][i][1]} transfer-info calls)'   # before the cancel, stopped at its first call with no byte; a file whose last call was before the cancel is done)
        if why: pass
        elif m.word(HEAD) or fn(m, 'sba_dl_busy') or m.word(MF): why = 'a message, a worker or the file lock is left'
        elif QUEUE in m.fs or fn(m, 'sba_dl_pending'): why = f'the queue is not empty ({on_card(m)}, {fn(m, "sba_dl_pending")} pending)'
        elif st['ret']: why = f'an add failed ({st["ret"]})'
        elif failure(m)[0] not in (0, SBA['NET']): why = 'a failure other than the broken transfer\'s is kept'
        return st['kinds'], st['done'], why
    return run


SWEEP_ONE = (('cancel',), ('all',), ('delete',), ('cancel', 'add'), ('all', 'add'), ('cancel', 'add', 'cancel'))
SWEEP_TWO = (('cancel', 'add'), ('all', 'add'), ('add', 'delete'))
SWEEP_HOLDS = ('nothing is left in the box or the queue, a file is whole and has its manifest row or is not there, a .part is a start of the file, the card\'s queue is the memory\'s at the stop, '
               'the track asked for last is downloaded, one deleted when downloaded is gone, one cancelled last does not wait at the stop, and gets no byte after the transfer-info call that takes the cancel')


def collision_tests(ctx):
    """A file on the card is never overwritten."""
    expect = ctx.expect
    t = track()
    final = f'{MUSIC}/{name_of(t)}'
    # the file is there but the manifest does not know it: adopted as it is, nothing fetched
    m = machine(); m.curl_site = server(m)
    m.put(final, b'mine, from an earlier run')
    r, th = add(m, t)
    calls = work(m, th)
    expect(m.fs[final] == b'mine, from an earlier run' and 'curl_perform' not in [c[0] for c in calls], 'an existing file of that name is kept and not fetched again')
    st, _, got, total = state(m)
    expect(st == DL['DONE'] and path_of(m) == final and f'w={len(b"mine, from an earlier run")}' in m.fs[IDX].decode(), 'it becomes the track\'s download (manifest row with its real size)')
    # the name belongs to another track in the manifest: a numbered name
    m = machine(); log = []; m.curl_site = server(m, log=log)
    row = (f'i=other-id\tt=Song One\tx=flac\tw=5\tp={name_of(t)}\n').encode()
    m.put(IDX, b'M1PLUS-DL 1\n' + row); m.put(final, b'other')
    m.dirs.add('/mnt/mmc/.m1plus/subsonic')
    r, th = add(m, t); work(m, th)
    alt = f'{MUSIC}/{name_of(t, 1)}'
    expect(m.fs[final] == b'other' and m.fs.get(alt) == DATA and len(log) == 1, 'a file of that name owned by another track is not touched: the download gets "(2)"')
    expect(path_of(m) == alt and path_of(m, 'other-id') == final, 'each track has its own file')
    expect(sorted(r['id'] for r in listing(m)) == ['other-id', 'tr-1'], 'both are listed')
    # the card folds the case of names: a name another track owns in other letters is the same file, never taken (and never adopted: the mock card, like a Linux one, has no such file)
    m = machine(); log = []; m.curl_site = server(m, log=log)
    row = (f'i=other-id\tt=SONG ONE\tx=flac\tw=5\tp={name_of(t).upper()}\n').encode()
    m.put(IDX, b'M1PLUS-DL 1\n' + row); m.put(f'{MUSIC}/{name_of(t).upper()}', b'other')
    m.dirs.add('/mnt/mmc/.m1plus/subsonic')
    r, th = add(m, t); work(m, th)
    expect(path_of(m) == alt and m.fs.get(alt) == DATA and final not in m.fs and len(log) == 1, f'a name that differs only in case from another track\'s file: the download gets "(2)" ({path_of(m)})')
    expect(m.call(PSYMS['sba_dl_delete'], a0=m.cstr('tr-1'), count=20000000) == 0 and m.fs.get(f'{MUSIC}/{name_of(t).upper()}') == b'other', 'and removing it leaves the other track\'s file')
    # a card that folds the case of every script (exFAT's own table): a name that differs from another track's in the case of a letter outside ASCII IS that track's file; the card says so
    # (one inode) and the names do not
    cafe, CAFE = track('c1', 'Café'), track('c2', 'CAFÉ')
    m = machine(); m.nocase = True; log = []; m.curl_site = server(m, log=log)
    r, th = add(m, cafe); work(m, th)
    r, th = add(m, CAFE); work(m, th)
    p1, p2 = path_of(m, 'c1'), path_of(m, 'c2')
    expect(p1 and p2 and p1.casefold() != p2.casefold() and len(log) == 2 and m.fs.get(p1) == DATA and m.fs.get(p2) == DATA, f'two titles that differ in the case of a letter outside ASCII: two files, two downloads ({p1}, {p2})')
    expect(m.call(PSYMS['sba_dl_delete'], a0=m.cstr('c2'), count=20000000) == 0 and m.fs.get(p1) == DATA and path_of(m, 'c1') == p1, 'removing the second leaves the first one\'s file')
    # the same card, a file the manifest does not know and nobody else's: still adopted (in whatever case it is on the card)
    m = machine(); m.nocase = True; m.curl_site = server(m)
    shout = final.rsplit('/', 1)[0] + '/' + final.rsplit('/', 1)[1].upper()
    m.put(shout, b'mine, from an earlier run')
    r, th = add(m, t); calls = work(m, th)
    expect(state(m)[0] == DL['DONE'] and 'curl_perform' not in [c[0] for c in calls] and m.fs.get(shout) == b'mine, from an earlier run', 'a file of nobody else is adopted on such a card too')
    # characters that cannot be in a name
    m = machine(); m.curl_site = server(m)
    odd = track('x1', 'AC/DC: Back "in" <Black>?')
    r, th = add(m, odd); work(m, th)
    p = path_of(m, 'x1')
    expect(p == ALBUM_DIR + '/03 AC_DC_ Back _in_ _Black__.flac', f'unsafe characters in a title become underscores ({p})')


def scan_tests(ctx):
    """Stock's library learns the downloads: one scan of an album's folder when the worker leaves it or ends."""
    expect = ctx.expect
    m = machine(); m.curl_site = server(m)
    d = track('dsd-1', 'Big DSD', suffix='dsf')
    r, th = add(m, d); work(m, th)
    expect(m.scans == ((ALBUM_DIR, 0),) and state(m, 'dsd-1')[0] == DL['DONE'], f'after a download stock scans the album\'s folder (drop 0: nothing is removed from the library) ({m.scans})')
    r, th = add(m, track()); work(m, th)
    expect(len(m.scans) == 2, 'a FLAC download scans too')
    m = machine(); m.curl_site = server(m)
    other = dict(track('o1', 'Else'), album='Other Album')
    r, th = add(m, track()); add(m, track('tr-2', 'Song Two')); add(m, other); add(m, dict(track('o2', 'More'), album='Other Album'))
    work(m, th)
    expect(m.scans == ((ALBUM_DIR, 0), (MUSIC + '/An Artist/Other Album', 0)), f'four tracks of two albums: each folder is scanned once, when its last track is there ({m.scans})')
    m = machine(); m.curl_site = lambda url, o: dict(rc=22, code=404, body=b'', length=0)
    r, th = add(m, d); work(m, th)
    expect(m.scans == (), 'a failed download does not scan')
    # the worker stops (Wi-Fi lost): what is on the card by then is scanned
    m = machine(); m.curl_site = server(m)
    r, th = add(m, track()); add(m, track('tr-2', 'Song Two'))
    site = m.curl_site
    m.curl_site = lambda url, o: (setattr(m, 'wifi', -1), site(url, o))[1]
    work(m, th)
    expect(m.scans == ((ALBUM_DIR, 0),) and state(m)[0] == DL['DONE'] and state(m, 'tr-2')[:2] == (DL['FAILED'], SBA['NOWIFI']), 'a queue that stops half-way scans the folder of what arrived')


def layout_tests(ctx):
    """The file of a track: <artist>/<album>/<nn> <title>.<suffix>, the artist being the album's."""
    expect = ctx.expect

    def got(t, seed=None):
        m = machine(); m.curl_site = server(m)
        if seed: seed(m)
        r, th = add(m, t); work(m, th)
        p = path_of(m, t['id'])
        return p[len(MUSIC) + 1:] if p and m.fs.get(p) == DATA else p

    expect(got(track()) == 'An Artist/An Album/03 Song One.flac', 'artist, album, the two-digit track number and the title')
    expect(got(dict(track(), disc=2)) == 'An Artist/An Album/2-03 Song One.flac', 'a second disc carries its number')
    expect(got(dict(track(), track=0)) == 'An Artist/An Album/Song One.flac', 'no track number: the title alone')
    expect(got(dict(track(), track=112)) == 'An Artist/An Album/112 Song One.flac', 'a three-digit track number')
    expect(got(dict(track(), artist='', album='', title='')) == 'Unknown Artist/Unknown Album/03 Track.flac', 'empty tags have stand-in names')
    expect(got(dict(track(), artist='  AC/DC ', album='...And Justice.', title='What?')) == 'AC_DC/_..And Justice/03 What_.flac',
           'no slash, no leading dot, no leading or trailing space and no trailing dot in a folder name')
    long = got(dict(track(), artist='\u6b4c' * 40, album='B' * 90, title='T' * 150))
    a, b, c = long.encode('latin-1').decode().split('/')   # (read_cstr shows bytes as latin-1 characters)
    expect(a == '\u6b4c' * 21 and b == 'B' * 64 and c == '03 ' + 'T' * 100 + '.flac', f'long names are cut (64 bytes a folder, 100 the title) at a character ({len(a.encode())}, {len(b)}, {len(c)})')
    albums = lambda m: SA.seed(m, '/mnt/mmc/.m1plus/subsonic/albums.idx', 'album', [dict(id='zz', name='Else', artist='Nobody'), dict(id='al-1', name='An Album', artist='Various Artists')])
    expect(got(dict(track(), artist='Guest feat. Someone'), albums) == 'Various Artists/An Album/03 Song One.flac', 'the folder is the ALBUM\'s artist when the cache knows the album (a compilation stays together)')
    expect(got(dict(track(), album_id='nope'), albums) == 'An Artist/An Album/03 Song One.flac', 'an album the cache does not have: the track\'s artist')


def qlast_tests(ctx):
    """The queue file is a log: the last row of a track is the track's. A row before a cancel's line that a failed rewrite left behind is never the one downloaded or kept."""
    expect = ctx.expect
    m = machine(); m.curl_site = server(m)
    m.dirs.add('/mnt/mmc/.m1plus/subsonic')
    m.put(QUEUE, b'i=k1\tt=Old Title\tx=flac\tp=\n-=k1\ni=k2\tt=Two\tx=flac\tp=\n')
    expect(state(m, 'k1')[0] == DL['NONE'] and state(m, 'k2')[0] == DL['WAIT'], 'a row, its cancel and another row on the card: only the other track waits')
    r, th = add(m, track('k1', 'New Title'))
    cancel(m, 'k2'); take(m)
    text = m.fs.get(QUEUE, b'').decode()
    expect(r == 0 and text.count('i=k1\t') == 1 and 'New Title' in text and 'Old Title' not in text and '-=' not in text and 'k2' not in text,
           f'added again with another title, then a rewrite: the file holds the new row alone ({text!r})')
    m.put(QUEUE, b'i=k1\tt=Old Title\tx=flac\tp=\n-=k1\n' + m.fs[QUEUE])   # (as a failed rewrite would have left it)
    work(m, th)
    p = path_of(m, 'k1')
    expect(p and p.endswith('New Title.flac'), f'the worker downloads the track as its last row says ({p})')


def manifest_tests(ctx):
    """dl.idx: replaced whole, tolerant of bad lines, rows with tabs and odd text."""
    expect = ctx.expect
    t = track(title='Tab\tand\nline')
    m = machine(); m.curl_site = server(m)
    r, th = add(m, t); work(m, th)
    rows = listing(m)
    expect(len(rows) == 1 and rows[0]['title'] == 'Tab and line' and rows[0]['artist'] == 'An Artist', 'a tab or newline in a title is a space in the manifest (the row stays one line)')
    expect(IDX + '.tmp' not in m.fs and IDX in m.fs, 'the manifest is replaced through a temp file')
    # bad lines are skipped
    m = machine()
    m.dirs.add('/mnt/mmc/.m1plus/subsonic')
    good = track('g1', 'Good')
    gf = name_of(good)
    bad = ('../../etc/passwd', 'A/../../x.flac', '/etc/passwd', 'A//x.flac', 'A/.hidden/x.flac', '.x.flac', 'A/B/', 'A\\x.flac')
    m.put(IDX, ('M1PLUS-DL 1\n' 'garbage\n' 'i=\n' 'i=noPath\tt=x\n' + ''.join(f'i=esc{k}\tt=x\tp={b}\n' for k, b in enumerate(bad)) + f'i=g1\tt=Good\tx=flac\tp={gf}\tw=3\n' '\n').encode())
    m.put(f'{MUSIC}/{gf}', b'abc'); m.put('/etc/passwd', b'x'); m.put(MUSIC + '/A/x.flac', b'x'); m.put('/mnt/mmc/x.flac', b'x'); m.put(MUSIC + '/.x.flac', b'x'); m.put(MUSIC + '/A/.hidden/x.flac', b'x')
    expect([r['id'] for r in listing(m)] == ['g1'], 'lines with no id, no file name or a path out of the folder (.., an absolute path, an empty or hidden part, a backslash) are skipped')
    expect(all(state(m, f'esc{k}')[0] == DL['NONE'] for k in range(len(bad))) and state(m, 'g1')[0] == DL['DONE'], 'and are not Downloaded')
    # another download keeps the earlier rows and replaces an older row of the same track
    m.curl_site = server(m)
    r, th = add(m, track('t9', 'Nine')); work(m, th)
    ids = [r['id'] for r in listing(m)]
    expect(ids == ['g1', 't9'], f'a new download is appended to the manifest ({ids})')
    # unreadable / absent manifest
    m = machine()
    expect(listing(m) == [] and state(m)[0] == DL['NONE'], 'no manifest: nothing downloaded')
    m.put(IDX, b'\xff\xfe\x00\x01')
    expect(listing(m) == [], 'a binary file is not a manifest')
    # a manifest over the size cap is not overwritten by the next edit
    m = machine()
    m.dirs.add('/mnt/mmc/.m1plus/subsonic')
    big = b'M1PLUS-DL 1\n' + b'x' * (4 * 1024 * 1024 + 16)
    m.put(IDX, big); m.curl_site = server(m)
    r, th = add(m, track('t9', 'Nine')); work(m, th)
    expect(m.fs.get(IDX) == big, 'an oversized manifest is kept, not replaced by one row')


SECTIONS = [queue_tests, cap_tests, transfer_tests, resume_tests, validator_tests, failure_tests, report_tests, collision_tests, scan_tests, layout_tests, qlast_tests, manifest_tests]
