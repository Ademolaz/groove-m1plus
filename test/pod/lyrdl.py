"""Download Lyrics (patch/lyrdl.c, docs/modules/lyrdl.md): the page's rows and setting file, a run over a made-up library (synced lyrics first, plain as the fallback, an existing .lrc never
replaced or asked for, Unknown artists and CUE tracks left out, the exact request with the length TagLib reads, a 404 and an instrumental in the not-found list, which the next run skips and Retry Not
Found clears), the busy answer's waits and its end, a network failure, Stop, the guards, and Auto Download from Home after a library update."""
import json
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)
import pod_pages as P

PCS = sibling('pcsearch')
PCN, fn = PCS.PCN, PCS.fn
PN = dict(PCN.PN, CANCELLED=12, OVERLOAD=18)
LRCLIB = 'https://lrclib.net/api/get?'
MISS, STAMP, LIBUPD, AUTO = '/mnt/mmc/.m1plus/lyrics-missing', '/mnt/mmc/.m1plus/lyrics-auto-done', '/mnt/mmc/.m1plus/library-updated', '/mnt/data/m1plus/lyrics-auto'
SYNCED, PLAIN = '[00:01.00] first line\n[00:05.00] second line', 'first line\nsecond line'


def L(p): return p.encode('utf-8').decode('latin-1')   # a path as the machine's file tables hold it (bytes as latin-1)


def enc(s):
    from urllib.parse import quote
    return quote(s, safe='-_.~')


def record(title, artist, album, secs, synced=SYNCED, plain=PLAIN, instrumental=False):
    return json.dumps({'id': 1, 'trackName': title, 'artistName': artist, 'albumName': album, 'duration': secs, 'instrumental': instrumental,
                       'plainLyrics': plain, 'syncedLyrics': synced}).encode()


class Site:
    """LRCLIB's get: the answer for each title (a dict: a body or a failure), every request logged."""
    def __init__(self, answers): self.answers, self.urls = answers, []

    def __call__(self, url, o):
        self.urls.append(url)
        for title, r in self.answers.items():
            if f'track_name={enc(title)}&' in url: return r() if callable(r) else r
        return {'rc': 22, 'code': 404}


SONGS = [   # (path, title, artist, album, seconds)
    ('/mnt/mmc/m/a/01 Karma Police.flac', 'Karma Police', 'Radiohead', 'OK Computer & Co', 261),
    ('/mnt/mmc/m/a/02 Lucky.flac', 'Lucky', 'Radiohead', 'OK Computer & Co', 259),
    ('/mnt/mmc/m/b/song.mp3', 'Has One', 'Someone', 'Album', 200),
    ('/mnt/mmc/m/b/UPPER.mp3', 'Has Upper', 'Someone', 'Album', 200),
    ('/mnt/mmc/m/c/x.flac', 'No Artist', 'Unknown', 'Album', 100),
    ('/mnt/mmc/m/d/gone.flac', 'Nowhere', 'Nobody', 'Unknown', 180),
    ('/mnt/mmc/m/d/inst.flac', 'Instrumental', 'Band', 'Album', 300),
    ('/mnt/mmc/m/d/other.flac', 'Other Cut', 'Band', 'Album', 300),
    ('/mnt/mmc/m/e/晴天.flac', '晴天', '周杰倫', '葉惠美', 269),
]


def answers():
    return {
        'Karma Police': {'body': record('Karma Police', 'Radiohead', 'OK Computer', 261)},
        'Lucky': {'body': record('Lucky', 'Radiohead', 'OK Computer', 259, synced=None)},
        'Instrumental': {'body': record('Instrumental', 'Band', 'Album', 300, synced=None, plain=None, instrumental=True)},
        'Other Cut': {'body': record('Other Cut', 'Band', 'Album', 330)},   # another recording: 30 s longer
        '晴天': {'body': record('晴天', '周杰倫', '葉惠美', 269)},
    }


