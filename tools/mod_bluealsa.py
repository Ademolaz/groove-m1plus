#!/usr/bin/env python3
"""bluealsa: a transport that survives a track skip, on a stock whose AAC source capability already offers 48 kHz only
(docs/modules/bluetooth.md "AAC at 48 kHz", "Keep-alive and silence fill").

AAC at 48 kHz. The player always feeds stock bluealsa (bluez-alsa v4.0.0, Shanling's build) 48 kHz. The V2.3 source
capability (object type, sampling frequencies, channels, VBR and bitrate) is `c0 00 84 84 e2 00` at file offset
0x317b7: octet 1 (44.1 kHz) is already clear and octet 2's top bit is 48 kHz, so a headset that opens the stream itself
cannot pick 44.1 kHz. The step pins that byte as stock and fails on a mismatch; it writes nothing there.

Keep-alive and silence fill. A manual skip closes hciplayer's PCM; without --keep-alive bluealsa then releases and
restarts the transport, and while no PCM arrives it sends no packets. The launcher /usr/bin/bluealsa2 gains
`--keep-alive=5`, and patch/btstream.c (own code, linked at BASE, appended as a PT_LOAD in the unused final
program header) keeps the encoder fed with up to 2 s of silence after a DROP or a Drain, through three call sites
inside stock's io_poll_and_read_pcm (shared by every A2DP encoder thread).

A launcher argument and call-site hooks, not the player's: the kill switch does not restore them.

Usage: mod_bluealsa.py SRC_WORKDIR OUT_WORKDIR     (OUT == SRC edits in place)
"""
import functools, io, os, pathlib, struct, sys, tempfile
from elftools.elf.elffile import ELFFile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modlib import clone_workdir, sha256, write_keep_mode
import pod

REL = 'usr/bin/bluealsa'
STOCK_SHA = '23a586376a3a90364247fe339419eec3b71a28d97e5daac768b937f5c48a8bb7'
STOCK_LEN = 0x34e98
AAC_CAPS, AAC_STOCK = 0x317b7, bytes.fromhex('c00084 84e200'.replace(' ', ''))   # octet 1 (44.1 kHz) is already 0x00

LAUNCHER = 'usr/bin/bluealsa2'
LAUNCHER_SHA = '3686168d4a919b526802c2adc96e89b078ca904414b8464e22e64910c28ce66a'
LAUNCHER_STOCK = b'\nbluealsa -c LDAC -c aptX-HD -c aptX -c AAC\n\n'
LAUNCHER_OURS = b'\nbluealsa --keep-alive=5 -c LDAC -c aptX-HD -c aptX -c AAC\n\n'

BASE = 0x450000   # stock's last LOAD ends at 0x4449e0
# Stock functions the payload calls (plain O32, no $gp) and the three call sites inside io_poll_and_read_pcm (0x4145b0).
POLL_STUB, POLL_SLOT = 0x430780, 0x4413f8
IO_PCM_READ, IO_PCM_FLUSH = 0x41412c, 0x414098
# (address, stock word, name of the payload function that replaces the jal's target)
CALLS = ((0x41464c, 0x0c10c1e0, 'bs_poll'), (0x414734, 0x0c10504b, 'bs_read'), (0x41478c, 0x0c105026, 'bs_flush'))
SIGNAL_TABLE = (0x42d070, (0x41461c, 0x414770, 0x414720, 0x41461c, 0x414770, 0x414780, 0x41478c))   # index 5 Drain, 6 DROP
# Checked, not written: (address, stock word, what it proves).
PINS = (
    (0x4145b0, 0x27bdffa8, 'io_poll_and_read_pcm prologue'),
    (0x414650, 0x241effff, 'poll call delay slot: $fp = -1'),
    (0x414654, 0x105e0028, 'poll: beq $v0, $fp (error) -> 0x4146f8'),
    (0x41465c, 0x14400014, 'poll: bnez $v0 -> 0x4146b0 (a signal or PCM)'),
    (0x414660, 0x97a2001e, 'poll returned 0: lhu $v0, 0x1e($sp), fds[0].revents'),
    (0x4146b0, 0x30420001, 'poll returned data: andi $v0, $v0, POLLIN on fds[0].revents'),
    (0x4146b4, 0x1040001a, 'poll returned data: beqz -> 0x414720, the read'),
    (0x414738, 0x02202025, 'read call delay slot: move $a0, $s1 (the pcm)'),
    (0x414790, 0x02202025, 'flush call delay slot: move $a0, $s1 (the pcm)'),
    (0x41479c, 0x1040ffb8, 'read returned: beqz $v0 -> return 0'),
    (0x414098, 0x27bdffd8, 'io_pcm_flush prologue'),
    (0x4140ac, 0x8c840024, 'io_pcm_flush: lw $a0, 0x24($a0), the pcm fd'),
    (0x4140d8, 0x9603002a, 'io_pcm_flush: lhu $v1, 0x2a($s0), the sample format'),
    (0x4140dc, 0x7c632a00, 'io_pcm_flush: ext $v1, $v1, 8, 6, the bytes per sample'),
    (0x41412c, 0x27bdffc8, 'io_pcm_read prologue'),
    (0x41416c, 0x8e320024, 'io_pcm_read: lw $s2, 0x24($s1), the pcm fd'),
    (0x414178, 0x9630002a, 'io_pcm_read: lhu $s0, 0x2a($s1), the sample format'),
    (0x41417c, 0x7e162a00, 'io_pcm_read: ext $s6, $s0, 8, 6, the bytes per sample'),
    (0x414180, 0x72d39802, 'io_pcm_read: mul $s3, $s6, $s3, the samples in bytes'),
    (POLL_STUB, 0x3c0f0044, 'poll stub: lui $t7, 0x44'),
    (POLL_STUB + 4, 0x8df913f8, 'poll stub: lw $t9, 0x13f8($t7), the GOT slot 0x4413f8'),
)


