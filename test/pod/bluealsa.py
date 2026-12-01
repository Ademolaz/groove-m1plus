"""bluealsa (tools/mod_bluealsa.py, docs/modules/bluetooth.md "AAC at 48 kHz", "Keep-alive and silence fill"): the built
binary differs from stock in three call words, program header 10 and the appended payload; the launcher
gains --keep-alive=5; both keep mode and mtime; the step refuses any other input; and the patched
io_poll_and_read_pcm runs under Unicorn through the silence fill's paths."""
import io, os, re, struct
from elftools.elf.elffile import ELFFile
from unicorn import Uc, UC_ARCH_MIPS, UC_MODE_MIPS32, UC_MODE_LITTLE_ENDIAN, UC_HOOK_CODE
from unicorn import mips_const as MC
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)
import mod_bluealsa as mb
import mod_wpa as mw

IO_POLL_AND_READ = 0x4145b0
SENTINEL, STACK, HEAP = 0x7e000000, 0x7f000000, 0x600000
IO, PCM, OBJ, BUF, FDS_ERRNO = HEAP, HEAP + 0x100, HEAP + 0x200, HEAP + 0x10000, HEAP + 0x300
STUBS = {0x430aa0: 'plain', 0x40c780: 'pcm_open', 0x42ff50: 'plain', 0x42fcd0: 'errno', 0x42fee0: 'plain', 0x40b7a4: 'recv'}
HANDLER = 0x4f0000   # the io's signal handler: a Python trap that answers the jump-table index (the signal's own number)
BUDGET = 192000


class Rig:
    """The built bluealsa image mapped at its addresses; stock's poll, io_pcm_read / io_pcm_flush and the helpers around
    them are Python traps, everything else (io_poll_and_read_pcm and the payload) is the machine code."""

    def __init__(self, image):
        self.syms, _ = mb.payload()
        self.u = u = Uc(UC_ARCH_MIPS, UC_MODE_MIPS32 | UC_MODE_LITTLE_ENDIAN)
        u.mem_map(0x400000, 0x100000)
        for seg in ELFFile(io.BytesIO(image)).iter_segments():
            if seg['p_type'] == 'PT_LOAD': u.mem_write(seg['p_vaddr'], image[seg['p_offset']:seg['p_offset'] + seg['p_filesz']])
        u.mem_map(HEAP, 0x20000); u.mem_map(STACK, 0x10000)
        for a, kind in STUBS.items(): u.hook_add(UC_HOOK_CODE, self._stub, begin=a, end=a, user_data=kind)
        for a, kind in ((mb.POLL_STUB, 'poll'), (mb.IO_PCM_READ, 'read'), (mb.IO_PCM_FLUSH, 'flush'), (HANDLER, 'handler')):
            u.hook_add(UC_HOOK_CODE, self._stub, begin=a, end=a, user_data=kind)
        self.reset()

    def reset(self, fmt=0x0200, quiet=0, filling=0, zero_next=0):
        u = self.u
        u.mem_write(IO, bytes(0x100)); u.mem_write(PCM, bytes(0x100)); u.mem_write(OBJ, bytes(0x100))
        u.mem_write(IO, struct.pack('<I', HANDLER)); u.mem_write(IO + 0x30, struct.pack('<i', -1))
        u.mem_write(PCM + 0x24, struct.pack('<i', 7)); u.mem_write(PCM + 0x2a, struct.pack('<H', fmt))
        self.set_state(quiet, filling, zero_next)
        self.events, self.polls, self.reads, self.flushes, self.handled = [], [], [], [], []
        self.blocked = False

    def set_state(self, quiet, filling, zero_next):
        for n, v in (('quiet', quiet), ('filling', filling), ('zero_next', zero_next)):
            self.u.mem_write(self.syms[n], struct.pack('<I', v))

    def state(self):
        return tuple(struct.unpack('<I', self.u.mem_read(self.syms[n], 4))[0] for n in ('quiet', 'filling', 'zero_next'))

    def reg(self, r): return self.u.reg_read(r)

    def _ret(self, v):
        self.u.reg_write(MC.UC_MIPS_REG_V0, v & 0xffffffff); self.u.reg_write(MC.UC_MIPS_REG_PC, self.reg(MC.UC_MIPS_REG_RA))

    def _stub(self, u, address, size, kind):
        a0, a1, a2 = (self.reg(r) for r in (MC.UC_MIPS_REG_A0, MC.UC_MIPS_REG_A1, MC.UC_MIPS_REG_A2))
        if kind == 'plain': self._ret(0)
        elif kind == 'pcm_open': self._ret(1)
        elif kind == 'errno': self._ret(FDS_ERRNO)
        elif kind == 'recv':   # the signal the thread received: events[0] is ('sig', n)
            u.mem_write(a1, struct.pack('<I', self.events.pop(0)[1])); self._ret(0)
        elif kind == 'handler': self.handled.append(a0); self._ret(a0)
        elif kind == 'poll':
            timeout = struct.unpack('<i', struct.pack('<I', a2))[0]
            self.polls.append(timeout)
            head = self.events[0] if self.events else None
            if head and head[0] == 'sig': u.mem_write(a0 + 6, struct.pack('<H', 1)); self._ret(1)   # fds[0].revents = POLLIN
            elif head and head[0] == 'pcm': u.mem_write(a0 + 8 + 6, struct.pack('<H', 1)); self._ret(1)   # fds[1].revents = POLLIN
            elif timeout == -1: self.blocked = True; u.emu_stop()
            else: self._ret(0)
        elif kind == 'read':
            self.reads.append(a2)
            n = self.events.pop(0)[1] if self.events and self.events[0][0] == 'pcm' else 0
            u.mem_write(a1, b'\x55' * (n * (struct.unpack('<H', u.mem_read(a0 + 0x2a, 2))[0] >> 8 & 0x3f)))
            self._ret(n)
        elif kind == 'flush': self.flushes.append(1); self._ret(0)

    def run(self, samples=480):
        """One io_poll_and_read_pcm call; ('ret', value) or ('blocked', None) when stock would wait in poll(-1)."""
        u = self.u
        self.blocked = False
        u.mem_write(BUF, b'\xaa' * 0x8000)
        for r, v in ((MC.UC_MIPS_REG_SP, STACK + 0x8000), (MC.UC_MIPS_REG_RA, SENTINEL), (MC.UC_MIPS_REG_A0, IO),
                     (MC.UC_MIPS_REG_A1, PCM), (MC.UC_MIPS_REG_A2, BUF), (MC.UC_MIPS_REG_A3, samples),
                     (MC.UC_MIPS_REG_FP, 0x1234), (MC.UC_MIPS_REG_GP, 0)):
            u.reg_write(r, v)
        # the thread's struct at a1+4 (stock loads it into $s7): its fd is read at +0x44
        u.mem_write(PCM + 4, struct.pack('<I', OBJ))
        u.emu_start(IO_POLL_AND_READ, SENTINEL, count=2000000)
        if self.blocked: return ('blocked', None)
        return ('ret', struct.unpack('<i', struct.pack('<I', self.reg(MC.UC_MIPS_REG_V0)))[0])

    def buf(self, n): return bytes(self.u.mem_read(BUF, n))