def machine(site, songs=SONGS):
    m = PCS.machine(site=site)
    m.dirs.update({'/mnt/mmc/m', '/mnt/data/m1plus'})
    m.showlist = [m.record(path=p, title=t, artist=a, album=al, name=p.rsplit('/', 1)[1], rid=i + 1) for i, (p, t, a, al, _) in enumerate(songs)]
    m.durations = {L(p): s for p, _, _, _, s in songs}
    for p, *_ in songs: m.present.add(L(p))
    m.put('/mnt/mmc/m/b/song.lrc', b'mine')
    m.put('/mnt/mmc/m/b/UPPER.LRC', b'MINE')
    return m


def text(m, name):
    buf = m.alloc(64)
    fn(m, name, buf, 64)
    return m.read_cstr(buf).encode('latin-1').decode('utf-8')


def key(m, path): return fn(m, 'dur_key', m.cstr(path)) & 0xffffffff


def run_once(m, auto=False):
    """A run from the page's row (or Home's timer): the copy ticks, then the worker to its end, then the page's poll. The worker's thread, or None."""
    m.thread = None
    if auto: fired(m, 'ld_on_home')
    else: fn(m, 'lyrdl_run')
    for _ in range(50):
        if fn(m, 'lyrdl_running') == 0 or m.thread: break
        fired(m, 'ld_on_copy')
    th = m.thread
    if th: PCN.work(m, th)
    fired(m, 'ld_on_poll')
    return th


def page_tests(ctx):
    expect = ctx.expect
    pg = P.LYRDL_PAGE
    labels = [r.label for r in pg.rows]
    expect(labels == ['Status', 'Saved', 'Not Found', 'Download Missing Lyrics', 'Auto Download', 'Retry Not Found'], f'the rows: {labels}')
    expect([r.arg for r in pg.rows[:3]] == [P.INFO_LDSTATUS, P.INFO_LDSAVED, P.INFO_LDMISS] and len({P.INFO_LDSTATUS, P.INFO_LDSAVED, P.INFO_LDMISS, P.INFO_CRSTATUS}) == 4,
           'three info rows of their own kinds')
    expect(P.ACT_LDRUN in P.ACTION_ACTIONS and P.ACT_LDRETRY in P.ACTION_ACTIONS and P.ACT_LDAUTO in P.SWITCH_ACTIONS and {P.ACT_LDRUN, P.ACT_LDAUTO, P.ACT_LDRETRY} <= set(P.NOGLYPH_ACTIONS),
           'Download and Retry act in place, Auto Download is a switch; no glyphs')
    lib = [(r.label, r.action, r.arg) for r in P.REXTRAS_PAGE.rows][:1]
    expect(lib == [('Download Lyrics', P.ACT_PAGE, P.LYRDL_PAGE_INDEX)] and 'Download Lyrics' not in [r.label for r in P.LIBRARY_PAGE.rows],
           f'the Retro redesign: Download Lyrics is the first row of Home > Extras, no longer on Settings > Library ({lib})')
    expect('lyrics-auto' in P.SETTING_FILES and P.PAGE_ORDER[-5] == 'm1plus_lyrdl', 'its setting is a Settings Files row; the page is last in PAGE_ORDER before the four Retro redesign pages')
    m = machine(Site({}))
    expect(fn(m, 'lyrdl_auto') == 0, 'Auto Download is off by default')
    expect(fn(m, 'lyrdl_auto_toggle') == 1 and m.fs.get(AUTO, b'').strip() == b'1' and fn(m, 'lyrdl_auto') == 1, 'the switch saves 1')
    expect(fn(m, 'lyrdl_auto_toggle') == 0 and m.fs.get(AUTO, b'').strip() == b'0' and fn(m, 'lyrdl_auto') == 0, '... and 0')
    expect(text(m, 'lyrdl_status_text') == 'Ready' and text(m, 'lyrdl_saved_text') == '' and text(m, 'lyrdl_missing_text') == '0', 'before a run: Ready, no Saved, 0 not found')


