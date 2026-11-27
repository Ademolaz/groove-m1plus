"""Bluetooth Sync Volume (patch/btsync.c, docs/modules/btsync.md): the hook on set_devicevolume (0x4d6cf8, payload hook 47) and the tick bp_capacity runs.

The payload runs in Unicorn against the built demo. Stock's set_devicevolume behind the trampoline is a recording mock (a call with 100 is unity: mclSetVol(100, 100)), stock's volume key and slider
handlers run for real (their guards, their stores before the call and their read-backs after it), and libbtctl behaves as BlueZ does: the cached Volume changes only when the test delivers a
PropertiesChanged-like update (deliver()); a write is queued, never applied at once, and a headset may round what it is given."""
import os, struct
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)
import cdefs

D = cdefs.defines(os.path.join(ROOT, 'patch', 'btsync.h'), strings=True)
FILE, KILL = D['BTSYNC_FILE'], '/mnt/mmc/m1plus-off'
UP, DOWN, SLIDER, CONNECT, BOOT, DLNA = (D[n] for n in ('BSY_RA_UP', 'BSY_RA_DOWN', 'BSY_RA_SLIDER', 'BSY_RA_CONNECT', 'BSY_RA_BOOT', 'BSY_RA_DLNA'))
STEP, MAXH, CONFIRM = D['BSY_STEP'], D['BSY_MAX'], D['BSY_CONFIRM']
RESTORE = 0x4d8818   # reconfig_player's call: any other stock caller inside demo's text
PAYLOAD = 0xb00000   # a caller that is not demo's
OUT, BTSRC, MAXVOL, PAGEFLAG = (pod.DATA[n][0] for n in ('HEADSET_OUTPUT', 'BT_VOLUME', 'MAX_VOLUME', 'BT_RECV_PAGE'))
NONE = 0xffffffff
# Stock's volume dialog handlers (static disassembly of demo): run for real in the emulator, only their leaves are recorded.
H_UP, H_DOWN, H_SLIDER = 0x47df08, 0x47e06c, 0x47e1b8   # the Bluetooth branch is taken while headset_output is 2
WRITE_CFG, REFRESH, REFRESH2, RESET_TIMER = 0x4d6a2c, 0x47d664, 0x47de2c, 0x4d7874


def disp(h): return (h * 100 + MAXH // 2) // MAXH
def hs(d): return (d * MAXH + 50) // 100


class BM(Machine):
    """The hook with libbtctl, stock's set_devicevolume and the dialog's leaves mocked."""
    COUNT = True

    def __init__(self):
        super().__init__()
        self.handlers[PSYMS['stock_devicevolume_trampoline']] = 'stock_devicevolume'
        self.handlers.pop(pod.DEVVOL, None)   # set_devicevolume is the built demo's `j btsync_devicevolume`: the keys' handlers reach the hook for real
        self.cache = -1          # the transport's cached Volume (-1: no transport / no property)
        self.queue = []          # writes BlueZ has not answered yet
        self.set_fail = False
        self.rounding = lambda v: v   # what a headset makes of a value it is given
        self.digital = None      # the digital volume stock was last given (100 is unity)
        for a, n in ((WRITE_CFG, 'write_int_config'), (REFRESH, 'dialog_refresh'), (REFRESH2, 'dialog_refresh2'), (RESET_TIMER, 'reset_poweroptions_timer')):
            self.handlers[a] = n   # the leaves of stock's volume handlers: recorded, not run

    def _hook(self, u, address, size, _):
        name = self.handlers.get(address, '')
        a0 = u.reg_read(UC_MIPS_REG_A0)
        ret = None
        if name == 'btctl_transport_get_volume':
            self.calls.append(('get',)); ret = self.cache & 0xffffffff
        elif name == 'btctl_transport_set_volume':
            self.calls.append(('set', a0))
            if a0 >= 0x80 or self.set_fail: ret = NONE
            else: self.queue.append(a0); ret = 0
        elif name == 'stock_devicevolume':
            self.calls.append(('stock', a0)); self.digital = a0; ret = 0
        elif name == 'write_int_config': self.calls.append(('save', a0)); ret = 0   # [PLAYSET] BTVOLUME: the key handlers save btsource_volume as the call left it
        elif name in ('dialog_refresh', 'dialog_refresh2'): self.calls.append(('refresh', self.shown)); ret = 0   # the dialog shows btsource_volume (and sets the slider to it)
        elif name == 'reset_poweroptions_timer': ret = 0
        if ret is None: return super()._hook(u, address, size, _)
        u.reg_write(UC_MIPS_REG_V0, ret & 0xffffffff); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))

    def deliver(self):
        """BlueZ's PropertiesChanged for the writes queued: the cache takes the last one (as the headset rounds it)."""
        if self.queue: self.cache = self.rounding(self.queue[-1])
        self.queue = []

    @property
    def shown(self): return self.word(BTSRC)

    def loud(self):
        """The loudness in 0..127 units: the headset's level (what the cache will show) times the digital volume stock was last given."""
        pending = self.rounding(self.queue[-1]) if self.queue else self.cache
        return max(pending, 0) * (100 if self.digital is None else self.digital) / 100


