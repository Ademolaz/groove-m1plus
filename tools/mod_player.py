#!/usr/bin/env python3
"""The player side of the parametric EQ, Mono Audio / Crossfeed, Crossfade, VU tap, radio ICY tap and MQA probe skip:
hciplayer's equalizer filter replaced by patch/peq_player.c (docs/modules/peq.md, docs/modules/stereo.md,
docs/modules/crossfade.md, docs/modules/vu.md, docs/modules/radio.md, docs/modules/mqa.md).

hciplayer (/usr/bin/hciplayer, the audio daemon: MPlayer 1.3.0 modified) is pinned by SHA-256. Its final program
header is an unused PT_NULL; pod.py's append_payload turns it into a file-backed PT_LOAD (RWX) at PLAYER_BASE holding the
payload (patch/peq.c, patch/stereo.c, patch/vu.c and patch/peq_player.c, built with PEQ_PLAYER, non-PIC, linked at PLAYER_BASE, no .bss: per-instance
state is heap). Five edit groups, each pinned with its neighbours and the facts the C code reads:

  * the equalizer's af_info open slot (EQ_OPEN_SLOT, stock af_equalizer open 0x450644) becomes peq_open;
  * stock skips the equalizer above 48 kHz in two places (RATE_GATES): the mcl-seteq command (beqz to the
    "===setequalizer off===" log) becomes a nop, and the playback loop's per-stream insert (bnez around the add at
    0x42fed4) an unconditional branch, so the filter runs at every rate (it passes DSD through itself);
  * the strtol call that parses mcl-seteq's flag (SETEQ_CALL) becomes peq_seteq_flag, which answers 2 for an off flag, so
    stock keeps the filter in the chain with its Equalizer switch off (the filter then passes the native format through
    unless Mono Audio or Crossfeed is on) and, when the filter must leave native pass-through, calls stock's removal
    0x4292dc so the playback loop adds a float one. The kill switch gets stock's own answer;
  * the ICY metadata tap calls (ICY_CALLS) and Crossfade's ao_alsa slots and uninit/reinit calls (AO_SLOTS, UNINIT_CALLS);
  * mqa_probe's two non-MQA return immediates (MQA_PROBE_RET: 0x42e75c, 0x42e778) change from 1 to 0, so ordinary
    FLAC/PCM tracks skip stock's shadow MQA decoder while real MQA tracks still return 2.

libc is reached only through hciplayer's own PLT GOT slots (no new import): a stub sets $gp and $t8 (the slot, which
the lazy resolver PLT0 expects) and jumps through it, as q2-pod's tools/peq.py does.

Usage: mod_player.py SRC_WORKDIR OUT_WORKDIR     (OUT == SRC edits in place)
"""
import json, os, pathlib, re, stat, struct, sys
from elftools.elf.elffile import ELFFile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modlib import clone_workdir
import pod

REL = 'usr/bin/hciplayer'
PLAYER_SHA = '1091fcd76eea50e038fff1883790159677b6220dac25fa41725763618acf6a40'
PLAYER_GP = 0xb17950          # DT_PLTGOT + 0x7ff0
PLAYER_BASE = 0xe20000        # stock's .bss ends at 0xe14cf8
SOURCES = ['peq.c', 'stereo.c', 'vu.c', 'icy.c', 'xfade.c', 'xfsrc.c', 'peq_player.c']
FLAGS = [*pod.FLAGS, '-mnan=2008', '-fno-math-errno', '-DPEQ_PLAYER']   # hciplayer: FP64, NaN2008 (its .MIPS.abiflags, e_flags 0x400)

# The equalizer's af_info: info, name ("equalizer"), author, comment, flags, open.
EQ_INFO = 0x895058
EQ_INFO_WORDS = (0x89500c, 0x88750c, 0x894d9c, 0x88db98, 1, 0x450644)
EQ_OPEN_SLOT, STOCK_OPEN = EQ_INFO + 0x14, 0x450644
# (address, stock word, patched word)
RATE_GATES = ((0x42cf30, 0x10400098, 0),             # mcl-seteq: beqz $v0, 0x42d194 ("setequalizer off") -> nop
              (0x42fde4, 0x1440003b, 0x1000003b))    # the insert: bnez $v0, 0x42fed4 -> b 0x42fed4
# Non-MQA probe returns (docs/modules/mqa.md): mqa_probe (0x42e63c) returns 1 when the track-start probe finds no MQA
# (or a short/unaligned first read), causing reinit_audio_chain (0x42eb8c) to create the MQA decoder and feed every block
# through it only to discard the output. Returning 0 skips the decoder while real MQA tracks still return 2.
MQA_PROBE_RET = ((0x42e75c, 0x24020001, 0x24020000),  # unaligned/short probe: addiu $v0, $zero, 1 -> 0
                 (0x42e778, 0x24020001, 0x24020000))  # detector returned 0:   addiu $v0, $zero, 1 -> 0
# The strtol call that parses mcl-seteq's flag (jal 0xadca80, the PLT stub of strtol): peq_seteq_flag takes it over.
SETEQ_CALL, SETEQ_STOCK = 0x42ce18, 0x0c2b72a0
# Read-only ICY metadata tap (patch/icy.c, docs/modules/radio.md): MPlayer HTTP mp_msg (jal 0x44661c) and FFmpeg HTTPS av_opt_set (jal 0x6f9dc0).
ICY_MP_CALL, ICY_MP_STOCK = 0x4bfb80, 0x0c111987
ICY_FF_CALL, ICY_FF_STOCK = 0x50379c, 0x0c1be770
# ao_alsa's driver table (0x8908f4): the init, pause and resume slots -> Crossfade's wrappers, which call stock's function
# (patch/xfsrc.c, docs/modules/crossfade.md).
AO_SLOTS = ((0x8908fc, 0x4389e8, 'xf_ao_init'), (0x890914, 0x4385c4, 'xf_ao_pause'), (0x890918, 0x43884c, 'xf_ao_resume'))
# Two jal calls. The end-of-track cleanup's uninit_player (0x421864) is the only one wrapped: xf_uninit_player keeps ALSA open
# across an automatic change while Crossfade is on, and drops ALSA's queue at a manual change on Bluetooth
# (patch/xfsrc.c). The other uninit_player sites (0x4240b4, 0x424284,
# 0x425e38, 0x42e3c8, 0x42ed54, 0x42fd68, 0x42fe78, 0x4303f0) stay stock. And reinit_audio_chain (0x421de8): xf_reinit_chain
# prepares the swap's chain.
UNINIT_CALLS = ((0x421864, 0x0c10b842, 'xf_uninit_player'),
                (0x421de8, 0x0c10ba25, 'xf_reinit_chain'))