def run_tests(ctx):
    expect = ctx.expect
    site = Site(answers())
    m = machine(site)
    th = run_once(m)
    expect(th and th[0] == PSYMS['ld_main'], 'the run is one worker in the network job slot')
    want = {
        '/mnt/mmc/m/a/01 Karma Police.lrc': SYNCED,
        '/mnt/mmc/m/a/02 Lucky.lrc': PLAIN,
        '/mnt/mmc/m/e/晴天.lrc': SYNCED,
    }
    for p, t in want.items():
        expect(m.fs.get(L(p), b'').decode('utf-8') == t, f'{p}: {"synced" if t == SYNCED else "plain (no synced)"} lyrics saved ({m.fs.get(p)!r})')
    expect(m.fs['/mnt/mmc/m/b/song.lrc'] == b'mine' and m.fs['/mnt/mmc/m/b/UPPER.LRC'] == b'MINE' and '/mnt/mmc/m/b/UPPER.lrc' not in m.fs, 'an existing .lrc or .LRC is never replaced, and no second file is made')
    asked = [u.split('track_name=')[1].split('&')[0] for u in site.urls]
    expect(asked == [enc(t) for t in ('Karma Police', 'Lucky', 'Nowhere', 'Instrumental', 'Other Cut', '晴天')], f'asked once each: not the songs with lyrics, not an Unknown artist ({asked})')
    expect(site.urls[0] == LRCLIB + 'track_name=Karma%20Police&artist_name=Radiohead&album_name=OK%20Computer%20%26%20Co&duration=261', f'the exact request with the length TagLib reads: {site.urls[0]}')
    expect('album_name' not in site.urls[2] and site.urls[2].endswith('&duration=180'), f'an Unknown album is not sent: {site.urls[2]}')
    expect(site.urls[5:] == [LRCLIB + 'track_name=%E6%99%B4%E5%A4%A9&artist_name=%E5%91%A8%E6%9D%B0%E5%80%AB&album_name=%E8%91%89%E6%83%A0%E7%BE%8E&duration=269'], f'UTF-8 escaped: {site.urls[5:]}')
    for p in ('/mnt/mmc/m/d/gone.lrc', '/mnt/mmc/m/d/inst.lrc', '/mnt/mmc/m/d/other.lrc', '/mnt/mmc/m/c/x.lrc'): expect(p not in m.fs, f'{p}: nothing saved')
    miss = m.fs.get(MISS, b'').decode()
    keys = [f'{key(m, p):08x}' for p in ('/mnt/mmc/m/d/gone.flac', '/mnt/mmc/m/d/inst.flac', '/mnt/mmc/m/d/other.flac')]
    expect(miss == ''.join(k + '\n' for k in keys), f'the 404, the instrumental and the other recording are listed, one hex key a line ({miss!r})')
    expect(text(m, 'lyrdl_status_text') == 'Done' and text(m, 'lyrdl_saved_text') == '3' and text(m, 'lyrdl_missing_text') == '3', 'Done, 3 saved, 3 not found')
    expect(fn(m, 'pn_job_busy') == 0, 'the slot is free again')
    # the second run asks nobody: every song has lyrics or is listed
    site.urls.clear()
    run_once(m)
    expect(site.urls == [] and text(m, 'lyrdl_status_text') == 'Done' and text(m, 'lyrdl_saved_text') == '0', f'a second run asks nothing ({site.urls})')
    # Retry Not Found: the list goes, the next run asks the three again
    fn(m, 'lyrdl_retry')
    expect(MISS not in m.fs and 'Not found songs will be asked again' in toasts(m), 'Retry Not Found deletes the list (a toast)')
    run_once(m)
    expect(len(site.urls) == 3 and m.fs.get(MISS, b'').count(b'\n') == 3, f'... and the next run asks those three again ({len(site.urls)})')


def pacing_tests(ctx):
    """The requests are at least a second apart, slept in steps of 100 ms (so Stop is heard)."""
    expect = ctx.expect
    m3 = machine(Site(answers()))
    m3.thread = None
    fn(m3, 'lyrdl_run')
    for _ in range(50):
        if m3.thread: break
        fired(m3, 'ld_on_copy')
    m3.call(m3.thread[0], a0=m3.thread[1], count=1 << 40)
    waits = [c[1] for c in m3.calls if c[0] == 'usleep']
    expect(sum(waits) >= 5 * 1000000 and all(w <= 100000 for w in waits), f'six requests, at least 1 s between two, slept in steps of at most 100 ms ({sum(waits)} us)')