def machine(h=40, saved=60, maxvol=100, output=2, way=1, setting=None):
    """Bluetooth the active output, a headset reporting Volume h (-1: none), the saved Bluetooth volume `saved` (what stock passes at connect), Max Volume maxvol, the setting file as given (None: none)."""
    m = BM()
    m.cache = h
    m.setword(OUT, output); m.out_way = way
    m.setword(BTSRC, saved); m.setword(MAXVOL, maxvol); m.setword(PAGEFLAG, 0)
    m.wall = 1000
    if setting is not None: m.fs[FILE] = setting
    return m


def dispatch(m, vol, ra):
    """btsync_dispatch(vol, ra): the calls it made."""
    m.call(PSYMS['btsync_dispatch'], a0=vol, a1=ra, count=200000)
    return list(m.calls)


def press(m, kind, vol=None):
    """A volume key or the slider through stock's own handler code: Up reads btsource_volume and does nothing at 100, Down does nothing at 0, both store the number +-1 and call set_devicevolume (our hook,
    entered with the real return address) and save btsource_volume as the call left it; the slider stores its value 0..100. Returns the calls."""
    if kind == 'slider':
        w, ev = m.alloc(0x40), m.alloc(0x40)
        m.setword(ev + 0x10, w); m.props[(w, 'value')] = vol
        m.call(H_SLIDER, a0=0x20001000, a1=ev, count=200000)
    else:
        m.call(H_UP if kind == 'up' else H_DOWN, a0=0x20001000, count=200000)
    return list(m.calls)


def sets(calls): return [c[1] for c in calls if c[0] == 'set']
def stocks(calls): return [c[1] for c in calls if c[0] == 'stock']
def saves(calls): return [c[1] for c in calls if c[0] == 'save']
def names(calls): return [c[0] for c in calls]


def connect(m):
    """The connect call: checkBluetoothStatus passes btsource_volume, the saved Bluetooth volume."""
    return dispatch(m, m.shown, CONNECT)


def tick(m, dt=1, killed=0):
    m.wall += dt
    m.call(PSYMS['btsync_tick'], a0=killed, count=200000)
    return list(m.calls)


def active(h=40, saved=60, **kw):
    """A headset connected with Sync Volume on: the link is adopted (its level shown, digital unity)."""
    m = machine(h=h, saved=saved, **kw)
    connect(m)
    return m


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------- the build

