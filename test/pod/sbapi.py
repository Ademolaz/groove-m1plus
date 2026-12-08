"""The Navidrome data layer (patch/sbapi.c, patch/sbapi.h, docs/modules/subsonic.md "Cache and requests"): the conf file, the guard, the cache files on the card, the metadata worker (one detached
thread, a small request queue, a generation counter, a status record) and every request it makes, against a scripted libcurl. The parsers are patch/sbparse.c's (real), so the fixtures are real Subsonic JSON. Sections: conf, guard, cache, worker, sync, songs, folders, star, cover, play, urls, bg, big (everything, or `sbapi/<section>`)."""
import hashlib, json, os, re, struct
from urllib.parse import parse_qs, urlparse
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)

HERE = os.path.dirname(os.path.abspath(__file__))


PCN = sibling('pcnet')   # the card machine and scripted libcurl the podcast network tests use
CONF, ND, COVERS, CA = '/mnt/mmc/.m1plus/subsonic.conf', '/mnt/mmc/.m1plus/subsonic', '/mnt/mmc/.m1plus/subsonic/covers', '/etc/m1plus-cacert.pem'
R = dict(OK=0, NOCONF=1, NOWIFI=2, NOCLOCK=3, NOCERT=4, CERT=5, NET=6, AUTH=7, NOTFOUND=8, HTTP=9, PARSE=10, STORAGE=11, MEM=12, QFULL=13, CARDFULL=14, NOTAUDIO=15, WRITE=16, CANCELLED=17)
K = dict(PING=0, SYNC=1, ALBUM=2, ARTIST=3, PLAYLIST=4, SONGS=5, SEARCH=6, COVER=7, STAR=8, SCROBBLE=9, FOLDER=10)
ST = dict(NONE=0, LOAD=1, OK=2, FAIL=3)
KIND = dict(track=1, album=2, artist=3, playlist=4)
TRACK = '<64s192s192s192s64s64s12s9I2B2x'      # sba_track_t
ALBUM = '<64s192s192s64s64s4IB3x'             # sba_album_t
ARTIST = '<64s192s64sIB3x'                    # sba_artist_t
PLAYLIST = '<64s192s64s2I'                    # sba_playlist_t
FMT = dict(track=TRACK, album=ALBUM, artist=ARTIST, playlist=PLAYLIST)
# the status record's place in the state struct (patch/sbapi.c `sba`): conf 4 + 256 + 64 + 128, 8 slots of 160, seq, stat_next, 48 statuses of 16, busy, net, then gen, cancel
GEN_OFF, CANCEL_OFF = 2516, 2520
JPEG = b'\xff\xd8\xff\xe0' + b'JFIF\0' + bytes(40)
PASSWORD = 's3cret'
SALT = 'a1b2c3d4e5f60718'


def secret(pw, salt=SALT):
    """The login secret the conf holds for a password (patch/sbnet.c sbn_auth_make): the salt, then md5(password + salt)."""
    return salt + hashlib.md5((pw + salt).encode()).hexdigest()


def conf_pw(blob, pw):
    """The conf's third field is a secret made from pw (any salt), and pw itself is not in the file."""
    parts = (blob or b'').decode().split('|')
    sec = parts[2] if len(parts) == 3 else ''
    return len(sec) == 48 and all(c in '0123456789abcdef' for c in sec) and hashlib.md5((pw + sec[:16]).encode()).hexdigest() == sec[16:]


def conf_is(blob, url, user, pw): return (blob or b'').decode().split('|')[:2] == [url, user] and conf_pw(blob, pw)
URL = 'https://nd.example:4533'


fnv = fnv_plain   # (sbsrc and ndflow read it as SA.fnv)


def row(kind, **kw):
    """A cache row as the payload's struct lays it out (strings and numbers by member name; the rest zero)."""
    names = dict(track=('id', 'title', 'artist', 'album', 'album_id', 'cover', 'suffix', 'seconds', 'track', 'disc', 'year', 'size', 'bitrate', 'sample_rate', 'bit_depth', 'created', 'starred', 'dir'),
                 album=('id', 'name', 'artist', 'artist_id', 'cover', 'year', 'songs', 'seconds', 'created', 'starred'),
                 artist=('id', 'name', 'cover', 'albums', 'starred'), playlist=('id', 'name', 'cover', 'songs', 'seconds'))[kind]
    out, i = [], 0
    for count, code in re.findall(r'(\d*)([sIB])', FMT[kind][1:]):
        for _ in range(1 if code == 's' else int(count or 1)):
            v = kw.get(names[i], '' if code == 's' else 0)
            out.append(v.encode() if isinstance(v, str) else v)
            i += 1
    return struct.pack(FMT[kind], *out)


def unrow(kind, data):
    fmt = FMT[kind]
    t = struct.unpack(fmt, data)
    return [v.split(b'\0')[0].decode() if isinstance(v, bytes) else v for v in t]


def cache_file(kind, rows, flags=0, rowsize=None):
    size = struct.calcsize(FMT[kind])
    return b'SBA1' + struct.pack('<3I', KIND[kind], rowsize or size, flags) + b''.join(rows)


def read_rows(m, path, kind):
    data = m.fs.get(path)
    if data is None:
        return None
    size = struct.calcsize(FMT[kind])
    assert data[:4] == b'SBA1' and struct.unpack('<3I', data[4:16])[:2] == (KIND[kind], size) and (len(data) - 16) % size == 0, f'{path}: a cache file of {kind} rows'
    return [unrow(kind, data[16 + i:16 + i + size]) for i in range(0, len(data) - 16, size)]


def ok_json(**body): return json.dumps({'subsonic-response': {'status': 'ok', 'version': '1.16.1', **body}}).encode()


def err_json(code): return json.dumps({'subsonic-response': {'status': 'failed', 'version': '1.16.1', 'error': {'code': code, 'message': 'x'}}}).encode()


def songs_json(ids, **extra): return ok_json(searchResult3={'song': [{'id': i, 'title': f'Song {i}', 'albumId': 'al1', 'coverArt': f'cv-{i}', 'suffix': 'flac'} for i in ids], **extra})


def machine(site=None, conf=True, **kw):
    m = PCN.machine(site=site, **kw)
    m.dirs.update({'/mnt/mmc', '/mnt/mmc/.m1plus'})
    m.reuse_heap = True
    m.fs['/dev/urandom'] = os.urandom(1 << 16)
    if conf:
        m.put(CONF, f'{URL}|alice|{secret(PASSWORD)}'.encode())
    return m


def call(m, fn, *args, **kw):
    regs = {}
    for i, v in enumerate(args):
        v = m.cstr(v) if isinstance(v, str) else v
        if i < 4:
            regs[f'a{i}'] = v
        else:
            m.setword(STACK + 16 + 4 * (i - 4), v)   # o32: the fifth and later arguments sit above the four register slots
    r = m.call(PSYMS[fn], count=1 << 40, **regs, **kw)
    return r - (1 << 32) if r >= 1 << 31 else r   # (a C int)


def ask(m, fn, *args):
    """A request: (result, the worker thread it started or None)."""
    m.thread = None
    r = call(m, fn, *args)
    return r, m.thread


def drain(m, th):
    """The worker's body, run to its end (what the detached thread would do)."""
    m.call(th[0], a0=th[1], count=1 << 40)


def state(m, kind, ident=''):
    code = m.alloc(4)
    st = call(m, 'sba_state', kind, ident, code)
    return st, m.word(code)


def tstate(m): return call(m, 'sba_trial_state', call(m, 'sba_trial_id'), 0)   # the latest trial ping's state


def gen(m): return call(m, 'sba_gen')


def busy(m): return sba_at(m, GEN_OFF - 8)   # `busy` sits two words before gen (no accessor: nothing in the firmware asks)


def ping_saved(m):
    """A ping with the saved login (sba_ping_try, whose answer is the trial status)."""
    return ask(m, 'sba_ping_try', URL, 'alice', '')


def tfull(m):
    """(state, code) of the latest trial ping."""
    p = m.alloc(4)
    s = call(m, 'sba_trial_state', call(m, 'sba_trial_id'), p)
    return s, m.word(p)


def sba_at(m, off): return m.word(PSYMS['sba'] + off)


class Site:
    """A scripted server: routes by view name; every request is kept."""
    def __init__(self, **routes):
        self.routes, self.urls, self.opts, self.default = routes, [], [], {'body': ok_json()}

    def __call__(self, url, opts):
        self.urls.append(url); self.opts.append(dict(opts))
        view = re.search(r'/rest/(\w+)\.view', url)
        r = self.routes.get(view.group(1) if view else '', self.default)
        return r(url, opts) if callable(r) else r

    def views(self): return [re.search(r'/rest/(\w+)\.view', u).group(1) for u in self.urls]

    def query(self, i=-1): return {k: v[0] for k, v in parse_qs(urlparse(self.urls[i]).query, keep_blank_values=True).items()}


def run_one(m, fn, *args, site=None):
    """Ask, then run the worker to its end; (result, state of the request is read by the caller)."""
    if site is not None:
        m.curl_site = site
    r, th = ask(m, fn, *args)
    if th:
        drain(m, th)
    return r


def acov_file(albums):
    """albcov.idx for albums (dicts with id and cover, in albums.idx order) as every sync writes it: per album the id's two hashes (FNV-1a, h*33 ^ c from 5381), the cover id's FNV (0 = none), the row."""
    def hash2(s):
        h = 5381
        for b in s.encode():
            h = ((h * 33) ^ b) & 0xffffffff
        return h
    return b'SBA1' + struct.pack('<3I', 5, 16, 0) + b''.join(struct.pack('<4I', fnv(a['id']), hash2(a['id']), fnv(a['cover']) if a.get('cover') else 0, i) for i, a in enumerate(albums))


def seed(m, path, kind, rows, flags=0):
    m.put(path, cache_file(kind, [row(kind, **r) for r in rows], flags))
    if kind == 'album' and path.endswith('/albums.idx'):   # (the sync writes albcov.idx with it)
        m.put(path[:-10] + 'albcov.idx', acov_file(rows))


# --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------


