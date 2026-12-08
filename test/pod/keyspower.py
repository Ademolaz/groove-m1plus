"""Settings > Buttons & Power (patch/keyspower.c, docs/modules/keyspower.md): our page for stock's key lock, Tap to Wake, Auto-Standby and Auto-Shutdown. Every state is stock's own and is written the way
stock's own pages write it, which the tests check by running stock's click handlers under the emulator on the same state and comparing the stored values, the saves and the countdown calls, in order, with ours."""
import os
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)
import awtk_ui, savepower

FLAG, MODE, TAP, STANDBY, SHUTDOWN = (pod.DATA[n][0] for n in ('KEY_LOCK_FLAG', 'KEY_LOCK_MODE', 'TAP_WAKE', 'STANDBY_FLAG', 'SHUTDOWN_MODE'))
LOCK_SWITCH, LOCK_CHOICE = 0x4a8464, {1: 0x4a84dc, 2: 0x4a8518, 3: 0x4a8554}   # stock's systemset/keylock_page click handlers (the window in a0)
SYSSET_CLICK = 0x4ae210                                                       # stock's shared sysset list click handler (the row item in a0; its name is the row's number)
STANDBY_SWITCH, SHUTDOWN_SWITCH = 0x4aa224, 0x4aa0cc                           # stock's systemset/powermanager_page switches
SHUTDOWN_CHOICE = {1: 0x4aa714, 2: 0x4aa6b0, 3: 0x4aa64c, 4: 0x4aa5e8}        # ... and its four durations (1, 3, 5, 10 min)
CAR, CARSTART = pod.DATA['CAR_MODE'][0], pod.DATA['CAR_STARTFLAG'][0]
WIN = 0x30000000
LEAVES = {0x747030: 'memset', 0x713ad8: 'tk_snprintf', 0x747860: 'atoi'}   # (the PLT stubs stock's code calls through)
STOCK_WIDGETS = ('img_switch', 'listitem1', 'listitem2', 'listitem3', 'listitem4', 'img_choice1', 'img_choice2', 'img_choice3', 'img_doublewake7', 'img_carmode6', 'imgswitch_standby', 'imgswitch_saver',
                 'standby_listitem2', 'standby_listitem3', 'standby_listitem4', 'standby_listitem5', 'standby_listitem6') + tuple(f'standby_imgchoice{i}' for i in range(1, 6))   # the widgets stock's refreshes look up
KINDS = ('pod_value', 'pod_label', 'pod_switch', 'pod_check')


class KM(Machine):
    """Stock's handlers and refreshes run for real, with the leaves above mocked. Every save and every countdown call records the four state words as they are at that moment: the order of the stores and the saves."""
    def __init__(self, flag=0, mode=1, tap=0, standby=0, shutdown=0):
        super().__init__()
        for a, n in LEAVES.items(): self.handlers[a] = n
        self.snap = []
        self.u.mem_write(FLAG, bytes([flag])); self.setword(MODE, mode)
        self.u.mem_write(TAP, bytes([tap])); self.u.mem_write(STANDBY, bytes([standby])); self.setword(SHUTDOWN, shutdown)

    def _hook(self, u, address, size, _):
        name = self.handlers.get(address)
        if name in ('write_int_config', 'reset_poweroptions_timer'): self.snap.append(self.state())
        if name != 'tk_snprintf': return super()._hook(u, address, size, _)
        a0, a2, a3 = (u.reg_read(r) for r in (UC_MIPS_REG_A0, UC_MIPS_REG_A2, UC_MIPS_REG_A3))
        text = self.read_cstr(a2) % a3
        u.mem_write(a0, text.encode() + b'\0')
        u.reg_write(UC_MIPS_REG_V0, len(text)); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))

    def byte(self, a): return self.u.mem_read(a, 1)[0]
    def state(self): return (self.byte(FLAG), self.word(MODE), self.byte(TAP), self.byte(STANDBY), self.word(SHUTDOWN))
    def stock_widgets(self):
        for n in STOCK_WIDGETS: self.widget(n)
        return self


class CM(KM):
    """The same machine with Car Mode's byte and word in the state every call records."""
    def __init__(self, car=0, start=0, **kw):
        super().__init__(**kw)
        self.u.mem_write(CAR, bytes([car])); self.setword(CARSTART, start)

    def state(self): return super().state() + (self.byte(CAR), self.word(CARSTART))


def saves(m):
    """What reaches stock's state: the saves and the countdown calls, in order."""
    return [c[:4] for c in m.calls if c[0] in ('write_int_config', 'reset_poweroptions_timer')]


def run_stock(m, *handlers):
    calls = []
    for h in handlers:
        m.call(h, a0=WIN, count=3000000)   # (a call starts the machine's call list again: the clicks' calls are put together here)
        calls += m.calls
    m.calls = calls
    return m


def same(expect, mo, ms, what):
    """Ours against stock's: the final state, the saves and calls in order, and the state at each of them."""
    expect(mo.state() == ms.state() and saves(mo) == saves(ms) and mo.snap == ms.snap, f'{what}: state {mo.state()} / {ms.state()}, calls {saves(mo)} / {saves(ms)}, at each call {mo.snap} / {ms.snap}')


def lock_tests(ctx):
    """kp_lock / kp_lock_set against stock's switch and the three choices, run for real on the same state."""
    expect = ctx.expect
    expect((FLAG, MODE) == (0xa0a1c0, 0x981178) and pod.DATA['KEY_LOCK_FLAG'][1] == 'keylock_flag' and pod.DATA['KEY_LOCK_MODE'][1] == 'keylock_mode', 'the byte and the word are stock\'s (checked against demo\'s dynsym by the build)')
    pins = {a: w for a, w, _ in pod.KEYSPOWER_PINS}
    expect(all(a in pins for a in (0x4a8498, 0x4a84a0, 0x4a84bc, 0x4a84c0, 0x4a8360, 0x4a83e0, 0x4a83e4, 0x4a83e8, 0x4a8504, 0x4a8540, 0x4a857c, 0x47ee10, 0x4cdd0c, 0x4cdecc, 0x4e67a4, 0x4e680c)),
           'the switch\'s store and save, the mode store and save, the three choices, the three key gates and config_init\'s clamps are pinned')
    for flag, mode, want in ((0, 1, 0), (0, 3, 0), (1, 1, 1), (1, 2, 2), (1, 3, 3), (1, 0, 1), (1, 4, 1), (1, -1, 1)):
        expect(KM(flag=flag, mode=mode).call(PSYMS['kp_lock'], count=200000) == want, f'flag {flag}, mode {mode}: the lock is {want}')
    # every change the picker can make, from every state stock's page can be in, as the stock clicks it takes (the switch, then the choice)
    for flag in (0, 1):
        for mode in (1, 2, 3):
            for new in range(4):
                ms = KM(flag=flag, mode=mode).stock_widgets()
                if new == 0: run_stock(ms, *([LOCK_SWITCH] if flag else []))
                else: run_stock(ms, *([LOCK_SWITCH] if not flag else []), LOCK_CHOICE[new])
                mo = KM(flag=flag, mode=mode); r = mo.call(PSYMS['kp_lock_set'], a0=new, count=2000000)
                expect(r == 0, f'flag {flag} mode {mode} -> {new}: answers 0')
                same(expect, mo, ms, f'flag {flag}, mode {mode} -> {new}')
    for flag, mode, new, want in ((1, 2, 0, [('write_int_config', 0, 'SYSSET', 'LOCKFLAG')]), (0, 2, 3, [('write_int_config', 1, 'SYSSET', 'LOCKFLAG'), ('write_int_config', 3, 'SYSSET', 'LOCKMODE')]),
                                  (0, 2, 2, [('write_int_config', 1, 'SYSSET', 'LOCKFLAG')]), (1, 2, 1, [('write_int_config', 1, 'SYSSET', 'LOCKMODE')]), (1, 2, 2, []), (0, 1, 0, [])):
        m = KM(flag=flag, mode=mode); m.call(PSYMS['kp_lock_set'], a0=new, count=2000000)
        expect(saves(m) == want and not [c for c in m.calls if c[0] in ('reset_poweroptions_timer', 'system', 'popen')], f'flag {flag}, mode {mode} -> {new}: the saves {saves(m)}, no countdown, no other call')
    m = KM(flag=1, mode=3); m.call(PSYMS['kp_lock_set'], a0=0, count=2000000)
    expect(m.state()[:2] == (0, 3), 'Off keeps the mode, as stock\'s page does')
    for bad in (-1, 4, 99):
        m = KM(flag=1, mode=2)
        expect(m.call(PSYMS['kp_lock_set'], a0=bad & 0xffffffff, count=200000) == 0xffffffff and m.state()[:2] == (1, 2) and not saves(m), f'choice {bad}: refused, nothing written')


def tap_tests(ctx):
    """kp_tap / kp_tap_set against stock's sysset click handler (Single Tap) and our double-tap-wake file (Double Tap)."""
    expect = ctx.expect
    DTAP = '/mnt/data/m1plus/double-tap-wake'
    expect(pod.DATA['TAP_WAKE'] == (0xa0a1c1, 'doublewake_flag'), 'the byte is stock\'s (checked against demo\'s dynsym by the build)')
    pins = {a: w for a, w, _ in pod.KEYSPOWER_PINS}
    expect(all(a in pins for a in (0x4ae390, 0x4ae3a4, 0x4ae3a8, 0x4ae3b4, 0x4ae3b8, 0x4ae3bc, 0x4e6744, 0x4e675c, 0x4e6764)), 'the case\'s byte, xor, key, save and store, and config_init\'s clamp are pinned')
    # Off <-> Single Tap matches stock's row 7 click handler (one byte store, one write_int_config of DOUBLEWAKE)
    for st, new in ((0, 1), (1, 0)):
        ms = KM(tap=st).stock_widgets()
        node = ms.alloc(0x40); ms.setword(node + 0x10, ms.cstr('7'))   # the row item: its name is the row's number
        expect(ms.word(0x980f50 + 4 * 7) == 7, 'the sysset list\'s table maps the row number 7 to the case 7 (Tap to Wake)')
        ms.call(SYSSET_CLICK, a0=node, count=3000000)
        mo = KM(tap=st); r = mo.call(PSYMS['kp_tap_set'], a0=new, count=2000000)
        expect(r == 0 and mo.byte(TAP) == ms.byte(TAP) == new and saves(mo) == saves(ms) == [('write_int_config', new, 'SYSSET', 'DOUBLEWAKE')], f'Tap to Wake {st} -> {new}: the byte and the one save are stock\'s ({saves(mo)} / {saves(ms)})')
        same(expect, mo, ms, f'Tap to Wake {st} -> {new}')
        expect(KM(tap=st).call(PSYMS['kp_tap'], count=200000) == st, f'the byte {st}: kp_tap returns {st}')
    for v, want in ((2, 0), (3, 1), (0xff, 1)):
        expect(KM(tap=v).call(PSYMS['kp_tap'], count=200000) == want, f'the byte {v}: kp_tap reads the low bit ({want})')
    # Double Tap (mode 2): saved in double-tap-wake, stock DOUBLEWAKE stays 0; stock byte wins if set externally
    m = KM(tap=0); m.fs[DTAP] = b'1\n'
    expect(m.call(PSYMS['kp_tap'], count=200000) == 2, 'double-tap-wake 1 with DOUBLEWAKE 0: mode 2 (Double Tap)')
    m = KM(tap=1); m.fs[DTAP] = b'1\n'
    expect(m.call(PSYMS['kp_tap'], count=200000) == 1, 'stock DOUBLEWAKE 1 wins over double-tap-wake 1 (disable_fb branches on it)')
    m = KM(tap=1)
    expect(m.call(PSYMS['kp_tap_set'], a0=2, count=4000000) == 0 and m.byte(TAP) == 0 and m.fs[DTAP] == b'1\n'
           and saves(m) == [('write_int_config', 0, 'SYSSET', 'DOUBLEWAKE')] and m.call(PSYMS['kp_tap'], count=200000) == 2,
           'Single -> Double: writes double-tap-wake=1 and clears DOUBLEWAKE=0')
    m.calls = []
    expect(m.call(PSYMS['kp_tap_set'], a0=2, count=2000000) == 0 and not saves(m) and not any(c[0] == 'rename' for c in m.calls), 'Double -> Double writes nothing')
    expect(m.call(PSYMS['kp_tap_set'], a0=1, count=4000000) == 0 and m.byte(TAP) == 1 and m.fs[DTAP] == b'0\n'
           and saves(m) == [('write_int_config', 1, 'SYSSET', 'DOUBLEWAKE')] and m.call(PSYMS['kp_tap'], count=200000) == 1,
           'Double -> Single: clears double-tap-wake=0 and sets DOUBLEWAKE=1')
    m = KM(tap=0); m.fs[DTAP] = b'1\n'
    expect(m.call(PSYMS['kp_tap_set'], a0=0, count=4000000) == 0 and m.byte(TAP) == 0 and m.fs[DTAP] == b'0\n' and not saves(m) and m.call(PSYMS['kp_tap'], count=200000) == 0,
           'Double -> Off: clears double-tap-wake=0 without touching DOUBLEWAKE')
    for bad in (-1, 3, 99):
        m = KM(tap=1)
        expect(m.call(PSYMS['kp_tap_set'], a0=bad & 0xffffffff, count=200000) == 0xffffffff and m.byte(TAP) == 1 and not saves(m), f'Tap to Wake choice {bad}: refused')