def pin_tests(ctx):
    expect = ctx.expect
    stock_demo, built = stock_demo_bytes(), built_demo_bytes()
    w = lambda b, a: struct.unpack_from('<I', b, pod.fileoff(b, a))[0]
    expect(tuple(w(stock_demo, pod.DEVVOL + 4 * i) for i in range(3)) == pod.DEVVOL_PROLOGUE and pod.DEVVOL == 0x4d6cf8
           and w(built, pod.DEVVOL) == ((2 << 26) | (PSYMS['btsync_devicevolume'] >> 2)) and w(built, pod.DEVVOL + 4) == 0,
           'set_devicevolume\'s prologue is stock\'s in the stock demo and `j btsync_devicevolume; nop` in the build')
    expect(all(w(stock_demo, a) == old and w(built, a) == old for a, old, _ in pod.BTSYNC_PINS), 'every pinned word is stock\'s, in the stock demo and in the build')
    expect(MANIFEST['hook_devicevolume'] == {'addr': pod.DEVVOL, 'target': PSYMS['btsync_devicevolume']}, 'the manifest records the hook')
    # the return addresses the hook tells apart: each follows a `jalr` / `bal` of set_devicevolume and its delay slot
    jalr = 0x0320f809
    expect(all(w(stock_demo, ra - 8) == jalr for ra in (UP, DOWN, SLIDER, DLNA)) and w(stock_demo, CONNECT - 8) == 0x0411027f and w(stock_demo, BOOT - 8) == 0x0411c08d
           and D['BSY_TEXT_LO'] <= RESTORE < D['BSY_TEXT_HI'] and MAXH == 127,
           'the six return addresses are the words after the calls\' delay slots (key up, key down, slider, DLNA: jalr; connect, boot: bal)')
    for ra, nm in ((UP, 'key up'), (DOWN, 'key down'), (SLIDER, 'slider')):   # the number is stored in the delay slot and read back after the call: our rewrite is what the handler saves
        expect(w(stock_demo, ra - 4) >> 26 == 0x2b, f'{nm}: the delay slot is a store (sw) of the new number')
    # the setting is listed on Settings Files, and in the order setfiles.c has it
    expect(pod_pages.SETTING_FILES[-1] == 'bluetooth-sync-volume' and FILE == '/mnt/data/m1plus/' + pod_pages.SETTING_FILES[-1], 'the setting file is the last of Settings Files')
    # a changed pinned word refuses the build
    for a, _, what in (pod.BTSYNC_PINS[0], pod.BTSYNC_PINS[-1]):
        img = bytearray(stock_demo)
        struct.pack_into('<I', img, pod.fileoff(img, a), w(stock_demo, a) ^ 0x100)
        expect(w(img, a) != [o for x, o, _ in pod.BTSYNC_PINS if x == a][0], f'a changed word at {a:#x} ({what}) differs from the pin, which pod.py checks before writing')
    img = bytearray(stock_demo); struct.pack_into('<I', img, pod.fileoff(img, pod.DEVVOL), 0)
    try:
        pod.hook(img, pod.DEVVOL, pod.DEVVOL_PROLOGUE, PSYMS['btsync_devicevolume'], 'btsync_devicevolume'); refused = False
    except (SystemExit, AssertionError, ValueError):
        refused = True
    expect(refused, 'a changed set_devicevolume prologue refuses the build')
    expect(all(disp(hs(d)) == d for d in range(101)) and disp(0) == 0 and disp(MAXH) == 100 and hs(0) == 0 and hs(100) == MAXH, 'the 0..100 and 0..127 mappings: the percentage survives a round trip')


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------- adoption