ICY_CALLS = ((ICY_MP_CALL, ICY_MP_STOCK, 'icy_mplayer_msg'), (ICY_FF_CALL, ICY_FF_STOCK, 'icy_av_opt_set'))
# Checked, not written: (address, stock word, what it proves).
PINS = (
    (0x42ce10, 0x2406000a, 'mcl-seteq flag: a2 = 10 (base)'),
    (0x42ce14, 0x00002825, 'mcl-seteq flag: a1 = 0 (no end pointer)'),
    (0x42ce1c, 0x27a40e5c, 'mcl-seteq flag: a0 = the text (delay slot of the call)'),
    (0x42ce20, 0x24030001, 'mcl-seteq flag: v1 = 1'),
    (0x42ce24, 0x1043003c, 'mcl-seteq flag: beq v0, v1 -> flag 1 (0x42cf18)'),
    (0x42ce28, 0x00408825, 'mcl-seteq flag: s1 = the flag'),
    (0x42ce2c, 0x24020002, 'mcl-seteq flag: v0 = 2'),
    (0x42ce30, 0x12220032, 'mcl-seteq flag: beq s1, v0 -> flag 2 (0x42cefc)'),
    (0x42ce50, 0x0c10a4b7, 'mcl-seteq flag 0 (not reached once the flag answers 2): jal 0x4292dc, remove "equalizer"'),
    (0x42ce60, 0xac402008, 'mcl-seteq flag 0 (not reached): sw $zero, 0x2008: the insert state 0'),
    (0x42cefc, 0x3c060088, 'mcl-seteq flag 2: lui $a2, 0x88 (log)'),
    (0x42cf08, 0x24c67ee4, 'mcl-seteq flag 2: the log text "====pre_eqset======" (0x887ee4)'),
    (0x42cf0c, 0x3c0200b1, 'mcl-seteq flag 2: lui $v0, 0xb1'),
    (0x42cf10, 0x1000fc3e, 'mcl-seteq flag 2: b 0x42c00c'),
    (0x42cf14, 0xac512008, 'mcl-seteq flag 2: sw $s1, 0x2008($v0): the insert state becomes the flag, 2'),
    (0x42cf38, 0x24030002, 'mcl-seteq flag 1: v1 = 2'),
    (0x42cf40, 0xac432008, 'mcl-seteq flag 1: sw $v1, 0x2008($v0): the insert state 2'),
    (0x4292dc, 0x27bdffd8, 'remove: the function stock removes "equalizer" with (a0 = mpctx + 0x40): addiu sp'),
    (0x4292f0, 0x8c920004, 'remove: lw $s2, 4($a0): the filter chain'),
    (0x42252c, 0x8c432008, 'file start: lw the insert state'),
    (0x422530, 0x14640002, 'file start: bne state, 1'),
    (0x422538, 0xac432008, 'file start: state 1 becomes 2 (the filter is added again for each file)'),
    (0x42f6c8, 0x8e432008, 'the loop: lw the insert state'),
    (0x42fee4, 0xae422008, 'the insert: state 1 after the add'),
    (0xadca80, 0x3c0f00b0, 'strtol stub: lui $t7, 0xb0'),
    (0xadca84, 0x8df9aafc, 'strtol stub: lw $t9, -0x5504($t7): the GOT slot 0xafaafc (strtol)'),
    (0x42cf18, 0x3c0200b0, 'mcl-seteq gate: lui $v0, 0xb0'),
    (0x42cf1c, 0x3403bb81, 'mcl-seteq gate: ori $v1, $zero, 48001'),
    (0x42cf20, 0x8c42b030, 'mcl-seteq gate: lw $v0, -0x4fd0($v0): mpctx at 0xafb030'),
    (0x42cf24, 0x8c42002c, 'mcl-seteq gate: lw $v0, 0x2c($v0): mpctx->sh_audio'),
    (0x42cf28, 0x8c42003c, 'mcl-seteq gate: lw $v0, 0x3c($v0): the sample rate'),
    (0x42cf2c, 0x0043102a, 'mcl-seteq gate: slt $v0, $v0, $v1'),
    (0x42f6cc, 0x106201c0, 'the loop: beq $v1, $v0 (insert pending) to the insert gate'),
    (0x42fdd4, 0x3403bb81, 'the loop: ori $v1, $zero, 48001'),
    (0x42fdd0, 0x8e84b030, 'insert gate: lw $a0, -0x4fd0($s4): mpctx'),
    (0x42fdd8, 0x8c82002c, 'insert gate: sh_audio'),
    (0x42fddc, 0x8c42003c, 'insert gate: the sample rate'),
    (0x42fde0, 0x0043102a, 'insert gate: slt'),
    (0x42fed4, 0x0c10a483, 'the insert: jal 0x42920c (find or add "equalizer", then GAIN SET channels 0..7)'),
    (0x429238, 0x2671750c, 'add: the name "equalizer" (0x88750c)'),
    (0x429268, 0x3c1300b1, 'add: lui $s3, 0xb1'),
    (0x42926c, 0x3c124000, 'add: lui $s2, 0x4000'),
    (0x429274, 0x2673200c, 'add: the gains at 0xb1200c'),
    (0x429278, 0x26521d00, 'add: AF_CONTROL_EQUALIZER_GAIN | SET (0x40001d00)'),
    (0x42927c, 0x8e190004, 'add: lw $t9, 4($s0): af->control'),
    (0x429290, 0x0320f809, 'add: jalr $t9'),
    (0x42cb70, 0x2457200c, 'mcl-seteq: the ten gains parsed into 0xb1200c'),
    (0x42cb78, 0xe440200c, 'mcl-seteq: swc1 (float gains)'),
    (0x42fa58, 0x8e82b030, 'the audio EOF test: lw $v0, -0x4fd0($s4): mpctx'),
    (0x42fa5c, 0x8c420034, 'the audio EOF test: mpctx->d_audio (+0x34)'),
    (0x42fa60, 0x8c42001c, 'the audio EOF test: d_audio->eof (+0x1c), what the carried filter memory reads'),
    (0x47fc2c, 0x8e020004, 'sh_audio->codec (+4)'),
    (0x47fc44, 0x8c4703d0, 'codec->name (+0x3d0)'),
    (0x47fc4c, 0x8c4203e0, 'codec->drv (+0x3e0)'),
    (0x450668, 0xac820004, 'stock open: af->control at +4'),
    (0x450678, 0xac820008, 'stock open: af->uninit at +8'),
    (0x450684, 0xf4800028, 'stock open: af->mul (double) at +0x28'),
    (0x450690, 0xae02000c, 'stock open: af->play at +0xc'),
    (0x45069c, 0xae020014, 'stock open: af->data at +0x14'),
    (0x4506ac, 0xae020010, 'stock open: af->setup at +0x10'),
    (0x450768, 0x3c021000, 'stock control: lui 0x1000'),
    (0x45076c, 0x24420100, 'stock control: AF_CONTROL_REINIT 0x10000100'),
    (0x450778, 0x3c022000, 'stock control: lui 0x2000'),
    (0x45077c, 0x24420300, 'stock control: AF_CONTROL_COMMAND_LINE 0x20000300'),
    (0x4268ac, 0x8e060008, 'playing_audio_pts caller: lw $a2, 8($s0): mpctx->audio_out (the level tap reads the output delay from it)'),
    (0x4268b8, 0x8e050034, 'playing_audio_pts caller: lw $a1, 0x34($s0): mpctx->d_audio'),
    (0x4268bc, 0x0c10c125, 'playing_audio_pts caller: jal 0x430494'),
    (0x4304ac, 0x00c08825, 'playing_audio_pts: move $s1, $a2 (the audio_out)'),
    (0x4304e8, 0x8e39001c, 'playing_audio_pts: lw $t9, 0x1c($s1): audio_out->get_delay'),
    (0x430510, 0x0320f809, 'playing_audio_pts: jalr $t9 (no argument; the float seconds come back in $f0)'),
    (0x43052c, 0x46010002, 'playing_audio_pts: mul.s $f0, $f0, $f1 (speed): the delay is a single float'),
    (0x45070c, 0x3c024000, 'stock control: lui 0x4000'),
    (0x45071c, 0x24431d00, 'stock control: AF_CONTROL_EQUALIZER_GAIN 0x40001d00'),
    (0x4bf620, 0x24428c64, 'MPlayer ICY: addiu $v0, $v0, 0x8c64 ("\\nICY Info: %s\\n" at 0x8a8c64)'),
    (0x4bfb70, 0x8fa6002c, 'MPlayer ICY: lw $a2, 0x2c($sp) (format string)'),
    (0x4bfb74, 0x24050004, 'MPlayer ICY: a1 = MSGL_INFO (4)'),
    (0x4bfb78, 0x24040005, 'MPlayer ICY: a0 = MSGT_NETWORK (5)'),
    (0x4bfb7c, 0x03c03825, 'MPlayer ICY: a3 = $fp (ICY info string)'),
    (0x4bfb84, 0xa0400000, 'MPlayer ICY: delay slot sb $zero, ($v0) (NUL-terminates $fp)'),
    (0x44661c, 0x27bdffd8, 'mp_msg prologue: addiu $sp, $sp, -0x28'),
    (0x44662c, 0xafa70034, 'mp_msg prologue: sw $a3, 0x34($sp)'),
    (0x503784, 0x3c05008b, 'FFmpeg ICY: lui $a1, 0x8b'),
    (0x50378c, 0x00003825, 'FFmpeg ICY: a3 = 0 (flags)'),
    (0x503790, 0x24a54580, 'FFmpeg ICY: a1 = "icy_metadata_packet" (0x8b4580)'),
    (0x503794, 0x00403025, 'FFmpeg ICY: a2 = $v0 (packet buffer)'),
    (0x503798, 0xa2800001, 'FFmpeg ICY: sb $zero, 1($s4) (NUL-terminates packet buffer)'),
    (0x5037a0, 0x02602025, 'FFmpeg ICY: delay slot a0 = $s3 (HTTPContext)'),
    (0x6f9dc0, 0x27bdffb0, 'av_opt_set prologue: addiu $sp, $sp, -0x50'),
    # Sticky output (patch/xfsrc.c): the end-of-track cleanup, the swap's mpctx copy, the AO-kept chain rebuild.
    (0x421854, 0x3404ff7a, 'end-of-track cleanup: ori $a0, $zero, 0xff7a (the uninit_player mask)'),
    (0x42185c, 0x8c421dc0, 'end-of-track cleanup: lw $v0, 0x1dc0($v0)'),
    (0x421860, 0x2c420001, 'end-of-track cleanup: sltiu $v0, $v0, 1 (mask + 1 when [0xb11dc0] == 0)'),
    (0x421868, 0x00442021, 'end-of-track cleanup: addu $a0, $v0, $a0 (delay slot: the mask)'),
    (0x42e108, 0x27bdffd0, 'uninit_player prologue (a0 = mask, anded with the flags word 0xb1208c)'),
    (0x42e13c, 0x02078024, 'uninit_player: and $s0, $s0, $a3 (mask & flags)'),
    (0x42e230, 0x32020002, 'uninit_player: andi $v0, $s0, 2 (the audio output bit)'),
    (0x42e264, 0x8c820008, 'uninit_player: lw $v0, 8($a0): mpctx->audio_out'),
    (0x422298, 0x8c440008, 'gapless swap: lw $a0, 8($v0): next_mpctx->audio_out is copied into mpctx'),
    (0x421a78, 0x8e032058, 'loop head: lw $v1, 0x2058($s0): the gapless switch'),
    (0x421a7c, 0x106201fa, 'loop head: beq $v1, 1 -> the swap'),
    (0x42e8e4, 0x32100002, 'reinit_audio_chain: andi $s0, $s0, 2 (audio output initialized: skip ao init)'),
    (0x42e9e0, 0x8c640008, 'reinit_audio_chain (output kept): lw $a0, 8($v1): mpctx->audio_out'),
    (0x42e9e8, 0xac640040, 'reinit_audio_chain (output kept): sw $a0, 0x40($v1)'),
    (0x42e9c4, 0x0c11ff75, 'reinit_audio_chain (output kept): jal init_audio_filters (0x47fdd4) against ao_data'),
    (0x44d0cc, 0x26130028, 'rate negotiation: addiu $s3, $s0, 0x28 (the wanted rate)'),
    (0x44d0d0, 0x26520100, 'rate negotiation: addiu $s2, $s2, 0x100 (AF_CONTROL_RESAMPLE_RATE | SET 0x40000100)'),
    (0x44d0d4, 0x8e390004, 'rate negotiation: lw $t9, 4($s1): the filter\'s control'),
    (0x44d0e0, 0x0320f809, 'rate negotiation: jalr $t9'),
    (0x44d0e8, 0x24030001, 'rate negotiation: v1 = 1 (AF_OK)'),
    (0x44d0ec, 0x10430057, 'rate negotiation: beq v0, v1: the first AF_OK stops the search'),
    (0x44d0f4, 0x8e31001c, 'rate negotiation: lw $s1, 0x1c($s1): the previous filter'),
    # The position of a track whose decoder gives no timestamps (patch/xfade.c track_a_pos): stock's calc_a_pts.
    (0x44694c, 0x8c8200d0, 'calc_a_pts: lw $v0, 0xd0($a0): sh_audio->pts_bytes'),
    (0x446950, 0xd4800020, 'calc_a_pts: ldc1 $f0, 0x20($a0): sh_audio->pts'),
    (0x446968, 0xd4a00010, 'calc_a_pts: ldc1 $f0, 0x10($a1): d_audio->pts'),
    (0x44696c, 0x8c830050, 'calc_a_pts: lw $v1, 0x50($a0): sh_audio->i_bps'),
    (0x4469c8, 0x8ca60004, 'calc_a_pts: lw $a2, 4($a1): d_audio->buffer_size'),
    (0x4469d0, 0x8ca20018, 'calc_a_pts: lw $v0, 0x18($a1): d_audio->pts_bytes'),
    (0x4469d4, 0x8ca50000, 'calc_a_pts: lw $a1, ($a1): d_audio->buffer_pos'),
    (0x4469d8, 0x8c83005c, 'calc_a_pts: lw $v1, 0x5c($a0): sh_audio->a_in_buffer_len'),
    # The unwritten tail (flush_tail) and pause in a sticky session (xf_ao_pause, xf_ao_resume).
    (0x42f530, 0x8c590014, 'fill_audio_out_buffers: lw $t9, 0x14($v0): the driver\'s get_space'),
    (0x42f95c, 0x8c590018, 'fill_audio_out_buffers: lw $t9, 0x18($v0): the driver\'s play'),
    (0x42f978, 0x8e26007c, 'fill_audio_out_buffers: lw $a2, 0x7c($s1): sh_audio->a_out_buffer_len (what play left)'),
    (0x42f97c, 0x8e240078, 'fill_audio_out_buffers: lw $a0, 0x78($s1): sh_audio->a_out_buffer'),
    (0x890908, 0x004381bc, 'ao_alsa driver table: get_space'),
    # The globals patch/xfsrc.c reads and writes, each pinned at one stock access (the lui or addiu and the load or store).
    (0x42d1b0, 0x3c0200b1, 'GAPLESS_SW (0xb12058): lui $v0, 0xb1'),
    (0x42d1b4, 0x8c442058, 'GAPLESS_SW (0xb12058): lw $a0, 0x2058($v0)'),
    (0x42b0bc, 0x3c1200b1, 'OUTPUT_WAY (0xb12054): lui $s2, 0xb1'),
    (0x42b0c0, 0x8e422054, 'OUTPUT_WAY (0xb12054): lw $v0, 0x2054($s2)'),
    (0x42b754, 0x3c0200b1, 'SKIP_FLAG (0xb1206c): lui $v0, 0xb1'),
    (0x42b758, 0x8c42206c, 'SKIP_FLAG (0xb1206c): lw $v0, 0x206c($v0)'),
    (0x42a4d8, 0x3c0300b1, 'CLOSE_FLAG (0xb12070): lui $v1, 0xb1'),
    (0x42a4dc, 0xac622070, 'CLOSE_FLAG (0xb12070): sw $v0, 0x2070($v1)'),
    (0x42e8d0, 0x3c1400b1, 'PLAYER_FLAGS (0xb1208c): lui $s4, 0xb1'),
    (0x42e8d4, 0x8e90208c, 'PLAYER_FLAGS (0xb1208c): lw $s0, 0x208c($s4)'),
    (0x42e900, 0x3c1300b0, 'AO_RATE (0xafb3a0): lui $s3, 0xb0'),
    (0x42e908, 0x8e62b3a0, 'AO_RATE (0xafb3a0): lw $v0, -0x4c60($s3)'),
    (0x42e9b0, 0x3c0700b0, 'AO_CH (0xafb3a4): lui $a3, 0xb0'),
    (0x42e9b8, 0x24e7b3a4, 'AO_CH (0xafb3a4): addiu $a3, $a3, -0x4c5c'),
    (0x438138, 0x3c0200b0, 'AO_FMT (0xafb3a8): lui $v0, 0xb0'),
    (0x43813c, 0x8c42b3a8, 'AO_FMT (0xafb3a8): lw $v0, -0x4c58($v0)'),
    (0x4382a4, 0x3c0200b0, 'AO_BUFFERSIZE (0xafb3b4): lui $v0, 0xb0'),
    (0x4382a8, 0x8c42b3b4, 'AO_BUFFERSIZE (0xafb3b4): lw $v0, -0x4c4c($v0)'),
    (0x8908f4, 0x0089091c, 'AO_ALSA (0x8908f4): the ao_alsa driver table\'s first word'),
    (0x42ffe4, 0x8c790020, 'pause loop: lw $t9, 0x20($v1): the driver\'s pause'),
    (0x4301ac, 0x8c420014, 'pause loop end: lw $v0, 0x14($v0): mpctx->eof'),
    (0x4301b0, 0x10400099, 'pause loop end: beqz -> the driver\'s resume (else its reset)'),
    (0x430418, 0x8c790024, 'pause loop end: lw $t9, 0x24($v1): the driver\'s resume'),
    (0x4303f0, 0x0c10b842, 'pause loop end, output device changed: jal uninit_player'),
    (0x4303f4, 0x24040002, 'pause loop end, output device changed: a0 = 2 (the audio output)'),
    (0x4303f8, 0x0c10ba25, 'pause loop end, output device changed: jal reinit_audio_chain, then the resume'),
    (0x42e894, 0x27bdff88, 'reinit_audio_chain prologue'),
    (0x4a5600, 0x27bdffd8, 'usec_sleep prologue'),
    # A manual change on Bluetooth drops ALSA's queue (xf_uninit_player's drop_skipped, xf_ao_init): the skip and close
    # flags, the output way, and what ao_alsa's init does with a PCM left open.
    (0x42d400, 0xac43206c, 'set-nexturl: sw $v1, 0x206c($v0): the skip flag = 1'),
    (0x42b758, 0x8c42206c, 'loop: lw $v1, 0x206c($v1): the skip flag'),
    (0x421828, 0xac430014, 'loop: sw $v1, 0x14($v0): mpctx->eof = 4, then the end-of-track cleanup'),
    (0x422528, 0xac60206c, 'file start: sw $zero, 0x206c($a0): the skip flag cleared'),
    (0x438730, 0x8c422070, 'ao_alsa uninit: lw $v0, 0x2070($v0): the close flag'),
    (0x438734, 0x10430006, 'ao_alsa uninit: beq flag, 1 -> close (otherwise it returns with the PCM open)'),
    (0x42b748, 0x8c422070, 'stall-watchdog helper (called every loop pass): lw $v0, 0x2070($v0): the close flag'),
    (0x42b74c, 0x10430005, 'stall-watchdog helper: beq close flag, 1 -> return 1 (else the skip flag below)'),
    (0x43969c, 0x24020001, 'ao_alsa init, device name: v1 = 1'),
    (0x4396a0, 0x10820085, 'ao_alsa init, device name: beq way, 1 -> 0x4398b8'),
    (0x439718, 0x24030001, 'ao_alsa init, device name (hardware types 7, 11, 14, 15): v1 = 1'),
    (0x43971c, 0x10830066, 'ao_alsa init, device name (hardware types 7, 11, 14, 15): beq way, 1 -> 0x4398b8, plug:bluealsa'),
    (0x4398bc, 0x2442ff30, 'ao_alsa init, output way 1: the device "plug:bluealsa" (0x88ff30)'),
    (0x438d50, 0x8ea42740, 'ao_alsa init, format changed or gapless off: lw $a0, 0x2740($s5): the PCM handle (0xb22740)'),
    (0x438d5c, 0x10430004, 'ao_alsa init: beq way, 2 -> close (USB does not drain)'),
    (0x438d64, 0x0c2b72e8, 'ao_alsa init: jal snd_pcm_drain, its result unused'),
    (0x438d70, 0x0c2b72d4, 'ao_alsa init: jal snd_pcm_close, then the reopen'),
    (0x438dbc, 0x8ea22740, 'ao_alsa init, gapless in the same format: lw the PCM handle'),
    (0x438dc0, 0x1040011d, 'ao_alsa init: beqz handle -> open (an open one is reused as it is, no hw_params)'),
    # libswresample (statically linked, plain O32 calls, patch/xfsrc.c).
    (0x724c8c, 0x27bdffc0, 'swr_alloc_set_opts prologue: addiu $sp, $sp, -0x40'),
    (0x724ca4, 0xafa40040, 'swr_alloc_set_opts: sw $a0, 0x40($sp)'),
    (0x724ca8, 0x8fb00050, 'swr_alloc_set_opts: lw $s0, 0x50($sp): the stack arguments start at the caller\'s 0x10'),
    (0x41e38c, 0x27bdf798, 'swr_init prologue: addiu $sp, $sp, -0x868'),
    (0x726210, 0x27bdfea0, 'swr_convert prologue: addiu $sp, $sp, -0x160'),
    (0x726214, 0x8c8231f8, 'swr_convert: lw $v0, 0x31f8($a0)'),
    (0x41e330, 0x27bdffd8, 'swr_free prologue: addiu $sp, $sp, -0x28'),
    (0x6fae40, 0x27bdffb0, 'av_opt_set_int prologue: addiu $sp, $sp, -0x50'),
    (0x6fae44, 0x00c01825, 'av_opt_set_int: move $v1, $a2 (the int64 value in a2:a3)'),
    (0x6f9ddc, 0x00c09025, 'av_opt_set prologue: move $s2, $a2'),
    # Crossfade (patch/xfade.c, docs/modules/crossfade.md): PreInitNextSong next_mpctx, codec init, cleanup, duration, ReplayGain.
    (0x42b9c4, 0x2610ad90, 'PreInitNextSong: next_mpctx 0xafad90'),
    (0x42bad0, 0xae020028, 'PreInitNextSong: next_mpctx->demuxer (+0x28)'),
    (0x42bb78, 0xac441fe8, 'PreInitNextSong: next_state = 2 (0xb11fe8)'),
    (0x42bb98, 0x8c461e30, 'PreInitNextSong: afm_list (0xb11e30)'),
    (0x42bba0, 0x0c11fe88, 'PreInitNextSong: jal init_best_audio_codec (0x47fa20)'),
    (0x42bba4, 0x8c451e54, 'PreInitNextSong: acodec_list (0xb11e54)'),
    (0x42bbb8, 0xac431f70, 'PreInitNextSong: next_codec_inited = 1 (0xb11f70)'),
    (0x42bb34, 0x8c631e5c, 'PreInitNextSong: mqa_mode (0xb11e5c)'),
    (0x422278, 0x8c631fe8, 'gapless swap: lw next_state (0xb11fe8)'),
    (0x422288, 0x2442ad90, 'gapless swap: next_mpctx (0xafad90)'),
    (0x4222e8, 0x8c821f70, 'gapless swap: lw next_codec_inited (0xb11f70)'),
    (0x42aa0c, 0x27bdffd8, 'uninit_next_song prologue'),
    (0x42aa20, 0x2610ad90, 'uninit_next_song: next_mpctx (0xafad90)'),
    (0x42aa5c, 0x8c631f70, 'uninit_next_song: lw next_codec_inited (0xb11f70)'),
    (0x42aaf4, 0x0c11fd34, 'uninit_next_song: jal uninit_audio (0x47f4d0)'),
    (0x42c2c8, 0x8c441fe8, 'mcl-closegapless: lw next_state (0xb11fe8)'),
    (0x42c2d0, 0xaca01ff8, 'mcl-closegapless: sw zero, next_flag (0xb11ff8)'),
    (0x42d158, 0xac431ff8, 'set-gapless: sw 1, next_flag (0xb11ff8)'),
    (0x47fa20, 0x27bdff90, 'init_best_audio_codec prologue'),
    (0x5b7bd4, 0x3c0200b2, 'flac_decode_frame: lui 0xb2 (FLAC seek trim 0xb26450)'),
    (0x5b7bd8, 0xc4416450, 'flac_decode_frame: lwc1 seek trim (0xb26450): frames starting before it return -1'),
    (0x5b7bdc, 0x4601003c, 'flac_decode_frame: c.lt.s start time, seek trim'),
    (0x48c198, 0xac406450, 'demux_audio close: seek trim = 0 (0xb26450)'),
    (0x48dca8, 0xe6406450, 'demux_audio FLAC seek: swc1 seek trim (0xb26450)'),
    (0x4877e4, 0x27bdffc8, 'demuxer_get_time_length prologue'),
    (0x42cacc, 0xac472048, 'mcl-replaygain: sw rg_mode (0xb12048)'),
    (0x428398, 0x24c3d990, 'replaygain: rg_next (0xb0d990)'),
    (0x48022c, 0x8fc90088, 'mp_decode_audio: lw ad_driver (+0x88)'),
    (0x48023c, 0x8d390014, 'mp_decode_audio: lw decode_audio (+0x14)'),
    (0x44694c, 0x8c8200d0, 'audio_pts: lw sh->pts_bytes (+0xd0)'),
    (0x446950, 0xd4800020, 'audio_pts: ldc1 sh->pts (+0x20)'),
    (0x4469a8, 0x8c83004c, 'audio_pts: lw sh->o_bps (+0x4c)'),
    # MQA track-start probe (0x42e63c, docs/modules/mqa.md) and its callers / play_audio gates.
    (0x42e63c, 0x27bdffd8, 'mqa_probe prologue: addiu $sp, $sp, -0x28'),
    (0x42e644, 0x2403000b, 'mqa_probe: codec 11 (FLAC/PCM)'),
    (0x42e664, 0x2403000d, 'mqa_probe: codec 13 (FLAC/PCM)'),
    (0x42e68c, 0x24020002, 'mqa_probe: stereo check (2 channels)'),
    (0x42e690, 0x1622fff8, 'mqa_probe: bne $s1, 2 -> return 0'),
    (0x42e6ec, 0x0c1cc274, 'mqa_probe: jal 0x7309d0 (alloc MQA detector)'),
    (0x42e750, 0x0c1cc28c, 'mqa_probe: jal 0x730a30 (free detector on unaligned/short read)'),
    (0x42e758, 0x1000ffc6, 'mqa_probe: b 0x42e674 (return path for 0x42e75c delay slot)'),
    (0x42e764, 0x0c1cc294, 'mqa_probe: jal 0x730a50 (run MQA detector)'),
    (0x42e770, 0x0c1cc28c, 'mqa_probe: jal 0x730a30 (free detector after probe)'),
    (0x42e774, 0x00408025, 'mqa_probe: move $s0, $v0 (detector result)'),
    (0x42e77c, 0x3a100001, 'mqa_probe: xori $s0, $s0, 1 (0 when real MQA)'),
    (0x42e780, 0x1000ffbc, 'mqa_probe: b 0x42e674 (return)'),
    (0x42e784, 0x0230100a, 'mqa_probe: movz $v0, $s1, $s0 (real MQA returns 2)'),
    (0x42e78c, 0x2402ffff, 'mqa_probe: decode error returns -1'),
    (0x42eb64, 0x0c10b98f, 'reinit_audio_chain: jal 0x42e63c (mqa_probe, 0xc00 bytes)'),
    (0x42eb8c, 0x18600093, 'reinit_audio_chain: blez $v1, 0x42eddc (skip MQA decoder when <= 0)'),
    (0x42f304, 0x0c10b98f, 'reinit_audio_chain: jal 0x42e63c (mqa_probe, 0x10000 bytes)'),
    (0x42ece0, 0x0c1cc296, 'reinit_audio_chain: jal 0x730a58 (create MQA decoder)'),
    (0x42f2c0, 0xada31e5c, 'reinit_audio_chain: sw $v1, 0x1e5c($t5) (store mqa_mode)'),
    (0x42f6f4, 0x8c421e5c, 'fill_audio_out_buffers: lw mqa_mode (status check)'),
    (0x42f91c, 0x8c421e5c, 'fill_audio_out_buffers: lw mqa_mode (decode gate)'),
    (0x42fa98, 0x8c421e5c, 'fill_audio_out_buffers: lw mqa_mode (EOF flush gate)'),
    # The bits a sample (sh_audio + 0xd8), set only on the open-output path; xf_reinit_chain's stock_bits copies it.
    (0x42e8e8, 0x1200004d, 'reinit_audio_chain: beqz (output not open) -> the open path 0x42ea20'),
    (0x42ea88, 0x8c820038, 'open path: lw $v0, 0x38($a0): sh_audio->sample_format'),
    (0x42ea8c, 0x8c8b00d4, 'open path: lw $t3, 0xd4($a0): the codec index'),
    (0x42ea90, 0x2443fff8, 'open path: format - 8'),
    (0x42ea98, 0x146000cc, 'open path: < 4 -> 16 bits (0x42edcc)'),
    (0x42eaa0, 0x2443fff0, 'open path: format - 0x10'),
    (0x42eab0, 0x24030018, 'open path: < 4 -> 24 bits'),
    (0x42eab8, 0xac8300d8, 'open path: sw the bits at sh_audio + 0xd8'),
    (0x42edcc, 0x24030010, 'open path: 16 bits'),
    (0x42eaac, 0x2443ffe8, 'open path: format - 0x18'),
    (0x42f0e8, 0x2c630004, 'open path: < 4 (32-bit formats)'),
    (0x42f0f0, 0x2443ffe4, 'open path: format - 0x1c'),
    (0x42f0f4, 0x24030007, 'open path: codec 7 -> the byte at 0xb1203c'),
    (0x42f0fc, 0x2403000d, 'open path: codec 13 -> 24 bits'),
    (0x42f104, 0x24030020, 'open path: other codecs 32 bits'),
    (0x42f11c, 0x2c630002, 'open path: format 0x1c..0x1d -> 32 bits, else 16'),
    (0x42f394, 0x8063203c, 'open path: lb the byte at 0xb1203c'),
    (0x42f390, 0x24050018, 'open path: 24 -> 24 bits, else 32'),
    (0x42c69c, 0x8c6200d8, '{media-info}: lw $v0, 0xd8($v1): the bits it reports'),
)
NAME_AT, NAME = 0x88750c, b'equalizer\0'
DSD_DRV = (0x89cd30, b'dsdiff\0')   # the vendor's DSD driver name, as the filter compares it
ICY_STRS = ((0x8a8c64, b'\nICY Info: %s\n\0'), (0x8b4580, b'icy_metadata_packet\0'))
# libc: name -> (C prototype, the PLT symbol hciplayer imports it as)
LIBC = {
    'memset': ('void *', 'void *, int, unsigned', 'memset'), 'memcpy': ('void *', 'void *, const void *, unsigned', 'memcpy'),
    'memcmp': ('int', 'const void *, const void *, unsigned', 'memcmp'), 'strcmp': ('int', 'const char *, const char *', 'strcmp'),
    'strlen': ('unsigned', 'const char *', 'strlen'), 'calloc': ('void *', 'unsigned, unsigned', 'calloc'),
    'free': ('void', 'void *', 'free'), 'fopen': ('void *', 'const char *, const char *', 'fopen64'),
    'fread': ('unsigned', 'void *, unsigned, unsigned, void *', 'fread'), 'fclose': ('int', 'void *', 'fclose'),
    'fseek': ('int', 'void *, long, int', 'fseek'), 'fwrite': ('unsigned', 'const void *, unsigned, unsigned, void *', 'fwrite'),
    'clock_gettime': ('int', 'int, void *', 'clock_gettime'), 'strtol': ('long', 'const char *, char **, int', 'strtol'),
    'pow': ('double', 'double, double', '__pow_finite'), 'cos': ('double', 'double', 'cos'), 'sin': ('double', 'double', 'sin'),
    'snd_pcm_drop': ('int', 'void *', 'snd_pcm_drop'), 'snd_pcm_prepare': ('int', 'void *', 'snd_pcm_prepare'),
    'snd_pcm_state': ('int', 'void *', 'snd_pcm_state'),
}