def sig_tests(ours, expect):
    # The payload's stock addresses reach btstream.c as -DBS_* from these constants: each must be a pinned stock word, and the
    # source must hold no other absolute address.
    pinned = {a for a, _, _ in mb.PINS}
    for name, a in (('BS_POLL', mb.POLL_STUB), ('BS_READ', mb.IO_PCM_READ), ('BS_FLUSH', mb.IO_PCM_FLUSH)):
        expect(a in pinned, f'btstream.c {name} = {a:#x} is pinned in tools/mod_bluealsa.py PINS')
    expect(not re.findall(r'0x[0-9a-fA-F]{6,}', open(os.path.join(mb.pod.PATCH, 'btstream.c')).read()), 'btstream.c holds no absolute stock address besides the BS_* defines')
    rig = Rig(ours)

    # pass-through with no budget: a skip's DROP, then an empty FIFO: stock's blocking poll, nothing filled
    rig.reset(); rig.events = [('sig', 6)]
    r = rig.run()
    expect(r == ('blocked', None) and rig.flushes == [1] and rig.polls == [-1, -1] and rig.state() == (0, 0, 0),
           f'no budget: DROP flushes, then poll(-1) blocks, no fill ({r}, polls {rig.polls}, {rig.state()})')
    rig.reset(); rig.events = [('sig', 5)]
    r = rig.run()
    expect(r == ('ret', 0) and rig.polls == [-1, 100] and rig.state() == (0, 0, 0),
           f'no budget: a Drain times out as stock (returns 0, no fill) ({r}, polls {rig.polls}, {rig.state()})')

    # real PCM arms the budget and is read as stock does
    rig.reset(); rig.events = [('pcm', 100)]
    r = rig.run()
    expect(r == ('ret', 100) and rig.reads == [480] and rig.buf(200) == b'\x55' * 200 and rig.state() == (BUDGET, 0, 0),
           f'real PCM is passed through and arms the budget ({r}, {rig.state()})')

    # DROP, then an empty FIFO: zeros of the right byte count, S16 and a 4-byte format
    for fmt, bps, name in ((0x0200, 2, 'S16'), (0x0400, 4, '4-byte')):
        rig.reset(fmt=fmt, quiet=BUDGET); rig.events = [('sig', 6)]
        r = rig.run(480)
        n = 480 * bps
        expect(r == ('ret', 480) and rig.flushes == [1] and rig.buf(n) == bytes(n) and rig.buf(n + 4)[n:] == b'\xaa' * 4
               and rig.state() == (BUDGET - 480, 1, 0) and rig.polls == [-1, 0] and rig.reads == [],
               f'{name}: after DROP the empty FIFO returns 480 zero samples ({n} bytes) and nothing else ({r}, polls {rig.polls}, {rig.state()})')

    # the fill goes on call after call, then the budget runs out and polling blocks again with timeout -1
    rig.reset(quiet=50000, filling=1)
    got = [rig.run(20000) for _ in range(4)]
    expect(got == [('ret', 20000), ('ret', 20000), ('ret', 10000), ('blocked', None)] and rig.polls == [0, 0, 0, -1] and rig.state() == (0, 0, 0),
           f'the budget runs out: 20000, 20000, 10000, then poll(-1) ({got}, polls {rig.polls}, {rig.state()})')

    # real PCM during the fill ends it: stock's read, budget refilled
    rig.reset(quiet=1000, filling=1); rig.events = [('pcm', 64)]
    r = rig.run()
    expect(r == ('ret', 64) and rig.polls == [0] and rig.state() == (BUDGET, 0, 0) and rig.buf(8) == b'\x55' * 8,
           f'real PCM ends the fill and refills the budget ({r}, polls {rig.polls}, {rig.state()})')

    # a pending signal during the fill reaches stock's signal path (a DROP flushes) and no zeros come back
    rig.reset(quiet=1000, filling=1); rig.events = [('sig', 6)]
    r = rig.run()
    expect(rig.handled == [6] and rig.flushes == [1] and rig.polls[0] == 0 and r[0] == 'ret' and r[1] == 480,
           f'a signal during the fill is handled first, then the fill goes on ({r}, handled {rig.handled}, polls {rig.polls})')
    rig.reset(quiet=1000, filling=1); rig.events = [('sig', 0)]
    r = rig.run(100)
    expect(rig.handled == [0] and rig.reads == [] and r == ('ret', 100) and rig.polls[:2] == [0, 0],
           f'an ignored signal does not consume the fill ({r}, polls {rig.polls})')

    # a Drain's timeout stays stock and arms the fill (the next call's empty poll returns zeros)
    rig.reset(quiet=BUDGET); rig.events = [('sig', 5)]
    r = rig.run()
    expect(r == ('ret', 0) and rig.polls == [-1, 100] and rig.state() == (BUDGET, 1, 0),
           f'a Drain times out as stock and arms the fill ({r}, polls {rig.polls}, {rig.state()})')
    rig.polls = []
    r = rig.run(480)
    expect(r == ('ret', 480) and rig.polls == [0] and rig.buf(960) == bytes(960),
           f'after the Drain the next empty poll is zero-filled ({r}, polls {rig.polls})')

    # the fill is for a quiet stream only: with a FIFO that was never fed (quiet 0) a Drain's expiry arms nothing
    rig.reset(quiet=0, filling=0); rig.events = [('sig', 5)]
    rig.run()
    expect(rig.state()[1] == 0, 'no budget: a Drain arms nothing')