def car_tests(ctx):
    """kp_car / kp_car_toggle against the case of stock's sysset click handler for the Car Mode row (row 6)."""
    expect = ctx.expect
    expect(pod.DATA['CAR_MODE'] == (0xa0a1c6, 'car_mode') and pod.DATA['CAR_STARTFLAG'] == (0xa0a0fc, 'carmode_startflag'), 'the byte and the word are stock\'s (checked against demo\'s dynsym by the build)')
    pins = {a: w for a, w, _ in pod.KEYSPOWER_PINS}
    expect(all(a in pins for a in (0x74ce78, 0x980f68, 0x4ae2ac, 0x4ae2c0, 0x4ae2c4, 0x4ae2c8, 0x4ae2d0, 0x4ae2d4, 0x4ae2d8, 0x4ae338, 0x4ae37c, 0x4ae348, 0x4ae354, 0x4ae358, 0x4e63a0, 0x4e63b8, 0x4e63c0,
                                 0x4ce934, 0x4ce9fc, 0x4ce4bc, 0x4ce214, 0x536a74, 0x4e37fc)),
           'the case\'s byte, xor, key, save, image and word, config_init\'s clamp and the byte\'s readers (the countdowns, the USB checks, the start-up resume) are pinned')
    for st in (0, 1):
        for start in (0, 1, 2, 3):
            ms = CM(car=st, start=start).stock_widgets()
            node = ms.alloc(0x40); ms.setword(node + 0x10, ms.cstr('6'))   # the row item: its name is the row's number
            expect(ms.word(0x980f50 + 4 * 6) == 6, 'the sysset list\'s table maps the row number 6 to the case 6 (Car Mode)')
            ms.call(SYSSET_CLICK, a0=node, count=3000000)
            mo = CM(car=st, start=start); r = mo.call(PSYMS['kp_car_toggle'], count=2000000)
            want = [('write_int_config', 1 - st, 'SYSSET', 'CARMODE')]
            expect(r == 1 - st and mo.byte(CAR) == ms.byte(CAR) == 1 - st and mo.word(CARSTART) == ms.word(CARSTART) == 0 and saves(mo) == saves(ms) == want,
                   f'Car Mode from {st} (start flag {start}): the byte, the one save and the start flag cleared are stock\'s ({saves(mo)} / {saves(ms)}, {mo.word(CARSTART)} / {ms.word(CARSTART)})')
            same(expect, mo, ms, f'Car Mode from {st}, start flag {start}')
            other = {c[0] for c in ms.calls} - {'memset', 'tk_snprintf', 'widget_lookup', 'image_base_set_image', 'atoi', 'write_int_config'}
            expect(not other and {c[0] for c in mo.calls} == {'write_int_config'}, f'stock\'s handler only saves, looks up and sets the row\'s image ({sorted(other)}); ours calls nothing but the save')
    for v, want in ((0, 0), (1, 1), (2, 1), (0xff, 1)):
        expect(CM(car=v).call(PSYMS['kp_car'], count=200000) == want, f'the byte {v}: the switch shows {want} (non-zero, as stock\'s image test)')


def power_tests(ctx):
    """kp_standby / kp_standby_toggle / kp_shutdown / kp_shutdown_set against stock's two switches and four durations."""
    expect = ctx.expect
    expect(pod.DATA['STANDBY_FLAG'] == (0xa0a1ac, 'standbyflag') and pod.DATA['SHUTDOWN_MODE'] == (0xa0a1a4, 'savepowermode'), 'the byte and the word are stock\'s (checked against demo\'s dynsym by the build)')
    pins = {a: w for a, w, _ in pod.KEYSPOWER_PINS}
    expect(all(a in pins for a in (0x4aa258, 0x4aa260, 0x4aa26c, 0x4aa27c, 0x4aa2ec, 0x4aa370, 0x4aa378, 0x4aa2b4, 0x4aa1f0, 0x4aa210, 0x4aa17c, 0x4aa1c4, 0x4aa008, 0x4a9f84, 0x4aa638, 0x4aa60c,
                                 0x4aa734, 0x4aa6d0, 0x4aa66c, 0x4e6460, 0x4e6478)) and savepower.CLAMP in {a for a, *_ in savepower.EDITS},
           'both switches\' stores, saves and countdown arguments, the duration refresh and the four duration handlers, and config_init\'s clamps are pinned (SAVEPOWERMODE\'s by tools/savepower.py, which widens it)')
    states = [(0, w) for w in range(8)] + [(1, 0)]   # (Auto-Standby, Auto-Shutdown): the two are never both on; the words 5 .. 7 are the longer durations (stock's handlers take any positive word)
    for sb, sh in states:
        ms = run_stock(KM(standby=sb, shutdown=sh).stock_widgets(), STANDBY_SWITCH)
        mo = KM(standby=sb, shutdown=sh); r = mo.call(PSYMS['kp_standby_toggle'], count=2000000)
        expect(r == mo.byte(STANDBY) == 1 - sb, f'Auto-Standby from ({sb}, {sh}): answers the new state')
        same(expect, mo, ms, f'Auto-Standby from ({sb}, {sh})')
        expect(not (mo.byte(STANDBY) and mo.word(SHUTDOWN)) and saves(mo)[-1] == ('reset_poweroptions_timer', 1, 1, 0), f'Auto-Standby from ({sb}, {sh}): never both on; ends with reset_poweroptions_timer(1, 1, 0)')
    for sb, sh in states:
        for new in range(8):
            mo = KM(standby=sb, shutdown=sh); r = mo.call(PSYMS['kp_shutdown_set'], a0=new, count=2000000)
            expect(r == 0, f'Auto-Shutdown ({sb}, {sh}) -> {new}: answers 0')
            if new <= 4:
                ms = KM(standby=sb, shutdown=sh).stock_widgets()
                if new == 0: run_stock(ms, *([SHUTDOWN_SWITCH] if sh else []))
                else: run_stock(ms, *([SHUTDOWN_SWITCH] if not sh else []), SHUTDOWN_CHOICE[new])
                same(expect, mo, ms, f'Auto-Shutdown ({sb}, {sh}) -> {new}')
            else:   # no stock handler: the calls of a stock duration (the switch from Off, then the choice unless it is the word already), with this word
                want = [] if sh else ([('write_int_config', 0, 'SYSSET', 'STANDBYMODE')] if sb else []) + [('write_int_config', 1, 'SYSSET', 'SAVEPOWERMODE'), ('reset_poweroptions_timer', 1, 1, 0)]
                if sh != new: want += [('write_int_config', new, 'SYSSET', 'SAVEPOWERMODE'), ('reset_poweroptions_timer', 0, 1, 0)]
                expect(saves(mo) == want, f'Auto-Shutdown ({sb}, {sh}) -> {new}: a stock duration\'s calls with the word {new} ({saves(mo)})')
            expect(not (mo.byte(STANDBY) and mo.word(SHUTDOWN)) and mo.word(SHUTDOWN) == new, f'Auto-Shutdown ({sb}, {sh}) -> {new}: never both on, the word is {new}')
    # the calls spelled out (the argument orders the comparison above proves against stock)
    S, T = 'SYSSET', 'reset_poweroptions_timer'
    for (sb, sh, op, arg), want in {
            (0, 3, 'standby', None): [('write_int_config', 0, S, 'SAVEPOWERMODE'), ('write_int_config', 1, S, 'STANDBYMODE'), (T, 1, 1, 0)],
            (1, 0, 'standby', None): [('write_int_config', 0, S, 'STANDBYMODE'), (T, 1, 1, 0)],
            (0, 0, 'standby', None): [('write_int_config', 1, S, 'STANDBYMODE'), (T, 1, 1, 0)],
            (1, 0, 'shutdown', 3): [('write_int_config', 0, S, 'STANDBYMODE'), ('write_int_config', 1, S, 'SAVEPOWERMODE'), (T, 1, 1, 0), ('write_int_config', 3, S, 'SAVEPOWERMODE'), (T, 0, 1, 0)],
            (0, 0, 'shutdown', 1): [('write_int_config', 1, S, 'SAVEPOWERMODE'), (T, 1, 1, 0)],
            (0, 2, 'shutdown', 4): [('write_int_config', 4, S, 'SAVEPOWERMODE'), (T, 0, 1, 0)],
            (0, 2, 'shutdown', 7): [('write_int_config', 7, S, 'SAVEPOWERMODE'), (T, 0, 1, 0)],
            (1, 0, 'shutdown', 6): [('write_int_config', 0, S, 'STANDBYMODE'), ('write_int_config', 1, S, 'SAVEPOWERMODE'), (T, 1, 1, 0), ('write_int_config', 6, S, 'SAVEPOWERMODE'), (T, 0, 1, 0)],
            (0, 5, 'shutdown', 5): [],
            (0, 6, 'shutdown', 0): [('write_int_config', 0, S, 'SAVEPOWERMODE'), (T, 1, 1, 0)],
            (0, 5, 'standby', None): [('write_int_config', 0, S, 'SAVEPOWERMODE'), ('write_int_config', 1, S, 'STANDBYMODE'), (T, 1, 1, 0)],
            (0, 2, 'shutdown', 2): [],
            (0, 2, 'shutdown', 0): [('write_int_config', 0, S, 'SAVEPOWERMODE'), (T, 1, 1, 0)],
            (0, 0, 'shutdown', 0): []}.items():
        m = KM(standby=sb, shutdown=sh)
        m.call(PSYMS['kp_standby_toggle'] if op == 'standby' else PSYMS['kp_shutdown_set'], a0=arg or 0, count=2000000)
        expect(saves(m) == want, f'({sb}, {sh}) {op} {arg}: {saves(m)}')
    for sb, want in ((0, 0), (1, 1), (2, 0), (3, 1)):
        expect(KM(standby=sb).call(PSYMS['kp_standby'], count=200000) == want, f'the byte {sb}: Auto-Standby {want}')
    for sh, want in ((0, 0), (1, 1), (4, 4), (5, 5), (7, 7), (8, 0), (-1, 0), (0x7fffffff, 0)):
        expect(KM(shutdown=sh).call(PSYMS['kp_shutdown'], count=200000) == want, f'the word {sh}: Auto-Shutdown {want}')
    for bad in (-1, 8, 100):
        m = KM(shutdown=2)
        expect(m.call(PSYMS['kp_shutdown_set'], a0=bad & 0xffffffff, count=200000) == 0xffffffff and m.word(SHUTDOWN) == 2 and not saves(m), f'duration {bad}: refused, nothing written')


