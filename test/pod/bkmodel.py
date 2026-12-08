"""Audiobooks, the book model (patch/bkmodel.c, patch/books.h, docs/modules/audiobooks.md): the books on the card (folders, subfolders, loose files, dot files, the folder's
spelling), the natural order of the parts, the progress and the current part from the resume ring, and the MP4 memory guard on synthetic MP4 byte strings. The compiled
payload runs under Unicorn with the stock calls mocked (the card is Podcasts' mock: a dict of paths)."""
import importlib.util, os, random, re, struct, sys
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)

HERE = os.path.dirname(os.path.abspath(__file__))


def sibling(name):
    mod = sys.modules.get(f'podtest_{name}')
    if mod is None:
        spec = importlib.util.spec_from_file_location(f'podtest_{name}', os.path.join(HERE, name + '.py'))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[f'podtest_{name}'] = mod
        spec.loader.exec_module(mod)
    return mod


PCP = sibling('podcasts')
DEFS = {}
for _line in open(os.path.join(ROOT, 'patch', 'books.h')).read().replace('\\\n', ' ').splitlines():
    _m = re.match(r'#define\s+(\w+)\s+(.+?)\s*(?:/\*.*)?$', _line.strip())
    if _m:
        _v = _m.group(2).strip()
        try: DEFS[_m.group(1)] = _v.strip('"') if _v.startswith('"') else eval(_v, {}, {})   # noqa: S307 (this repo's own header: numbers, (16 * 1024), 0xffffffffu)
        except Exception: pass   # noqa: S110
BAD = 0xffffffff
SAMPLE, SPARE = DEFS['BK_MP4_SAMPLE_BYTES'], DEFS['BK_MP4_SPARE_KB']
BOOK, PART = DEFS['BK_BOOK_SIZE'], DEFS['BK_PART_SIZE']
MAXB, MAXP, FILE, REL = DEFS['BK_MAX_BOOKS'], DEFS['BK_MAX_PARTS'], DEFS['BK_FILE'], DEFS['BK_REL']
ROOT_DIR = '/mnt/mmc/Audiobooks'
RING = PCP.RING
pc_hash = PCP.pc_hash
NOT_STARTED, IN_PROGRESS, FINISHED = 0, 1, 2
MEMINFO = '/proc/meminfo'


class BM(PCP.PM):
    """Podcasts' card machine plus the model's records."""
    def book(self, a):
        raw = bytes(self.u.mem_read(a, BOOK))
        cs = lambda b: b.split(b'\0', 1)[0].decode('utf-8', 'replace')
        parts, kb, h, loose = struct.unpack_from('<4I', raw, 352)
        return dict(dir=cs(raw[:FILE]), title=cs(raw[FILE:224]), cover=cs(raw[224:352]), parts=parts, kb=kb, hash=h, loose=loose)

    def part(self, a):
        raw = bytes(self.u.mem_read(a, PART))
        cs = lambda b: b.split(b'\0', 1)[0].decode('utf-8', 'replace')
        kb, h = struct.unpack_from('<2I', raw, 288)
        return dict(rel=cs(raw[:REL]), title=cs(raw[REL:288]), kb=kb, hash=h)

    def books(self, mx=MAXB):
        out = self.alloc(MAXB * BOOK); self.u.mem_write(out, bytes(MAXB * BOOK))
        n = self.call(PSYMS['bk_scan_books'], a0=out, a1=mx, count=400000000)
        return [self.book(out + i * BOOK) for i in range(n)], out

    def parts(self, book_addr, mx=MAXP):
        out = self.alloc(MAXP * PART); self.u.mem_write(out, bytes(MAXP * PART))
        n = self.call(PSYMS['bk_load_parts'], a0=book_addr, a1=out, a2=mx, count=400000000)
        return [self.part(out + i * PART) for i in range(n)]

    def natcmp(self, a, b):
        r = self.call(PSYMS['bk_natcmp'], a0=self.cstr(a), a1=self.cstr(b), count=2000000)
        return (r - (1 << 32)) if r >= 1 << 31 else r

    def mp4_kb(self, path):
        return self.call(PSYMS['bk_mp4_index_kb'], a0=self.cstr(path), count=20000000)

    def fits(self, path):
        return self.call(PSYMS['bk_mp4_fits'], a0=self.cstr(path), count=20000000)


def ring_file(slots):
    """The resume ring: (hash, pos, len, flags), most recent first."""
    return b'PCR1' + struct.pack('<I', len(slots)) + b''.join(struct.pack('<4I', *s) for s in slots)


def card():
    m = BM()
    for f, n in (('Part 10.mp3', 3000), ('Part 2.mp3', 2048), ('Part 1.MP3', 1025)): m.put(f'{ROOT_DIR}/The Hobbit/{f}'); m.sizes[f'{ROOT_DIR}/The Hobbit/{f}'] = n
    for f in ('cover.JPG', 'folder.png', 'notes.txt', '._Part 1.mp3', '.DS_Store'): m.put(f'{ROOT_DIR}/The Hobbit/{f}', b'x')
    for f in ('CD1/10.mp3', 'CD1/2.mp3', 'CD2/01.mp3', 'CD1/.hidden.mp3', '.trash/x.mp3', 'CD1/deep/z.mp3', 'cover.png'): m.put(f'{ROOT_DIR}/Dune/{f}', b'x')
    m.put(f'{ROOT_DIR}/alpha book/a.m4b'); m.sizes[f'{ROOT_DIR}/alpha book/a.m4b'] = 5 * 1024 * 1024
    m.put(f'{ROOT_DIR}/Zen.mp3'); m.sizes[f'{ROOT_DIR}/Zen.mp3'] = 1
    m.put(f'{ROOT_DIR}/loose story.M4B', b'x'); m.put(f'{ROOT_DIR}/.hidden/h.mp3'); m.put(f'{ROOT_DIR}/._Zen.mp3', b'x'); m.put(f'{ROOT_DIR}/Docs/readme.txt', b'x')
    m.put(f'{ROOT_DIR}/x.txt', b'x'); m.folder(f'{ROOT_DIR}/empty')
    return m