def adopt_tests(ctx):
    expect = ctx.expect
    # connect with the headset's Volume readable: its own level is shown, the digital volume goes to unity once, nothing is written
    for h in (0, 1, 40, 64, 126, 127):
        m = machine(h=h, saved=60)
        c = connect(m)
        expect(stocks(c) == [100] and not sets(c) and m.shown == disp(h), f'connect at headset {h}: the number is its level {disp(h)} (not the saved 60), stock gets unity once, no write: {c}')
    m = machine(h=40, saved=60, maxvol=30)
    c = connect(m)
    expect(m.shown == disp(40) and stocks(c) == [100] and not sets(c), 'Max Volume does not cap the adoption: the headset\'s own level is shown as it is')
    # Volume not readable at connect: stock's attenuation of the saved volume; the tick adopts it when it appears (a few seconds later)
    for none in (-1, 128, 0x7fff):
        m = machine(h=none, saved=60)
        c = connect(m)
        expect(stocks(c) == [60] and not sets(c) and m.shown == 60 and m.digital == 60, f'Volume {none}: stock\'s behaviour, the saved volume as the attenuation')
    m = machine(h=-1, saved=60); connect(m)
    for _ in range(3): c = tick(m)
    expect(names(c) == ['get'] and m.shown == 60 and m.digital == 60, f'three ticks with no Volume: only a read, nothing changes: {c}')
    m.cache = 90
    c = tick(m)
    expect(stocks(c) == [100] and not sets(c) and m.shown == disp(90) and m.digital == 100, f'the Volume appears: its level is shown, the digital volume goes to unity once: {c}')
    c = tick(m)
    expect(names(c) == ['get'], f'adopted: the next tick only reads: {c}')
    # a key before the first tick adopts too, and the key applies on top of the headset's level (not the saved volume)
    m = machine(h=-1, saved=60); connect(m)
    m.cache = 50
    c = press(m, 'up')
    expect(sets(c) == [50 + STEP] and stocks(c) == [100] and m.shown == disp(50 + STEP) and saves(c) == [disp(50 + STEP)], f'a key with a Volume that came late: 50 + {STEP} written, unity, the number saved: {c}')
    # a new link adopts again: the old state is dropped
    m = active(h=40)
    press(m, 'up')
    m.cache = 90; m.queue = []
    c = connect(m)
    expect(stocks(c) == [100] and not sets(c) and m.shown == disp(90), 'a second connect (another headset): its level is shown, a pending write of the first is dropped')
    # a restore caller: nothing is written, the number is the level
    m = active(h=40)
    c = dispatch(m, 25, RESTORE)
    expect(stocks(c) == [100] and not sets(c) and m.shown == disp(40), 'another stock caller (reconfig_player) asking for 25: the digital volume stays unity, no write, the number is the level')
    m = machine(h=70, saved=60)   # not adopted yet (a headset whose Volume appeared before the first caller)
    c = dispatch(m, 25, RESTORE)
    expect(stocks(c) == [100] and not sets(c) and m.shown == disp(70), 'a restore caller that finds a readable Volume adopts it')
    # the boot caller is stock's, whatever the state (config_init): no libbtctl call
    m = machine(h=40, saved=60)
    c = dispatch(m, 60, BOOT)
    expect(c == [('stock', 60)], f'boot: stock\'s function with its argument, no read of the headset: {c}')
    m = active(h=40)
    c = dispatch(m, 60, BOOT)
    expect(c == [('stock', 60)] and m.shown == disp(40), f'boot caller while active (never in practice): stock\'s too: {c}')
    # the payload's own calls and unknown callers outside demo are stock's (and end sync mode: stock owns the digital volume now)
    m = active(h=40)
    c = dispatch(m, 33, PAYLOAD)
    expect(c == [('stock', 33)], f'a caller in the payload: stock\'s function: {c}')
    c = tick(m)
    expect(stocks(c) == [100], 'the next tick adopts again (the digital volume is unity once more)')
    # a cheap hook: the instruction count of a key at an adopted headset
    m = active(h=40)
    dispatch(m, 50, UP)
    expect(m.icount < 700, f'a key costs few instructions ({m.icount})')


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------- keys, slider, DLNA

