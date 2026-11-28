"""Longer Auto-Shutdown durations: 20, 30 and 60 minutes (docs/modules/keyspower.md "Auto-Standby and Auto-Shutdown").

Stock keeps the choice as a step in `config.ini [SYSSET] SAVEPOWERMODE` (the RAM word `savepowermode` 0xa05a84: 0 off,
1 .. 4 = 1, 3, 5, 10 minutes). `setsavepower_time` (0x4d783c, 14 words) turns the step into seconds through the table
0x74b87c (four halfwords 60, 180, 300, 600; the screen timeout's table follows it at 0x74b884, so it cannot grow), and
`reset_poweroptions_timer` stores the result as the countdown `to_poweroptions` counts down once a second.

Pinned word edits in demo, no payload code and no hook, so the durations work with the kill switch too:

- `setsavepower_time` is rewritten in place for the steps 1 .. 7, with its table of seven halfwords inside its own 14
  words. It finds the table through t9, which is its own address: its one caller loads t9 from the GOT and stock's own
  prologue computed gp from it (both pinned). Any other step still answers 0 (no countdown), as in stock;
- the clamp in `config_init`: `sltiu v1, v0, 5` becomes `sltiu v1, v0, 8`, so a saved 5 .. 7 is kept at start.

Stock firmware reads a saved 5 .. 7 as 0 (off). Stock's own page (systemset/powermanager_page) shows the switch on and
no duration ticked for 5 .. 7: its refresh skips a `standby_imgchoice%d` it does not find.
"""
import struct

FUNC = 0x4d783c            # setsavepower_time(step): seconds, 0 for no countdown
CLAMP = 0x4e6034           # config_init: the range test of the saved step
SECONDS = (60, 180, 300, 600, 1200, 1800, 3600)   # step 1 .. 7; the first four are stock's table
STOCK_STEPS, STEPS = 4, len(SECONDS)
TABLE = FUNC + 0x24        # the seven halfwords, after the function's jr ra and its delay slot

STOCK_FUNC = (0x3c1c0053, 0x279cc694, 0x0399e021,   # lui gp / addiu gp / addu gp, gp, t9
              0x2484ffff, 0x2c830004, 0x10600006, 0x00001025,   # addiu a0, a0, -1 / sltiu v1, a0, 4 / beqz v1, ret / move v0, zero
              0x8f828020, 0x00042040, 0x2442b87c, 0x00822021, 0x84820000,   # lw v0, GOT 0x750000 / sll a0, a0, 1 / addiu v0, v0, -0x4784 (0x74b87c) / addu a0, a0, v0 / lh v0, (a0)
              0x03e00008, 0x00000000)   # jr ra / nop
NEW_FUNC = (0x2484ffff,                    # addiu a0, a0, -1
            0x2c830000 | STEPS,            # sltiu v1, a0, 7
            0x10600004,                    # beqz  v1, FUNC + 0x1c (the jr ra)
            0x00001025,                    # move  v0, zero        (delay slot: the answer for any other step)
            0x00042040,                    # sll   a0, a0, 1
            0x00992021,                    # addu  a0, a0, t9      (t9 = FUNC)
            0x84820000 | (TABLE - FUNC),   # lh    v0, 0x24(a0)
            0x03e00008, 0x00000000,        # jr ra / nop
            ) + struct.unpack('<4I', struct.pack('<7hH', *SECONDS, 0)) + (0x00000000,)

# (address, stock word, new word, what)
EDITS = tuple((FUNC + 4 * i, old, new, f'setsavepower_time word {i}') for i, (old, new) in enumerate(zip(STOCK_FUNC, NEW_FUNC)) if old != new) + (
    (CLAMP, 0x2c430005, 0x2c430000 | (STEPS + 1), 'config_init: SAVEPOWERMODE sltiu v1, v0, 5 -> 8: 0 .. 7 kept'),)
# stock words that must stay: the function's unchanged words, its one caller (t9 from the GOT, the step in a0, the result stored as the countdown), the GOT slot,
# what the clamp feeds, and the countdown's tests (any positive step and any positive seconds count down)
PINS = tuple((FUNC + 4 * i, old, f'setsavepower_time word {i} (unchanged)') for i, (old, new) in enumerate(zip(STOCK_FUNC, NEW_FUNC)) if old == new) + (
    (0x4d78c0, 0x8f82afdc, 'reset_poweroptions_timer: lw v0, GOT savepowermode'), (0x4d78c4, 0x8f99b778, 'reset_poweroptions_timer: lw t9, GOT setsavepower_time'),
    (0x4d78c8, 0x0411ffdc, 'reset_poweroptions_timer: bal setsavepower_time'), (0x4d78cc, 0x8c440000, 'reset_poweroptions_timer: lw a0, (v0): the step (delay slot)'),
    (0x4d78d4, 0x8f83b3a8, 'reset_poweroptions_timer: lw v1, GOT the countdown 0xa05a80'), (0x4d78d8, 0xac620000, 'reset_poweroptions_timer: sw v0, (v1): the seconds as a word'),
    (0x9ff648, FUNC, 'GOT slot -0x4888(gp): setsavepower_time itself, so t9 is the function\'s address'),
    (CLAMP - 4, 0x8fbc0018, 'config_init: lw gp'), (CLAMP + 4, 0x0003100a, 'config_init: movz v0, zero, v1: out of range reads as 0'),
    (0x4ce700, 0x8c420000, 'to_poweroptions: lw v0, (savepowermode)'), (0x4ce704, 0x18400020, 'to_poweroptions: blez: only a step of 0 or less is off'),
    (0x4ce710, 0x8e220000, 'to_poweroptions: lw v0, (the countdown)'), (0x4ce714, 0x1840001c, 'to_poweroptions: blez: nothing left to count'),
    (0x4ce764, 0x2442ffff, 'to_poweroptions: addiu v0, v0, -1: one second'), (0x4ce768, 0x14400007, 'to_poweroptions: bnez: not yet'), (0x4ce76c, 0xae220000, 'to_poweroptions: sw v0, (the countdown)'))


def _word(patched, fileoff, a):
    return struct.unpack_from('<I', patched, fileoff(patched, a))[0]


def apply(patched, fileoff):
    """Check every stock word, then write the new ones into the bytearray `patched`; a mismatch changes nothing."""
    for a, old, _, what in EDITS:
        got = _word(patched, fileoff, a)
        if got != old: raise ValueError(f'{a:#x} ({what}): {got:#010x} != pinned {old:#010x}')
    for a, old, what in PINS:
        got = _word(patched, fileoff, a)
        if got != old: raise ValueError(f'{a:#x} ({what}): {got:#010x} != pinned {old:#010x}')
    for a, _, new, _ in EDITS:
        struct.pack_into('<I', patched, fileoff(patched, a), new)