def settings_tests(ctx):
    """The Settings row, the page, its three pickers, the switches, the value texts, the refresh on return and the assets."""
    expect, P = ctx.expect, pod_pages
    V, K, L, T, S = P.SETTINGS_PAGE, P.KEYSPOWER_PAGE, P.KEYLOCK_PAGE, P.TAPWAKE_PAGE, P.SHUTDOWN_PAGE
    labels = [r.label for r in V.rows]
    ki = labels.index('Buttons & Power')
    expect(V.rows[ki].action == P.ACT_PAGE and V.rows[ki].arg == P.KEYSPOWER_PAGE_INDEX and P.PAGES[P.KEYSPOWER_PAGE_INDEX] is P.KEYSPOWER_PAGE and P.row_kind(V.rows[ki]) == 'link' and labels[ki - 1] == 'Library' and labels[ki + 1] == 'Battery',
           'Settings > Buttons & Power: after Library, opens our page')
    expect(P.PAGES[P.KEYSPOWER_PAGE_INDEX] is K and P.PAGES[P.KEYLOCK_PAGE_INDEX] is L and P.PAGES[P.TAPWAKE_PAGE_INDEX] is T and P.PAGES[P.SHUTDOWN_PAGE_INDEX] is S
           and (K.key, K.title, L.key, L.title, T.key, T.title, S.key, S.title) == ('m1plus_keyspower', 'Buttons & Power', 'm1plus_keylock', 'Button Lock', 'm1plus_tapwake', 'Tap to Wake', 'm1plus_shutdown', 'Auto-Shutdown'), 'the four pages')
    expect([(r.label, r.action, r.arg) for r in K.rows] == [('Button Lock', P.ACT_KEYLOCK, P.KEYLOCK_PAGE_INDEX), ('Tap to Wake', P.ACT_TAPWAKE, P.TAPWAKE_PAGE_INDEX), ('Swap Prev / Next', P.ACT_SWAPKEYS, 0), ('Hold to Seek', P.ACT_SEEKKEYS, 0), ('Tap for Volume', P.ACT_VOLTAP, 0), ('Auto-Standby', P.ACT_STANDBY, 0),
                                                           ('Auto-Shutdown', P.ACT_SHUTDOWN, P.SHUTDOWN_PAGE_INDEX), ('Car Mode', P.ACT_CARMODE, 0)] and [P.row_kind(r) for r in K.rows] == ['value', 'value', 'switch', 'switch', 'switch', 'switch', 'value', 'switch'], 'the page\'s rows and their kinds')
    kl = [x.label if isinstance(x, P.Row) else x.text if isinstance(x, (P.Note, P.Hdr)) else x for x in K.layout]
    expect(kl == ['Buttons', 'Button Lock', 'Only effective when the screen is off', 'Tap to Wake', P.GAP, 'Swap Prev / Next', 'Next moves to the upper button', P.GAP, 'Hold to Seek', 'Hold prev/next to seek anywhere, including screen off', P.GAP, 'Tap for Volume', 'Tapping the top of the screen opens the Volume page', 'Power', 'Auto-Standby', 'Auto-Shutdown', 'Only one of Auto-Standby and Auto-Shutdown is on at a time', P.GAP,
                 'Car Mode', 'Resumes the last track at start. Auto-Standby, Auto-Shutdown and USB connections are ignored.'],
           f'the Retro redesign: a Buttons and a Power group; Button Lock with its note; Tap to Wake; Swap Prev / Next with its note; Hold to Seek with its note; Tap for Volume with its note; Auto-Standby + Auto-Shutdown with its note; Car Mode with its note ({kl})')
    expect([(r.label, r.action, r.arg) for r in L.rows] == [('Off', P.ACT_KEYLOCKSET, 0), ('Lock Volume Only', P.ACT_KEYLOCKSET, 1), ('Lock Buttons Only', P.ACT_KEYLOCKSET, 2), ('Lock Volume & Buttons', P.ACT_KEYLOCKSET, 3)]
           and all(P.row_kind(r) == 'check' for r in L.rows) and [x.text for x in L.layout if isinstance(x, P.Note)] == ['Only effective when the screen is off'] and P.KEYLOCK_VALUES == ('Off', 'Volume', 'Buttons', 'Both'),
           'the Button Lock picker: Off and stock\'s three modes in stock\'s numbers, the note repeated')
    expect([(r.label, r.action, r.arg) for r in T.rows] == [('Off', P.ACT_TAPWAKESET, 0), ('Single Tap', P.ACT_TAPWAKESET, 1), ('Double Tap', P.ACT_TAPWAKESET, 2)]
           and all(P.row_kind(r) == 'check' for r in T.rows) and [x.text for x in T.layout if isinstance(x, P.Note)] == [P.TAPWAKE_NOTE] and P.TAPWAKE_VALUES == ('Off', 'Single', 'Double'),
           'the Tap to Wake picker: Off, Single Tap, Double Tap and its screen-off note')
    expect([(r.label, r.action, r.arg) for r in S.rows] == [(t, P.ACT_SHUTDOWNSET, i) for i, t in enumerate(('Off', '1min', '3min', '5min', '10min', '20min', '30min', '60min'))] and all(P.row_kind(r) == 'check' for r in S.rows)
           and P.SHUTDOWN_VALUES == ('Off', '1min', '3min', '5min', '10min', '20min', '30min', '60min') and len(P.SHUTDOWN_VALUES) == savepower.STEPS + 1,
           'the Auto-Shutdown picker: Off, stock\'s four durations and the three longer ones, the argument is stock\'s word')
    expect((P.ACT_KEYLOCK, P.ACT_KEYLOCKSET, P.ACT_TAPWAKE, P.ACT_TAPWAKESET, P.ACT_STANDBY, P.ACT_SHUTDOWN, P.ACT_SHUTDOWNSET) == (102, 103, 104, 224, 105, 106, 107) and {P.ACT_STANDBY} <= set(P.SWITCH_ACTIONS)
           and {P.ACT_KEYLOCK, P.ACT_TAPWAKE, P.ACT_SHUTDOWN} <= set(P.VALUE_ACTIONS) and {P.ACT_KEYLOCKSET, P.ACT_TAPWAKESET, P.ACT_SHUTDOWNSET} <= set(P.CHECK_ACTIONS), 'the actions')
    expect(not any(r.action == P.ACT_STOCK for r in K.rows) and not any(n.split('/')[-1] in ('keylock_page', 'powermanager_page', 'sysset_page') for n, *_ in P.STOCK_PAGES), 'no row opens a stock page')
    import pod_i18n
    import mod_icons
    for loc in pod_i18n.LOCALES:
        expect(all(pod_i18n.TEXT[k][loc] for k in ('Buttons & Power', 'Button Lock', 'Tap to Wake', 'Single', 'Double', 'Single Tap', 'Double Tap', P.TAPWAKE_NOTE, 'Auto-Standby', 'Auto-Shutdown', 'Off', 'Volume', 'Buttons', 'Both', 'Lock Volume Only', 'Lock Buttons Only',
                                                    'Lock Volume & Buttons', 'Only effective when the screen is off', 'Only one of Auto-Standby and Auto-Shutdown is on at a time')), f'the page texts have a translation in {loc}')
    expect(all(pod_i18n.key_for(t) is None for t in ('1min', '3min', '5min', '10min')) and pod_i18n.TEXT['Tap to Wake']['en_US'] == 'Tap to Wake' and pod_i18n.key_for('Tap to Wake') == 'Tap to Wake',
           'the times are plain texts; Tap to Wake is our own short key, not stock\'s long text')
    expect([mod_icons.CARD_GLYPHS[k] for k in ('Buttons & Power', 'Button Lock', 'Tap to Wake', 'Auto-Standby', 'Auto-Shutdown')] == ['power', 'lock-keyhole', 'pointer', 'moon', 'power'], 'the glyphs')

    def page(index, nrows, kinds=('pod_check', 'pod_label'), fs=None, **state):
        m = KM(**state)
        if fs: m.fs.update(fs)
        m.widgets = {n: 0x30000000 + 0x100 * i for i, n in enumerate(['btn_return', 'btn_backtoplayer'] + [f'{k}{i}' for k in ('pod_row',) + tuple(kinds) for i in range(nrows)])}
        row = m.alloc(12)
        m.setword(row, m.cstr('pod_row0')); m.setword(row + 4, P.ACT_PAGE); m.setword(row + 8, index)
        m.call(PSYMS['on_row'], a0=row, count=6000000)
        return m

    def checks(m, n):
        out = []
        for i in range(n):
            v = [c[2] for c in m.calls if c[0] == 'widget_set_visible' and c[1] == m.widgets[f'pod_check{i}']]
            out.append(v[-1] if v else None)
        return out
    # the Button Lock picker: the check follows the flag and the mode; a tap saves as stock's switch and choice do
    for flag, mode, want in ((0, 2, 0), (0, 1, 0), (1, 1, 1), (1, 2, 2), (1, 3, 3)):
        m = page(P.KEYLOCK_PAGE_INDEX, 4, flag=flag, mode=mode)
        expect(('window_open', L.key) in m.calls and checks(m, 4) == [int(i == want) for i in range(4)] and not saves(m), f'flag {flag}, mode {mode}: the picker\'s check {checks(m, 4)}, nothing written')
    m = page(P.KEYLOCK_PAGE_INDEX, 4, flag=0, mode=1)
    m.click('pod_row3')
    expect(m.state()[:2] == (1, 3) and saves(m) == [('write_int_config', 1, 'SYSSET', 'LOCKFLAG'), ('write_int_config', 3, 'SYSSET', 'LOCKMODE')] and checks(m, 4) == [0, 0, 0, 1], 'a tap on Lock Volume & Buttons: the flag, the mode, the check follows')
    m.calls = []; m.click('pod_row3')
    expect(not saves(m), 'a tap on the chosen row writes nothing')
    m.click('pod_row0')
    expect(m.state()[:2] == (0, 3) and saves(m) == [('write_int_config', 0, 'SYSSET', 'LOCKFLAG')] and checks(m, 4) == [1, 0, 0, 0], 'Off: the flag only, the mode stays')
    # the Tap to Wake picker
    DTAP = '/mnt/data/m1plus/double-tap-wake'
    for tap, fs, want in ((0, {}, 0), (1, {}, 1), (0, {DTAP: b'1\n'}, 2), (1, {DTAP: b'1\n'}, 1)):
        m = page(P.TAPWAKE_PAGE_INDEX, 3, tap=tap, fs=fs)
        expect(('window_open', T.key) in m.calls and checks(m, 3) == [int(i == want) for i in range(3)] and not saves(m), f'tap {tap}, dtap {bool(fs)}: picker check {checks(m, 3)}')
    m = page(P.TAPWAKE_PAGE_INDEX, 3, tap=0)
    m.click('pod_row2')
    expect(m.byte(TAP) == 0 and m.fs[DTAP] == b'1\n' and checks(m, 3) == [0, 0, 1], 'Double Tap choice writes double-tap-wake=1 and checks row 2')
    m.click('pod_row1')
    expect(m.byte(TAP) == 1 and m.fs[DTAP] == b'0\n' and checks(m, 3) == [0, 1, 0], 'Single Tap choice writes DOUBLEWAKE=1 and clears double-tap-wake')
    m.click('pod_row0')
    expect(m.byte(TAP) == 0 and m.fs[DTAP] == b'0\n' and checks(m, 3) == [1, 0, 0], 'Off choice clears DOUBLEWAKE=0')
    # the Auto-Shutdown picker
    for sh in range(8):
        m = page(P.SHUTDOWN_PAGE_INDEX, 8, shutdown=sh)
        expect(('window_open', S.key) in m.calls and checks(m, 8) == [int(i == sh) for i in range(8)] and not saves(m), f'the word {sh}: the picker\'s check {checks(m, 8)}, nothing written')
    m = page(P.SHUTDOWN_PAGE_INDEX, 8, shutdown=4)
    m.click('pod_row7')
    expect(m.state()[3:] == (0, 7) and saves(m) == [('write_int_config', 7, 'SYSSET', 'SAVEPOWERMODE'), ('reset_poweroptions_timer', 0, 1, 0)] and checks(m, 8) == [0, 0, 0, 0, 0, 0, 0, 1], f'a tap on 60min from 10min: the word 7, its save, the countdown set again ({saves(m)})')
    m = page(P.SHUTDOWN_PAGE_INDEX, 8, standby=1, shutdown=0)
    m.click('pod_row4')
    expect(m.state()[3:] == (0, 4) and saves(m) == [('write_int_config', 0, 'SYSSET', 'STANDBYMODE'), ('write_int_config', 1, 'SYSSET', 'SAVEPOWERMODE'), ('reset_poweroptions_timer', 1, 1, 0),
                                                    ('write_int_config', 4, 'SYSSET', 'SAVEPOWERMODE'), ('reset_poweroptions_timer', 0, 1, 0)] and checks(m, 8) == [0, 0, 0, 0, 1, 0, 0, 0], f'a tap on 10min from Off with Auto-Standby on: stock\'s two clicks ({saves(m)})')
    # the page: the values, the switches, the pickers' rows
    PK = ('pod_value', 'pod_label', 'pod_switch')

    def value(m, i):
        got = [(c[0], c[2]) for c in m.calls if c[0] in ('widget_set_text_utf8', 'widget_set_tr_text') and c[1] == m.widgets[f'pod_value{i}']]
        return got, [t for n, t in got if n == 'widget_set_tr_text']

    def sw_images(m, i): return [c[2] for c in m.calls if c[0] == 'image_base_set_image' and c[1] == m.widgets[f'pod_switch{i}']]
    for flag, mode, want in ((0, 3, 'Off'), (1, 1, 'Volume'), (1, 2, 'Buttons'), (1, 3, 'Both'), (1, 9, 'Volume')):
        got, tr = value(page(P.KEYSPOWER_PAGE_INDEX, 8, PK, flag=flag, mode=mode), 0)
        expect(tr == [want], f'flag {flag}, mode {mode}: the Button Lock row shows {tr}')
    for tap, fs, want in ((0, {}, 'Off'), (1, {}, 'Single'), (0, {DTAP: b'1\n'}, 'Double')):
        got, tr = value(page(P.KEYSPOWER_PAGE_INDEX, 8, PK, tap=tap, fs=fs), 1)
        expect(tr == [want], f'tap {tap}, dtap {bool(fs)}: the Tap to Wake row shows {tr}')
    for sh, want in ((0, ['Off']), (1, []), (4, []), (5, []), (7, [])):
        got, tr = value(page(P.KEYSPOWER_PAGE_INDEX, 8, PK, shutdown=sh), 6)
        expect(tr == want and got[-1][1] == ('Off', '1min', '3min', '5min', '10min', '20min', '30min', '60min')[sh], f'the word {sh}: the Auto-Shutdown row shows {got}')
    for sb, img_s in ((0, 'sset_off'), (1, 'sset_on')):
        m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK, standby=sb)
        expect(sw_images(m, 5) == [img_s] and not saves(m), f'Auto-Standby opens {img_s} with byte {sb}, nothing written')
    # Auto-Standby on while Auto-Shutdown is on: the shutdown row shows Off at once (the page reads the words again after the tap)
    m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK, standby=0, shutdown=3)
    m.click('pod_row5')
    got, tr = value(m, 6)
    expect(m.state()[3:] == (1, 0) and sw_images(m, 5)[-1] == 'sset_on' and got[-1][1] == 'Off' and tr[-1] == 'Off', f'Auto-Standby on turns Auto-Shutdown off: the words and the row follow ({m.state()}, {got[-2:]})')
    m.click('pod_row5')
    expect(m.state()[3:] == (0, 0) and sw_images(m, 5)[-1] == 'sset_off', 'Auto-Standby off')
    m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK)
    m.calls = []; m.click('pod_row0')
    expect([c[1] for c in m.calls if c[0] == 'window_open'] == [L.key] and 'navigator_to' not in m.names(), 'the Button Lock row opens our picker')
    m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK); m.calls = []; m.click('pod_row1')
    expect([c[1] for c in m.calls if c[0] == 'window_open'] == [T.key] and 'navigator_to' not in m.names(), 'the Tap to Wake row opens our picker')
    m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK); m.calls = []; m.click('pod_row6')
    expect([c[1] for c in m.calls if c[0] == 'window_open'] == [S.key] and 'navigator_to' not in m.names(), 'the Auto-Shutdown row opens our picker')
    # back in front: the words are read again (the Control Center's Button Lock tile writes the byte; stock's pages write all of them)
    m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK, flag=0, mode=2, tap=0, standby=0, shutdown=0)
    m.u.mem_write(FLAG, b'\1'); m.u.mem_write(TAP, b'\1'); m.u.mem_write(STANDBY, b'\1')
    m.calls = []; m.fire(O['EVT_WINDOW_TO_FG'])
    got, tr = value(m, 0)
    _, tr_t = value(m, 1)
    expect(tr == ['Buttons'] and tr_t == ['Single'] and sw_images(m, 5) == ['sset_on'] and not saves(m), f'back in front: the lock, Tap to Wake and Auto-Standby follow the state ({tr}, {tr_t}, {sw_images(m, 5)}), nothing written')
    m.setword(SHUTDOWN, 2); m.u.mem_write(STANDBY, b'\0'); m.calls = []; m.fire(O['EVT_WINDOW_TO_FG'])
    got, tr = value(m, 6)
    expect(got[-1][1] == '3min' and sw_images(m, 5) == ['sset_off'], 'back in front: Auto-Shutdown shows the word stock\'s page set')
    m = page(P.KEYLOCK_PAGE_INDEX, 4, flag=1, mode=1)
    m.u.mem_write(FLAG, b'\0'); m.calls = []; m.fire(O['EVT_WINDOW_TO_FG'])
    expect(checks(m, 4) == [1, 0, 0, 0], 'the picker follows the tile too: Off checked after the byte was cleared')
    # the assets
    raw = os.path.join(WORK, 'rootfs/release/assets/default/raw/ui')
    kt = awtk_ui.parse(open(os.path.join(raw, 'm1plus_keyspower.bin'), 'rb').read())
    lt = awtk_ui.parse(open(os.path.join(raw, 'm1plus_keylock.bin'), 'rb').read())
    tt = awtk_ui.parse(open(os.path.join(raw, 'm1plus_tapwake.bin'), 'rb').read())
    st = awtk_ui.parse(open(os.path.join(raw, 'm1plus_shutdown.bin'), 'rb').read())
    se = awtk_ui.parse(open(os.path.join(raw, 'm1plus_settings.bin'), 'rb').read())
    expect([kt.find(f'pod_row{i}').find('pod_icon').get('image') for i in range(8)] == ['pod_ci_lock_keyhole', 'pod_ci_pointer', 'pod_ci_skip_forward', 'pod_ci_move_horizontal', 'pod_ci_volume_2', 'pod_ci_moon', 'pod_ci_power', 'pod_ci_car'] and kt.find('label_title').get('tr_text') == 'Buttons & Power'
           and se.find(f'pod_row{ki}').find('pod_icon').get('image') == 'pod_ci_power', 'the page asset: the eight glyphs and the title; the Settings row\'s glyph')
    expect([kt.find(f'pod_label{i}').get('tr_text') for i in range(8)] == ['Button Lock', 'Tap to Wake', 'Swap Prev / Next', 'Hold to Seek', 'Tap for Volume', 'Auto-Standby', 'Auto-Shutdown', 'Car Mode'], 'the row labels are our short keys')
    # Car Mode: the switch follows the byte and a tap is stock's click (the byte, the save, the start flag cleared)
    for car, img in ((0, 'sset_off'), (1, 'sset_on')):
        m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK, tap=0)
        m.u.mem_write(CAR, bytes([car])); m.calls = []; m.fire(O['EVT_WINDOW_TO_FG'])
        expect(sw_images(m, 7)[-1] == img and not saves(m), f'the byte {car}: the Car Mode switch shows {img} when the page is back in front, nothing written')
    m = page(P.KEYSPOWER_PAGE_INDEX, 8, PK)
    m.setword(CARSTART, 3); m.calls = []; m.click('pod_row7')
    expect(m.byte(CAR) == 1 and m.word(CARSTART) == 0 and saves(m) == [('write_int_config', 1, 'SYSSET', 'CARMODE')] and sw_images(m, 7)[-1] == 'sset_on', f'a tap turns Car Mode on: the byte, the save, the start flag cleared, the switch ({saves(m)})')
    m.click('pod_row7')
    expect(m.byte(CAR) == 0 and sw_images(m, 7)[-1] == 'sset_off' and saves(m)[-1] == ('write_int_config', 0, 'SYSSET', 'CARMODE'), 'and off again')
    expect(P.ACT_CARMODE == 154 and P.ACT_CARMODE in P.SWITCH_ACTIONS and pod_i18n.key_for('Car Mode') == 'Car Mode' and mod_icons.CARD_GLYPHS['Car Mode'] == 'car', 'the action 154, a switch row; our short key and the car glyph')
    for tree, n, title, first in ((lt, 4, 'Button Lock', 'Off'), (tt, 3, 'Tap to Wake', 'Off'), (st, 8, 'Auto-Shutdown', 'Off')):
        expect(all(tree.find(f'pod_check{i}').get('visible') == 'false' and tree.find(f'pod_check{i}').get('sensitive') == 'false' for i in range(n)) and tree.find('label_title').get('tr_text') == title
               and tree.find('pod_label0').get('tr_text') == first, f'the {title} picker asset: {n} rows, a hidden insensitive check each')
    expect([st.find(f'pod_label{i}').get('text') for i in range(1, 8)] == ['1min', '3min', '5min', '10min', '20min', '30min', '60min'] and [lt.find(f'pod_label{i}').get('tr_text') for i in range(4)] == ['Off', 'Lock Volume Only', 'Lock Buttons Only', 'Lock Volume & Buttons']
           and [tt.find(f'pod_label{i}').get('tr_text') for i in range(3)] == ['Off', 'Single Tap', 'Double Tap'],
           'the durations as stock writes them; the lock and tap-to-wake choices translated')


