"""Settings > Display > Instant Wake (patch/display.c iw_*; docs/modules/display.md "Instant Wake"): the switch and its file, the two
FBIOBLANK call sites of disable_fb / enable_fb (jal to the stubs, their delay slots kept), and what each stub leaves for the ioctl:
stock's blank level when off, a harmless FBIOGET_VSCREENINFO into the function's own buffer when the panel is kept on."""
import struct
from harness import *   # noqa: F401,F403
from unicorn.mips_const import UC_MIPS_REG_S1

FILE = '/mnt/data/m1plus/instant-wake'
FBIOBLANK, FBIOGET_VSCREENINFO = 0x4611, 0x4600


def run(ctx):
    import pod_pages
    expect = ctx.expect
    D = pod_pages.DISPLAY_PAGE
    expect(('Instant Wake', pod_pages.ACT_IWAKE) in [(r.label, r.action) for r in D.rows] and pod_pages.ACT_IWAKE in pod_pages.SWITCH_ACTIONS,
           'Settings > Display has the Instant Wake switch')
    d = built_demo_bytes(); image = bytearray(d)
    for site, name in ((pod.IWAKE_DARK_SITE, 'iw_dark_site'), (pod.IWAKE_LIGHT_SITE, 'iw_light_site')):
        got = struct.unpack_from('<I', d, pod.fileoff(image, site))[0]
        expect(got == pod.jal(PSYMS[name], site), f'{site:#x} is jal {name} ({got:#x})')
    for a, old, what in pod.IWAKE_PINS:
        if a in (pod.IWAKE_DARK_SITE, pod.IWAKE_LIGHT_SITE): continue
        expect(struct.unpack_from('<I', d, pod.fileoff(image, a))[0] == old, f'pinned {a:#x} ({what}) is stock')

    m = Machine()
    expect(m.call(PSYMS['iw_setting']) == 0, 'missing file: Instant Wake is off')
    expect(m.call(PSYMS['iw_toggle']) == 1 and m.fs.get(FILE) == b'1\n' and m.call(PSYMS['iw_setting']) == 1, 'first toggle: on, 1\\n')
    expect(m.call(PSYMS['iw_toggle']) == 0 and m.fs.get(FILE) == b'0\n' and m.call(PSYMS['iw_setting']) == 0, 'second toggle: off, 0\\n')

    def site(name, s1=0x7a5a0000):
        """Call a stub as its call site does (a1 = FBIOBLANK from the delay slot); (a1, a2, t9 kept, sp kept, v0) after."""
        m.u.reg_write(UC_MIPS_REG_S1, s1)
        m.call(PSYMS[name], a1=FBIOBLANK, count=200000)
        r = lambda x: m.u.reg_read(x)
        return r(UC_MIPS_REG_A1), r(UC_MIPS_REG_A2), r(UC_MIPS_REG_T9) == PSYMS[name], r(UC_MIPS_REG_SP) == STACK
    # off: stock both ways
    m.fs.pop(FILE, None)
    a1, a2, t9, sp = site('iw_dark_site')
    expect((a1, a2, t9, sp) == (FBIOBLANK, 4, True, True), f'off: the dark blanks as stock (FBIOBLANK, FB_BLANK_POWERDOWN), t9 and sp kept ({a1:#x}, {a2})')
    a1, a2, t9, sp = site('iw_light_site')
    expect((a1, a2, t9, sp) == (FBIOBLANK, 0, True, True), f'off: the wake unblanks as stock ({a1:#x}, {a2})')
    # on: the dark keeps the panel powered, and the next wake skips the power-on (once)
    m.fs[FILE] = b'1\n'
    a1, a2, t9, sp = site('iw_dark_site')
    expect((a1, a2, t9, sp) == (FBIOGET_VSCREENINFO, STACK + 0x18, True, True), f'on: the dark reads the screen info into disable_fb\'s buffer instead of blanking ({a1:#x}, {a2:#x})')
    a1, a2, t9, sp = site('iw_light_site', s1=0x7a5a0018)
    expect((a1, a2, t9, sp) == (FBIOGET_VSCREENINFO, 0x7a5a0018, True, True), f'on: the wake skips the unblank, reading into enable_fb\'s buffer (s1) ({a1:#x}, {a2:#x})')
    a1, a2, *_ = site('iw_light_site')
    expect((a1, a2) == (FBIOBLANK, 0), 'a second wake without a dark in between unblanks as stock')
    # switched off while dark: the wake still skips (the panel was kept on); switched on while dark: the wake unblanks
    a1, a2, *_ = site('iw_dark_site'); m.fs[FILE] = b'0\n'
    a1, a2, *_ = site('iw_light_site')
    expect((a1, a2) != (FBIOBLANK, 0) and a1 == FBIOGET_VSCREENINFO, 'turned off while dark: the panel was kept on, so the wake has nothing to power on')
    a1, a2, *_ = site('iw_dark_site'); m.fs[FILE] = b'1\n'
    a1, a2, *_ = site('iw_light_site')
    expect((a1, a2) == (FBIOBLANK, 0), 'turned on while dark: the panel was powered down, so the wake unblanks as stock')
    # the kill switch: stock
    m = Machine(); m.fs[FILE] = b'1\n'; m.present.add('/mnt/mmc/m1plus-off')   # (a fresh session: the kill switch is read once)
    a1, a2, *_ = site('iw_dark_site')
    expect((a1, a2) == (FBIOBLANK, 4), 'kill switch: the dark blanks as stock')