def run(ctx):
    expect = ctx.expect
    stock_path = os.path.join(mw.stock_root(), mb.REL)
    ours_path = os.path.join(WORK, 'rootfs', mb.REL)
    stock, ours = open(stock_path, 'rb').read(), open(ours_path, 'rb').read()

    # ---- the stock input ----
    expect(mb.sha256(stock) == mb.STOCK_SHA and len(stock) == mb.STOCK_LEN, 'the stock bluealsa is the pinned binary')
    expect(stock[mb.AAC_CAPS:mb.AAC_CAPS + 6] == bytes.fromhex('c0008484e200') and stock.count(mb.AAC_STOCK) == 1,
           'the AAC source capability is at 0x317b7 and only there, with 44.1 kHz already cleared: MPEG-2/4 LC, 48 kHz stereo, VBR, 320 kb/s')
    elf = ELFFile(io.BytesIO(stock))
    expect(len(list(elf.iter_segments())) == 11 and struct.unpack_from('<8I', stock, elf['e_phoff'] + 10 * 32) == (0,) * 7 + (4,),
           'stock program header 10 is the unused PT_NULL')
    expect(all(mb.word(stock, a) == w for a, w, _ in mb.PINS) and all(mb.word(stock, a) == w for a, w, _ in mb.CALLS),
           'the poll, read and flush call sites, their delay slots and the callees\' fields are the pinned words')
    expect(mb.word(stock, 0x414180) == 0x72d39802 and mb.word(stock, mb.IO_PCM_READ) == 0x27bdffc8, 'io_pcm_read is where the payload calls it')

    # ---- the built tree ----
    diff = [i for i in range(min(len(stock), len(ours))) if stock[i] != ours[i]]
    ph10 = elf['e_phoff'] + 10 * 32
    ph_diff = [i for i in diff if ph10 <= i < ph10 + 32]
    call_diff = {i & ~3 for i in diff if i not in ph_diff}
    expect(ph_diff and call_diff == {a - 0x400000 for a, _, _ in mb.CALLS} and
           ours[mb.AAC_CAPS:mb.AAC_CAPS + 6] == mb.AAC_STOCK, 'ours differs from stock in the three call words and program header 10 only; the AAC capability is untouched')
    oelf = ELFFile(io.BytesIO(ours))
    load = list(oelf.iter_segments())[10]
    syms, blob = mb.payload()
    expect((load['p_type'], load['p_vaddr'], load['p_paddr'], load['p_filesz'], load['p_memsz'], load['p_flags'], load['p_align']) ==
           ('PT_LOAD', mb.BASE, mb.BASE, len(blob), len(blob), 7, 0x10000) and load['p_offset'] % 0x10000 == 0 and
           load['p_offset'] >= len(stock) and ours[load['p_offset']:] == blob and ours[len(stock):load['p_offset']] == bytes(load['p_offset'] - len(stock)),
           'program header 10 is the payload\'s RWX PT_LOAD at 0x450000, file offset 64 KiB aligned past stock, align 0x10000')
    expect(mb.BASE >= max(s['p_vaddr'] + s['p_memsz'] for s in list(oelf.iter_segments())[:10] if s['p_type'] == 'PT_LOAD'),
           'the payload lies above every stock LOAD')
    for a, _, name in mb.CALLS:
        expect(mb.word(ours, a) == 0x0c000000 | syms[name] >> 2, f'{a:#x} calls {name}')
    s, o = os.stat(stock_path), os.stat(ours_path)
    expect((s.st_mode, int(s.st_mtime)) == (o.st_mode, int(o.st_mtime)), 'mode and mtime are stock\'s')
    expect(mb.patch(stock) == ours, 'the step is deterministic')

    # ---- the launcher ----
    lstock_path, lours_path = os.path.join(mw.stock_root(), mb.LAUNCHER), os.path.join(WORK, 'rootfs', mb.LAUNCHER)
    lstock, lours = open(lstock_path, 'rb').read(), open(lours_path, 'rb').read()
    expect(mb.sha256(lstock) == mb.LAUNCHER_SHA and lstock == mb.LAUNCHER_STOCK, 'the stock launcher is the pinned one line')
    expect(lours == b'\nbluealsa --keep-alive=5 -c LDAC -c aptX-HD -c aptX -c AAC\n\n', 'the launcher\'s exact new bytes: --keep-alive=5 right after bluealsa')
    s, o = os.stat(lstock_path), os.stat(lours_path)
    expect((s.st_mode, int(s.st_mtime)) == (o.st_mode, int(o.st_mtime)), 'the launcher keeps stock\'s mode and mtime')

    # ---- refusals ----
    def refuses(fn, bad):
        try: fn(bad); return False
        except ValueError: return True
    def poke(a, v):
        b = bytearray(stock); struct.pack_into('<I', b, a - 0x400000, v); return bytes(b)
    for what, bad in (('the patched binary', ours), ('a moved capability', stock[:mb.AAC_CAPS] + b'\0' + stock[mb.AAC_CAPS:-1])):
        expect(refuses(mb.patch, bad), f'the step refuses {what}')
    expect(refuses(mb.patch_launcher, lours) and refuses(mb.patch_launcher, lstock + b'\n') and refuses(mb.patch_launcher, b''),
           'the launcher step refuses the patched file, a longer file and an empty one')
    def pin_error(bad):
        """check_stock_elf's message for doctored stock bytes whose SHA-256 is let through: the pins must catch it alone."""
        saved, mb.STOCK_SHA = mb.STOCK_SHA, mb.sha256(bad)
        try: mb.check_stock_elf(bad); return None
        except ValueError as e: return str(e)
        finally: mb.STOCK_SHA = saved
    for a, _, what in mb.PINS[1:2] + mb.PINS[10:11] + mb.PINS[12:13] + mb.PINS[19:20] + mb.CALLS:
        msg = pin_error(poke(a, 0))
        expect(msg is not None and f'{a:#x}' in msg, f'a changed word at {a:#x} ({what}) is refused by its pin')
    bad = bytearray(stock); struct.pack_into('<I', bad, 0x42d070 - 0x400000 + 20, 0)
    expect('jump table' in (pin_error(bytes(bad)) or ''), 'a changed signal jump table word is refused')

    # ---- the patched io_poll_and_read_pcm under Unicorn ----
    sig_tests(ours, expect)