def key_tests(ctx):
    expect = ctx.expect
    m = active(h=40)
    c = press(m, 'up')
    expect(sets(c) == [40 + STEP] and stocks(c) == [100] and m.shown == disp(48) and saves(c) == [disp(48)] and ('refresh', disp(48)) in c, f'key up: +{STEP} of 127 written, the digital volume stays unity, the dialog shows and BTVOLUME saves {disp(48)}: {c}')
    expect(m.digital == 100, 'unity')
    # presses before BlueZ answers continue from our own target
    c = press(m, 'up'); c2 = press(m, 'up')
    expect(sets(c) == [56] and sets(c2) == [64] and m.shown == disp(64), f'three quick presses: 48, 56, 64 (never from the lagging cache): {sets(c)} {sets(c2)}')
    c = press(m, 'down')
    expect(sets(c) == [56] and m.shown == disp(56), 'a key down steps from the target as well')
    m.deliver()
    c = tick(m)
    expect(not sets(c) and m.shown == disp(56) and names(c) == ['get'], 'the cache catches up: nothing more to do, the number stays')
    # the ends: Down at the shown 0 and Up at the shown 100 are stock's guards (nothing is called); the steps clamp to 0 and 127
    m = active(h=5)
    c = press(m, 'down')
    expect(sets(c) == [0] and m.shown == 0, 'down from 5: clamped to 0')
    m.deliver()
    c = press(m, 'down')
    expect(not sets(c) and not stocks(c) and m.shown == 0, 'at the shown 0 stock\'s key handler does nothing')
    m = active(h=123)
    c = press(m, 'up')
    expect(sets(c) == [127] and m.shown == 100, 'up from 123: clamped to 127, shown 100')
    m.deliver()
    c = press(m, 'up')
    expect(not sets(c) and not stocks(c) and m.shown == 100, 'at the shown 100 stock\'s key handler does nothing')
    m = active(h=126)
    expect(m.shown == 99, 'headset 126 shows 99')
    c = press(m, 'up')
    expect(sets(c) == [127] and m.shown == 100, 'up from the shown 99 reaches the top')
    # from 0 to 127 and back is 16 steps and ends on the ends
    m = active(h=0)
    ups = 0
    while m.shown < 100 and ups < 40:
        press(m, 'up'); m.deliver(); ups += 1
    expect(ups == 16 and m.cache == 127, f'0 to 127 in 16 key presses ({ups})')
    downs = 0
    while m.shown > 0 and downs < 40:
        press(m, 'down'); m.deliver(); downs += 1
    expect(downs == 16 and m.cache == 0, f'and back in 16 ({downs})')
    # the digital volume was unity throughout
    expect(m.digital == 100, 'the digital volume is unity after 32 presses')
    # the slider: the percentage as a headset level; its echo (the dialog sets the slider to the number) writes nothing
    m = active(h=40)
    c = press(m, 'slider', 50)
    expect(sets(c) == [hs(50)] and m.shown == 50 and stocks(c) == [100] and saves(c) == [50], f'slider 50: written as {hs(50)}, shown 50, saved: {c}')
    c = press(m, 'slider', 50)
    expect(not sets(c) and stocks(c) == [100] and m.shown == 50, 'the slider\'s echo of the shown number writes nothing')
    m.deliver()
    c = press(m, 'slider', 50)
    expect(not sets(c), 'nor after the cache has caught up (hs(50) maps back to 50)')
    for v in range(101):
        mm = active(h=hs(v)); c = press(mm, 'slider', v)
        if sets(c): break
    expect(not sets(c), 'no value of the slider written where the headset already is: no rounding ping-pong')
    c = press(m, 'slider', 0)
    expect(sets(c) == [0] and m.shown == 0, 'slider to 0')
    c = press(m, 'slider', 100)
    expect(sets(c) == [127] and m.shown == 100, 'slider to 100')
    # DLNA's setter: the same as the slider; 0 mutes the headset
    m = active(h=80)
    c = dispatch(m, 30, DLNA)
    expect(sets(c) == [hs(30)] and m.shown == 30 and stocks(c) == [100], f'a DLNA request of 30: the headset to {hs(30)}, shown 30, unity: {c}')
    c = dispatch(m, 0, DLNA)
    expect(sets(c) == [0] and m.shown == 0, 'a DLNA request of 0')
    # Max Volume caps keys, slider and DLNA (stock applies it to the jacks only); a level above it stays, a key up never lowers it
    m = active(h=60, maxvol=50)
    cap = hs(50)
    c = press(m, 'up')
    expect(sets(c) == [cap] and m.shown == disp(cap), f'Max Volume 50: a key up from 60 goes to {cap}, not 68 ({c})')
    m = active(h=cap + 5, maxvol=50)
    c = press(m, 'up')
    expect(not sets(c) and stocks(c) == [100] and m.shown == disp(cap + 5), 'a level above Max Volume: a key up changes nothing')
    c = press(m, 'down')
    expect(sets(c) == [cap + 5 - STEP], 'a key down still lowers it')
    m = active(h=20, maxvol=50)
    c = press(m, 'slider', 90)
    expect(sets(c) == [cap] and m.shown == disp(cap), 'the slider\'s 90 is capped')
    c = dispatch(m, 100, DLNA)
    expect(not sets(c), 'DLNA\'s 100 at the cap: nothing to write')
    m = active(h=20, maxvol=0)
    c = press(m, 'up')
    expect(not sets(c) and m.shown == disp(20), 'Max Volume 0: the headset is not raised')
    # a refused write (the transport is gone): stock's behaviour with the request as the attenuation, nothing raised
    m = active(h=40)
    m.set_fail = True
    c = press(m, 'up')
    expect(stocks(c) == [disp(40) + 1] and m.digital == disp(40) + 1 and m.shown == disp(40) + 1, f'a refused write: stock\'s function with the key\'s number as the attenuation: {c}')
    expect(m.loud() <= 40, f'and the loudness did not rise ({m.loud()})')
    c = tick(m)
    expect(stocks(c) == [100] and m.shown == disp(40), 'the tick finds the Volume readable again and adopts it')


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------- the headset's own changes, the lag

