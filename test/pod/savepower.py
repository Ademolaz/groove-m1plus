"""Longer Auto-Shutdown durations (tools/savepower.py, docs/modules/keyspower.md): demo's own code under Unicorn, once with the
stock words written back (the app as it was: four durations, the saved step clamped to 0 .. 4) and once as built.

- setsavepower_time (0x4d8134): the seconds for every step, in range and out of it;
- reset_poweroptions_timer's own auto power-off part (0x4d81b8 .. 0x4d81d4: t9 from the GOT, the step read from savepowermode,
  the bal, the store): the countdown word it leaves;
- config_init's clamp (0x4e64c0 sltiu, 0x4e64c4 movz): what the RAM word gets for a saved value;
- the pinned words themselves, stock's two tables, and that apply() refuses a changed word."""
import struct
import savepower
from harness import *   # noqa: F401,F403

MODE, LEFT = pod.DATA['SHUTDOWN_MODE'][0], 0xa0a1a0   # savepowermode and the auto power-off countdown (seconds)
GP = 0xa08550                                          # demo's gp (the GOT slot of setsavepower_time is -0x485c(gp))
PART, PART_END = 0x4d81b8, 0x4d81d4                    # reset_poweroptions_timer: lw v0, GOT savepowermode .. sw v0, (the countdown)
STOCK_TABLE, LIGHT_TABLE = 0x74fe6c, 0x74fe74          # stock's four durations, then the screen timeout's four


def machine(stock):
    m = Machine()
    if stock:
        for a, old, _, _ in savepower.EDITS: m.setword(a, old)
    return m


def seconds(m, step):
    return m.call(savepower.FUNC, a0=step & 0xffffffff, count=200)


def countdown(m, step):
    """The countdown reset_poweroptions_timer stores for a step: its own words from the GOT loads to the store."""
    u = m.u
    m.setword(MODE, step); m.setword(LEFT, 0xdead)
    u.reg_write(UC_MIPS_REG_GP, GP); u.reg_write(UC_MIPS_REG_SP, STACK - 0x100); u.reg_write(UC_MIPS_REG_T9, 0)
    m.setword(STACK - 0x100 + 0x10, GP)   # (the function's saved gp, read back after the call)
    u.emu_start(PART, PART_END)
    return m.word(LEFT)


def clamp(m, stored):
    """The word config_init keeps for a saved SAVEPOWERMODE: sltiu v1, v0, N / movz v0, zero, v1 run from demo."""
    u = m.u
    u.reg_write(UC_MIPS_REG_V0, stored & 0xffffffff)
    u.emu_start(savepower.CLAMP, savepower.CLAMP + 8)
    return u.reg_read(UC_MIPS_REG_V0)


def run(ctx):
    ex = ctx.expect
    stock, built = machine(True), machine(False)
    steps = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 100, -1, 0x7fffffff, -0x80000000)
    S = savepower.SECONDS
    ex(S == (60, 180, 300, 600, 1200, 1800, 3600) and (savepower.STOCK_STEPS, savepower.STEPS) == (4, 7), 'the durations: 1, 3, 5, 10, 20, 30 and 60 minutes')
    ex(struct.unpack('<4h', bytes(stock.u.mem_read(STOCK_TABLE, 8))) == S[:4], 'the first four are stock\'s own table')
    # the seconds
    ex([seconds(stock, s) for s in steps] == [0, 60, 180, 300, 600] + [0] * 9, 'stock: the steps 1 .. 4 are 60, 180, 300, 600 s, any other step is no countdown')
    got = [seconds(built, s) for s in steps]
    ex(got == [0, *S] + [0] * 6, f'built: the steps 1 .. 7 are {S} s, any other step is no countdown ({got})')
    ex([seconds(built, s) for s in range(1, 5)] == [seconds(stock, s) for s in range(1, 5)], 'the four stock durations are what they were')
    # through the caller's own words: the step in savepowermode, the seconds in the countdown
    ex([countdown(stock, s) for s in range(9)] == [0, 60, 180, 300, 600, 0, 0, 0, 0], 'stock\'s reset_poweroptions_timer stores the countdown for 1 .. 4')
    got = [countdown(built, s) for s in range(9)]
    ex(got == [0, *S, 0], f'built: reset_poweroptions_timer finds the function through the GOT and stores every duration ({got})')
    # the saved step at start
    saved = (0, 1, 4, 5, 6, 7, 8, 100, -1)
    ex([clamp(stock, v) for v in saved] == [0, 1, 4, 0, 0, 0, 0, 0, 0], 'stock keeps a saved 0 .. 4 and reads anything else as off')
    ex([clamp(built, v) for v in saved] == [0, 1, 4, 5, 6, 7, 0, 0, 0], 'built keeps a saved 0 .. 7 and reads anything else as off')
    # the words
    lo, hi = savepower.FUNC - 0x40, savepower.FUNC + 0x100
    diff = [a for a in range(lo, hi, 4) if built.word(a) != stock.word(a)] + [a for a in range(savepower.CLAMP - 0x40, savepower.CLAMP + 0x40, 4) if built.word(a) != stock.word(a)]
    ex(sorted(diff) == sorted(a for a, *_ in savepower.EDITS), f'only the pinned words differ from stock ({[hex(a) for a in diff]})')
    ex(all(built.word(a) == new for a, _, new, _ in savepower.EDITS) and all(built.word(a) == w for a, w, _ in savepower.PINS), 'the built demo holds every new word and every pinned neighbour')
    ex(all(savepower.FUNC <= a < savepower.FUNC + 4 * len(savepower.STOCK_FUNC) or a == savepower.CLAMP for a, *_ in savepower.EDITS) and len(savepower.NEW_FUNC) == len(savepower.STOCK_FUNC) == 14,
       'the edits stay inside the function\'s 14 words and the one clamp word')
    ex(struct.unpack('<7h', bytes(built.u.mem_read(savepower.TABLE, 14))) == S and built.word(savepower.FUNC + 0x1c) == 0x03e00008 and built.word(savepower.FUNC + 0x20) == 0,
       'the table sits after the function\'s return and its delay slot')
    ex(bytes(built.u.mem_read(STOCK_TABLE, 16)) == bytes(stock.u.mem_read(STOCK_TABLE, 16)) and struct.unpack('<4h', bytes(built.u.mem_read(LIGHT_TABLE, 8))) == (15, 30, 60, 300),
       'stock\'s tables are untouched (the screen timeout\'s follows the durations\')')
    # apply() refuses a changed stock word and writes nothing
    img = bytearray(0x1000000)
    ident = lambda b, a: a
    for a, old, _, _ in savepower.EDITS: struct.pack_into('<I', img, a, old)
    for a, w, _ in savepower.PINS: struct.pack_into('<I', img, a, w)
    for a in [e[0] for e in savepower.EDITS[:2]] + [savepower.CLAMP, 0x4d81c0, 0xa03cf4, 0x4cea0c]:
        bad = bytearray(img); bad[a] ^= 1; before = bytes(bad)
        try: savepower.apply(bad, ident); refused = False
        except ValueError: refused = True
        ex(refused and bytes(bad) == before, f'savepower refuses a changed stock word at {a:#x} and writes nothing')
    savepower.apply(img, ident)
    ex(all(struct.unpack_from('<I', img, a)[0] == new for a, _, new, _ in savepower.EDITS), 'apply writes every new word')