def plt_slots(path):
    """name -> the .got.plt slot of each LIBC import (the MIPS PLT: .rel.plt's R_MIPS_JUMP_SLOT entries)."""
    with open(path, 'rb') as f:
        elf = ELFFile(f)
        rel, syms = elf.get_section_by_name('.rel.plt'), elf.get_section_by_name('.dynsym')
        found = {syms.get_symbol(r['r_info_sym']).name: r['r_offset'] for r in rel.iter_relocations()}
    want = {imp for _, _, imp in LIBC.values()}
    missing = sorted(want - set(found))
    pod.check(not missing, f'hciplayer does not import {missing}')
    return {name: found[imp] for name, (_, _, imp) in LIBC.items()}


def word(b, a): return struct.unpack_from('<I', b, pod.fileoff(b, a))[0]


def check_stock(raw):
    pod.check(pod.sha(raw) == PLAYER_SHA, f'{REL} is not the pinned stock binary')
    got = tuple(word(raw, EQ_INFO + 4 * i) for i in range(6))
    pod.check(got == EQ_INFO_WORDS, f'equalizer af_info at {EQ_INFO:#x}: {[hex(w) for w in got]}')
    pod.check(word(raw, SETEQ_CALL) == SETEQ_STOCK, f'{SETEQ_CALL:#x}: mcl-seteq strtol call {word(raw, SETEQ_CALL):#010x}')
    for a, old, name in ICY_CALLS:
        pod.check(word(raw, a) == old, f'{a:#x} ({name}): {word(raw, a):#010x} != {old:#010x}')
    for a, old, name in UNINIT_CALLS:
        pod.check(word(raw, a) == old, f'{a:#x} ({name}): {word(raw, a):#010x} != {old:#010x}')
    for a, old, name in AO_SLOTS:
        pod.check(word(raw, a) == old, f'{a:#x} ({name}): ao_alsa slot {word(raw, a):#010x} != {old:#010x}')
    for a, old, _ in RATE_GATES:
        pod.check(word(raw, a) == old, f'{a:#x}: rate gate {word(raw, a):#010x} != {old:#010x}')
    for a, old, _ in MQA_PROBE_RET:
        pod.check(word(raw, a) == old, f'{a:#x}: mqa probe return {word(raw, a):#010x} != {old:#010x}')
    for a, old, what in PINS:
        pod.check(word(raw, a) == old, f'{a:#x} ({what}): {word(raw, a):#010x} != pinned {old:#010x}')
    for a, s in ((NAME_AT, NAME), DSD_DRV, *ICY_STRS):
        off = pod.fileoff(raw, a)
        pod.check(raw[off:off + len(s)] == s, f'{a:#x}: not {s!r}')