def word(b, a): return struct.unpack_from('<I', b, pod.fileoff(b, a))[0]


def check_stock_elf(data):
    pod.check(sha256(data) == STOCK_SHA and len(data) == STOCK_LEN, f'{REL}: not the pinned stock binary')
    pod.check(data[AAC_CAPS:AAC_CAPS + len(AAC_STOCK)] == AAC_STOCK and data.count(AAC_STOCK) == 1,
              f'{REL}: the AAC capability is not at {AAC_CAPS:#x} with 44.1 kHz already cleared')
    for a, old, name in CALLS:
        pod.check(word(data, a) == old, f'{a:#x} ({name}): {word(data, a):#010x} != {old:#010x}')
    pod.check_pins(data, PINS)
    at, want = SIGNAL_TABLE
    got = struct.unpack_from(f'<{len(want)}I', data, pod.fileoff(data, at))
    pod.check(got == want, f'the signal jump table at {at:#x}: {[hex(w) for w in got]}')
    elf = ELFFile(io.BytesIO(data))
    rel, syms = elf.get_section_by_name('.rel.plt'), elf.get_section_by_name('.dynsym')
    slots = {syms.get_symbol(r['r_info_sym']).name: r['r_offset'] for r in rel.iter_relocations()}
    pod.check(slots.get('poll') == POLL_SLOT, f'poll\'s GOT slot is {slots.get("poll")}, not {POLL_SLOT:#x}')


@functools.cache
def payload():
    """(symbols, bytes) of patch/btstream.c linked at BASE (no .bss, no libc)."""
    with tempfile.TemporaryDirectory() as tmp:
        build = pathlib.Path(tmp)
        defs = [f'-DBS_POLL={POLL_STUB:#x}', f'-DBS_READ={IO_PCM_READ:#x}', f'-DBS_FLUSH={IO_PCM_FLUSH:#x}']
        pod.run(pod.CLANG, *pod.FLAGS, *defs, '-c', os.path.join(pod.PATCH, 'btstream.c'), '-o', build / 'bs.o')
        script = build / 'bs.ld'
        script.write_text(f'SECTIONS {{ . = {BASE:#x}; .text : {{ *(.text*) }} .rodata : {{ *(.rodata*) }} '
                          '.data : { *(.data*) *(.sdata*) } .bss : { *(.bss*) *(.sbss*) *(COMMON) } '
                          '/DISCARD/ : { *(.comment) *(.note*) *(.pdr) *(.mdebug*) *(.MIPS.abiflags) *(.reginfo) *(.gnu.attributes) } }\n')
        pod.run(pod.LD, '-m', 'elf32ltsmip', '--gc-sections', '-T', script, '-e', 'bs_poll',
                *(x for _, _, n in CALLS for x in ('-u', n)), build / 'bs.o', '-o', build / 'bs.elf')
        pod.run(pod.OBJCOPY, '-O', 'binary', build / 'bs.elf', build / 'bs.bin')
        with open(build / 'bs.elf', 'rb') as f:
            elf = ELFFile(f)
            for sec in elf.iter_sections():
                if sec.name in ('.bss', '.sbss') and sec['sh_size']:
                    raise ValueError(f'btstream payload has non-empty {sec.name}: its state is in .data')
            syms = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols() if s.name}
        return syms, (build / 'bs.bin').read_bytes()


def patch(data):
    """The stock binary's bytes -> ours; ValueError on anything but the pinned stock file."""
    check_stock_elf(data)
    syms, blob = payload()
    out = bytearray(data)
    for a, _, name in CALLS:
        target = syms[name]
        pod.check(BASE <= target < BASE + len(blob), f'{name} outside the payload')
        struct.pack_into('<I', out, pod.fileoff(out, a), pod.jal(target, a))
    pod.append_payload(out, blob, BASE)
    return bytes(out)


def patch_launcher(data):
    """The stock launcher's bytes -> ours (--keep-alive=5); ValueError on anything but the pinned stock file."""
    if sha256(data) != LAUNCHER_SHA or data != LAUNCHER_STOCK: raise ValueError(f'{LAUNCHER}: not the pinned stock launcher')
    return LAUNCHER_OURS


def apply(out):
    path = os.path.join(out, 'rootfs', REL)
    write_keep_mode(path, patch(open(path, 'rb').read()))
    lpath = os.path.join(out, 'rootfs', LAUNCHER)
    write_keep_mode(lpath, patch_launcher(open(lpath, 'rb').read()))
    print(f'bluealsa: --keep-alive=5, silence fill '
          f'({", ".join(f"{a:#x}" for a, _, _ in CALLS)}) @ {BASE:#x}')


if __name__ == '__main__':
    clone_workdir(sys.argv[1], sys.argv[2]); apply(sys.argv[2])