def swap_tests(ctx):
    """Swap Prev / Next: the event1 thread's key table load goes through pod_keys_site and kp_key_map. The site's stock code runs under the emulator from the table index to the resume point, for every key
    the table gives and each state of the setting file and the kill switch."""
    import struct
    from unicorn.mips_const import UC_MIPS_REG_V1
    expect, P = ctx.expect, pod_pages
    SWAP, KILL, TABLE = '/mnt/data/m1plus/buttons-swap', '/mnt/mmc/m1plus-off', 0x760054
    stock_demo, built = stock_demo_bytes(), built_demo_bytes()
    w = lambda b, a: struct.unpack_from('<I', b, pod.fileoff(b, a))[0]
    site, stub = pod.KEYS_SITE, PSYMS['pod_keys_site']
    expect(site == 0x63bdc8 and pod.KEYS_RESUME == 0x63bdd0 and O['KEY_PREV'] == 0xd6 and O['KEY_NEXT'] == 0xd7, 'the site 0x63bdc8, the resume 0x63bdd0, the codes 0xd6 / 0xd7')
    expect(all(w(stock_demo, a) == old and (a in (site, site + 4) or w(built, a) == old) for a, old, _ in pod.KEYS_PINS), f'all {len(pod.KEYS_PINS)} pinned words are stock\'s and unchanged in the build (but the two edited)')
    expect(w(built, site) == pod.j(stub) and w(built, site + 4) == 0 and w(built, site - 4) == w(stock_demo, site - 4) and w(built, site + 8) == w(stock_demo, site + 8), 'the two words became `j pod_keys_site; nop`, their neighbours stock\'s')
    expect(MANIFEST['hook_keys'] == {'addr': site, 'target': stub}, 'the manifest lists the hook')

    def press(code, fs=None, present=(), value=1, m=None):
        """The thread's words from `v0 = &table[code]` (0x63bdc4) to the resume point, for an event of that value (1 down, 2 repeat, 0 up); the key stored in the event at 0x58(sp)."""
        if m is None:
            m = Machine()
            m.fs.update(fs or {}); m.present.update(present)
        sp = STACK - 0x200
        m.setword(sp + 0x58, 0xdeadbeef); m.setword(sp + 0x7c, value)
        for r, v in ((UC_MIPS_REG_SP, sp), (UC_MIPS_REG_V0, (code & 0xff) * 4), (UC_MIPS_REG_V1, TABLE), (UC_MIPS_REG_GP, 0)): m.u.reg_write(r, v)
        m.calls = []; m._icount = 0; m.limit = 400000
        m.u.emu_start(0x63bdc4, pod.KEYS_RESUME)
        expect(m.u.reg_read(UC_MIPS_REG_GP) == 0xa08550 and m.u.reg_read(UC_MIPS_REG_SP) == sp and m.word(sp + 0x7c) == value, f'code {code:#x}: $gp is stock\'s again, the frame is the thread\'s and the value untouched')
        return m.word(sp + 0x58), m

    table = {c: w(stock_demo, TABLE + 4 * c) for c in range(256)}
    expect(table[0xa3] == 0xd7 and table[0xa5] == 0xd6 and table[0xa4] == 0xd5, 'event1: KEY_NEXTSONG next, KEY_PREVIOUSSONG previous, KEY_PLAYPAUSE play')
    for label, fs, present, swapped in (('missing', {}, (), 0), ('off', {SWAP: b'0\n'}, (), 0), ('on', {SWAP: b'1\n'}, (), 1), ('on, kill switch', {SWAP: b'1\n'}, (KILL,), 0)):
        for c in (0xa3, 0xa5, 0xa4, 0x74, 0x71, 0x80, 0x1c):
            want = {0xd6: 0xd7, 0xd7: 0xd6}.get(table[c], table[c]) if swapped else table[c]
            got, m = press(c, fs, present)
            expect(got == want, f'setting {label}, Linux code {c:#x}: the event gets {want:#x} ({got:#x})')
    got, m = press(0x74, {SWAP: b'1\n'})
    expect(not any(c[0] in ('open', 'access') for c in m.calls), 'a key other than previous or next reads no file')
    m = Machine()
    expect(m.call(PSYMS['kp_swap']) == 0 and m.call(PSYMS['kp_swap_toggle'], count=4000000) == 1 and m.fs[SWAP] == b'1\n' and m.call(PSYMS['kp_swap']) == 1
           and m.call(PSYMS['kp_key_map'], a0=0xd7, a1=1) == 0xd6 and m.call(PSYMS['kp_key_map'], a0=0xd7) == 0xd6 and m.call(PSYMS['kp_swap_toggle'], count=4000000) == 0 and m.fs[SWAP] == b'0\n' and m.call(PSYMS['kp_key_map'], a0=0xd7, a1=1) == 0xd7 and m.call(PSYMS['kp_key_map'], a0=0xd7) == 0xd7,
           'the switch: off by default; a toggle saves 1 atomically and swaps at once, then 0')
    # One press keeps the mapping of its key down through its repeats and its key up, whatever happens meanwhile; a new key down takes the setting and the kill switch anew
    PREV, NEXT = 0xa5, 0xa3
    def seq(m, steps):
        return [press(c, value=v, m=m)[0] for c, v in steps]
    m = Machine()
    got = [press(PREV, value=1, m=m)[0]]
    expect(m.call(PSYMS['kp_swap_toggle'], count=4000000) == 1, 'toggled on while previous is held')
    got += seq(m, ((PREV, 2), (PREV, 0), (PREV, 1), (PREV, 0)))
    expect(got == [0xd6, 0xd6, 0xd6, 0xd7, 0xd7], f'held through a toggle on: down, repeat and up stay previous; the next press is next ({[hex(g) for g in got]})')
    m = Machine(); m.fs[SWAP] = b'1\n'
    got = seq(m, ((NEXT, 1),))
    m.present.add(KILL)
    got += seq(m, ((NEXT, 2), (NEXT, 0), (NEXT, 1), (NEXT, 0)))
    expect(got == [0xd6, 0xd6, 0xd6, 0xd7, 0xd7], f'the kill switch appearing after the first press: the held press stays swapped, the next press is stock ({[hex(g) for g in got]})')
    # A lost key up: stock's pressed-key slots (input_device_status_update_key_status 0x6a88b8, slots of 0x18 bytes at ids + 0x18, the key first) must be empty once a later key up arrives
    UPDATE_KEY = 0x6a88b8
    expect(w(stock_demo, UPDATE_KEY) == 0x3c1c0036 and w(stock_demo, 0x6a8f9c) == 0x24060001 and w(stock_demo, 0x6a9090) == 0x00003025, 'stock\'s key status update: down at KEY_DOWN, up at KEY_UP')
    m = Machine(); m.fs[SWAP] = b'1\n'
    ids = m.alloc(0x200); m.u.mem_write(ids, bytes(0x200))
    m.handlers[m.word(0xa08550 - 0xa74)] = 'memset'   # the key up clears its slot with memset through stock's GOT
    def deliver(steps):
        out = []
        for c, v in steps:
            k = press(c, value=v, m=m)[0]; out.append(k)
            m.call(UPDATE_KEY, a0=ids, a1=k, a2=1 if v else 0, count=200000)
        return out
    held = lambda: [m.word(ids + 0x18 + 0x18 * i) for i in range(16) if m.word(ids + 0x18 + 0x18 * i)]
    got = deliver(((PREV, 1),))
    expect(m.call(PSYMS['kp_swap_toggle'], count=4000000) == 0, 'toggled off with the key up lost')
    got += deliver(((PREV, 1), (PREV, 0)))
    expect(got == [0xd7, 0xd7, 0xd7] and held() == [], f'a lost key up: the next press keeps the code stock holds, and its key up releases it ({[hex(g) for g in got]}, held {[hex(k) for k in held()]})')
    got = deliver(((PREV, 1), (PREV, 0)))
    expect(got == [0xd6, 0xd6] and held() == [], f'the press after it takes the setting anew ({[hex(g) for g in got]})')
    m = Machine()
    got = seq(m, ((PREV, 1),))
    expect(m.call(PSYMS['kp_swap_toggle'], count=4000000) == 1, 'toggled on while previous is held')
    got += seq(m, ((NEXT, 1), (NEXT, 2), (PREV, 0), (NEXT, 0), (NEXT, 1), (NEXT, 0)))
    expect(got == [0xd6, 0xd7, 0xd7, 0xd6, 0xd7, 0xd6, 0xd6], f'overlapping presses keep one mapping until both are up, so the two buttons never send the same key ({[hex(g) for g in got]})')
    # The first read cannot overwrite a toggle saved while it ran: the UI thread publishes Off (1) while the input thread reads the old file
    state = PSYMS.get('kp_swap_state')
    expect(state is not None, 'kp_swap_state is in the payload\'s symbols')
    if state is not None:
        class Racy(list):
            def append(self, c):
                super().append(c)
                if c[0] == 'open' and c[1] == SWAP: m.setword(state, 1)
        m = Machine(); m.fs[SWAP] = b'1\n'
        sp = STACK - 0x200
        m.setword(sp + 0x58, 0xdeadbeef); m.setword(sp + 0x7c, 1)
        for r, v in ((UC_MIPS_REG_SP, sp), (UC_MIPS_REG_V0, PREV * 4), (UC_MIPS_REG_V1, TABLE), (UC_MIPS_REG_GP, 0)): m.u.reg_write(r, v)
        m.calls = Racy(); m._icount = 0; m.limit = 400000
        m.u.emu_start(0x63bdc4, pod.KEYS_RESUME)
        expect(m.word(state) == 1 and m.word(sp + 0x58) == 0xd6 and m.call(PSYMS['kp_swap']) == 0, 'a toggle published during the first read wins: the state stays Off and the press is stock')
    expect(('Swap Prev / Next', P.ACT_SWAPKEYS) in [(r.label, r.action) for r in P.KEYSPOWER_PAGE.rows] and P.ACT_SWAPKEYS in P.SWITCH_ACTIONS and 'buttons-swap' in P.SETTING_FILES,
           'Buttons & Power has the switch, saved in buttons-swap and listed on Settings Files')