def compile_payload(build, slots):
    header = ['/* generated by tools/mod_player.py: hciplayer libc through its own PLT slots */', '#pragma once']
    asm = ['.set noreorder', '.text']
    for name, (ret, args, _) in LIBC.items():
        header += [f'extern {ret} peq_lib_{name}({args});', f'#define {name} peq_lib_{name}']
        slot = slots[name]
        asm += [f'.section .text.peq_lib_{name},"ax",@progbits', f'.globl peq_lib_{name}', f'peq_lib_{name}:',
                f'lui $gp, {PLAYER_GP >> 16}', f'ori $gp, $gp, {PLAYER_GP & 0xffff}',
                f'lui $t8, {slot >> 16}', f'ori $t8, $t8, {slot & 0xffff}', 'lw $t9, 0($t8)', 'jr $t9', 'nop']
    asm += ['.globl memcpy', '.set memcpy, peq_lib_memcpy', '.globl memset', '.set memset, peq_lib_memset']   # the compiler's own struct copies
    (build / 'player.h').write_text('\n'.join(header) + '\n')
    (build / 'player_asm.S').write_text('\n'.join(asm) + '\n')
    objs = []
    for src in SOURCES:
        obj = build / (src + '.o')
        pod.run(pod.CLANG, *FLAGS, '-I', build, '-I', pod.PATCH, '-c', os.path.join(pod.PATCH, src), '-o', obj)
        objs.append(obj)
    pod.run(pod.CLANG, *FLAGS, '-c', build / 'player_asm.S', '-o', build / 'player_asm.o')
    script = build / 'player.ld'
    script.write_text(f'SECTIONS {{ . = {PLAYER_BASE:#x}; .text : {{ *(.text*) }} .rodata : {{ *(.rodata*) }} '
                      '.data : { *(.data*) *(.sdata*) } .bss : { *(.bss*) *(.sbss*) *(COMMON) } '
                      '/DISCARD/ : { *(.comment) *(.note*) *(.pdr) *(.mdebug*) *(.MIPS.abiflags) *(.reginfo) *(.gnu.attributes) } }\n')
    pod.run(pod.LD, '-m', 'elf32ltsmip', '--gc-sections', '-T', script, '-e', 'peq_open', '-u', 'peq_seteq_flag',
            '-u', 'icy_mplayer_msg', '-u', 'icy_av_opt_set', *(x for _, _, n in UNINIT_CALLS for x in ('-u', n)),
            *(x for _, _, n in AO_SLOTS for x in ('-u', n)), *objs, build / 'player_asm.o', '-o', build / 'player.elf')
    pod.run(pod.OBJCOPY, '-O', 'binary', build / 'player.elf', build / 'player.bin')
    with open(build / 'player.elf', 'rb') as f:
        elf = ELFFile(f)
        for sec in elf.iter_sections():
            if sec.name in ('.bss', '.sbss') and sec['sh_size']:
                raise ValueError(f'player payload has non-empty {sec.name}: its state is per instance, on the heap')
        syms = {s.name: s['st_value'] for s in elf.get_section_by_name('.symtab').iter_symbols() if s.name}
    return syms, (build / 'player.bin').read_bytes()