def lag_tests(ctx):
    expect = ctx.expect
    # a change made on the headset shows in the number at the next tick
    m = active(h=40)
    m.cache = 90
    c = tick(m)
    expect(m.shown == disp(90) and not sets(c) and not stocks(c), f'a headset-side change (40 to 90): the number follows at the next tick, nothing written, stock not called: {c}')
    c = press(m, 'up')
    expect(sets(c) == [98], 'the next key steps from the headset\'s new level')
    # our own write lags: the cache still shows the old level; that is not a change made on the headset
    m = active(h=40)
    press(m, 'up')
    for _ in range(CONFIRM - 1):
        c = tick(m)
        expect(m.shown == disp(48) and not sets(c) and not stocks(c), f'the write is queued, the cache shows 40: the number stays {disp(48)}: {c}')
    m.deliver()
    c = tick(m)
    expect(m.shown == disp(48) and not sets(c) and not stocks(c), 'the write lands: the number is where it was')
    c = tick(m)
    expect(m.shown == disp(48), 'and stays (no pending write: the cache is the level)')
    # rapid presses across ticks step from the target
    m = active(h=40)
    got = []
    for _ in range(3):
        got += sets(press(m, 'up')); tick(m)
    expect(got == [48, 56, 64], f'presses a second apart with the cache still at 40: {got}')
    # the headset reports another value than the one written (it rounds): after the wait the cache is the level again, and the next key still moves
    m = active(h=40)
    m.rounding = lambda v: v - 1
    press(m, 'up'); m.deliver()
    for _ in range(CONFIRM):
        tick(m)
    expect(m.cache == 47 and m.shown == disp(47), f'a headset that keeps 47 for 48: the number follows the cache once the wait is over ({m.shown})')
    c = press(m, 'up')
    expect(sets(c) == [47 + STEP], 'and a key up moves it on')
    # a write that is lost: the same, the cache stays and the number returns to it
    m = active(h=40)
    press(m, 'up')
    for _ in range(CONFIRM):
        tick(m)
    expect(m.shown == disp(40), 'a write the headset never shows: the number returns to the cache after the wait')
    # a headset-side change while our write is pending is taken after the write is resolved
    m = active(h=40)
    press(m, 'up'); m.cache = 100; m.queue = []
    for _ in range(CONFIRM):
        c = tick(m)
    expect(m.shown == disp(100) and not sets(c), 'the headset moved while a write was pending: the cache wins once the wait is over')
    # the tick is once a second
    m = active(h=40)
    m.cache = 90
    c = tick(m, 1)
    expect(m.shown == disp(90) and names(c).count('get') == 1, 'one read a tick')
    m.cache = 20
    c = tick(m, 0)
    expect(m.shown == disp(90) and c == [], 'a second call in the same second does nothing')
    # the Volume vanishes while connected: stock's behaviour with the number as the attenuation
    m = active(h=40)
    m.cache = -1
    c = tick(m)
    expect(stocks(c) == [disp(40)] and m.digital == disp(40), f'the Volume vanished: stock\'s function with the shown level {disp(40)}: {c}')
    expect(m.loud() <= 40, 'the loudness did not rise')
    m.cache = 40
    c = tick(m)
    expect(stocks(c) == [100], 'and it is adopted again when it returns')