def double_tap_tests(ctx):
    """Double Tap to Wake (hooks 44 and 45): kp_tp_power keeps the panel on while dark; kp_ts_dispatch swallows dark touches and wakes on a valid double tap."""
    import struct
    expect, P = ctx.expect, pod_pages
    DTAP, KILL = '/mnt/data/m1plus/double-tap-wake', '/mnt/mmc/m1plus-off'
    BL = pod.DATA['BACKLIGHT_STATUS'][0]
    stock_demo, built = stock_demo_bytes(), built_demo_bytes()
    w = lambda b, a: struct.unpack_from('<I', b, pod.fileoff(b, a))[0]
    tp_fn, ts_fn = PSYMS['kp_tp_power'], PSYMS['kp_ts_dispatch']
    expect((pod.TP_OFF_SITE, pod.TP_ON_SITE, pod.TS_DISPATCH_SITE) == (0x4e7620, 0x4e7254, 0x63b84c), 'the three call-site addresses')
    expect(all(w(stock_demo, a) == old and (a in (pod.TP_OFF_SITE, pod.TP_ON_SITE, pod.TS_DISPATCH_SITE) or w(built, a) == old) for a, old, _ in pod.TAPWAKE_PINS),
           f'all {len(pod.TAPWAKE_PINS)} pinned words are stock\'s and unchanged in the build (but the three call sites)')
    expect(w(built, pod.TP_OFF_SITE) == pod.jal(tp_fn, pod.TP_OFF_SITE) and w(built, pod.TP_ON_SITE) == pod.jal(tp_fn, pod.TP_ON_SITE)
           and w(built, pod.TS_DISPATCH_SITE) == pod.jal(ts_fn, pod.TS_DISPATCH_SITE), 'the three call sites jump to kp_tp_power and kp_ts_dispatch')
    expect(MANIFEST['hook_tp_power'] == {'sites': [hex(pod.TP_OFF_SITE), hex(pod.TP_ON_SITE)], 'target': tp_fn}
           and MANIFEST['hook_ts_dispatch'] == {'addr': pod.TS_DISPATCH_SITE, 'target': ts_fn}, 'the manifest lists hooks 44 and 45')
    expect('double-tap-wake' in P.SETTING_FILES, 'double-tap-wake is listed on Settings Files')

    # Hook 44 (kp_tp_power): off / single / kill-switch call stock tp_power; double keeps TP powered through dark and skips the matching power-on once
    for label, tap, fs, present, skip_off in (('off', 0, {}, (), False), ('single', 1, {DTAP: b'1\n'}, (), False),
                                              ('double', 0, {DTAP: b'1\n'}, (), True), ('double + kill switch', 0, {DTAP: b'1\n'}, (KILL,), False)):
        m = KM(tap=tap)
        m.fs.update(fs); m.present.update(present)
        r0 = m.call(tp_fn, a0=0, count=400000)
        off_calls = [c for c in m.calls if c[0] == 'tp_power']
        r1 = m.call(tp_fn, a0=1, count=400000)
        on_calls = [c for c in m.calls if c[0] == 'tp_power']
        r2 = m.call(tp_fn, a0=1, count=400000)
        on2_calls = [c for c in m.calls if c[0] == 'tp_power']
        expect(r0 == 1 and r1 == 1 and r2 == 1 and off_calls == ([] if skip_off else [('tp_power', 0)])
               and on_calls == ([] if skip_off else [('tp_power', 1)]) and on2_calls == [('tp_power', 1)],
               f'kp_tp_power ({label}): off={off_calls}, on1={on_calls}, on2={on2_calls}')

    # Hook 45 (kp_ts_dispatch): helper to send pointer events at a given timestamp
    CTX, TAG = 0x31000000, 0x31001000
    DN, MV, UP = O['EVT_POINTER_DOWN'], O['EVT_POINTER_MOVE'], O['EVT_POINTER_UP']
    KDN, KUP, KPWR = O['EVT_KEY_DOWN'], O['EVT_KEY_UP'], O['KEY_POWER']

    def send(m, etype, x, y, t=None):
        if t is not None: m.clock = t
        req = m.alloc(0x30)
        m.u.mem_write(req, struct.pack('<8I', etype, 0, 0, 0, 0, 0, x & 0xffffffff, y & 0xffffffff))
        m.calls = []
        r = m.call(ts_fn, a0=CTX, a1=req, a2=TAG, count=400000)
        dispatched = [c for c in m.calls if c[0] == 'input_dispatch_to_main_loop']
        return r, dispatched

    def tap_once(m, x, y, t0, hold=60, move=None):
        out = []
        _, d = send(m, DN, x, y, t0); out += d
        if move:
            mx, my = move
            _, d = send(m, MV, mx, my, t0 + hold // 2); out += d
        _, d = send(m, UP, move[0] if move else x, move[1] if move else y, t0 + hold); out += d
        return out

    # Lit screen: passes straight through with zero I/O or time_now_ms calls
    m = KM(tap=0); m.fs[DTAP] = b'1\n'; m.u.mem_write(BL, b'\1')
    r, d = send(m, DN, 100, 200, 1000)
    expect(r == 0 and d == [('input_dispatch_to_main_loop', CTX, DN, 100, 200)] and not any(c[0] in ('time_now_ms', 'open', 'access') for c in m.calls), 'lit screen: fast pass-through with no timer or file calls')
    _, d = send(m, UP, 100, 200, 1050)
    expect(d == [('input_dispatch_to_main_loop', CTX, UP, 100, 200)], 'lit release passes through')

    # Dark screen with Double Tap inactive (kp_tp_kept == 0): passes through untouched
    m = KM(tap=0); m.u.mem_write(BL, b'\0')
    _, d = send(m, DN, 50, 60, 2000)
    expect(d == [('input_dispatch_to_main_loop', CTX, DN, 50, 60)], 'dark without kp_tp_kept: passes through')

    # Dark screen with Double Tap active: valid double tap wakes via synthetic KEY_POWER down+up
    m = KM(tap=0); m.fs[DTAP] = b'1\n'; m.u.mem_write(BL, b'\0')
    expect(m.call(tp_fn, a0=0, count=400000) == 1, 'dark entry keeps touch panel active')
    expect(tap_once(m, 160, 240, 1000, hold=50) == [], 'first tap swallowed, no wake')
    woke = tap_once(m, 175, 225, 1250, hold=60)
    expect(woke == [('input_dispatch_to_main_loop', CTX, KDN, KPWR, 0), ('input_dispatch_to_main_loop', CTX, KUP, KPWR, 0)], f'second tap within gap and distance wakes with KEY_POWER ({woke})')
    # Extra taps right after wake are swallowed during DTAP_WOKE_MS; once screen lights, touches pass through again
    expect(tap_once(m, 160, 240, 1400, hold=40) == [], 'extra tap during wake window swallowed')
    expect(tap_once(m, 160, 240, 1500, hold=40) == [], 'second extra tap during wake window still swallowed')
    # If screen never lit after 1 s, wake guard clears so user can double-tap again
    expect(tap_once(m, 160, 240, 2400, hold=40) == [], 'after 1 s still dark: tap 1 accepted again')
    expect(len(tap_once(m, 160, 240, 2600, hold=40)) == 2, 'after 1 s still dark: tap 2 wakes again')
    # Screen turns on: touches immediately pass through
    m.u.mem_write(BL, b'\1'); m.call(tp_fn, a0=1, count=400000)
    _, d = send(m, DN, 80, 90, 2700)
    expect(d == [('input_dispatch_to_main_loop', CTX, DN, 80, 90)], 'after screen lights: touch passes through immediately')

    # Rejection cases while dark: gap > 450 ms, distance > 60 px, hold > 300 ms, drag > 32 px, press started while lit
    m = KM(tap=0); m.fs[DTAP] = b'1\n'; m.u.mem_write(BL, b'\0'); m.call(tp_fn, a0=0, count=400000)
    expect(tap_once(m, 100, 100, 1000, hold=50) == [], 'slow gap: tap 1')
    expect(tap_once(m, 100, 100, 1600, hold=50) == [], 'slow gap (> 450 ms): does not wake, becomes new tap 1')
    expect(len(tap_once(m, 100, 100, 1800, hold=50)) == 2, 'tap 3 within 450 ms of tap 2 wakes')

    m = KM(tap=0); m.fs[DTAP] = b'1\n'; m.u.mem_write(BL, b'\0'); m.call(tp_fn, a0=0, count=400000)
    expect(tap_once(m, 40, 40, 1000, hold=50) == [], 'far taps: tap 1')
    expect(tap_once(m, 120, 40, 1200, hold=50) == [], 'far taps (dx=80 > 60): does not wake, becomes new tap 1')
    expect(len(tap_once(m, 130, 50, 1400, hold=50)) == 2, 'near tap after far tap wakes')

    m = KM(tap=0); m.fs[DTAP] = b'1\n'; m.u.mem_write(BL, b'\0'); m.call(tp_fn, a0=0, count=400000)
    expect(tap_once(m, 100, 100, 1000, hold=350) == [], 'long press (> 300 ms): rejected')
    expect(tap_once(m, 100, 100, 1500, hold=50) == [], 'short tap after long press is only tap 1')
    expect(tap_once(m, 100, 100, 1650, hold=50, move=(150, 100)) == [], 'swipe (dx=50 > 32): rejected and clears tap 1')
    expect(tap_once(m, 100, 100, 1800, hold=50) == [], 'tap after swipe is only tap 1')
    expect(len(tap_once(m, 100, 100, 1950, hold=50)) == 2, 'clean second tap wakes')

    # Finger held when screen turns off: queues an EVT_POINTER_ABORT cancel idle, swallows dark move/up without counting as tap 1
    m = KM(tap=0); m.fs[DTAP] = b'1\n'; m.u.mem_write(BL, b'\1')
    _, d = send(m, DN, 100, 100, 1000)
    expect(len(d) == 1 and not any(c[0] == 'idle_queue' for c in m.calls), 'press starts while screen is lit (no cancel queued)')
    m.u.mem_write(BL, b'\0'); m.calls = []; m.call(tp_fn, a0=0, count=400000)
    idles = [c for c in m.calls if c[0] == 'idle_queue']
    expect(len(idles) == 1, f'screen-off during active lit press queues one cancel idle ({idles})')
    expect(send(m, MV, 102, 100, 1050)[1] == [] and not any(c[0] == 'idle_queue' for c in m.calls), 'dark move swallowed without queueing a second cancel')
    expect(send(m, UP, 102, 100, 1100)[1] == [] and not any(c[0] == 'idle_queue' for c in m.calls), 'dark release swallowed without queueing a second cancel')
    expect(tap_once(m, 100, 100, 1200, hold=50) == [], 'first fresh tap after dark release does not wake')
    expect(len(tap_once(m, 100, 100, 1400, hold=50)) == 2, 'second fresh tap wakes')

    # Reproducer: keyboard Delete held across screen-off must stop its repeat timer and not erase the remaining text
    raw_kb = os.path.join(WORK, 'rootfs/release/assets/default/raw/ui/m1plus_keyboard.bin')
    kb_tree = awtk_ui.parse(open(raw_kb, 'rb').read())

    class CancelMachine(ListMachine):
        """Runs stock widget_dispatch_event_to_target_recursive and widget_dispatch for real, delivering emitter events to payload handlers."""
        def __init__(self):
            super().__init__()
            for a, n in {0x670f50: 'widget_ref', 0x67102c: 'widget_unref', 0x678820: 'widget_on_event_default', 0x6f8658: 'emitter_dispatch'}.items():
                self.handlers[a] = n
            for n in ('widget_dispatch', 'widget_dispatch_event_to_target_recursive'):
                self.handlers.pop(pod.FUNCTIONS[n][2], None)
            self.owner, self.emitted = {}, []
            self.vt = self.alloc(0xa0); self.u.mem_write(self.vt, bytes(0xa0))
            self.wm = self.alloc(0x80); self.u.mem_write(self.wm, bytes(0x80))
            self.setword(self.wm + 0x70, self.vt)

        def attach_emitter(self, w):
            em = self.alloc(0x20); self.owner[em] = w
            self.setword(w + 0x5c, em); self.setword(w + 0x70, self.vt)

        def _hook(self, u, address, size, _):
            name = self.handlers.get(address)
            if name in ('widget_ref', 'widget_unref', 'widget_on_event_default'):
                u.reg_write(UC_MIPS_REG_V0, 0); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA)); return
            if name == 'emitter_dispatch':
                a0, a1 = u.reg_read(UC_MIPS_REG_A0), u.reg_read(UC_MIPS_REG_A1)
                self.emitted.append((self.owner.get(a0, a0), self.word(a1) & 0xffff, bytes(self.u.mem_read(a1, 0x30))))
                u.reg_write(UC_MIPS_REG_V0, 0); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA)); return
            return super()._hook(u, address, size, _)

        def deliver_emitted(self):
            out = list(self.emitted); self.emitted = []
            for owner, evt, raw in out:
                if (owner, evt) in self.bound:
                    fn, ctx = self.bound[(owner, evt)]
                    ev = self.alloc(0x30); self.u.mem_write(ev, raw)
                    self.call(fn, a0=ctx, a1=ev, count=4000000)
            return [(owner, evt) for owner, evt, _ in out]

    def kb_setup(initial='abcde'):
        cm = CancelMachine()
        cm.mem_geometry = True; cm.fs[DTAP] = b'1\n'; cm.u.mem_write(BL, b'\1')
        for w in kb_tree.walk():
            if not w.name: continue
            h = cm.widget(w.name)
            cm.rect(h, w.x, w.y, w.w, w.h)
            cm.props[(h, 'visible')] = 0 if w.get('visible') == 'false' else 1
            cm.props[(h, 'sensitive')] = 0 if w.get('sensitive') == 'false' else 1
        pad, win, dl = cm.widgets['kb_pad'], cm.alloc(0x80), cm.widgets['kb_del']
        cm.u.mem_write(win, bytes(0x80))
        for w, y, parent in ((pad, 270, win), (win, 30, 0)):
            cm.setword(w, 0); cm.setword(w + 4, y); cm.setword(w + 8, 320); cm.setword(w + 0xc, 450 if w == win else 180); cm.setword(w + 0x44, parent)
        cm.setword(dl + 0x44, pad)
        for w in (win, pad, dl): cm.attach_emitter(w)
        cm.setword(STACK + 16, 0); cm.setword(STACK + 20, 0)
        expect(cm.call(PSYMS['keyboard_open'], a0=0, a1=cm.cstr('Search'), a2=cm.cstr(initial), a3=0, count=40000000) == 0, 'keyboard opened for cancel reproducer')
        return cm, win, pad, dl

    def kb_text(cm):
        ts = [c[2] for c in cm.all_text if c[0] == 'widget_set_text_utf8' and c[1] == cm.widgets['kb_text']]
        return ts[-1] if ts else ''

    # 1. Direct Delete button press, screen turns off (kp_tp_power), dark release swallowed, queued cancel idle stops repeat timer
    cm, win, pad, dl = kb_setup('abcde')
    cm.all_text = [c for c in cm.calls if c[0] == 'widget_set_text_utf8']
    dx, dy = cm.props[(dl, 'x')] + cm.props[(dl, 'w')] // 2, 300 + cm.props[(dl, 'y')] + cm.props[(dl, 'h')] // 2
    _, d = send(cm, DN, dx, dy, 1000)
    expect(len(d) == 1, 'lit Delete DOWN forwarded to main loop')
    cm.setword(cm.wm + 0x4c, win); cm.setword(win + 0x48, pad); cm.setword(pad + 0x48, dl)
    ev = cm.alloc(0x30); cm.u.mem_write(ev, struct.pack('<8I', DN, 0x30, 1000, 0, 0, 0, dx, dy))
    fn, fctx = cm.bound[(dl, DN)]
    cm.timers = []; cm.call(fn, a0=fctx, a1=ev, count=4000000); cm.all_text += [c for c in cm.calls if c[0] == 'widget_set_text_utf8']
    expect(kb_text(cm) == 'abcd' and len(cm.timers) == 1, f'Delete press removes one char and arms repeat timer ({kb_text(cm)}, {cm.timers})')
    rep_fn = cm.timers[-1][0]
    cm.u.mem_write(BL, b'\0'); cm.calls = []; cm.call(tp_fn, a0=0, count=400000)
    idles = [c for c in cm.calls if c[0] == 'idle_queue']
    expect(len(idles) == 1, 'screen-off queues pointer-cancel idle for held Delete')
    _, d = send(cm, UP, dx, dy, 1100)
    expect(d == [] and not any(c[0] == 'idle_queue' for c in cm.calls), 'dark Delete release swallowed')
    cm.call(idles[0][1], a0=0, count=400000)
    delivered = cm.deliver_emitted()
    expect((dl, O['EVT_POINTER_ABORT']) in delivered and any(c[0] == 'timer_remove' for c in cm.calls), f'cancel idle delivers EVT_POINTER_ABORT to kb_del and removes repeat timer ({delivered})')
    for _ in range(10):
        rc = cm.call(rep_fn, a0=0, count=400000); cm.all_text += [c for c in cm.calls if c[0] == 'widget_set_text_utf8']
        expect(rc == 0, 'kb_repeat returns RET_OK after cancellation')
    expect(kb_text(cm) == 'abcd', f'remaining text untouched after screen-off release ({kb_text(cm)})')

    # 2. Race path: kp_tp_kept already set before dark UP arrives with kp_lit_down == 1 -> kp_ts_dispatch itself queues cancel before swallowing UP
    cm, win, pad, dl = kb_setup('abcde')
    cm.all_text = [c for c in cm.calls if c[0] == 'widget_set_text_utf8']
    cm.call(tp_fn, a0=0, count=400000)   # arms kp_tp_kept while kp_lit_down is still 0
    _, d = send(cm, DN, dx, dy, 1000)
    expect(len(d) == 1, 'lit Delete DOWN sets kp_lit_down')
    cm.setword(cm.wm + 0x4c, win); cm.setword(win + 0x48, pad); cm.setword(pad + 0x48, dl)
    ev = cm.alloc(0x30); cm.u.mem_write(ev, struct.pack('<8I', DN, 0x30, 1000, 0, 0, 0, dx, dy))
    fn, fctx = cm.bound[(dl, DN)]
    cm.timers = []; cm.call(fn, a0=fctx, a1=ev, count=4000000); cm.all_text += [c for c in cm.calls if c[0] == 'widget_set_text_utf8']
    rep_fn = cm.timers[-1][0]
    cm.u.mem_write(BL, b'\0')
    _, d = send(cm, UP, dx, dy, 1100)
    idles = [c for c in cm.calls if c[0] == 'idle_queue']
    expect(d == [] and len(idles) == 1, f'kp_ts_dispatch queues cancel idle before swallowing dark release ({idles})')
    cm.call(idles[0][1], a0=0, count=400000); cm.deliver_emitted()
    expect(cm.call(rep_fn, a0=0, count=400000) == 0 and kb_text(cm) == 'abcd', 'race path also stops Delete repeat timer and preserves text')

    # 3. Gap press on kb_pad next to Delete (no grab): cancel idle walks wm->target -> win->target -> kb_pad and stops Delete repeat
    cm, win, pad, dl = kb_setup('abcde')
    cm.all_text = [c for c in cm.calls if c[0] == 'widget_set_text_utf8']
    gx, gy = cm.props[(dl, 'x')] - 1, 300 + cm.props[(dl, 'y')] + cm.props[(dl, 'h')] // 2
    send(cm, DN, gx, gy, 1000)
    cm.setword(cm.wm + 0x48, win); cm.setword(win + 0x48, pad); cm.setword(pad + 0x48, 0)
    ev = cm.alloc(0x30); cm.u.mem_write(ev, struct.pack('<8I', DN, 0x30, 1000, 0, 0, 0, gx, gy))
    pfn, pctx = cm.bound[(pad, DN)]
    cm.timers = []; cm.call(pfn, a0=pctx, a1=ev, count=4000000); cm.all_text += [c for c in cm.calls if c[0] == 'widget_set_text_utf8']
    expect(kb_text(cm) == 'abcd' and len(cm.timers) == 1, 'gap press on Delete starts repeat timer without grabbing')
    rep_fn = cm.timers[-1][0]
    cm.u.mem_write(BL, b'\0'); cm.calls = []; cm.call(tp_fn, a0=0, count=400000)
    idles = [c for c in cm.calls if c[0] == 'idle_queue']
    cm.call(idles[0][1], a0=0, count=400000)
    delivered = cm.deliver_emitted()
    expect((pad, O['EVT_POINTER_ABORT']) in delivered and cm.call(rep_fn, a0=0, count=400000) == 0 and kb_text(cm) == 'abcd',
           f'gap press cancelled via EVT_POINTER_ABORT on kb_pad ({delivered})')

    # 4. Fresh lit DOWN suppresses a stale pending cancel; failed idle_queue retries on the next dark event
    cm, win, pad, dl = kb_setup('abcde')
    cm.setword(cm.wm + 0x4c, win); cm.setword(win + 0x48, pad); cm.setword(pad + 0x48, dl)
    send(cm, DN, dx, dy, 1000)
    cm.u.mem_write(BL, b'\0'); cm.fail.add(('idle_queue',)); cm.calls = []; cm.call(tp_fn, a0=0, count=400000)
    expect([c[0] for c in cm.calls].count('idle_queue') == 1, 'failed idle_queue attempted on screen-off')
    cm.fail.discard(('idle_queue',))
    send(cm, UP, dx, dy, 1050)
    idles = [c for c in cm.calls if c[0] == 'idle_queue']
    expect(len(idles) == 1, 'after idle_queue failure, dark release retries cancel')
    cm.u.mem_write(BL, b'\1'); send(cm, DN, dx, dy, 1100)
    cm.emitted = []; cm.call(idles[0][1], a0=0, count=400000)
    expect(cm.emitted == [], 'fresh lit DOWN cancels stale queued abort idle')