def cache(ctx):
    expect = ctx.expect
    m = machine()
    seed(m, f'{ND}/albums.idx', 'album', [dict(id='a1', name='Kind of Blue', artist='Miles Davis', year=1959, songs=5), dict(id='a2', name='ZZ', songs=1)])
    seed(m, f'{ND}/artists.idx', 'artist', [dict(id='r1', name='Miles Davis', albums=3)])
    seed(m, f'{ND}/playlists.idx', 'playlist', [dict(id='p1', name='Road', songs=4, seconds=900)])
    out = m.alloc(8)
    n = call(m, 'sba_albums', out)
    v = m.word(out + 4)
    first = unrow('album', bytes(m.u.mem_read(v, struct.calcsize(ALBUM))))
    expect(n == 2 and m.word(out) == 2 and first[:3] == ['a1', 'Kind of Blue', 'Miles Davis'] and first[5:7] == [1959, 5], 'sba_albums: the rows as stored, a heap copy')
    call(m, 'sba_free_albums', out)
    expect(m.word(out) == 0 and m.word(out + 4) == 0 and ('free', v) in m.calls, 'sba_free_albums frees the copy and zeroes the list')
    n = call(m, 'sba_artists', out)
    expect(n == 1 and unrow('artist', bytes(m.u.mem_read(m.word(out + 4), struct.calcsize(ARTIST))))[:2] == ['r1', 'Miles Davis'], 'sba_artists')
    call(m, 'sba_free_artists', out)
    n = call(m, 'sba_playlists', out)
    expect(n == 1 and unrow('playlist', bytes(m.u.mem_read(m.word(out + 4), struct.calcsize(PLAYLIST))))[3:] == [4, 900], 'sba_playlists')
    call(m, 'sba_free_playlists', out)
    expect(call(m, 'sba_album_tracks', 'nope', out) == 0 and m.word(out) == 0 and m.word(out + 4) == 0, 'a list never cached: 0 rows, NULL')
    # album tracks: disc, then track; an id with odd characters gets a hashed file name
    tracks = [dict(id='t3', title='C', disc=2, track=1), dict(id='t2', title='B', disc=1, track=2), dict(id='t1', title='A', disc=1, track=1), dict(id='t4', title='D', disc=2, track=1)]
    seed(m, f'{ND}/al/al1.idx', 'track', tracks)
    n = call(m, 'sba_album_tracks', 'al1', out)
    got = [unrow('track', bytes(m.u.mem_read(m.word(out + 4) + i * struct.calcsize(TRACK), struct.calcsize(TRACK))))[0] for i in range(n)]
    expect(got == ['t1', 't2', 't3', 't4'], f'album tracks come back disc then track, ties in file order: {got}')
    call(m, 'sba_free_tracks', out)
    weird = 'a/b c'
    seed(m, f'{ND}/al/x{fnv(weird):08x}.idx', 'track', [dict(id='w1', title='W')])
    expect(call(m, 'sba_album_tracks', weird, out) == 1, 'an id with a slash is read from a hashed file name, never a path')
    call(m, 'sba_free_tracks', out)
    seed(m, f'{ND}/ar/r1.idx', 'album', [dict(id='a1', name='X')])
    seed(m, f'{ND}/pl/p1.idx', 'track', [dict(id='t9', title='P')])
    expect(call(m, 'sba_artist_albums', 'r1', out) == 1, 'ar/<id>.idx is the artist\'s albums')
    call(m, 'sba_free_albums', out)
    expect(call(m, 'sba_playlist_tracks', 'p1', out) == 1, 'pl/<id>.idx is the playlist\'s tracks')
    call(m, 'sba_free_tracks', out)
    # stale or foreign files read as empty
    data = cache_file('album', [row('album', id='a1')])
    for what, blob in (('wrong magic', b'XXXX' + data[4:]), ('wrong kind', data[:4] + struct.pack('<I', 1) + data[8:]), ('wrong row size', cache_file('album', [row('album', id='a1')], rowsize=100)),
                       ('truncated row', data[:-5]), ('header only', data[:16]), ('short header', data[:9]), ('empty file', b'')):
        m.put(f'{ND}/albums.idx', blob)
        expect(call(m, 'sba_albums', out) == 0 and m.word(out + 4) == 0, f'albums.idx with {what}: read as empty')
    m.fs.pop(f'{ND}/albums.idx')
    expect(call(m, 'sba_albums', out) == 0, 'albums.idx missing: 0 rows')
    # songs: the flag of the last page
    seed(m, f'{ND}/songs.idx', 'track', [dict(id=f's{i}') for i in range(3)], flags=1)
    expect(call(m, 'sba_songs_more') == 1 and call(m, 'sba_songs_cached') == 3 and call(m, 'sba_songs', out) == 3, 'songs.idx: more to ask when the last page was full; 3 rows cached')
    call(m, 'sba_free_tracks', out)
    seed(m, f'{ND}/songs.idx', 'track', [dict(id='s0')], flags=0)
    expect(call(m, 'sba_songs_more') == 0, 'a short last page: nothing more')
    # the summary
    m.put(f'{ND}/sync.txt', b'1799999000 1234 1\n')
    s, w, t = m.alloc(4), m.alloc(4), m.alloc(4)
    expect(call(m, 'sba_summary', s, w, t) == 1 and (m.word(s), m.word(w), m.word(t)) == (1234, 1799999000, 1), 'sba_summary reads sync.txt')
    m.fs.pop(f'{ND}/sync.txt')
    expect(call(m, 'sba_summary', s, w, t) == 0, 'no sync yet: 0')


def sync(ctx):
    expect = ctx.expect
    site_views = lambda m: m.curl_site.views()

    def albums_page(start, n):
        return ok_json(albumList2={'album': [{'id': f'a{i}', 'name': f'Album {i}', 'songCount': 10, 'coverArt': f'al-a{i}'} for i in range(start, start + n)]})
    pages = {0: albums_page(0, 250), 250: albums_page(250, 250), 500: albums_page(500, 120)}
    site = Site(getAlbumList2=lambda url, o: {'body': pages[int(parse_qs(urlparse(url).query)['offset'][0])]},
                getArtists={'body': ok_json(artists={'index': []})}, getPlaylists={'body': ok_json(playlists={'playlist': []})},
                getStarred2={'body': ok_json(starred2={'song': [{'id': 's1', 'title': 'Fav'}], 'album': [{'id': 'a3', 'name': 'Album 3'}]})},
                search3=lambda url, o: {'body': songs_json(['s0'])}, getCoverArt={'body': JPEG})   # (phase 2 follows the sync on the same worker: an empty library of songs, covers that arrive)
    m = machine(site=site)
    m.wall = 1800000000
    expect(call(m, 'sba_sync_due') == 1, 'no sync yet: due')
    g0 = gen(m)
    r = run_one(m, 'sba_sync')
    expect(r == 0 and state(m, K['SYNC']) == (ST['OK'], 0), 'a sync finishes OK')
    expect(site.views()[:6] == ['getAlbumList2'] * 3 + ['getArtists', 'getPlaylists', 'getStarred2'], f'albums by pages, then artists, playlists, favorites: {site.views()[:6]}')
    expect(site.views()[6:8] == ['search3'] * 2 and set(site.views()[8:]) == {'getCoverArt'}, 'and then phase 2 (the songs, then the covers), nothing before the sync is whole')
    q0, q1 = site.query(0), site.query(1)
    expect((q0['type'], q0['size'], q0['offset'], q1['offset']) == ('alphabeticalByName', '250', '0', '250'), 'getAlbumList2 alphabeticalByName, 250 a page, the offset advancing')
    rows = read_rows(m, f'{ND}/albums.idx', 'album')
    expect(len(rows) == 620 and rows[0][:2] == ['a0', 'Album 0'] and rows[-1][0] == 'a619', 'albums.idx holds both pages in order')
    expect(m.fs.get(f'{ND}/albcov.idx') == acov_file([dict(id=r[0], cover=r[4]) for r in rows]),
           'albcov.idx is written with it: per album the two hashes of its id, its cover id\'s hash and its row in albums.idx (a track finds its album\'s cover file with it)')
    expect(read_rows(m, f'{ND}/starred.idx', 'track')[0][:2] == ['s1', 'Fav'] and f'{ND}/starred-al.idx' not in m.fs
           and read_rows(m, f'{ND}/artists.idx', 'artist') == [] and read_rows(m, f'{ND}/playlists.idx', 'playlist') == [], 'artists, playlists and the favorites list are replaced whole (no starred-al.idx)')
    s, w, t = m.alloc(4), m.alloc(4), m.alloc(4)
    expect(call(m, 'sba_summary', s, w, t) == 1 and (m.word(s), m.word(w), m.word(t)) == (6200, 1800000000, 0), 'sync.txt: time, the sum of the albums\' track counts, not truncated')
    expect(re.fullmatch(rb'1800000000 6200 0 \d+\n', m.fs[f'{ND}/sync.txt']) and int(m.fs[f'{ND}/sync.txt'].split()[3]) % 2 == 1, 'and the library signature (never 0)')
    expect(not [p for p in m.fs if p.endswith('.tmp')] and gen(m) != g0, 'no temp file is left')
    # the staleness rule
    m.curl_site = Site()
    r, th = ask(m, 'sba_sync_auto')
    expect(r == 0 and th is None and call(m, 'sba_sync_due') == 0, 'a fresh cache (under 15 minutes): the automatic sync queues nothing')
    m.wall += 899
    expect(call(m, 'sba_sync_due') == 0, '899 s later: still fresh')
    m.wall += 1
    r, th = ask(m, 'sba_sync_auto')
    expect(call(m, 'sba_sync_due') == 1 and r == 0 and th is not None, '900 s later: due, the automatic sync starts')
    drain(m, th)
    m.wall -= 1000
    expect(call(m, 'sba_sync_due') == 1, 'a clock that went back counts as stale')
    m.wall = 1800000910
    r, th = ask(m, 'sba_sync')
    expect(r == 0 and th is not None, 'Sync Now always starts (even when fresh)')
    m.wifi = -1
    expect(call(m, 'sba_sync_due') == 0 and call(m, 'sba_sync_auto') == R['OK'], 'fresh and offline: the automatic sync refuses nothing')
    # the sync itself no longer touches songs.idx (it would cut a complete list back to a page): phase 2 replaces it whole when the library changed
    m = machine(site=Site(getAlbumList2={'body': albums_page(0, 2)}, getArtists={'body': ok_json(artists={})}, getPlaylists={'body': ok_json(playlists={})}, getStarred2={'body': ok_json(starred2={})},
                          search3={'body': songs_json(['n0', 'n1'])}, getCoverArt={'body': JPEG}))
    m.wall = 1800000000
    seed(m, f'{ND}/songs.idx', 'track', [dict(id=f'o{i}') for i in range(5)])
    r, th = ask(m, 'sba_sync')
    m.curl_site.urls.clear()
    keep = m.fs[f'{ND}/songs.idx']
    expect(r == 0 and m.fs[f'{ND}/songs.idx'] == keep and not m.curl_site.urls, 'asking for a sync does not touch songs.idx')
    drain(m, th)
    expect([r[0] for r in read_rows(m, f'{ND}/songs.idx', 'track')] == ['n0', 'n1'] and site_views(m)[4] == 'search3' and m.curl_site.query(4)['songOffset'] == '0',
           'phase 2 pages the songs from offset 0 and replaces songs.idx with the whole list')
    # a failing stage fails the sync, keeps the earlier files, writes no sync.txt, and a library over the cap is cut and says so
    m = machine(site=Site(getAlbumList2={'body': albums_page(0, 3)}, getArtists={'rc': 7}))
    m.wall = 1800000000
    run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['FAIL'], R['NET']) and f'{ND}/sync.txt' not in m.fs and len(read_rows(m, f'{ND}/albums.idx', 'album')) == 3,
           'artists unreachable: SBA_NET, albums.idx is already replaced, no sync.txt, so the next open syncs again')
    m = machine(site=Site(getAlbumList2={'body': err_json(40)}))
    seed(m, f'{ND}/albums.idx', 'album', [dict(id='keep')])
    old, old_cov = m.fs[f'{ND}/albums.idx'], m.fs[f'{ND}/albcov.idx']
    run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['FAIL'], R['AUTH']) and m.fs[f'{ND}/albums.idx'] == old and m.fs[f'{ND}/albcov.idx'] == old_cov and not [p for p in m.fs if p.endswith('.tmp')],
           'a refused first page: SBA_AUTH, the old albums.idx and albcov.idx kept, no temp file')
    m = machine(site=Site(getAlbumList2={'body': ok_json(albumList2={'album': [{'id': f'a{i}', 'name': 'A'} for i in range(250)]}), 'chunk': 4096}, getArtists={'body': ok_json(artists={})}, getPlaylists={'body': ok_json(playlists={})}, getStarred2={'body': ok_json(starred2={})}))
    m.wall = 1800000000
    run_one(m, 'sba_sync')
    expect(len(m.curl_site.urls) > 20 and len(read_rows(m, f'{ND}/albums.idx', 'album')) == 20000 and call(m, 'sba_summary', s, w, t) == 1 and m.word(t) == 1,
           f'a library of more than 20,000 albums is cut there ({len(m.curl_site.urls)} requests) and sync.txt says truncated')
    expect(len(m.fs[f'{ND}/albcov.idx']) == 16 + 20000 * 16, 'and albcov.idx has the same 20,000 rows (320 KB)')
    m = machine(site=Site())
    m.free_mb = 3
    r = run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['FAIL'], R['CARDFULL']), 'a card with less than the cache reserve free: SBA_CARDFULL')
    m = machine(site=Site(getAlbumList2={'body': albums_page(0, 2)}))
    m.fail.add(('write', f'{ND}/albums.idx.tmp'))
    run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['FAIL'], R['STORAGE']) and f'{ND}/albums.idx.tmp' not in m.fs, 'a write error: SBA_STORAGE, the temp file removed')
    # albcov.idx is a convenience: when it cannot be written the sync still succeeds, and the albcov.idx of the albums before is gone (it would name rows of the old file)
    m = machine(site=Site(getAlbumList2={'body': albums_page(0, 2)}, getArtists={'body': ok_json(artists={})}, getPlaylists={'body': ok_json(playlists={})}, getStarred2={'body': ok_json(starred2={})},
                          search3={'body': songs_json([])}, getCoverArt={'body': JPEG}))
    m.wall = 1800000000
    seed(m, f'{ND}/albums.idx', 'album', [dict(id='old', cover='al-old')])
    m.fail.add(('write', f'{ND}/albcov.idx.tmp'))
    run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['OK'], 0) and len(read_rows(m, f'{ND}/albums.idx', 'album')) == 2 and f'{ND}/albcov.idx' not in m.fs and f'{ND}/albcov.idx.tmp' not in m.fs,
           'albcov.idx cannot be written: the sync is OK, the old albcov.idx is removed, no temp file')
    # an optional list the server refuses (no rights to playlists): the albums are the sync; that list keeps its old file (an empty one when none), the sync is committed and the fill runs
    m = machine(site=Site(getAlbumList2={'body': albums_page(0, 2)}, getArtists={'body': ok_json(artists={})}, getPlaylists={'rc': 22, 'code': 500},
                          getStarred2={'body': ok_json(starred2={'song': [{'id': 's1', 'title': 'Fav'}]})}, search3={'body': songs_json([])}, getCoverArt={'body': JPEG}))
    m.wall = 1800000000
    seed(m, f'{ND}/playlists.idx', 'playlist', [dict(id='p-old', name='Old')])
    run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['OK'], 0) and f'{ND}/sync.txt' in m.fs and [r[0] for r in read_rows(m, f'{ND}/playlists.idx', 'playlist')] == ['p-old']
           and read_rows(m, f'{ND}/starred.idx', 'track')[0][0] == 's1' and 'search3' in m.curl_site.views(), 'playlists answer 500: the old playlists.idx stays, the rest of the sync and phase 2 go on')
    m = machine(site=Site(getAlbumList2={'body': albums_page(0, 2)}, getArtists={'body': ok_json(artists={})}, getPlaylists={'body': err_json(50)}, getStarred2={'body': ok_json(starred2={})},
                          search3={'body': songs_json([])}, getCoverArt={'body': JPEG}))
    m.wall = 1800000000
    run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['OK'], 0) and f'{ND}/sync.txt' in m.fs and read_rows(m, f'{ND}/playlists.idx', 'playlist') == [], 'a Subsonic error for playlists and no file before: an empty list, the sync commits')
    m = machine(site=Site(getAlbumList2={'body': albums_page(0, 2)}, getArtists={'body': err_json(40)}, getPlaylists={'body': ok_json(playlists={})}, getStarred2={'body': ok_json(starred2={})}))
    run_one(m, 'sba_sync')
    expect(state(m, K['SYNC']) == (ST['FAIL'], R['AUTH']) and f'{ND}/sync.txt' not in m.fs, 'a refused login still fails the whole sync')