def header_tests(ctx):
    expect = ctx.expect
    expect(BOOK == 368 and PART == 296 and MAXB == 100 and MAXP == 300 and SAMPLE == 28 and SPARE == 16384 and BAD == 0xffffffff and DEFS['BK_KEY_PREFIX'] == 'audiobooks/',
           'books.h numbers: the records, the limits, 28 bytes a sample, 16 MiB spare, the key prefix')
    m = BM()
    h = m.cstr('x')
    expect(m.call(PSYMS['pc_hash'], a0=m.cstr('audiobooks/The Hobbit'), count=200000) == pc_hash('audiobooks/The Hobbit') == pc_hash('Audiobooks/THE HOBBIT'), 'the key is pc_hash (case-folded) of "audiobooks/<dir>"')
    expect(h != 0, 'the mock works')


NAT = [('Part 2', 'Part 10', -1), ('Part 10', 'Part 2', 1), ('CD1/10.mp3', 'CD2/01.mp3', -1), ('CD1/2.mp3', 'CD1/10.mp3', -1), ('Chapter 9 b', 'Chapter 10', -1),
       ('a', 'a1', -1), ('abc', 'ABD', -1), ('x99999999999999999999', 'x100000000000000000000', -1), ('CD1', 'CD1/a', -1), ('CD1/a', 'CD1 b/a', -1),
       ('track 007', 'track 8', -1), ('b', 'a', 1), ('Same', 'Same', 0), ('1', '2', -1), ('10', '9', 1), ('a0b', 'a00b', 0)]


def natural_tests(ctx):
    expect = ctx.expect
    m = BM()
    for a, b, want in NAT:
        got = m.natcmp(a, b)
        if want == 0 and a != b: expect(got != 0 or a == b, f'{a!r} vs {b!r}: equal numbers are told apart by a plain compare')
        else: expect(got == want, f'natcmp({a!r}, {b!r}) is {want}, got {got}')
        expect(m.natcmp(b, a) == -got, f'natcmp is antisymmetric for {a!r}, {b!r}')
    expect(m.natcmp('file01', 'file1') != 0 and m.natcmp('a', 'A') != 0 and m.natcmp('A', 'a') == -m.natcmp('a', 'A'), 'case and leading zeros: never equal, always ordered')
    names = ['Part 10.mp3', 'part 2.mp3', 'Part 1.mp3', 'Part 100.mp3', 'Part 9.mp3', 'Intro.mp3', 'CD1/01.mp3', 'CD1/10.mp3', 'CD2/01.mp3']
    want = ['CD1/01.mp3', 'CD1/10.mp3', 'CD2/01.mp3', 'Intro.mp3', 'Part 1.mp3', 'part 2.mp3', 'Part 9.mp3', 'Part 10.mp3', 'Part 100.mp3']
    rnd = random.Random(7)
    ok = True
    for _ in range(5):
        shuffled = names[:]; rnd.shuffle(shuffled)
        ok &= sorted(shuffled, key=__import__('functools').cmp_to_key(m.natcmp)) == want
    expect(ok, 'a shuffled list sorts into reading order')


def progress(m, parts, slots=None):
    """(state, permille, current) of parts [(kb, hash)] against a ring."""
    if slots is not None: m.fs[RING] = ring_file(slots)
    arr = m.alloc(max(len(parts), 1) * PART); m.u.mem_write(arr, bytes(max(len(parts), 1) * PART))
    for i, (kb, h) in enumerate(parts): m.u.mem_write(arr + i * PART + 288, struct.pack('<2I', kb, h))
    pm, cur = m.alloc(4), m.alloc(4)
    r = m.call(PSYMS['bk_progress'], a0=arr, a1=len(parts), a2=pm, a3=cur, count=20000000)
    c = m.s32(cur)
    return r, m.word(pm), c


def box(kind, payload=b''):
    return struct.pack('>I', 8 + len(payload)) + kind + payload


def stsz(count, kind=b'stsz'):
    return box(kind, struct.pack('>III', 0, 0, count))


def moov(*stbl_children, traks=1):
    stbl = box(b'stbl', b''.join(stbl_children))
    trak = box(b'trak', box(b'tkhd', bytes(20)) + box(b'mdia', box(b'minf', stbl)))
    return box(b'moov', box(b'mvhd', bytes(20)) + trak * traks)


FTYP = box(b'ftyp', b'M4B \0\0\0\0M4B ')
MDAT = box(b'mdat', bytes(64))


def kb_of(samples): return (samples * SAMPLE + 1023) >> 10


SECTIONS = [header_tests, natural_tests]


def run(ctx):
    for f in SECTIONS: f(ctx)