# ---------------------------------------------------------------------------------------------------------------------------------------------------------------- the switch, the kill switch, other outputs

def switch_tests(ctx):
    expect = ctx.expect
    # Off: every caller is stock's, no libbtctl call at all
    for setting in (b'0\n', b'0'):
        m = machine(h=40, saved=60, setting=setting)
        c = connect(m)
        expect(stocks(c) == [60] and 'get' not in names(c) and m.shown == 60, f'off: the connect is stock\'s ({c})')
        c = press(m, 'up')
        expect(stocks(c) == [61] and not sets(c) and 'get' not in names(c) and m.shown == 61, f'off: a key is stock\'s: the digital volume 61, the headset untouched: {c}')
        c = press(m, 'slider', 30)
        expect(stocks(c) == [30] and 'get' not in names(c), 'off: the slider is stock\'s')
        c = dispatch(m, 77, DLNA)
        expect(stocks(c) == [77] and 'get' not in names(c), 'off: DLNA is stock\'s')
        c = tick(m)
        expect(names(c) == [], f'off: the tick does nothing: {c}')
    # any other content, or none, is on
    for setting in (None, b'1\n', b'1', b'', b'x', b'01'):
        m = machine(h=40, setting=setting)
        c = connect(m)
        expect(stocks(c) == [100], f'the file {setting!r}: on')
    # toggling on with a connected headset adopts it now
    m = machine(h=70, saved=30, setting=b'0\n')
    connect(m)
    expect(m.digital == 30, 'off: stock\'s attenuation of the saved volume')
    r = m.call(PSYMS['btsync_toggle'], count=2000000); c = list(m.calls)
    expect(r == 1 and m.fs[FILE].strip() == b'1' and stocks(c) == [100] and m.shown == disp(70) and not sets(c), f'on: the file says 1, the headset\'s level is shown, unity at once: {c}')
    expect(m.loud() == 70, 'the loudness is the headset\'s own level (accepted at that moment)')
    # ... and off goes back to stock with the number as the attenuation: the loudness can only fall
    press(m, 'up'); m.deliver()
    before = m.loud()
    r = m.call(PSYMS['btsync_toggle'], count=2000000); c = list(m.calls)
    expect(r == 0 and m.fs[FILE].strip() == b'0' and stocks(c) == [m.shown] and m.digital == m.shown and not sets(c), f'off: stock\'s function with the shown level {m.shown} as the attenuation: {c}')
    expect(m.loud() <= before, f'the loudness did not rise ({before} -> {m.loud()})')
    c = press(m, 'up')
    expect(stocks(c) == [m.shown] and not sets(c) and m.digital == m.shown, 'and the keys are stock\'s again (the number plus one)')
    # toggling with no connected headset only saves
    m = machine(h=-1, output=0)
    r = m.call(PSYMS['btsync_toggle'], count=2000000)
    expect(r == 0 and m.fs[FILE].strip() == b'0' and 'stock' not in names(m.calls) and 'get' not in names(m.calls), 'toggling on another output: the file only')
    r = m.call(PSYMS['btsync_toggle'], count=2000000)
    expect(r == 1 and m.fs[FILE].strip() == b'1' and 'stock' not in names(m.calls), 'and back on')
    m = machine(h=-1, saved=60, setting=b'0\n'); connect(m)
    m.call(PSYMS['btsync_toggle'], count=2000000)
    expect(m.digital == 60 and 'stock' not in names(m.calls), 'on with no Volume yet: stock\'s attenuation stands')
    m.cache = 40
    c = tick(m)
    expect(stocks(c) == [100] and m.shown == disp(40), 'the tick adopts it when it appears')
    # a setting that cannot be saved changes nothing
    m = active(h=40)
    m.fail.add(('rename', FILE))
    r = m.call(PSYMS['btsync_toggle'], count=2000000)
    expect(r == 0xffffffff and 'stock' not in names(m.calls) and m.digital == 100, 'a failed save: -1, still on, unity')
    # the kill switch: stock's function everywhere; the tick hands an adopted headset back
    m = active(h=40)
    m.present.add(KILL)
    c = press(m, 'up')
    expect(stocks(c) == [disp(40) + 1] and not sets(c) and 'get' not in names(c), f'kill switch: a key is stock\'s: {c}')
    m = active(h=40)
    c = tick(m, 1, killed=1)
    expect(stocks(c) == [disp(40)] and not sets(c) and m.digital == disp(40), f'kill switch appears while adopted: the tick gives stock the shown level as the attenuation: {c}')
    c = tick(m, 1, killed=1)
    expect(names(c) == [], 'and does nothing more')
    m.present.add(KILL)
    c = connect(m)
    expect(stocks(c) == [m.shown] and 'get' not in names(c), 'a connect with the kill switch is stock\'s')
    # other outputs, the receiver page and AirPlay: stock's function, nothing read
    for label, kw, extra in (('the jacks', dict(output=0, way=0), None), ('USB audio', dict(output=3, way=2), None), ('the way is not Bluetooth', dict(way=0), None), ('USB way', dict(way=2), None)):
        m = machine(h=40, **kw)
        c = dispatch(m, 55, UP)
        expect(c[-1] == ('stock', 55) and not sets(c) and 'get' not in names(c), f'{label}: stock\'s function ({c})')
    m = machine(h=40); m.setword(PAGEFLAG, 2)
    c = dispatch(m, 55, UP)
    expect(c[-1] == ('stock', 55) and not sets(c) and 'get' not in names(c), 'the receiver page: stock\'s')
    m = machine(h=40); m.airplay = 2
    c = dispatch(m, 55, UP)
    expect(c[-1] == ('stock', 55) and not sets(c) and 'get' not in names(c), 'AirPlay streaming: stock\'s')
    m = active(h=40)
    m.airplay = 2
    c = dispatch(m, 55, RESTORE)
    expect(c[-1] == ('stock', 55), 'AirPlay starting while adopted: the call is stock\'s')
    m.airplay = 0
    c = tick(m)
    expect(stocks(c) == [100] and m.shown == disp(40), 'and the headset is adopted again when it stops')
    m = active(h=40)
    m.setword(PAGEFLAG, 2)
    c = tick(m)
    expect(stocks(c) == [disp(40)] and m.digital == disp(40), 'the receiver page opens while adopted: the tick hands the volume back to stock (the shown level as the attenuation)')
    # the cost on every other output: one word compare in the hook and in the tick
    m = machine(h=40, output=0, way=0)
    dispatch(m, 55, UP)
    expect(m.icount < 80, f'the hook on the jacks: a compare and stock\'s call ({m.icount} instructions)')
    c = tick(m)
    expect(not sets(c) and not stocks(c), 'the tick on the jacks: nothing')
    m = machine(h=40, output=0, way=0)
    m.call(PSYMS['btsync_dispatch'], a0=55, a1=BOOT, count=200000)
    expect(m.calls == [('stock', 55)], 'boot on the jacks: stock\'s')
    # the output leaves Bluetooth: the state is dropped, the next connect adopts
    m = active(h=40)
    m.setword(OUT, 0); m.out_way = 0
    dispatch(m, 50, RESTORE)   # stock's jack call: the digital volume is stock's now
    m.setword(OUT, 2); m.out_way = 1
    c = tick(m)
    expect(stocks(c) == [100], 'after the jacks, Bluetooth again: adopted again')


SECTIONS = [pin_tests, adopt_tests, key_tests, lag_tests, switch_tests]
