"""A playlist's songs in insertion order (tools/plorder.py, docs/modules/playlists.md "The stock database calls"): demo's own code
under Unicorn, once with the stock words written back (V2.3's sorted query) and once as built.

- loadLocalClassList's class 0xff13 case (0x4eee0c .. 0x4eee20) and memeory_startplayer's playlist resume (0x4e3b80 .. 0x4e3b90): the
  statement that reaches toolsQueryDbTable (through the payload's real query hook, pq_filter), its callback and its sort flag, with the
  playlist sort setting on and off, and the id each passes;
- the pinned words themselves, and that apply() refuses a changed word and writes nothing."""
import re, struct
import plorder
from harness import *   # noqa: F401,F403

GP = 0xa08550
SORT_BYTE = 0xa0a5fc          # playlist_sort_by_alphabet (0x4d7334): lbu v0, -0x5a04(0xa10000)
CLASSINFO = 0xa10ed8          # GOT slot of loadLocalClassList's classinfo pointer; the playlist id is at +4
SQL_PLAIN, SQL_SORTED = 'select * from playlist where id > 100 and cd_num=%d', 'select * from playlist where id > 100 and cd_num=%d ORDER BY id DESC'


def libc(m):
    """demo's own libc imports the two statement builders call (dynamic GOT slots, empty in the image): memset, sprintf and snprintf, as a C library does them."""
    def fmt(m, f, args):
        out, ai = '', 0
        for part in re.split(r'(%[sd])', f):
            if part == '%s': out += m.read_cstr(args[ai]); ai += 1
            elif part == '%d': out += str(struct.unpack('<i', struct.pack('<I', args[ai]))[0]); ai += 1
            else: out += part
        return out
    def hook(u, address, size, _):
        a0, a1, a2, a3, sp, ra = (u.reg_read(r) for r in (UC_MIPS_REG_A0, UC_MIPS_REG_A1, UC_MIPS_REG_A2, UC_MIPS_REG_A3, UC_MIPS_REG_SP, UC_MIPS_REG_RA))
        if address == traps['memset']: m.u.mem_write(a0, bytes([a1 & 0xff]) * a2)
        elif address == traps['sprintf']: m.u.mem_write(a0, fmt(m, m.read_cstr(a1), [a2, a3]).encode() + b'\0')
        else: m.u.mem_write(a0, fmt(m, m.read_cstr(a2), [a3, m.word(sp + 16)]).encode() + b'\0')   # snprintf(buf, n, fmt, "playlist", id): the id is the stack argument
        u.reg_write(UC_MIPS_REG_PC, ra)
    traps = {}
    for name, slot in (('memset', -0xa74), ('sprintf', -0x9b0), ('snprintf', -0x9b4)):
        traps[name] = m.alloc(16); m.setword(GP + slot, traps[name]); m.u.hook_add(UC_HOOK_CODE, hook, begin=traps[name], end=traps[name])
    m.u.ctl_flush_tb()   # (blocks translated before a hook was added would run without it)


def machine(stock):
    m = Machine()
    libc(m)
    if stock:
        for a, old, _, _ in plorder.EDITS: m.setword(a, old)
    return m


def query(m, site, pid, sort):
    """The toolsQueryDbTable call a call site ends in: (statement, callback, flag)."""
    u = m.u
    m.calls = []; m.limit = 5000; m._icount = 0
    m.u.mem_write(SORT_BYTE, bytes([sort]))
    u.reg_write(UC_MIPS_REG_SP, STACK); u.reg_write(UC_MIPS_REG_GP, GP); u.reg_write(UC_MIPS_REG_RA, RET)
    if site == plorder.LCL_SITE:
        m.setword(CLASSINFO + 4, pid)
        start, end = site - 4, site + 16
    else:
        m.setword(STACK + 0x620, pid)
        start, end = site, site + 16
    u.emu_start(start, end, count=100000)   # (counted: an uncounted run from the middle of a function crashes Unicorn here)
    q = [c for c in m.calls if c[0] == 'toolsQueryDbTable']
    return [(c[2], c[3], c[4]) for c in q]


def run(ctx):
    ex = ctx.expect
    stock, built = machine(True), machine(False)
    CB = 0x4e9698
    for name, site in (('loadLocalClassList, class 0xff13', plorder.LCL_SITE), ('memeory_startplayer, the resume', plorder.RESUME_SITE)):
        for sort in (0, 1):
            ex(query(stock, site, 123, sort) == [(SQL_SORTED % 123, CB, sort)], f'stock V2.3 {name}: ORDER BY id DESC, the sort flag {sort}')
            ex(query(built, site, 123, sort) == [(SQL_PLAIN % 123, CB, 0)], f'built {name}: the unsorted statement for playlist 123, flag 0, whatever the sort setting is ({sort})')
        ex(query(built, site, 105, 1) == [(SQL_PLAIN % 105, CB, 0)], f'built {name}: the playlist id comes from the caller\'s own argument')
    ex(all(built.word(a) == new for a, _, new, _ in plorder.EDITS) and all(built.word(a) == w for a, w, _ in plorder.PINS), 'the built demo holds both new words and every pinned neighbour')
    diff = [a for a in range(0x4e3a00, 0x4eef00, 4) if built.word(a) != stock.word(a)]
    ex(sorted(diff) == sorted(a for a, *_ in plorder.EDITS), f'only the two pinned words differ from stock ({[hex(a) for a in diff]})')
    ex(built.word(plorder.PLAIN_GOT) == plorder.PLAIN and (plorder.NEW & 0xffff) == (plorder.PLAIN_GOT - GP) & 0xffff and (plorder.OLD & 0xffff) == (plorder.SORTED_GOT - GP) & 0xffff,
       'the new word loads the slot that holds getMusicByPlayList, the old one the sorted function\'s')
    # apply() refuses a changed word and writes nothing
    img = bytearray(0x1000000)
    ident = lambda b, a: a
    for a, old, _, _ in plorder.EDITS: struct.pack_into('<I', img, a, old)
    for a, w, _ in plorder.PINS: struct.pack_into('<I', img, a, w)
    for a in [e[0] for e in plorder.EDITS] + [plorder.PLAIN_GOT, plorder.RESUME_SITE + 4, plorder.LCL_SITE + 8, 0x4ee4d8]:
        bad = bytearray(img); bad[a] ^= 1; before = bytes(bad)
        try: plorder.apply(bad, ident); refused = False
        except ValueError: refused = True
        ex(refused and bytes(bad) == before, f'plorder refuses a changed stock word at {a:#x} and writes nothing')
    plorder.apply(img, ident)
    ex(all(struct.unpack_from('<I', img, a)[0] == new for a, _, new, _ in plorder.EDITS), 'apply writes both new words')