def failure_tests(ctx):
    expect = ctx.expect
    # busy: 30 s waits, three more tries, then the run ends with Lyrics Service Busy
    busy = Site({'Karma Police': {'rc': 22, 'code': 503}})
    m = machine(busy, songs=SONGS[:2])
    m.thread = None
    fn(m, 'lyrdl_run')
    for _ in range(50):
        if m.thread: break
        fired(m, 'ld_on_copy')
    m.call(m.thread[0], a0=m.thread[1], count=1 << 40)
    waited = sum(c[1] for c in m.calls if c[0] == 'usleep')
    fired(m, 'ld_on_poll')
    expect(len(busy.urls) == 4 and waited >= 90 * 1000000, f'a busy answer: asked again 3 times, 30 s apart ({len(busy.urls)} asks, {waited // 1000000} s)')
    expect(text(m, 'lyrdl_status_text') == 'Lyrics Service Busy' and '/mnt/mmc/m/a/02 Lucky.lrc' not in m.fs and MISS not in m.fs, 'then the run ends: Lyrics Service Busy, nothing listed')
    # a network failure ends the run at once; what was saved stays
    net = Site({'Karma Police': answers()['Karma Police'], 'Lucky': {'rc': 6}})
    m = machine(net)
    run_once(m)
    expect(len(net.urls) == 2 and '/mnt/mmc/m/a/01 Karma Police.lrc' in m.fs and text(m, 'lyrdl_status_text') == "Can't connect" and MISS not in m.fs, f'a network failure ends the run ({len(net.urls)} asks)')
    # Stop: heard within a wait
    m = machine(Site(answers()))
    m.on_usleep = lambda k, m=m: PCS.cancel(m) if k == 3 else None
    run_once(m)
    expect(text(m, 'lyrdl_status_text') == 'Stopped' and '/mnt/mmc/m/a/01 Karma Police.lrc' in m.fs and '/mnt/mmc/m/a/02 Lucky.lrc' not in m.fs and fn(m, 'pn_job_busy') == 0, 'Stop ends the run between two requests')
    # the guards: no Wi-Fi, another job
    m = machine(Site(answers()))
    m.wifi = 0
    fn(m, 'lyrdl_run')
    expect('Connect to Wi-Fi first' in toasts(m) and fn(m, 'lyrdl_running') == 0, 'no Wi-Fi: a toast, nothing runs')
    m = machine(Site(answers()))
    m.showlist = []
    fn(m, 'lyrdl_run')
    expect(fn(m, 'lyrdl_running') == 0 and m.thread is None, 'an empty library: no worker')


def auto_tests(ctx):
    expect = ctx.expect
    site = Site(answers())
    m = machine(site)
    m.put(LIBUPD, b'1765000000\n')
    m.put(AUTO, b'1\n')
    run_once(m, auto=True)
    expect(len(site.urls) == 6 and m.fs.get(STAMP, b'').strip() == b'1765000000', f'Auto Download: Home runs it after a library update and records that update ({len(site.urls)} asks, {m.fs.get(STAMP)!r})')
    expect(not [c for c in m.calls if c[0] == 'reset_poweroptions_timer'], 'an automatic run does not keep the player awake')
    site.urls.clear()
    m.thread = None
    fired(m, 'ld_on_home')
    expect(m.thread is None and fn(m, 'lyrdl_running') == 0, 'the same library again: no run')
    m.put(LIBUPD, b'1765100000\n')
    m.put('/mnt/mmc/m/f/new.flac', b'')
    run_once(m, auto=True)
    expect(site.urls == [] and m.fs[STAMP].strip() == b'1765100000', 'a newer update: a run, which asks only songs with no .lrc that are not listed')
    m = machine(Site(answers()))
    m.put(LIBUPD, b'1765000000\n')
    m.thread = None
    fired(m, 'ld_on_home')
    expect(m.thread is None and fn(m, 'lyrdl_running') == 0, 'Auto Download off: no run')


def run(ctx):
    page_tests(ctx)
    run_tests(ctx)
    pacing_tests(ctx)
    failure_tests(ctx)
    auto_tests(ctx)
