"""Covers kept while the computer holds the card (patch/covercache.c ck_*; docs/modules/covercache.md "Covers while the card is away"): every picture decoded from the card is copied into a
small LRU in RAM; with the card unmounted (a USB drive) a decode that cannot open its file takes the copy, and cc_url names a kept cover whose file it cannot see. With the card in, the
copies are never read."""
from harness import *   # noqa: F401,F403

URL = 'file:///mnt/mmc/.m1plus/covers/r00001234-168.jpg'


def pixels(seed, w=8, h=8):
    return bytes(((x * 31 + y * 7 + seed) & 255, (seed * 3) & 255, (x + y) & 255, 255)[c] for y in range(h) for x in range(w) for c in range(4))


def run(ctx):
    expect = ctx.expect
    m = Machine()
    out = m.alloc(64 * 64 * 4)

    def decode(url, size=4, box=1, fit=None):
        m.u.mem_write(out, bytes(size * size * 4))
        url_p = m.cstr(url)
        m.setword(STACK + 16, box if fit is None else fit); m.setword(STACK + 20, out)   # (o32: the fifth and sixth arguments on the caller's stack)
        r = m.call(PSYMS['cc_decode' if fit is None else 'cc_decode_fit'], a0=0x30000000, a1=url_p, a2=1, a3=size, count=40000000)
        return r, bytes(m.u.mem_read(out, size * size * 4))

    m.load_image = 0   # (the harness's loader fails unless a test says otherwise)
    m.images[URL] = (8, 8, pixels(1))
    r, first = decode(URL)
    expect(r == 1 and any(first), 'with the card in: the cover decodes from its file')
    # the computer takes the card: the file does not open
    m.images.pop(URL); m.load_image = 1; m.card_mounted = False
    r, again = decode(URL)
    expect(r == 1 and again == first, 'the card away: the same cover again, from the copy kept in RAM')
    r, _ = decode(URL, size=6)
    expect(r == 0, 'another size was never decoded: nothing kept for it, the caller\'s placeholder')
    r, _ = decode(URL, box=2)
    expect(r == 0, 'another crop (box) is another picture: not kept')
    r, _ = decode('file:///mnt/mmc/.m1plus/covers/r00009999-168.jpg')
    expect(r == 0, 'a cover never shown: nothing to keep, the placeholder')
    # cc_url sees the kept cover while the file is gone
    buf = m.alloc(80)
    got = m.call(PSYMS['cc_url'], a0=buf, a1=0x1234)
    expect(got == buf and m.read_cstr(buf) == URL, f'cc_url: the url of a kept cover while the card is away ({m.read_cstr(buf)!r})')
    expect(m.call(PSYMS['cc_url'], a0=buf, a1=0x9999) == 0, 'cc_url: a cover never kept is still no cover')
    # the card back: the copies are not read
    m.card_mounted = True
    r, _ = decode(URL)
    expect(r == 0, 'the card back and the file gone (deleted, rebuilt): the copy is not used')
    expect(m.call(PSYMS['cc_url'], a0=buf, a1=0x1234) == 0, 'cc_url with the card in: only what is on the card')
    # theme pictures (not on the card) are not copied
    m.load_image = 0; m.images['p_default'] = (8, 8, pixels(5))
    r, _ = decode('p_default')
    m.load_image = 1; m.card_mounted = False
    r2, _ = decode('p_default')
    expect(r == 1 and r2 == 0, 'a theme picture is never copied (only card files are)')
    # cc_decode_fit keeps its own copy (its background is part of what it made)
    m.card_mounted = True; m.load_image = 0; m.images[URL] = (8, 4, pixels(9, 8, 4))
    r, fitted = decode(URL, size=4, fit=0xff102030)
    m.images.pop(URL); m.load_image = 1; m.card_mounted = False
    r2, kept = decode(URL, size=4, fit=0xff102030)
    r3, _ = decode(URL, size=4, fit=0xff000000)
    expect(r == 1 and r2 == 1 and kept == fitted and r3 == 0, 'cc_decode_fit: kept with its background; another background is another picture')

    # the LRU: CC_KEEP_N pictures, CC_KEEP_BYTES in all; the oldest go first; a picture over a quarter of the budget is not kept
    m = Machine(); out = m.alloc(400 * 400 * 4); m.load_image = 0
    n = O['CC_KEEP_N']
    for i in range(n + 4):
        u = f'file:///mnt/mmc/.m1plus/covers/r{i:08x}-168.jpg'; m.images[u] = (8, 8, pixels(i))
        decode(u)
    m.load_image = 1; m.card_mounted = False
    kept = [decode(f'file:///mnt/mmc/.m1plus/covers/r{i:08x}-168.jpg')[0] for i in range(n + 4)]
    expect(kept == [0] * 4 + [1] * n, f'{n} pictures at most: the four oldest went ({kept.count(1)} kept)')
    m = Machine(); out = m.alloc(400 * 400 * 4); m.load_image = 0
    side = 1
    while (side + 1) ** 2 * 4 <= O['CC_KEEP_BYTES'] // 4: side += 1
    big = 'file:///mnt/mmc/a/big.jpg'
    m.images[big] = (8, 8, pixels(3))
    decode(big, size=side + 1)
    m.load_image = 1; m.card_mounted = False
    expect(decode(big, size=side + 1)[0] == 0, f'a picture over a quarter of the budget ({side + 1} px) is not kept')
    m.load_image = 0; m.card_mounted = True
    for i in range(5):
        u = f'file:///mnt/mmc/b/{i}.jpg'; m.images[u] = (8, 8, pixels(i))
        decode(u, size=side)
    m.load_image = 1; m.card_mounted = False
    kept = [decode(f'file:///mnt/mmc/b/{i}.jpg', size=side)[0] for i in range(5)]
    expect(kept == [0, 1, 1, 1, 1], f'{O["CC_KEEP_BYTES"]} bytes in all: four quarter-size pictures fit, the oldest made room for the fifth ({kept})')