def songs(ctx):
    expect = ctx.expect

    def page(start, n): return songs_json([f's{i}' for i in range(start, start + n)])
    pages = {0: page(0, 100), 100: page(100, 20)}
    site = Site(search3=lambda url, o: {'body': pages.get(int(parse_qs(urlparse(url).query)['songOffset'][0]), page(900, 5))})
    m = machine(site=site)
    run_one(m, 'sba_fetch_songs', 0)
    q = site.query(0)
    expect((q['query'], q['songCount'], q['songOffset'], q['albumCount'], q['artistCount']) == ('', '100', '0', '0', '0'), 'the Songs list: search3 with an empty query, 100 songs from offset 0')
    rows = read_rows(m, f'{ND}/songs.idx', 'track')
    expect(len(rows) == 100 and call(m, 'sba_songs_more') == 1 and call(m, 'sba_songs_cached') == 100, 'a full page: songs.idx has 100 rows and says there is more')
    run_one(m, 'sba_fetch_songs', 100)
    rows = read_rows(m, f'{ND}/songs.idx', 'track')
    expect(site.query(1)['songOffset'] == '100' and len(rows) == 120 and rows[0][0] == 's0' and rows[100][0] == 's100' and rows[-1][0] == 's119' and call(m, 'sba_songs_more') == 0,
           'the next page is appended (the first rows kept), a short page ends the list')
    expect(state(m, K['SONGS']) == (ST['OK'], 0), 'the status is OK')
    run_one(m, 'sba_fetch_songs', 0)
    expect(len(read_rows(m, f'{ND}/songs.idx', 'track')) == 100, 'offset 0 starts the list again')
    run_one(m, 'sba_fetch_songs', 900)
    expect(state(m, K['SONGS']) == (ST['FAIL'], R['PARSE']) or state(m, K['SONGS'])[0] == ST['FAIL'], 'an offset past what is cached is a failure, not a gap')
    expect(len(read_rows(m, f'{ND}/songs.idx', 'track')) == 100 and not [p for p in m.fs if p.endswith('.tmp')], 'and songs.idx is unchanged')
    run_one(m, 'sba_fetch_songs', 100)
    run_one(m, 'sba_fetch_songs', 100)
    expect(len(read_rows(m, f'{ND}/songs.idx', 'track')) == 120 and state(m, K['SONGS']) == (ST['OK'], 0), 'a stale page request (the list already holds those rows) changes nothing and is not a failure')
    # search
    site = Site(search3={'body': ok_json(searchResult3={'song': [{'id': 't1', 'title': 'One'}], 'album': [{'id': 'a1', 'name': 'Alb'}], 'artist': []})})
    m = machine(site=site)
    run_one(m, 'sba_search', 'Miles & Co é')
    q = site.query(0)
    expect(q['query'] == 'Miles & Co é' and '%C3%A9' in site.urls[0] and ' ' not in site.urls[0] and (q['songCount'], q['albumCount'], q['artistCount']) == ('20', '20', '20'),
           'search3 with the term escaped, 20 of each kind')
    expect(read_rows(m, f'{ND}/search.idx', 'track')[0][:2] == ['t1', 'One'] and read_rows(m, f'{ND}/search-al.idx', 'album')[0][0] == 'a1' and read_rows(m, f'{ND}/search-ar.idx', 'artist') == [],
           'tracks, albums and artists are three files, replaced by the next search')
    expect(call(m, 'sba_search', '') == R['PARSE'], 'an empty term is refused')
    # a search typed over: the older one queued behind is superseded and never goes out; sba_search_is says which term finished last
    site = Site(search3={'body': ok_json(searchResult3={'song': [{'id': 't1', 'title': 'One'}], 'album': [], 'artist': []})})
    m = machine(site=site)
    r1, th = ask(m, 'sba_search', 'mi')
    r2, _ = ask(m, 'sba_search', 'mile')
    expect(r1 == 0 and r2 == 0 and th, 'two searches queue')
    drain(m, th)
    expect(len(site.urls) == 1 and site.query(0)['query'] == 'mile', f'only the newest search is sent ({site.urls})')
    expect(call(m, 'sba_search_is', 'mile') == 1 and call(m, 'sba_search_is', 'mi') == 0 and state(m, K['SEARCH'])[0] == ST['OK'], 'sba_search_is names the term that finished')
    # album / artist / playlist on open
    site = Site(getAlbum={'body': ok_json(album={'id': 'al1', 'name': 'A', 'song': [{'id': 't2', 'title': 'B'}, {'id': 't1', 'title': 'A'}]})},
                getArtist={'body': ok_json(artist={'id': 'r1', 'album': [{'id': 'a1', 'name': 'X'}]})},
                getPlaylist={'body': ok_json(playlist={'id': 'p1', 'entry': [{'id': 't7', 'title': 'P'}]})})
    m = machine(site=site)
    for fn, ident in (('sba_fetch_album', 'al1'), ('sba_fetch_artist', 'r1'), ('sba_fetch_playlist', 'p1')):
        run_one(m, fn, ident)
    expect(site.views() == ['getAlbum', 'getArtist', 'getPlaylist'] and [site.query(i)['id'] for i in range(3)] == ['al1', 'r1', 'p1'], 'getAlbum, getArtist, getPlaylist with the id')
    expect([r[0] for r in read_rows(m, f'{ND}/al/al1.idx', 'track')] == ['t2', 't1'] and read_rows(m, f'{ND}/ar/r1.idx', 'album')[0][0] == 'a1'
           and read_rows(m, f'{ND}/pl/p1.idx', 'track')[0][0] == 't7', 'al/, ar/ and pl/ files hold the rows')
    run_one(m, 'sba_fetch_album', 'a/b c')
    expect(f'{ND}/al/x{fnv("a/b c"):08x}.idx' in m.fs and not [p for p in m.fs if 'a/b' in p], 'an id with a slash is hashed in the file name')
    expect(call(m, 'sba_fetch_album', '') == R['NOTFOUND'], 'an empty id is refused')