def patch(raw, payload, syms):
    image = bytearray(raw)
    entry = syms['peq_open']
    pod.check(PLAYER_BASE <= entry < PLAYER_BASE + len(payload), 'peq_open outside the payload')
    struct.pack_into('<I', image, pod.fileoff(image, EQ_OPEN_SLOT), entry)
    for a, _, new in RATE_GATES: struct.pack_into('<I', image, pod.fileoff(image, a), new)
    for a, _, new in MQA_PROBE_RET: struct.pack_into('<I', image, pod.fileoff(image, a), new)
    flag = syms['peq_seteq_flag']
    pod.check(PLAYER_BASE <= flag < PLAYER_BASE + len(payload), 'peq_seteq_flag outside the payload')
    struct.pack_into('<I', image, pod.fileoff(image, SETEQ_CALL), 0x0c000000 | flag >> 2)
    for a, _, name in ICY_CALLS:
        target = syms[name]
        pod.check(PLAYER_BASE <= target < PLAYER_BASE + len(payload), f'{name} outside the payload')
        struct.pack_into('<I', image, pod.fileoff(image, a), 0x0c000000 | target >> 2)
    for a, _, name in UNINIT_CALLS:
        target = syms[name]
        pod.check(PLAYER_BASE <= target < PLAYER_BASE + len(payload), f'{name} outside the payload')
        struct.pack_into('<I', image, pod.fileoff(image, a), 0x0c000000 | target >> 2)
    for a, _, name in AO_SLOTS:
        target = syms[name]
        pod.check(PLAYER_BASE <= target < PLAYER_BASE + len(payload), f'{name} outside the payload')
        struct.pack_into('<I', image, pod.fileoff(image, a), target)
    seg_off = pod.append_payload(image, payload, PLAYER_BASE)
    return bytes(image), seg_off