def hold_seek_tests(ctx):
    """Hold to Seek: global prev/next long-press seeking via mclSetSeek across all screens and screen-off."""
    import struct
    expect, P = ctx.expect, pod_pages
    SEEK, KILL = '/mnt/data/m1plus/buttons-seek', '/mnt/mmc/m1plus-off'
    BL = pod.DATA['BACKLIGHT_STATUS'][0]
    ROT = pod.DATA['ROTATEMODE'][0]
    PLF = pod.DATA['PLAY_LONG_FLAG'][0]
    BT = pod.DATA['BT_RECV_PAGE'][0]
    DMR = pod.DATA['DMR_SERVERFLAG'][0]
    STBY = pod.DATA['STANDBY_MODE'][0]
    DN, LP, UP = O['EVT_KEY_DOWN_BEFORE'], O['EVT_KEY_LONG_PRESS'], O['EVT_KEY_UP_BEFORE']
    PREV, NEXT = O['KEY_PREV'], O['KEY_NEXT']
    RET_OK, RET_REPEAT, RET_STOP = 0, 8, 11

    stock_demo, built = stock_demo_bytes(), built_demo_bytes()
    w = lambda b, a: struct.unpack_from('<I', b, pod.fileoff(b, a))[0]
    expect(all(w(stock_demo, a) == old and w(built, a) == old for a, old, _ in pod.HOLDSEEK_PINS),
           f'all {len(pod.HOLDSEEK_PINS)} HOLDSEEK_PINS match stock and stay untouched')

    class SM(Machine):
        def __init__(self):
            super().__init__()
            self.seek_ret = 1
            self.seeks = []

        def byte(self, a):
            return self.u.mem_read(a, 1)[0]

        def _hook(self, u, address, size, user_data):
            if self.handlers.get(address) == 'mclSetSeek':
                a0 = u.reg_read(UC_MIPS_REG_A0)
                self.calls.append(('mclSetSeek', a0))
                self.seeks.append(a0)
                u.reg_write(UC_MIPS_REG_V0, self.seek_ret & 0xffffffff)
                u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
                return
            super()._hook(u, address, size, user_data)

    def setup(top='bigcover_page', lit=1, status=2, pos=40, length=200, cue=0, lock=0, lock_mode=2, rot=0, fs=None, present=()):
        m = SM()
        if fs: m.fs.update(fs)
        m.present.update(present)
        m.u.mem_write(BL, bytes([lit]))
        m.u.mem_write(FLAG, bytes([lock]))
        m.setword(MODE, lock_mode)
        m.setword(ROT, rot)
        m.setword(BT, 0); m.setword(DMR, 0); m.setword(STBY, 0)
        m.u.mem_write(PLF, b'\1')
        win = m.alloc(0x80)
        m.setword(win + O['W_NAME'], m.cstr(top) if top else 0)
        m.top_window = win
        rec = m.alloc(0x80)
        m.setword(rec + O['REC_CUE_START'], cue)
        m.play_status = status
        m.pt = (pos, length, 1)
        m.play([rec], 0)
        m.call(PSYMS['kp_seek_boot'], count=400000)
        m.calls = []
        return m, rec

    def kev(m, key):
        ev = m.alloc(0x30)
        m.setword(ev + O['EV_KEY'], key)
        return ev

    def fire(m, etype, key):
        fn, ctx_p = m.bound[(m.wm, etype)]
        return m.call(fn, a0=ctx_p, a1=kev(m, key), count=400000)

    def seeks(m):
        return m.seeks

    # 1. Setting default on, toggle saves 0/1 atomically, registered once on wm
    m, _ = setup()
    expect(m.call(PSYMS['kp_seek_on']) == 1 and m.call(PSYMS['kp_seek_toggle'], count=4000000) == 0 and m.fs[SEEK] == b'0\n'
           and m.call(PSYMS['kp_seek_on']) == 0 and m.call(PSYMS['kp_seek_toggle'], count=4000000) == 1 and m.fs[SEEK] == b'1\n',
           'Hold to Seek is on by default and toggles atomically')
    expect(all((m.wm, e) in m.bound for e in (DN, LP, UP)), 'kp_seek_boot binds DOWN_BEFORE, LONG_PRESS, UP_BEFORE on wm')
    m.calls = []; m.call(PSYMS['kp_seek_boot'], count=400000)
    expect('widget_on' not in m.names(), 'kp_seek_boot binds only once')

    # 2. Lit on bigcover_page: immediate +5 s seek (with CUE offset), repeat DOWN swallowed, 6 slow ticks (+5) then fast (+10), clamp at len-1, UP stops timer and returns RET_STOP
    m, _ = setup(top='bigcover_page', lit=1, status=2, pos=145, length=200, cue=100)
    expect(fire(m, LP, NEXT) == RET_STOP and seeks(m) == [250] and m.byte(PLF) == 0 and len(m.timers) == 1 and m.timers[0][1] == O['KP_SEEK_MS'],
           f'long-press NEXT on bigcover_page seeks +5s with CUE start and starts {O["KP_SEEK_MS"]}ms timer ({seeks(m)}, {m.timers})')
    expect(fire(m, DN, NEXT) == RET_STOP and fire(m, DN, PREV) == RET_OK, 'repeat DOWN swallowed for held key only')
    tick_fn = m.timers[0][0]
    # ticks 1..5 are slow (+5 each -> 155, 160, 165, 170, 175); tick 6..8 are fast (+10 each -> 185, 195, clamped 199); next tick clamped (no seek)
    for _ in range(9):
        expect(m.call(tick_fn, a0=0, count=400000) == RET_REPEAT, 'timer returns RET_REPEAT while held')
    expect(seeks(m) == [250, 255, 260, 265, 270, 275, 285, 295, 299], f'speed ramp (5s x6 then 10s) and clamp at len-1 ({seeks(m)})')
    m.calls = []
    expect(fire(m, UP, PREV) == RET_OK and fire(m, UP, NEXT) == RET_STOP and any(c[0] == 'timer_remove' for c in m.calls)
           and ('reset_poweroptions_timer', 1, 1, 0) in m.calls,
           f'UP on held key removes timer, resets power options, and stops on_wm_keyup_fun ({m.calls})')

    # 3. Screen off while playing (even on playing_page): rewinds audibly, clamps at 0, clears PLAY_LONG_FLAG
    m, _ = setup(top='playing_page', lit=0, status=2, pos=8, length=200)
    expect(fire(m, LP, PREV) == RET_STOP and seeks(m) == [3] and m.byte(PLF) == 0, f'dark playing_page PREV seeks -5s and clears PLAY_LONG_FLAG ({seeks(m)})')
    tick_fn = m.timers[0][0]
    expect(m.call(tick_fn, a0=0, count=400000) == RET_REPEAT and m.call(tick_fn, a0=0, count=400000) == RET_REPEAT and seeks(m) == [3, 0],
           f'rewind clamps at 0 without redundant seeks ({seeks(m)})')
    expect(fire(m, UP, PREV) == RET_STOP, 'dark release swallowed')

    # 4. Screen off + paused: ignored (no silent blind scrub); lit + paused on bigcover_page: allowed
    m, _ = setup(top='bigcover_page', lit=0, status=3, pos=40, length=200)
    expect(fire(m, LP, NEXT) == RET_OK and not seeks(m), 'dark + paused does not seek')
    m, _ = setup(top='bigcover_page', lit=1, status=3, pos=40, length=200)
    expect(fire(m, LP, NEXT) == RET_STOP and seeks(m) == [45], 'lit + paused on bigcover_page seeks')

    # 5. Lit on playing_page: passes through to stock slider scrub
    m, _ = setup(top='playing_page', lit=1, status=2, pos=40, length=200)
    expect(fire(m, LP, NEXT) == RET_OK and not seeks(m) and m.byte(PLF) == 1, 'lit playing_page stays stock')

    # 6. Button Lock when screen off: mode 2/3 blocked (and clears PLAY_LONG_FLAG); mode 1 (volume only) still seeks
    for mode in (2, 3):
        m, _ = setup(top='playing_page', lit=0, status=2, lock=1, lock_mode=mode)
        expect(fire(m, LP, NEXT) == RET_STOP and not seeks(m) and m.byte(PLF) == 0, f'dark lock mode {mode} blocks seek and clears PLAY_LONG_FLAG')
    m, _ = setup(top='bigcover_page', lit=0, status=2, lock=1, lock_mode=1)
    expect(fire(m, LP, NEXT) == RET_STOP and seeks(m) == [45], 'dark lock mode 1 (volume only) still seeks')

    # 7. Screen Rotation (ROTATEMODE == 1) reverses direction
    m, _ = setup(top='screensaver_page', lit=1, status=2, pos=40, length=200, rot=1)
    expect(fire(m, LP, NEXT) == RET_STOP and seeks(m) == [35], f'ROTATEMODE=1 turns NEXT into rewind ({seeks(m)})')

    # 8. Guards: setting off, kill switch, stopped, BT recv, DLNA, poweroff, Wi-Fi Transfer
    for label, kw in (('off', dict(fs={SEEK: b'0\n'})), ('kill switch', dict(present=(KILL,))), ('stopped', dict(status=1)),
                      ('wifi stock', dict(top='wifitransport_page')), ('wifi mod', dict(top='m1plus_wifitransfer_page'))):
        m, _ = setup(**kw)
        expect(fire(m, LP, NEXT) == RET_OK and not seeks(m), f'guard {label}: no seek')
    for label, addr, val in (('BT recv', BT, 2), ('DLNA', DMR, 1), ('standby/poweroff', STBY, 2)):
        m, _ = setup()
        m.setword(addr, val)
        expect(fire(m, LP, NEXT) == RET_OK and not seeks(m), f'guard {label}: no seek')

    # 9. Track change mid-hold stops timer but release UP is still swallowed (no accidental track skip)
    m, _ = setup(top='bigcover_page', lit=0, status=2, pos=40, length=200)
    expect(fire(m, LP, NEXT) == RET_STOP and seeks(m) == [45], 'seek started')
    tick_fn = m.timers[0][0]
    m.play([m.alloc(0x80)], 0)   # track changed
    expect(m.call(tick_fn, a0=0, count=400000) == RET_OK and fire(m, UP, NEXT) == RET_STOP,
           'track change ends timer cleanly and release UP is still swallowed')

    # 10. Overlapping holds: second long press does not overwrite the active hold and both releases are swallowed (both release orders)
    for order in ((PREV, NEXT), (NEXT, PREV)):
        m, _ = setup(top='bigcover_page', lit=0, status=2, pos=40, length=200)
        expect(fire(m, LP, NEXT) == RET_STOP and seeks(m) == [45], f'overlap {order}: first hold NEXT starts seeking')
        tick_fn = m.timers[0][0]
        expect(fire(m, LP, PREV) == RET_STOP and seeks(m) == [45], f'overlap {order}: second hold PREV does not replace active seek')
        expect(fire(m, DN, PREV) == RET_STOP and fire(m, DN, NEXT) == RET_STOP, f'overlap {order}: repeats swallowed for both held keys')
        expect(fire(m, UP, order[0]) == RET_STOP, f'overlap {order}: first release swallowed')
        if order[0] == PREV:
            expect(m.call(tick_fn, a0=0, count=400000) == RET_REPEAT and seeks(m) == [45, 50], f'overlap {order}: releasing second key keeps active seek running')
        expect(fire(m, UP, order[1]) == RET_STOP, f'overlap {order}: second release also swallowed (no track skip)')
        expect(fire(m, UP, NEXT) == RET_OK and fire(m, UP, PREV) == RET_OK, f'overlap {order}: subsequent short-tap releases pass through')

    expect(('Hold to Seek', P.ACT_SEEKKEYS) in [(r.label, r.action) for r in P.KEYSPOWER_PAGE.rows] and P.ACT_SEEKKEYS in P.SWITCH_ACTIONS and 'buttons-seek' in P.SETTING_FILES,
           'Buttons & Power has Hold to Seek, saved in buttons-seek and listed on Settings Files')


SECTIONS = [lock_tests, tap_tests, power_tests, settings_tests, car_tests, swap_tests, double_tap_tests, hold_seek_tests]