def folders(ctx):
    """The Folders levels (docs/modules/subsonic.md "Folders"): getMusicFolders / getIndexes / getMusicDirectory into nd/dir/<key>.idx, read back, refreshed, kept on a failure, gone on Sign Out."""
    expect = ctx.expect
    DIR = f'{ND}/nd/dir'

    def path(key): return f'{DIR}/{key}.idx' if key.isalnum() else f'{DIR}/x{fnv(key):08x}.idx'

    def fetch(m, key, site=None): return run_one(m, 'sba_fetch_folder', key, site=site)

    def rows(m, key): return read_rows(m, path(key), 'track')

    def level(m, key):
        out = m.alloc(8)
        n = call(m, 'sba_folder_rows', key, out)
        got = [unrow('track', bytes(m.u.mem_read(m.word(out + 4) + i * struct.calcsize(TRACK), struct.calcsize(TRACK)))) for i in range(n)]
        call(m, 'sba_free_tracks', out)
        return got
    here = os.path.dirname(os.path.abspath(__file__))

    def load(name):
        with open(os.path.join(os.path.dirname(here), 'data', 'navidrome', name), 'rb') as f:
            return f.read()
    # Navidrome (real answers): one music folder, so the root is its getIndexes
    site = Site(getMusicFolders={'body': load('folders-musicfolders.json')}, getIndexes={'body': load('folders-indexes.json')})
    m = machine(site=site)
    g0 = gen(m)
    expect(call(m, 'sba_folder_rows', '/', m.alloc(8)) == 0, 'a level never cached: 0 rows')
    fetch(m, '/')
    expect(site.views() == ['getMusicFolders', 'getIndexes'] and 'musicFolderId' not in site.query(1), f'root, one music folder: getMusicFolders then a plain getIndexes ({site.views()})')
    r = rows(m, '/')
    expect(r is not None and len(r) == 26 and r[0][0] == '33X3V2Xn7Cip7WqqfXNkL8' and r[0][1] == '2 Mello' and r[0][3] == '#' and r[1][3] == 'B' and all(x[-1] == 1 for x in r),
           f'nd/dir/<hashed "/">.idx holds the index entries in the server order as dir rows (letter in album): {r and r[:2]}')
    expect(state(m, K['FOLDER'], '/') == (ST['OK'], 0) and gen(m) != g0 and level(m, '/') == r, 'the status is OK, the generation moved, sba_folder_rows returns the same rows')
    # a directory level, songs and directories
    site.routes['getMusicDirectory'] = {'body': load('folders-dir-album.json')}
    fetch(m, '6qVa68sKTKahAuJabPcGQu')
    q = site.query(-1)
    r = rows(m, '6qVa68sKTKahAuJabPcGQu')
    expect(site.views()[-1] == 'getMusicDirectory' and q['id'] == '6qVa68sKTKahAuJabPcGQu' and [x[1] for x in r] == ['Intro', 'Public Chrono Announcement (Jay-Z vs. Chrono Trigger Mashup)', 'An Encore in Time (Jay-Z vs. Chrono Trigger Mashup)']
           and r[0][6] == 'mp3' and r[0][7] == 20 and all(x[-1] == 0 for x in r), 'getMusicDirectory?id=: the songs as song rows in nd/dir/<id>.idx')
    expect(state(m, K['FOLDER'], '6qVa68sKTKahAuJabPcGQu') == (ST['OK'], 0), 'each level has its own status')
    # Gonic style: several music folders, a mixed directory
    mixed = ok_json(directory={'id': 'd1', 'name': 'Album', 'child': [{'id': 'd1-cd1', 'isDir': True, 'title': 'CD1', 'coverArt': 'al-9'}, {'id': 'tr-1', 'isDir': False, 'title': 'Intro', 'suffix': 'flac'},
                                                                 {'id': 'd1-x', 'isDir': True, 'title': 'Scans'}, {'id': 'tr-2', 'isDir': False, 'title': 'Outro', 'suffix': 'dsf'}]})
    two = ok_json(musicFolders={'musicFolder': [{'id': 1, 'name': 'Music'}, {'id': 2, 'name': 'Books'}]})
    site = Site(getMusicFolders={'body': two}, getIndexes=lambda url, o: {'body': ok_json(indexes={'index': [{'name': 'A', 'artist': [{'id': 'ar-1', 'name': 'ABBA'}]}], 'child': [{'id': 'tr-7', 'isDir': False, 'title': 'Loose', 'suffix': 'mp3'}]})},
                getMusicDirectory={'body': mixed})
    m = machine(site=site)
    fetch(m, '/')
    r = rows(m, '/')
    expect(site.views() == ['getMusicFolders'] and [(x[0], x[1], x[-1]) for x in r] == [('mf:1', 'Music', 1), ('mf:2', 'Books', 1)], f'several music folders: the root level is the folders and nothing else is asked: {site.views()} {r}')
    fetch(m, 'mf:2')
    q = site.query(-1)
    r = rows(m, 'mf:2')
    expect(site.views()[-1] == 'getIndexes' and q['musicFolderId'] == '2' and [(x[0], x[-1]) for x in r] == [('ar-1', 1), ('tr-7', 0)] and state(m, K['FOLDER'], 'mf:2') == (ST['OK'], 0),
           'a music folder key asks getIndexes with musicFolderId; the loose root song is a song row after the artists')
    fetch(m, 'd1')
    r = rows(m, 'd1')
    expect([(x[0], x[-1]) for x in r] == [('d1-cd1', 1), ('tr-1', 0), ('d1-x', 1), ('tr-2', 0)] and r[0][5] == 'al-9' and r[3][6] == 'dsf', 'a mixed directory is stored in the server order')
    expect([x[0] for x in level(m, 'd1')] == ['d1-cd1', 'tr-1', 'd1-x', 'tr-2'], 'sba_folder_rows reads it back in the same order')
    # a refresh replaces the file; a failed one keeps it
    site.routes['getMusicDirectory'] = {'body': ok_json(directory={'id': 'd1', 'child': [{'id': 'tr-9', 'isDir': False, 'title': 'New', 'suffix': 'flac'}]})}
    g0 = gen(m)
    fetch(m, 'd1')
    expect([x[0] for x in rows(m, 'd1')] == ['tr-9'] and gen(m) != g0, 'a refresh replaces the level and moves the generation')
    before = m.fs[path('d1')]
    for why, reply, want in (('Subsonic 70', {'body': err_json(70)}, 'NOTFOUND'), ('a web page', {'body': b'<html>502</html>'}, 'PARSE'), ('HTTP 500', {'rc': 22, 'code': 500}, 'HTTP'), ('no answer', {'rc': 7}, 'NET'),
                             ('a truncated answer', {'body': mixed[:len(mixed) // 2]}, 'PARSE')):
        site.routes['getMusicDirectory'] = reply
        fetch(m, 'd1')
        expect(state(m, K['FOLDER'], 'd1') == (ST['FAIL'], R[want]) and m.fs[path('d1')] == before and not [p for p in m.fs if p.endswith('.tmp')],
               f'a refresh that fails ({why}): SBA_{want}, the cached level and its rows stay, no temporary file left')
    site.routes['getMusicDirectory'] = {'body': ok_json(directory={'id': 'd1'})}
    fetch(m, 'd1')
    expect(rows(m, 'd1') == [] and state(m, K['FOLDER'], 'd1')[0] == ST['OK'], 'an emptied directory is an empty cached level (OK, not a failure)')
    # a failed first fetch leaves nothing; a failed root (getMusicFolders) keeps the old root
    site.routes['getMusicFolders'] = {'rc': 7}
    fetch(m, '/')
    expect(state(m, K['FOLDER'], '/') == (ST['FAIL'], R['NET']) and rows(m, '/') is not None and len(rows(m, '/')) == 2, 'a failed root refresh keeps the old root')
    site.routes['getMusicDirectory'] = {'rc': 7}
    fetch(m, 'neverseen')
    expect(path('neverseen') not in m.fs and level(m, 'neverseen') == [], 'a failed first fetch caches nothing')
    # the page's calls: guards at once (offline reads the cache), repeats are one request, a bad key
    m.wifi = -1
    r, th = ask(m, 'sba_fetch_folder', 'd1')
    expect(r == R['NOWIFI'] and th is None and len(level(m, '/')) == 2 and state(m, K['FOLDER'], 'd1')[0] != ST['LOAD'], 'offline: the ask is refused at once with SBA_NOWIFI and the cached level still reads')
    m.wifi = 3
    r1, th = ask(m, 'sba_fetch_folder', 'd1')
    r2, th2 = ask(m, 'sba_fetch_folder', 'd1')
    expect(r1 == 0 and r2 == 0 and th and th2 is None and state(m, K['FOLDER'], 'd1')[0] == ST['LOAD'], 'asking for a level already queued is one request (status LOAD meanwhile)')
    drain(m, th)
    expect(call(m, 'sba_fetch_folder', '') == R['NOTFOUND'], 'an empty key is refused')
    # Sign Out and a changed server clear nd/dir with the rest of the cache
    m.put(f'{ND}/dl.idx', b'manifest')
    expect(path('d1') in m.fs and f'{ND}/nd' in m.dirs, 'the levels are on the card before Sign Out')
    call(m, 'sba_conf_user_set', 'bob')
    expect(not [p for p in m.fs if p.startswith(f'{ND}/nd')] and f'{DIR}' not in m.dirs and f'{ND}/dl.idx' in m.fs, 'another user empties nd/dir (the manifest stays)')
    m.put(f'{ND}/albums.idx', b'x')
    site.routes['getMusicFolders'] = {'body': two}
    fetch(m, '/')
    expect(path('/') in m.fs, 'a level is fetched again after the clear (the folders are made anew)')
    expect(call(m, 'sba_conf_clear') == 0 and not [p for p in m.fs if p.startswith(f'{ND}/nd')] and f'{ND}/albums.idx' not in m.fs and f'{ND}/nd' not in m.dirs, 'Sign Out removes nd/dir and nd')


def star(ctx):
    expect = ctx.expect
    site = Site(star={'body': ok_json()}, unstar={'body': ok_json()})
    m = machine(site=site)
    seed(m, f'{ND}/songs.idx', 'track', [dict(id='t0'), dict(id='t1', title='One', album_id='al1'), dict(id='t2')])
    seed(m, f'{ND}/al/al1.idx', 'track', [dict(id='t1', title='One')])
    seed(m, f'{ND}/search.idx', 'track', [dict(id='t1', title='One')])
    t = m.alloc(struct.calcsize(TRACK))
    m.u.mem_write(t, row('track', id='t1', title='One', album_id='al1'))
    flag = lambda p, i=0: read_rows(m, p, 'track')[i][-2]
    pending = lambda: call(m, 'sba_star_pending', 't1')
    out = m.alloc(8)

    def songs_flag(i=1):
        n = call(m, 'sba_songs', out)
        v = struct.unpack(TRACK, bytes(m.u.mem_read(m.word(out + 4) + i * struct.calcsize(TRACK), struct.calcsize(TRACK))))[-2]
        call(m, 'sba_free_tracks', out)
        return v if n > i else None
    before = bytes(m.fs[f'{ND}/songs.idx'])
    g0 = gen(m)
    r, th = ask(m, 'sba_star', t, 1)
    expect(r == 0 and th is not None and pending() == 1 and gen(m) != g0 and songs_flag() == 1 and songs_flag(0) == 0,
           'the heart flips at once through the overlay (the track list read shows it) and the generation moves')
    expect(bytes(m.fs[f'{ND}/songs.idx']) == before and f'{ND}/starred.idx' not in m.fs, 'the page side wrote no cache file: the worker has not run yet')
    expect(state(m, K['STAR'], 't1')[0] == ST['LOAD'], 'the request is pending')
    drain(m, th)
    expect(pending() == -1 and site.views() == ['star'] and site.query(0)['id'] == 't1' and state(m, K['STAR'], 't1') == (ST['OK'], 0), 'star.view with the id; the server accepts; the overlay is gone')
    expect(flag(f'{ND}/songs.idx', 1) == 1 and flag(f'{ND}/al/al1.idx') == 1 and flag(f'{ND}/search.idx') == 1 and flag(f'{ND}/songs.idx', 0) == 0 and len(m.fs[f'{ND}/songs.idx']) == len(before),
           'the worker flipped the row in place in songs, its album file and search, and no other row')
    expect([x[:2] for x in read_rows(m, f'{ND}/starred.idx', 'track')] == [['t1', 'One']] and flag(f'{ND}/starred.idx') == 1, 'starred.idx (not there yet) is made with the track')
    expect(not [c for c in m.calls if c[0] == 'open' and c[1] in (f'{ND}/songs.idx.tmp', f'{ND}/search.idx.tmp', f'{ND}/al/al1.idx.tmp')], 'no copy of the three row files (no .tmp)')
    r, th = ask(m, 'sba_star', t, 0)
    expect(pending() == 0 and songs_flag() == 0, 'unstar: the overlay says off at once')
    drain(m, th)
    expect(site.views() == ['star', 'unstar'], 'unstar.view')
    expect(read_rows(m, f'{ND}/starred.idx', 'track') == [] and flag(f'{ND}/songs.idx', 1) == 0 and flag(f'{ND}/al/al1.idx') == 0, 'gone from starred.idx, the flag cleared')
    # a row that no file has: songs.idx is not rewritten
    seed(m, f'{ND}/songs.idx', 'track', [dict(id='t0'), dict(id='t2')])
    before = bytes(m.fs[f'{ND}/songs.idx'])
    m.calls.clear()
    r, th = ask(m, 'sba_star', t, 1)
    drain(m, th)
    expect(bytes(m.fs[f'{ND}/songs.idx']) == before and not [c for c in m.calls if c[0] == 'write' and c[1] == f'{ND}/songs.idx'] and not [c for c in m.calls if c[0] == 'open' and c[1] == f'{ND}/songs.idx.tmp'],
           'a star whose row songs.idx does not have leaves it byte-identical, with no write and no copy')
    ask_un = ask(m, 'sba_star', t, 0)
    drain(m, ask_un[1])
    seed(m, f'{ND}/songs.idx', 'track', [dict(id='t0'), dict(id='t1', title='One', album_id='al1'), dict(id='t2')])
    # refused: the cache goes back
    m.curl_site = Site(star={'body': err_json(70)})
    r, th = ask(m, 'sba_star', t, 1)
    expect(pending() == 1 and songs_flag() == 1, 'flipped at once')
    drain(m, th)
    expect(pending() == -1 and state(m, K['STAR'], 't1') == (ST['FAIL'], R['NOTFOUND']) and flag(f'{ND}/songs.idx', 1) == 0 and flag(f'{ND}/al/al1.idx') == 0 and read_rows(m, f'{ND}/starred.idx', 'track') == [],
           'the server refuses (SBA_NOTFOUND): the heart goes back everywhere')
    m.curl_site = Site(star={'rc': 7})
    r, th = ask(m, 'sba_star', t, 1)
    drain(m, th)
    expect(state(m, K['STAR'], 't1') == (ST['FAIL'], R['NET']) and flag(f'{ND}/songs.idx', 1) == 0 and read_rows(m, f'{ND}/starred.idx', 'track') == [] and pending() == -1, 'no answer: reverted too')
    # offline: refused, nothing flips
    m.wifi = -1
    r, th = ask(m, 'sba_star', t, 1)
    expect(r == R['NOWIFI'] and th is None and flag(f'{ND}/songs.idx', 1) == 0 and pending() == -1, 'offline: SBA_NOWIFI, the overlay is not left set')
    m.wifi = 3
    # a full queue drops the overlay at once
    m.curl_site = Site()
    for i in range(8):
        ask(m, 'sba_fetch_album', f'q{i}')
    r, th = ask(m, 'sba_star', t, 1)
    expect(r == R['QFULL'] and pending() == -1 and flag(f'{ND}/songs.idx', 1) == 0 and read_rows(m, f'{ND}/starred.idx', 'track') == [], 'a full queue: SBA_QFULL and the flip is undone')
    # cancelled before it ran: undone, the files were never touched
    m = machine(site=Site())
    seed(m, f'{ND}/songs.idx', 'track', [dict(id='t1', title='One')])
    t = m.alloc(struct.calcsize(TRACK))
    m.u.mem_write(t, row('track', id='t1', title='One'))
    ask(m, 'sba_star', t, 1)
    expect(call(m, 'sba_star_pending', 't1') == 1, 'queued: the overlay holds the star')
    call(m, 'sba_cancel')
    expect(call(m, 'sba_star_pending', 't1') == -1 and read_rows(m, f'{ND}/songs.idx', 'track')[0][-2] == 0 and f'{ND}/starred.idx' not in m.fs,
           'a star dropped by sba_cancel is taken back (the overlay goes; no file was written)')
    # two stars of one id in flight: the overlay shows the latest wish until the last one is done
    m = machine(site=Site(star={'body': ok_json()}, unstar={'body': ok_json()}))
    seed(m, f'{ND}/songs.idx', 'track', [dict(id='t1', title='One')])
    t = m.alloc(struct.calcsize(TRACK))
    m.u.mem_write(t, row('track', id='t1', title='One'))
    r1, th1 = ask(m, 'sba_star', t, 1)
    r2, th2 = ask(m, 'sba_star', t, 0)
    expect(call(m, 'sba_star_pending', 't1') == 0, 'two stars in flight: the latest wish shows')
    drain(m, th1)
    expect(read_rows(m, f'{ND}/songs.idx', 'track')[0][-2] == 0 and read_rows(m, f'{ND}/starred.idx', 'track') == [] and call(m, 'sba_star_pending', 't1') == -1,
           'the worker ran both in order: star then unstar, the file is off, the overlay gone')


def cover(ctx):
    expect = ctx.expect
    site = Site(getCoverArt={'body': JPEG})
    m = machine(site=site)
    path = m.alloc(128)
    expect(call(m, 'sba_cover_path', path, 128, 'al-a1_5f3a') == 0 and m.read_cstr(path) == f'{COVERS}/{fnv("al-a1_5f3a"):08x}-168.jpg', 'the cover file is in Navidrome\'s own folder, named by the cover id')
    expect(not m.read_cstr(path).startswith('/mnt/mmc/.m1plus/covers/') and call(m, 'sba_cover_path', path, 16, 'x') == -1 and call(m, 'sba_cover_path', path, 128, '') == -1,
           'never Cover Flow\'s folder; a small buffer or an empty id is refused')
    want = f'{COVERS}/{fnv("al-a1_5f3a"):08x}-168.jpg'
    expect(call(m, 'sba_cover_have', 'al-a1_5f3a') == 0, 'no file yet')
    r, th = ask(m, 'sba_cover', 'al-a1_5f3a')
    expect(r == 0 and th is not None and state(m, K['COVER'], 'al-a1_5f3a')[0] == ST['LOAD'], 'a missing cover is queued')
    r2, th2 = ask(m, 'sba_cover', 'al-a1_5f3a')
    expect(r2 == 0 and th2 is None, 'the same cover is not queued twice')
    drain(m, th)
    q = site.query(0)
    expect(site.views() == ['getCoverArt'] and q['id'] == 'al-a1_5f3a' and q['size'] == '168', 'getCoverArt with the id and size 168')
    expect(m.fs.get(want) == JPEG and state(m, K['COVER'], 'al-a1_5f3a') == (ST['OK'], 0) and call(m, 'sba_cover_have', 'al-a1_5f3a') == 1 and not [p for p in m.fs if p.endswith('.tmp')],
           'the picture is written whole and atomically into the covers folder')
    expect(not [p for p in m.fs if p.startswith('/mnt/mmc/.m1plus/covers')], 'nothing under Cover Flow\'s own folder')
    n0 = len(site.urls)
    r, th = ask(m, 'sba_cover', 'al-a1_5f3a')
    expect(r == 0 and th is None and len(site.urls) == n0, 'a cover that is there: SBA_OK at once, no request')
    # not a picture
    m = machine(site=Site(getCoverArt={'body': b'<html>nope</html>' + bytes(20)}))
    run_one(m, 'sba_cover', 'c2')
    expect(state(m, K['COVER'], 'c2') == (ST['FAIL'], R['PARSE']) and call(m, 'sba_cover_have', 'c2') == 0, 'a web page instead of a picture: SBA_PARSE, no file')
    m = machine(site=Site(getCoverArt={'body': b'{"subsonic-response":{"status":"failed"}}'}))
    run_one(m, 'sba_cover', 'c3')
    expect(state(m, K['COVER'], 'c3')[0] == ST['FAIL'] and call(m, 'sba_cover_have', 'c3') == 0, 'a Subsonic error answer is not a picture either')
    m = machine(site=Site(getCoverArt={'body': b'\x89PNG\r\n\x1a\n' + bytes(30)}))
    run_one(m, 'sba_cover', 'c4')
    expect(call(m, 'sba_cover_have', 'c4') == 1, 'a PNG is accepted')
    # the server has none: an empty marker
    m = machine(site=Site(getCoverArt={'rc': 22, 'code': 404}))
    run_one(m, 'sba_cover', 'c5')
    expect(state(m, K['COVER'], 'c5') == (ST['FAIL'], R['NOTFOUND']) and call(m, 'sba_cover_have', 'c5') == -1, 'a 404 leaves an empty marker file: known to have no art')
    r, th = ask(m, 'sba_cover', 'c5')
    expect(r == R['NOTFOUND'] and th is None, 'and asking again is SBA_NOTFOUND at once')
    # Navidrome's stand-in for an artist or album with no art is a WebP served as it is (never resized): no art, the same marker, not a parse error
    m = machine(site=Site(getCoverArt={'body': b'RIFF\x1a\0\0\0WEBPVP8 ' + bytes(40)}))
    run_one(m, 'sba_cover', 'ar-c7')
    expect(state(m, K['COVER'], 'ar-c7') == (ST['FAIL'], R['NOTFOUND']) and call(m, 'sba_cover_have', 'ar-c7') == -1 and m.fs.get(f'{COVERS}/{fnv("ar-c7"):08x}-168.jpg') == b'', 'a WebP answer is the server\'s stand-in picture: an empty marker, no art')
    m = machine(site=Site(getCoverArt={'rc': 7}))
    run_one(m, 'sba_cover', 'c6')
    expect(state(m, K['COVER'], 'c6') == (ST['FAIL'], R['NET']) and call(m, 'sba_cover_have', 'c6') == 0, 'a network error leaves no marker (it is asked again later)')
    m = machine(site=Site(getCoverArt={'body': JPEG}))
    m.free_mb = 3
    run_one(m, 'sba_cover', 'c7')
    expect(state(m, K['COVER'], 'c7') == (ST['FAIL'], R['CARDFULL']) and call(m, 'sba_cover_have', 'c7') == 0, 'a nearly full card: no cover written')
    expect(call(m, 'sba_cover', '') == R['NOTFOUND'], 'an empty cover id: SBA_NOTFOUND')
    # a track shows its album's cover file (the one phase 2 fetched), not its own "mf-" cover: sba_track_cover(album id, own cover id, path, cap, ask)
    site = Site(getCoverArt={'body': JPEG})
    m = machine(site=site)
    albums = [dict(id=f'al{i}', cover=f'al-al{i}_5f') for i in range(1, 6)] + [dict(id='nocover', cover='')]   # (written in albums.idx order; the hashes are not in id order)
    seed(m, f'{ND}/albums.idx', 'album', albums)
    buf = m.alloc(128)
    file = lambda cover: f'{COVERS}/{fnv(cover):08x}-168.jpg'

    def track_cover(album, own, ask=1): return call(m, 'sba_track_cover', album, own, buf, 128, ask)

    def asked(): return [site.query(i)['id'] for i, v in enumerate(site.views()) if v == 'getCoverArt']
    expect(track_cover('al3', 'mf-s1_aa', 0) == 0 and not site.urls, 'ask 0 only looks at the card: nothing there, nothing asked')
    r, th = ask(m, 'sba_track_cover', 'al3', 'mf-s1_aa', buf, 128, 1)
    expect(r == 0 and th is not None and state(m, K['COVER'], 'al-al3_5f')[0] == ST['LOAD'] and state(m, K['COVER'], 'mf-s1_aa')[0] == ST['NONE'],
           'the album\'s cover is not cached: 0 and the ALBUM\'s cover id is queued, never the song\'s own')
    drain(m, th)
    expect(asked() == ['al-al3_5f'] and track_cover('al3', 'mf-s1_aa') == 1 and m.read_cstr(buf) == file('al-al3_5f'), 'the album\'s file arrives: 1 and its path')
    n0 = len(site.urls)
    expect(all(track_cover('al3', f'mf-s{i}_aa') == 1 and m.read_cstr(buf) == file('al-al3_5f') for i in range(2, 30)) and len(site.urls) == n0 and track_cover('al3', 'mf-s9_aa', 0) == 1,
           'every other song of the album answers 1 with the same file, no request (29 songs, 29 different own cover ids)')
    m.put(file('al-al5_5f'), JPEG)
    r, th = ask(m, 'sba_track_cover', 'al1', '', buf, 128, 1)
    expect(track_cover('al5', 'mf-zz_aa') == 1 and m.read_cstr(buf) == file('al-al5_5f') and r == 0 and th is not None and state(m, K['COVER'], 'al-al1_5f')[0] == ST['LOAD'],
           'a song with no cover id of its own still shows its album\'s; the first lookup of an album asks for its cover')
    drain(m, th)
    m.put(file('al-al2_5f'), b'')
    expect(track_cover('al2', 'mf-s1_aa') == -1 and state(m, K['COVER'], 'mf-s1_aa')[0] == ST['NONE'], 'an album the server has no picture for (empty marker): -1, the song\'s own cover is not tried')
    # the album is unknown, or has no coverArt: the song's own cover
    m.put(file('mf-own_aa'), JPEG)
    expect(track_cover('', 'mf-own_aa') == 1 and m.read_cstr(buf) == file('mf-own_aa') and track_cover('zz', 'mf-own_aa') == 1 and track_cover('nocover', 'mf-own_aa') == 1,
           'a song with no album id, an album that is not in albcov.idx, or an album with no coverArt shows its own cover file')
    r, th = ask(m, 'sba_track_cover', 'zz', 'mf-new_aa', buf, 128, 1)
    expect(r == 0 and th is not None and state(m, K['COVER'], 'mf-new_aa')[0] == ST['LOAD'] and track_cover('zz', '') == -1 and track_cover('', '', 0) == -1,
           'and asks for it when it is not cached; no cover at all: -1')
    drain(m, th)
    # albcov.idx is read again when a sync replaces it, and gone with the cache
    seed(m, f'{ND}/albums.idx', 'album', [dict(id='al3', cover='al-al3_6e')])
    expect(track_cover('al3', 'mf-s1_aa', 0) == 1, 'a changed albcov.idx is not read until a sync or a Sign Out moves it (the copy in memory answers)')
    call(m, 'sba_conf_clear')
    m.put(file('mf-s1_aa'), JPEG)
    expect(f'{ND}/albcov.idx' not in m.fs and track_cover('al3', 'mf-s1_aa', 0) == 1 and m.read_cstr(buf) == file('mf-s1_aa'), 'Sign Out removes albcov.idx and the copy: the song falls back to its own cover')
    # a stale albcov.idx (its row is another album, or beyond albums.idx): the album's row is read back only to ask, and the song's own cover is used
    m = machine(site=Site(getCoverArt={'body': JPEG}))
    seed(m, f'{ND}/albums.idx', 'album', [dict(id='x1', cover='al-x1'), dict(id='x2', cover='al-x2')])
    m.put(f'{ND}/albcov.idx', acov_file([dict(id='x2', cover='al-x2'), dict(id='x3', cover='al-x3')]))   # (x2 claims row 0, x3 row 1: both rows name other albums)
    buf = m.alloc(128)
    r, th = ask(m, 'sba_track_cover', 'x2', 'mf-x2_aa', buf, 128, 1)
    expect(r == 0 and th is not None and state(m, K['COVER'], 'mf-x2_aa')[0] == ST['LOAD'] and state(m, K['COVER'], 'al-x2')[0] == ST['NONE'],
           'an albcov.idx row that does not name the album in albums.idx: ignored, the song\'s own cover is asked for')


def play(ctx):
    expect = ctx.expect
    m = machine()
    buf = m.alloc(1100)
    expect(call(m, 'sba_stream_url', buf, 1024, 't1/x') == 0, 'a stream address is made')
    url = m.read_cstr(buf)
    q = {k: v[0] for k, v in parse_qs(urlparse(url).query).items()}
    expect(url.startswith(URL + '/rest/stream.view?') and q['id'] == 't1/x' and 't1%2Fx' in url and q['format'] == 'raw' and q['u'] == 'alice' and PASSWORD not in url
           and hashlib.md5((PASSWORD + q['s']).encode()).hexdigest() == q['t'], 'stream.view with the escaped id, format=raw (no transcoding), a salted token, no password')
    expect(q['s'] == SALT and q['t'] == secret(PASSWORD)[16:], 'the salt and the token are the saved secret\'s (nothing is made from a password per request)')
    expect(call(m, 'sba_stream_url', buf, 20, 't1') == -1 and call(m, 'sba_stream_url', buf, 1024, '') == -1 and call(machine(conf=False), 'sba_stream_url', buf, 1024, 't1') == -1,
           'a small buffer, an empty id or no server: -1')
    for suffix, want in (('dsf', 1), ('DFF', 1), ('dsd', 0), ('flac', 0), ('mp3', 0), ('', 0), ('dsfx', 0)):
        got = call(m, 'sba_is_dsd', suffix)
        expect(got == want, f'sba_is_dsd({suffix!r}) == {want}')
    # the queue record's file name
    def fname(**kw):
        t = m.alloc(struct.calcsize(TRACK))
        m.u.mem_write(t, row('track', **kw))
        n = call(m, 'sba_track_filename', buf, 64, t)
        return n, m.read_cstr(buf) if n >= 0 else None
    expect(fname(title='Song', suffix='flac') == (9, 'Song.flac'), 'title.suffix')
    expect(fname(title='A/B\tC', suffix='mp3')[1] == 'A_B_C.mp3', 'a slash and control characters are replaced')
    expect(fname(title='', suffix='dsf') == (12, 'Untitled.dsf'), 'no title: Untitled')
    expect(fname(title='T', suffix='f/la')[1] == 'T', 'a suffix with odd characters is left off')
    n, name = fname(title='音' * 40, suffix='flac')
    expect(0 < n < 64 and name.endswith('.flac') and len(name.encode('latin-1')) == n and name.encode('latin-1')[:-5].decode('utf-8') == '音' * ((n - 5) // 3), 'a long title is cut at a character boundary and keeps the suffix')
    # the queue map
    ids = ['t%d' % i for i in range(3)] + ['t0']          # a repeated id collides
    tracks = m.alloc(struct.calcsize(TRACK) * 4)
    for i, ident in enumerate(ids):
        m.u.mem_write(tracks + i * struct.calcsize(TRACK), row('track', id=ident, cover=f'cv-{ident}', title=ident, album_id=f'al-{ident}', suffix='flac', size=1000 * (i + 1)))
    recs = m.alloc(16)
    call(m, 'sba_queue_note', tracks, 4, recs)
    rec = [struct.unpack('<i', bytes(m.u.mem_read(recs + 4 * i, 4)))[0] for i in range(4)]
    expect(rec[0] == -((fnv('t0') & 0x3fffffff) + 2) and all(r <= -2 for r in rec) and len(set(rec)) == 4 and rec[3] == rec[0] - 1, f'synthetic REC_IDs are -(FNV-1a & 0x3fffffff) - 2, a collision is bumped: {rec}')
    expect(m.read_cstr(call(m, 'sba_rec_track', rec[1])) == 't1' and m.read_cstr(call(m, 'sba_rec_track', rec[3])) == 't0' and m.read_cstr(call(m, 'sba_rec_track', -999)) == '' and m.read_cstr(call(m, 'sba_rec_track', 5)) == '',
           'sba_rec_track maps a queue record back to its track id, "" for anything else')
    expect([call(m, 'sba_rec_size', rec[i]) for i in range(3)] == [1000, 2000, 3000] and call(m, 'sba_rec_size', -999) == 0 and call(m, 'sba_rec_size', 5) == 0,
           'sba_rec_size: the server size noted with the queue, 0 for an unknown or local record')
    m.put(f'{COVERS}/{fnv("cv-t1"):08x}-168.jpg', JPEG)
    record = m.alloc(0x60)
    m.setword(record, rec[1] & 0xffffffff)
    p = call(m, 'sba_now_cover', record)
    expect(p and m.read_cstr(p) == f'{COVERS}/{fnv("cv-t1"):08x}-168.jpg', 'sba_now_cover: the playing record -> its cover file in the Navidrome folder')
    m.setword(record, rec[2] & 0xffffffff)
    r, th = ask(m, 'sba_now_cover', record)
    expect(r == 0 and th and state(m, K['COVER'], 'cv-t2') == (ST['LOAD'], 0), 'no cover file yet: NULL, and the cover is asked for')
    drain(m, th)
    r, th = ask(m, 'sba_now_cover', record)
    expect(r == 0 and not th, 'asked once: a repeat while it is queued or after it failed starts nothing')
    m.setword(record, 7)
    expect(call(m, 'sba_now_cover', record) == 0 and call(m, 'sba_now_cover', 0) == 0, 'a local record or NULL: NULL')
    # sba_rec_cover: the same lookup with its answer kept apart (1 there, 0 on its way, -1 none)
    path = m.alloc(160)
    m.setword(record, rec[1] & 0xffffffff)
    expect(call(m, 'sba_rec_cover', record, path, 160) == 1 and m.read_cstr(path) == f'{COVERS}/{fnv("cv-t1"):08x}-168.jpg', 'sba_rec_cover: 1 and the path of a cached cover')
    m.setword(record, rec[0] & 0xffffffff)
    r, th = ask(m, 'sba_rec_cover', record, path, 160)
    expect(r == 0 and th, 'sba_rec_cover: a cover not cached yet is asked for and answers 0 (look again)')
    drain(m, th)
    m.setword(record, rec[2] & 0xffffffff)
    expect(call(m, 'sba_rec_cover', record, path, 160) == -1, 'sba_rec_cover: a cover whose ask failed answers -1 (the placeholder), not asked again')
    m.put(f'{COVERS}/{fnv("cv-t0"):08x}-168.jpg', b'')
    m.setword(record, rec[0] & 0xffffffff)
    expect(call(m, 'sba_rec_cover', record, path, 160) == -1, 'sba_rec_cover: the server has no picture (an empty marker file): -1')
    m.setword(record, 7)
    expect(call(m, 'sba_rec_cover', record, path, 160) == -1 and call(m, 'sba_rec_cover', 0, path, 160) == -1, 'sba_rec_cover: a local record or NULL: -1, nothing asked')
    # sba_rec_row: what the map kept (id, cover, album, suffix, size) so a queue record can be starred or downloaded
    out = m.alloc(struct.calcsize(TRACK))
    t1 = unrow('track', bytes(m.u.mem_read(out, struct.calcsize(TRACK)))) if call(m, 'sba_rec_row', rec[1], out) == 1 else None
    expect(t1 and (t1[0], t1[4], t1[5], t1[6], t1[11]) == ('t1', 'al-t1', 'cv-t1', 'flac', 2000) and not t1[1], 'sba_rec_row: id, album id, cover, suffix and size of the queue record\'s track, the rest zero')
    # the scrobble: one request, no status record, no generation move; the guard and the server's answer are its result and nobody's news
    ms = machine(); seen = []
    ms.curl_site = lambda url, o: (seen.append(url), {'body': ok_json()})[1]
    g0 = gen(ms)
    r = run_one(ms, 'sba_scrobble', 't1/x')
    expect(r == 0 and len(seen) == 1 and '/rest/scrobble.view?' in seen[0] and 'id=t1%2Fx' in seen[0] and seen[0].endswith('&submission=true') and PASSWORD not in seen[0],
           f'sba_scrobble: scrobble.view with the escaped id and submission=true ({seen})')
    expect(gen(ms) == g0 and state(ms, K['SCROBBLE'], 't1/x')[0] == ST['NONE'] and not busy(ms), 'it moves no generation and leaves no status record; the worker ends')
    ms.curl_site = lambda url, o: {'body': err_json(70)}
    expect(run_one(ms, 'sba_scrobble', 'gone') == 0 and gen(ms) == g0, 'a refusal by the server is nobody\'s news')
    ms.wifi = -1
    expect(call(ms, 'sba_scrobble', 't1') == R['NOWIFI'] and call(ms, 'sba_scrobble', '') == R['NOTFOUND'], 'no Wi-Fi: the guard\'s answer, nothing queued; an empty id is refused')
    # the album artist of a cached album (the download's folder)
    ma = machine(); out2 = ma.alloc(200)
    seed(ma, f'{ND}/albums.idx', 'album', [dict(id='a1', name='Kind of Blue', artist='Miles Davis'), dict(id='a2', name='ZZ', artist=''), dict(id='a3', name='Mix', artist='Various Artists')])
    expect(call(ma, 'sba_album_artist', 'a3', out2, 200) == 1 and ma.read_cstr(out2) == 'Various Artists' and call(ma, 'sba_album_artist', 'a1', out2, 200) == 1 and ma.read_cstr(out2) == 'Miles Davis',
           'sba_album_artist: the artist of an album in albums.idx')
    expect(call(ma, 'sba_album_artist', 'a2', out2, 200) == 0 and call(ma, 'sba_album_artist', 'nope', out2, 200) == 0 and call(ma, 'sba_album_artist', '', out2, 200) == 0
           and call(machine(), 'sba_album_artist', 'a1', out2, 200) == 0, 'an album with no artist, one that is not there, an empty id or no albums.idx: 0')
    expect(call(m, 'sba_rec_row', 7, out) == 0 and call(m, 'sba_rec_row', -999, out) == 0, 'sba_rec_row: a local or unknown record is not ours')
    call(m, 'sba_queue_note', tracks, 1, recs)
    expect(m.read_cstr(call(m, 'sba_rec_track', rec[1])) == '', 'a new queue replaces the map')


def urls(ctx):
    """sbn_url leaves a terminated string in every shape (id only, id + extra, no id, an escaped id, stream): the output buffer and the stack are pre-filled with 'A', so a missing terminator
    shows as trailing garbage (sbn_urlenc writes none)."""
    expect = ctx.expect
    m = machine()
    out = m.alloc(1024)
    shapes = [('getArtist', 'ar 1/x', None), ('getAlbum', 'al1', None), ('getPlaylist', 'pl1', None), ('download', 'tr-1', None), ('star', 'a\u00e9b', None), ('getArtists', None, None),
              ('getAlbumList2', None, '&type=newest&size=500'), ('search3', None, '&query=a%20b'), ('getArtist', 'ar1', '&x=1'), ('stream', 'tr-1', None), ('getCoverArt', 'cv-1', '&size=240')]
    bad = []
    for view, ident, extra in shapes:
        m.u.mem_write(out, b'A' * 1024)
        m.u.mem_write(STACK - 0x20000, b'A' * 0x20000)
        r = call(m, 'sbn_url', out, 1024, URL, 'alice', secret(PASSWORD), view, ident or 0, extra or 0)
        u = m.read_cstr(out)
        q = parse_qs(urlparse(u).query, keep_blank_values=True)
        want = {'u': ['alice'], 'v': ['1.16.1'], 'c': ['m1plus-music'], 'f': ['json']}
        if ident is not None: want['id'] = [ident]
        if view == 'stream': want['format'] = ['raw']
        want.update({k: v for k, v in parse_qs((extra or '').lstrip('&')).items()})
        got = {k: v for k, v in q.items() if k not in ('t', 's')}
        if r != 0 or got != want or 'AAAA' in u or not u.startswith(f'{URL}/rest/{view}.view?u=alice&t='):
            bad.append((view, ident, extra, r, u[-40:]))
    expect(not bad, f'every request shape ends where its last parameter ends, with a dirty buffer and stack ({bad[:2]})')
    m.u.mem_write(out, b'A' * 64)
    r = call(m, 'sbn_url', out, 40, URL, 'alice', secret(PASSWORD), 'getAlbum', 'al1', 0)
    expect(r == -1, 'an output too small for the request fails')
    expect(call(m, 'sbn_url', out, 1024, URL, 'alice', PASSWORD, 'ping', 0, 0) == -1 and call(m, 'sbn_url', out, 1024, URL, 'alice', secret(PASSWORD) + '0', 'ping', 0, 0) == -1
           and call(m, 'sbn_url', out, 1024, URL, 'alice', secret(PASSWORD).upper(), 'ping', 0, 0) == -1, 'a login that is not a secret (a password, a longer or upper-case text) makes no address')


def bg_lib(counts=(100, 100, 30), **routes):
    """A scripted library: albums a0.. with counts[i] songs each, search3 serving them interleaved (so no album is contiguous) in pages of 100, getAlbum serving one album in disc / track order.
    Returns (site, songs in the order search3 gives them, album ids)."""
    ids = [f'a{i}' for i in range(len(counts))]
    by = {a: [dict(id=f'{a}-t{t}', title=f'{a} T{t}', artist='Art', album=f'Album {a}', albumId=a, coverArt=f'al-{a}', track=t % 20 + 1, discNumber=t // 20 + 1, suffix='flac',
                   size=1000 + t, duration=100 + t, year=2020) for t in range(n)] for a, n in zip(ids, counts)}
    songs = [by[a][t] for t in range(max(counts)) for a in ids if t < len(by[a])]

    def page(url, o):
        off = int(parse_qs(urlparse(url).query)['songOffset'][0])
        return {'body': ok_json(searchResult3={'song': songs[off:off + 100]})}

    def album(url, o):
        a = parse_qs(urlparse(url).query)['id'][0]
        return {'body': ok_json(album={'id': a, 'name': f'Album {a}', 'coverArt': f'al-{a}', 'year': 2020, 'song': sorted(by[a], key=lambda s: (s['discNumber'], s['track']))})}
    site = Site(getAlbumList2={'body': ok_json(albumList2={'album': [dict(id=a, name=f'Album {a}', artist='Art', artistId='ar1', songCount=n, duration=n * 100, coverArt=f'al-{a}', created='2024-01-02T03:04:05Z')
                                                                      for a, n in zip(ids, counts)]})},
                getArtists={'body': ok_json(artists={'index': []})}, getPlaylists={'body': ok_json(playlists={'playlist': []})}, getStarred2={'body': ok_json(starred2={})},
                search3=page, getCoverArt={'body': JPEG}, getAlbum=album, **routes)
    return site, songs, ids


def bg_machine(site, **kw):
    m = machine(site=site, **kw)
    m.wall = 1800000000
    return m


def bg_progress(m):
    """(kind, done, total) of sba_bg_progress, read from inside a callback (the emulator is running)."""
    d, t = m.alloc(4), m.alloc(4)
    k = m.nested(PSYMS['sba_bg_progress'], d, t)
    return (k, m.word(d), m.word(t))


def bg_run(m):
    """A sync, the worker run to its end."""
    r = run_one(m, 'sba_sync')
    assert r == 0, r


def sleeps_of(m): return len([c for c in m.calls if c[0] == 'sleep'])


def bg_stage(m):
    t = m.fs.get(f'{ND}/bg.txt')
    return tuple(int(x) for x in t.split()) if t else None


def big(ctx):
    """A response bigger than the old 512 KiB buffer: the sink grows by doubling (64 KiB first) up to SBN_RESPONSE_MAX (4 MiB), a larger one fails cleanly, and the buffer is given back after the request."""
    expect = ctx.expect
    CAP = 4 << 20
    pad = 'x' * 160

    def entries(n, pad=pad): return [{'id': f't{i}', 'title': f'Song {i}', 'artist': 'Artist', 'album': 'Album', 'albumId': 'al1', 'coverArt': f'cv-{i}', 'suffix': 'flac', 'track': i % 20 + 1, 'comment': pad} for i in range(n)]
    pl = ok_json(playlist={'id': 'p1', 'entry': entries(3000)})
    expect(512 * 1024 < len(pl) < CAP, f'the fixture playlist is over the old limit and under the new ({len(pl)} bytes)')
    site = Site(getPlaylist={'body': pl, 'chunk': 65536})
    m = machine(site=site)
    run_one(m, 'sba_fetch_playlist', 'p1')
    calls = list(m.calls)   # (every later call clears the log)
    rows = read_rows(m, f'{ND}/pl/p1.idx', 'track')
    expect(state(m, K['PLAYLIST'], 'p1') == (ST['OK'], 0) and rows and len(rows) == 3000 and rows[0][0] == 't0' and rows[2999][0] == 't2999', f'a 3000-track getPlaylist opens whole ({len(rows or [])} rows)')
    sizes = [c[1] for c in calls if c[0] == 'calloc' and c[1] >= 64 * 1024 and c[1] & (c[1] - 1) == 0]
    expect(sizes[:4] == [1 << 16, 1 << 17, 1 << 18, 1 << 19] and sizes[-1] >= 1 << 20, f'the body buffer started at 64 KiB and doubled ({sizes[:6]})')
    frees = [c for c in calls if c[0] == 'free']
    expect(frees and any(c[1] != 0 for c in frees), 'and the grown buffer was freed after the request')
    # the same list is the album page's: SBA_ALBUM_TRACKS rows are kept
    site = Site(getAlbum={'body': ok_json(album={'id': 'al1', 'name': 'A', 'song': entries(3200)}), 'chunk': 65536})
    m = machine(site=site)
    run_one(m, 'sba_fetch_album', 'al1')
    expect(len(read_rows(m, f'{ND}/al/al1.idx', 'track') or []) == 3000, 'an album or playlist keeps at most 3000 tracks')
    # a response over the cap fails the transfer and keeps nothing
    over = ok_json(playlist={'id': 'p1', 'entry': []}) + b' ' * (CAP + 1)
    exact = bytearray(ok_json(playlist={'id': 'p1', 'entry': []})); exact += b' ' * (CAP - 1 - len(exact))
    site = Site(getPlaylist={'body': over, 'chunk': 65536})
    m = machine(site=site)
    run_one(m, 'sba_fetch_playlist', 'p1')
    expect(state(m, K['PLAYLIST'], 'p1')[0] == ST['FAIL'] and f'{ND}/pl/p1.idx' not in m.fs, 'a response over 4 MiB fails the request and writes no file')
    site.routes['getPlaylist'] = {'body': bytes(exact), 'chunk': 65536}
    run_one(m, 'sba_fetch_playlist', 'p1')
    expect(state(m, K['PLAYLIST'], 'p1') == (ST['OK'], 0), 'a response of 4 MiB less one byte (the buffer is full with its NUL) is read')
    m.calloc_fail_size = CAP
    site.routes['getPlaylist'] = {'body': ok_json(playlist={'id': 'p1', 'entry': entries(10)}) + b' ' * (3 << 20), 'chunk': 65536}
    run_one(m, 'sba_fetch_playlist', 'p1')
    expect(state(m, K['PLAYLIST'], 'p1')[0] == ST['FAIL'] and busy(m) == 0, 'no memory for the next doubling: the request fails cleanly')
    m.calloc_fail_size = 0
    # getStarred2 with 1500 favourite songs (the sync's last step)
    star = ok_json(starred2={'song': entries(1500, 'x' * 400), 'album': [{'id': 'a3', 'name': 'Album 3'}]})
    expect(len(star) > 512 * 1024, f'the favourites fixture is over the old limit ({len(star)} bytes)')
    site = Site(getAlbumList2={'body': ok_json(albumList2={'album': []})}, getArtists={'body': ok_json(artists={'index': []})}, getPlaylists={'body': ok_json(playlists={'playlist': []})},
                getStarred2={'body': star, 'chunk': 65536}, search3={'body': songs_json([])})
    m = machine(site=site)
    m.wall = 1800000000
    run_one(m, 'sba_sync')
    rows = read_rows(m, f'{ND}/starred.idx', 'track')
    expect(state(m, K['SYNC']) == (ST['OK'], 0) and rows and len(rows) == 1500 and rows[1499][0] == 't1499', f'a sync with 1500 favourites keeps them all ({len(rows or [])})')
    out = m.alloc(8)
    expect(call(m, 'sba_starred_tracks', out) == 1500, 'and the Favorites list reads them all')


def relogin(m):
    for fn, v in (('sba_conf_url_set', URL), ('sba_conf_user_set', 'alice'), ('sba_conf_password_set', PASSWORD)):
        assert call(m, fn, v) == 0


def hearts(ctx):
    """starred.idx is the truth for every heart on the page side; the stat record keeps the entries in use; a cancelled star is not put back."""
    expect = ctx.expect
    site = Site(star={'body': ok_json()}, unstar={'body': ok_json()})
    m = machine(site=site)
    size = struct.calcsize(TRACK)
    files = [dict(id='t0', title='A', album_id='al1', track=1, starred=0), dict(id='t1', title='B', album_id='al1', track=2, starred=1),
             dict(id='t2', title='C', album_id='al1', track=3, starred=0), dict(id='t3', title='D', album_id='al1', track=4, starred=1)]
    seed(m, f'{ND}/songs.idx', 'track', files)
    seed(m, f'{ND}/al/al1.idx', 'track', files)
    out = m.alloc(8)

    def flags(fn='sba_album_tracks', *args):
        n = call(m, fn, *args, out) if fn == 'sba_album_tracks' else call(m, fn, out)
        r = [struct.unpack(TRACK, bytes(m.u.mem_read(m.word(out + 4) + i * size, size)))[-2] for i in range(max(n, 0))]
        call(m, 'sba_free_tracks', out)
        return r

    def window():
        buf = m.alloc(4 * size)
        n = call(m, 'sba_songs_window', 0, 4, buf)
        return [struct.unpack(TRACK, bytes(m.u.mem_read(buf + i * size, size)))[-2] for i in range(n)]
    expect(flags('sba_album_tracks', 'al1') == [0, 1, 0, 1] and window() == [0, 1, 0, 1], 'no starred.idx (no sync yet): the files\' own flags stand, in an album and in the Songs window')
    m.put(f'{ND}/starred.idx', cache_file('track', [row('track', id='t0', starred=1), row('track', id='t2', starred=1)]))
    expect(flags('sba_album_tracks', 'al1') == [0, 1, 0, 1], 'a starred.idx the worker did not commit (no counter move) is not read again: the set is the one of before')
    # the set is read when first needed after a counter move: a sync's starred list does it (the file put above was not committed by the worker)
    m.curl_site = Site(getAlbumList2={'body': ok_json(albumList2={'album': [{'id': 'a0', 'name': 'A', 'songCount': 1}]})}, getArtists={'body': ok_json(artists={})},
                       getPlaylists={'body': ok_json(playlists={})}, getStarred2={'body': ok_json(starred2={'song': [{'id': 't0', 'title': 'A', 'starred': '2024-05-01T10:00:00Z'}, {'id': 't2', 'title': 'C', 'starred': '2024-05-01T10:00:00Z'}]})},
                       search3={'body': songs_json([])}, getCoverArt={'body': JPEG})
    m.wall = 1800000000
    run_one(m, 'sba_sync')
    seed(m, f'{ND}/songs.idx', 'track', files)
    seed(m, f'{ND}/al/al1.idx', 'track', files)
    expect(flags('sba_album_tracks', 'al1') == [1, 0, 1, 0] and window() == [1, 0, 1, 0],
           'the sync replaced starred.idx: a row whose file flag is 0 but whose id is in it reads starred, one whose flag is 1 but is not in it reads 0, in an album and in the Songs window')
    expect(flags('sba_starred_tracks') == [1, 1], 'the starred.idx rows themselves stay starred')
    call(m, 'sba_conf_clear')   # Sign Out: the cache goes and the set with it
    relogin(m)
    seed(m, f'{ND}/songs.idx', 'track', files)
    seed(m, f'{ND}/al/al1.idx', 'track', files)
    expect(flags('sba_album_tracks', 'al1') == [0, 1, 0, 1], 'after a cache clear, with no starred.idx, the files\' flags stand again (the old set is dropped)')
    m.curl_site = Site(getAlbumList2={'body': ok_json(albumList2={'album': [{'id': 'a0', 'name': 'A', 'songCount': 1}]})}, getArtists={'body': ok_json(artists={})},
                       getPlaylists={'body': ok_json(playlists={})}, getStarred2={'body': ok_json(starred2={'song': [{'id': 't3', 'title': 'D', 'starred': '2024-05-01T10:00:00Z'}, {'id': 't2', 'title': 'C', 'starred': '2024-05-01T10:00:00Z'}]})},
                       search3={'body': songs_json([])}, getCoverArt={'body': JPEG})
    m.wall = 1800000000
    run_one(m, 'sba_sync')
    seed(m, f'{ND}/songs.idx', 'track', files)
    seed(m, f'{ND}/al/al1.idx', 'track', files)
    expect(flags('sba_album_tracks', 'al1') == [0, 0, 1, 1], 'and the next sync\'s starred.idx (t2, t3) is read')
    m.curl_site = site
    # the overlay is on top: a star the worker has not finished, then the worker replacing starred.idx (a reload)
    t = m.alloc(size)
    m.u.mem_write(t, row('track', id='t1', title='B', album_id='al1', track=2))
    r, th = ask(m, 'sba_star', t, 1)
    expect(r == 0 and flags('sba_album_tracks', 'al1') == [0, 1, 1, 1], 'a star in flight (overlay) wins over a starred.idx that does not have the track')
    u = m.alloc(size)
    m.u.mem_write(u, row('track', id='t3', title='D', album_id='al1', track=4))
    r2, th2 = ask(m, 'sba_star', u, 0)
    expect(r2 == 0 and th2 is None and flags('sba_album_tracks', 'al1') == [0, 1, 1, 0], 'and an unstar in flight wins over a starred.idx that has it')
    drain(m, th)
    expect(flags('sba_album_tracks', 'al1') == [0, 1, 1, 0] and window() == [0, 1, 1, 0]
           and sorted(x[0] for x in read_rows(m, f'{ND}/starred.idx', 'track')) == ['t1', 't2'], 'the worker committed both: starred.idx has t1 and t2 and the set was read again')
    # the status record: the sync, the Songs pager and the search keep their entry through 60 other requests; an ordinary entry is replaced in its turn
    m = machine(site=Site(search3={'body': songs_json(['s0'])}))
    m.wall = 1800000000
    run_one(m, 'sba_sync')
    run_one(m, 'sba_fetch_songs', 0)
    run_one(m, 'sba_search', 'x')
    run_one(m, 'sba_fetch_album', 'first')
    want = [state(m, K['SYNC']), state(m, K['SONGS']), state(m, K['SEARCH']), state(m, K['ALBUM'], 'first')]
    expect(all(w[0] != ST['NONE'] for w in want), f'four finished requests have their status ({want})')
    for i in range(60):
        run_one(m, 'sba_fetch_album', f'other{i}')
    expect([state(m, K['SYNC']), state(m, K['SONGS']), state(m, K['SEARCH'])] == want[:3] and state(m, K['ALBUM'], 'first')[0] == ST['NONE'] and state(m, K['ALBUM'], 'other59')[0] != ST['NONE'],
           'after 60 other requests the sync, the Songs pager and the search still have their result; an ordinary entry was replaced')
    # a star cancelled while it runs (Sign Out): the unstar is not put back, so no starred.idx of the old server is made; the overlay is released
    m = machine()
    seed(m, f'{ND}/songs.idx', 'track', [dict(id='t1', title='One', starred=1)])
    m.put(f'{ND}/starred.idx', cache_file('track', [row('track', id='t1', title='One', starred=1)]))
    t = m.alloc(size)
    m.u.mem_write(t, row('track', id='t1', title='One'))

    def during(url, opts):
        if not hasattr(during, 'done'):
            during.done = True
            m.setword(PSYMS['sba'] + CANCEL_OFF, m.word(PSYMS['sba'] + CANCEL_OFF) + 1)
        return {'body': ok_json(), 'xfer': lambda u, sent, total: None}
    m.curl_site = during
    r, th = ask(m, 'sba_star', t, 0)
    drain(m, th)
    expect(read_rows(m, f'{ND}/starred.idx', 'track') == [] and call(m, 'sba_star_pending', 't1') == -1 and state(m, K['STAR'], 't1')[0] == ST['NONE'] and busy(m) == 0
           ,
           'an unstar cancelled during its request is not reverted (starred.idx stays without the track), the overlay is released and the status cleared')


SECTIONS = [cache, sync, songs, folders, star, hearts, cover, play, urls, big]


def run(ctx):
    for section in SECTIONS:
        section(ctx)