def apply(out):
    path = os.path.join(out, 'rootfs', REL)
    raw = open(path, 'rb').read()
    check_stock(raw)
    build = pathlib.Path(out) / 'playerbuild'; build.mkdir(exist_ok=True)
    slots = plt_slots(path)
    pod.check(slots['strtol'] == 0xafaafc, f'strtol slot {slots["strtol"]:#x}: not what the stub at 0xadca80 jumps through')
    syms, payload = compile_payload(build, slots)
    patched, seg_off = patch(raw, payload, syms)
    mode = stat.S_IMODE(os.stat(path).st_mode)
    os.chmod(path, mode | 0o200); open(path, 'wb').write(patched); os.chmod(path, mode)
    manifest = {'stock_sha256': PLAYER_SHA, 'patched_sha256': pod.sha(patched), 'base': PLAYER_BASE, 'gp': PLAYER_GP,
                'payload_len': len(payload), 'payload_sha256': pod.sha(payload), 'segment_file_off': seg_off,
                'open_slot': {'addr': EQ_OPEN_SLOT, 'stock': STOCK_OPEN, 'target': syms['peq_open']},
                'rate_gates': [[a, old, new] for a, old, new in RATE_GATES],
                'mqa_probe_ret': [[a, old, new] for a, old, new in MQA_PROBE_RET], 'libc_slots': slots,
                'seteq_call': {'addr': SETEQ_CALL, 'stock': SETEQ_STOCK, 'target': syms['peq_seteq_flag']},
                'uninit_calls': [{'addr': a, 'stock': old, 'target': syms[name], 'name': name} for a, old, name in UNINIT_CALLS],
                'icy_calls': [{'addr': a, 'stock': old, 'target': syms[name], 'name': name} for a, old, name in ICY_CALLS],
                'symbols': {n: syms[n] for n in sorted(syms) if re.fullmatch(r'(?:peq|icy|xf|xfsrc|xfade)_\w+', n)}}
    (build / 'manifest.json').write_text(json.dumps(manifest, indent=1) + '\n')
    print(f'player: payload {len(payload)} bytes @ {PLAYER_BASE:#x}, equalizer open {EQ_OPEN_SLOT:#x} -> '
          f'{syms["peq_open"]:#x}, rate gates {", ".join(hex(a) for a, _, _ in RATE_GATES)}, '
          f'mcl-seteq flag {SETEQ_CALL:#x} -> {syms["peq_seteq_flag"]:#x}, '
          f'icy {", ".join(f"{a:#x}->{syms[n]:#x}" for a, _, n in ICY_CALLS)}')


if __name__ == '__main__':
    clone_workdir(sys.argv[1], sys.argv[2]); apply(sys.argv[2])
