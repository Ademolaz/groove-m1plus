"""List gestures (patch/scroll.c): demo's own stock scroll_view, list_item and widget pointer-dispatch code (the window
manager's entry points widget_on_pointer_down / _move / _up and everything below them: hit testing, grab, the abort), executed
under Unicorn on a tree of real widget structs (list_view > scroll_view > list_item rows), with only the leaves mocked (timers,
animators, the emitter, widget states). Every scenario runs twice: with the slot of g_scroll_view_vtable zeroed, which is the
stock app (the failing gestures reproduce), and with the payload's hook in it (they are fixed); the gestures that must keep
working are checked in both."""
import struct
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)

SLOT = pod.SCROLL_SLOT
CLICK = O['EVT_CLICK']
ROW_H, ROWS, SV_W, SV_H = 64, 20, 310, 450
KILL_SD, KILL_FLASH = '/mnt/mmc/m1plus-off', '/mnt/data/m1plus-off'



class SM(StockEventMachine):
    """The machine: demo's code and data, the payload, and the gesture mocks. log holds what the last pointer event caused."""
    EXTRA = ("widget_animator_destroy",)

    def __init__(self, hooked):
        super().__init__()
        self.u.mem_write(SLOT, struct.pack("<I", PSYMS["m1plus_scroll_event"] if hooked else 0))

    def build(self, yslide=1, xslide=0, snap=0, button=False):
        """root > list_view > scroll_view > ROWS list_item rows; row 0 also holds a switch image and, with button, an up-arrow button."""
        self.root = self.widget(LV_VT, 0, 0, 320, SV_H)
        self.lv = self.widget(LV_VT, 0, 0, 320, SV_H, self.root)
        self.sv = sv = self.widget(SV_VT, 0, 0, SV_W, SV_H, self.lv)
        self.kids(self.root, [self.lv]); self.kids(self.lv, [sv])
        self.rows = [self.widget(LI_VT, 0, i * ROW_H, SV_W, ROW_H, sv, emitter=True) for i in range(ROWS)]
        self.kids(sv, self.rows)
        self.switch = self.widget(IMG_VT, 240, 12, 40, 40, self.rows[0])
        kids = [self.switch]
        self.button = None
        if button:
            self.button = self.widget(BTN_VT, 180, 0, 40, ROW_H, self.rows[0], emitter=True); kids.append(self.button)
        self.kids(self.rows[0], kids)
        for off, v in ((0x78, SV_W), (0x7c, ROWS * ROW_H), (0xec, 0x615650)): self.setword(sv + off, v)   # virtual size; scroll_view_create's clamp hook
        self.u.mem_write(sv + 0x90, bytes([xslide, yslide, snap]))
        speed = self.word(0x75e544); self.setword(sv + 0x88, speed); self.setword(sv + 0x8c, speed)   # the speed scales scroll_view_create stores

    # ---- the window manager's pointer events
    def play(self, steps):
        """steps: (d|m|u, x, y[, ms since the last event]); returns the rows that got a click, in order."""
        out = []
        for s in steps:
            self.pointer(s[0], s[1], s[2], *s[3:])
            out += self.clicks()
        return out

    def clicks(self): return [e[1] for e in self.log if e[0] == 'emit' and e[2] == CLICK]
    def yoff(self): return struct.unpack('<i', self.u.mem_read(self.sv + 0x84, 4))[0]
    def wa(self): return self.word(self.sv + 0xe8)
    def row_at(self, y): return self.rows[(y + self.yoff()) // ROW_H]
    def row_flags(self, row): return tuple(self.u.mem_read(row + 0x7c, 3))     # list_item: cancelled, pressed, down


def machine(hooked, steps=(), **build):
    m = SM(hooked); m.build(**build); m.clicked = m.play(steps)
    return m


FLICK = [('d', 100, 300, 0), ('m', 100, 270), ('m', 100, 200), ('u', 100, 150)]   # a quick swipe up that leaves a fling running
TAP = [('d', 100, 200, 0), ('u', 100, 200, 60)]


def run(ctx):
    expect = ctx.expect
    # -- the data word and everything the payload relies on
    d = built_demo_bytes(); image = bytearray(d)
    expect(struct.unpack_from('<I', d, pod.fileoff(image, SLOT))[0] == PSYMS['m1plus_scroll_event'] and 0xb00000 <= PSYMS['m1plus_scroll_event'] < 0xb00000 + MANIFEST['payload_len'],
           'the built demo has m1plus_scroll_event in the on_event_before_children slot of g_scroll_view_vtable')
    expect(MANIFEST['scroll_edit'] == [hex(SLOT), '0x0', hex(PSYMS['m1plus_scroll_event'])], 'the manifest records the one data word')
    for a, old, what in pod.SCROLL_PINS:   # every pinned word is still the stock word, but the slot itself
        got = struct.unpack_from('<I', d, pod.fileoff(image, a))[0]
        expect(got == (PSYMS['m1plus_scroll_event'] if a == SLOT else old), f'pinned {a:#x} ({what})')

    # -- 1. a swipe never plays a song --------------------------------------------------------------------------------
    holes = [   # the stock app clicks the row under the press in every one of these; each row cancels itself only on a MOVE of 11 px or more
        ('a MOVE of 5 px, UP 62 px away', [('d', 100, 200, 0), ('m', 100, 205), ('u', 100, 262)]),
        ('UP 80 px away, no MOVE at all', [('d', 100, 200, 0), ('u', 100, 280, 40)]),
        ('UP 12 px away, no MOVE', [('d', 100, 200, 0), ('u', 100, 212, 60)]),
        ('MOVEs of 2 px (8 px in all), UP 24 px away', [('d', 100, 200, 0)] + [('m', 100, 200 + 2 * i) for i in range(1, 5)] + [('u', 100, 224)]),
        ('a quick flick: MOVE 9 px, UP 100 px away', [('d', 100, 300, 0), ('m', 100, 291), ('u', 100, 200, 16)]),
        ('a MOVE of 9 px, UP 10 px from the press', [('d', 100, 200, 0), ('m', 100, 209), ('u', 100, 210, 40)]),
    ]
    for name, steps in holes:
        stock, hooked = machine(False, steps), machine(True, steps)
        expect(len(stock.clicked) == 1, f'STOCK {name}: the row under the press gets a click ({len(stock.clicked)})')
        expect(hooked.clicked == [], f'HOOKED {name}: no click ({len(hooked.clicked)})')
        row = hooked.rows[steps[0][2] // ROW_H]
        expect(hooked.row_flags(row) == (0, 0, 0) and hooked.states.get(row) in (None, 'normal'), f'HOOKED {name}: the row dropped its press ({hooked.row_flags(row)})')
        expect(stock.yoff() == hooked.yoff() and (stock.wa() != 0) == (hooked.wa() != 0), f'{name}: the scroll (offset, fling) is the stock one')
    # the quick flick still flings, with and without the hook
    stock, hooked = machine(False, FLICK), machine(True, FLICK)
    expect(stock.wa() != 0 and hooked.wa() != 0 and stock.yoff() == hooked.yoff() and stock.clicked == hooked.clicked == [], 'a flick starts the same scroll animation and is no click')
    scale = lambda m: struct.unpack('<f', bytes(m.u.mem_read(m.sv + 0x8c, 4)))[0]
    expect(round(scale(hooked), 2) in (0.6, 0.7, 0.85, 1.0) and scale(stock) not in (0.6, 0.7, 0.85, 1.0), f'a flick sets the fling distance scale by its speed (sc_fling: {scale(hooked)}; stock keeps its own: {scale(stock)})')
    for kind, speed, want in (('slow', 900.0, 0.6), ('medium', 2000.0, 0.7), ('fast', 4000.0, 0.85), ('very fast', 9000.0, 1.0)):
        m = SM(True); m.build()
        m.pointer('d', 100, 300, 0); m.pointer('m', 100, 250)
        m.u.mem_write(m.sv + 0xdc, struct.pack('<f', -speed))   # the velocity the release reads (either direction)
        m.pointer('u', 100, 150)
        expect(round(scale(m), 2) == want, f'a {kind} flick ({speed:.0f} px/s): scale {want} ({scale(m):.3f})')
    m = SM(True); m.build(); m.pointer('d', 100, 300, 0); m.pointer('m', 100, 305); m.pointer('u', 100, 306)
    expect(scale(m) == 1e6, f'a release within 10 px of the press (a touch that stops a glide) glides nowhere: scale 1e6 ({scale(m)})')
    fw = {a: (old, new) for a, old, new, _ in pod.FLING_EDITS + pod.dur_edits(PSYMS['sc_dur'], pod.jal)}
    expect(fw == {0x614724: (0x24070008, 0x24070002), 0x614728: (0x00003025, pod.jal(PSYMS['sc_dur'], 0x614728)), 0x61472c: (0x240500c8, 0x00003025)}
           and all(struct.unpack_from('<I', d, pod.fileoff(image, a))[0] == new for a, (_, new) in fw.items()),
           'the built demo eases every scroll out (EASING_QUADRATIC_OUT) and asks sc_dur for its length (FLING_EDITS, dur_edits)')
    for a, old, what in pod.DUR_PINS[2:]:
        expect(struct.unpack_from('<I', d, pod.fileoff(image, a))[0] == old, f'pinned {a:#x} ({what})')

    # -- the glide's length: 3 ms per px, 200 .. 1200 ms (sc_dur), so a glide to a short list's end is short
    def glide(dist_y, dist_x=0):
        m = SM(True); m.build()
        m.setword(m.sv + 0x80, 0); m.setword(m.sv + 0x84, 300)
        m.call(0x614540, a0=m.sv, a1=dist_x, a2=300 + dist_y, a3=200, count=200000)   # scroll_view_scroll_to(sv, x, y, 200)
        return m.anims[m.wa()]['dur'] if m.wa() else None
    for dist, want in ((10, 200), (-50, 200), (100, 300), (-150, 450), (300, 900), (400, 1200), (2000, 1200), (-5000, 900)):   # (-5000: clamped to the top, 300 px away)
        got = glide(dist)
        expect(got == want, f'a glide of {dist} px lasts {want} ms ({got})')
    short = [('d', 100, 300, 0), ('m', 100, 280), ('m', 100, 250), ('u', 100, 230)]   # a flick near the end of a short list (40 px left)
    m = SM(True); m.build(); m.setword(m.sv + 0x7c, SV_H + 40); m.play(short)
    an = m.anims.get(m.wa(), {})
    expect(m.wa() != 0 and an.get('y1') == 40 and an.get('dur', 9999) <= max(200, 3 * abs(an['y1'] - an['y0'])) < 1200,
           f'a flick on a short list glides to its end in {an.get("dur")} ms, not 1200 (from {an.get("y0")} to {an.get("y1")})')

    # drag out and back near the start: a MOVE past the threshold cancels in stock (the row and the scroll_view); the hook adds nothing
    for name, steps in (('out 40 px and back to 3 px', [('d', 100, 200, 0), ('m', 100, 240), ('m', 100, 203), ('u', 100, 203)]),
                        ('a MOVE sampled 62 px out and the next one back', [('d', 100, 200, 0), ('m', 100, 202), ('m', 100, 262), ('m', 100, 202), ('u', 100, 203)])):
        stock, hooked = machine(False, steps), machine(True, steps)
        expect(stock.clicked == [] and hooked.clicked == [], f'{name}: no click, with and without the hook')

    # a genuine tap, a little shaky, or a long press, still clicks the row under the finger (both)
    for name, steps in (('tap', TAP), ('tap with 3 px of jitter', [('d', 100, 200, 0), ('m', 102, 202), ('u', 103, 203, 70)]),
                        ('9 px of movement', [('d', 100, 200, 0), ('u', 100, 209, 70)]), ('a long press, held still', [('d', 100, 200, 0), ('u', 100, 200, 1500)])):
        stock, hooked = machine(False, steps), machine(True, steps)
        expect(stock.clicked == [stock.rows[3]] and hooked.clicked == [hooked.rows[3]], f'{name}: one click on the pressed row, with and without the hook')
    # the 30 ms press highlight timer is still armed by a DOWN on an idle list
    h = machine(True); h.pointer('d', 100, 200)
    expect(h.row_flags(h.rows[3]) == (0, 1, 1) and h.word(h.sv + 0x4c) == h.rows[3] and h.word(h.rows[3] + 0x78) == 0x777,
           'a DOWN on an idle list presses the row, grabs and arms the highlight timer, as stock')

    # a slow drag scrolls and ends without a click, as before
    SLOW = [('d', 100, 300, 0)] + [('m', 100, 300 - 6 * i) for i in range(1, 25)] + [('u', 100, 150, 400)]
    stock, hooked = machine(False, SLOW), machine(True, SLOW)
    expect(stock.yoff() > 100 and stock.yoff() == hooked.yoff() and stock.clicked == hooked.clicked == [],
           f'a slow drag scrolls the list ({stock.yoff()} / {hooked.yoff()} px) with no click, with and without the hook')

    # -- slow held drags: the chip sends bursts (2, 2, 7 px 13 ms apart, then nothing for 400 ms); the list glides between them
    def bursts(hooked, n=4, gap=400):
        m = SM(hooked); m.build()
        m.top_window = 0
        y, steps = 300, [('d', 100, 300, 0)]
        for b in range(n):
            for i, step in enumerate((2, 2, 7)):
                y -= step; steps.append(('m', 100, y, gap if (b and i == 0) else 13))
        return m, steps, y
    stock, steps, last = bursts(False)
    stock.play(steps)
    m, steps, _ = bursts(True)
    for st in steps:
        m.pointer(*st); m.clock = m.t
    target = 300 - last
    expect(stock.yoff() == target, f'STOCK: each burst moves the list in one step, to {target} ({stock.yoff()})')
    expect(m.yoff() < target, f'HOOKED: right after the last burst the list is still gliding ({m.yoff()} < {target})')
    tick = next((cb for cb, ms in reversed(m.timers) if ms == O['SM_TICK_MS']), None)
    expect(tick is not None, 'HOOKED: a slow drag starts the glide timer (SM_TICK_MS)')
    seen = []
    for _ in range(60):
        m.clock += 16; m.t = m.clock
        r = m.call(tick, a0=0, count=400000); seen.append(m.yoff())
        if r == O['RET_REMOVE']: break
    expect(seen and seen[-1] == target and r == O['RET_REMOVE'], f'HOOKED: the glide reaches the finger ({seen[-1] if seen else None} of {target}) and the timer ends')
    expect(all(b >= a for a, b in zip(seen, seen[1:])) and len(set(seen)) >= 6, f'HOOKED: it gets there in small steps, never back ({len(set(seen))} positions)')
    expect(max(b - a for a, b in zip(seen, seen[1:])) <= 3, f'HOOKED: no step of the glide is over 3 px ({max(b - a for a, b in zip(seen, seen[1:]))})')
    # a release: no click, no jump to the finger, no fling from the last step
    m.pointer('u', 100, last, 30)
    expect(m.clicks() == [] and m.yoff() == target, f'HOOKED: the release clicks nothing and the list stays ({m.yoff()})')
    # the window changes during the glide: the tick ends and leaves the list alone
    m, steps, _ = bursts(True, n=2)
    for st in steps: m.pointer(*st); m.clock = m.t
    tick = next(cb for cb, ms in reversed(m.timers) if ms == O['SM_TICK_MS'])
    y = m.yoff(); m.top_window = 0x1234; m.clock += 50
    r = m.call(tick, a0=0, count=400000)
    expect(r == O['RET_REMOVE'] and m.yoff() == y, 'HOOKED: another window on top: the glide timer ends and the list is not touched')
    # a swipe whose reports keep coming passes straight through (the same offsets as stock, MOVE by MOVE)
    SWIPE = [('d', 100, 400, 0)] + [('m', 100, 400 - 25 * i, 13) for i in range(1, 12)] + [('u', 100, 100, 13)]
    a, b = SM(False), SM(True); a.build(); b.build()
    same = True
    for st in SWIPE:
        a.pointer(*st); b.pointer(*st); b.clock = b.t
        same &= a.yoff() == b.yoff()
    expect(same and a.wa() != 0 and b.wa() != 0, 'a swipe: every MOVE scrolls the list exactly as stock, and it flings')
    # steady slow reports (no bursts, a small step every 13 ms) pass through after SM_RUN_MS
    STEADY = [('d', 100, 400, 0)] + [('m', 100, 400 - 3 * i, 13) for i in range(1, 30)]
    a, b = SM(False), SM(True); a.build(); b.build()
    for st in STEADY: a.pointer(*st); b.pointer(*st); b.clock = b.t
    expect(a.yoff() == b.yoff(), f'reports that keep coming: after {O["SM_RUN_MS"]} ms the list follows the finger as stock ({a.yoff()} / {b.yoff()})')

    # what the hook leaves alone: a horizontal drag in a vertical list (a slider in a row), a list that cannot scroll, a page-snapping scroll_view
    for name, steps, kw in (('a horizontal drag of 75 px in a vertical list', [('d', 100, 200, 0), ('m', 130, 201), ('u', 175, 201, 60)], {}),
                            ('a swipe on a list that cannot scroll', [('d', 100, 200, 0), ('u', 100, 280, 40)], dict(yslide=0)),
                            ('a swipe on a page-snapping scroll_view', [('d', 100, 200, 0), ('u', 100, 280, 40)], dict(snap=1))):
        stock, hooked = machine(False, steps, **kw), machine(True, steps, **kw)
        expect(len(stock.clicked) == 1 and len(hooked.clicked) == 1, f'{name}: as stock')

    # -- 2. a touch on a coasting list stops it and presses nothing ---------------------------------------------------
    for hooked in (False, True):
        tag = 'HOOKED' if hooked else 'STOCK'
        m = machine(hooked, FLICK)
        wa = m.wa()
        expect(wa != 0 and m.word(wa + 0x28) == 1, f'{tag}: the fling leaves a running scroll animator')
        row = m.row_at(200)
        m.pointer('d', 100, 200, 100)
        down = list(m.log)
        m.pointer('u', 100, 200, 60)
        if not hooked:
            expect(m.clicks() == [row], 'STOCK: a tap on the coasting list clicks the row under the finger')
            expect(m.wa() == wa and not any(e[0] == 'anim_destroy' for e in down), 'STOCK: the touch does not stop the coast')
        else:
            expect(m.clicks() == [], f'HOOKED: a tap on the coasting list clicks nothing ({len(m.clicks())})')
            expect(m.wa() == 0 and ('anim_destroy', wa) in down and m.word(wa + 0x28) == 0, 'HOOKED: the animator is destroyed and the scroll_view forgets it')
            expect(('simple', m.sv, 0x14f) in down and ('simple', m.sv, 0x151) in down, 'HOOKED: the stock end-of-scroll events are sent')
            expect(m.row_flags(row) == (0, 0, 0) and m.states.get(row) in (None, 'normal') and m.word(m.sv + 0x4c) == 0, 'HOOKED: the row was never pressed')
            y = m.yoff()
            expect(m.play(TAP) == [m.row_at(200)] and m.yoff() == y, 'HOOKED: the next plain tap clicks the row, and the list stays')
    # a drag that starts on a coasting list scrolls it from there (stock: the list ignores the finger until the animation ends)
    for hooked in (False, True):
        m = machine(hooked, FLICK)
        before = m.yoff()
        m.play([('d', 100, 300, 100)] + [('m', 100, 300 - 8 * i) for i in range(1, 12)] + [('u', 100, 212, 400)])
        moved = abs(m.yoff() - before)
        if hooked: expect(moved > 0 and m.wa() == 0 and m.clicks() == [], f'HOOKED: a drag that starts on the coasting list scrolls it ({moved} px)')
        else: expect(moved == 0, f'STOCK: the finger cannot move the coasting list ({moved} px)')
    # a coast that is not a live animator of the list is left to stock (a stale pointer is never destroyed)
    m = machine(True, FLICK); an = m.wa(); m.setword(an + 0x28, 4)   # finished
    m.play(TAP)
    expect(not any(e[0] == 'anim_destroy' for e in m.log) and m.wa() == an, 'an animator that is not running is left to stock')

    # -- 3. the other widgets in a row: the up-arrow button and the switch image of the Main Menu rows ---------------------
    for hooked in (False, True):
        tag = 'HOOKED' if hooked else 'STOCK'
        m = machine(hooked, [('d', 200, 30, 0), ('u', 200, 30, 60)], button=True)
        expect(m.clicked[:1] == [m.button], f'{tag}: a tap on the up-arrow button clicks the button first ({len(m.clicked)} clicks)')
        m = machine(hooked, [('d', 255, 30, 0), ('u', 255, 30, 60)], button=True)
        expect(m.clicked == [m.rows[0]], f'{tag}: a tap on the switch image clicks its row')
        m = machine(hooked, [('d', 100, 30, 0), ('u', 100, 30, 60)], button=True)
        expect(m.clicked == [m.rows[0]], f'{tag}: a tap on the row text clicks its row')
    tap = [('d', 200, 30, 0), ('u', 200, 30, 60)]
    expect(machine(False, tap, button=True).clicked == machine(True, tap, button=True).clicked, 'a tap on the arrow: the same clicks with and without the hook')
    for name, steps in (('arrow', [('d', 200, 30, 0), ('u', 200, 100, 60)]), ('switch', [('d', 255, 30, 0), ('m', 255, 36), ('u', 255, 100, 40)])):
        stock, hooked = machine(False, steps, button=True), machine(True, steps, button=True)
        expect(stock.clicked and hooked.clicked == [], f'a swipe that starts on the {name} (UP 70 px away): stock clicks {len(stock.clicked)}, the hook none')

    # -- 4. the kill switch, the syscalls and the cost ------------------------------------------------------------------
    for kill in (KILL_SD, KILL_FLASH):
        m = SM(True); m.build(); m.present.add(kill)
        expect(len(m.play([('d', 100, 200, 0), ('u', 100, 280, 40)])) == 1, f'kill switch {kill}: a late-drag release is stock (the row clicks)')
        m = SM(True); m.build(); m.present.add(kill); m.play(FLICK)
        expect(m.play(TAP) == [m.row_at(200)] and m.wa() != 0, f'kill switch {kill}: a touch on a coasting list is stock (the row clicks, the coast runs)')
    m = SM(True); m.build()
    seen = []
    def probe(steps):
        for s in steps:
            m.pointer(s[0], s[1], s[2], *s[3:])
            seen.extend(c for c in m.calls if c[0] == 'access')
    probe(TAP + [('d', 100, 200, 100)] + [('m', 100, 200 + i) for i in range(1, 8)] + [('u', 100, 207, 60)] + SLOW)
    expect(len(seen) <= 2 and len(seen) == len(set(c[1:] for c in seen)), f'taps, short touches and a normal drag: the kill switch (its two files) is read once a session at most, at the first release (sc_fling) ({seen})')
    probe([('d', 100, 200, 0), ('u', 100, 280, 40)])
    expect(seen == [('access', KILL_SD), ('access', KILL_FLASH)], f'the first late-drag release reads the kill switch, both files, once: {seen}')
    probe([('d', 100, 200, 0), ('u', 100, 280, 40)] + [('d', 100, 200, 100), ('u', 100, 270, 40)])
    expect(len(seen) == 2, 'and never again')
    # instructions of the hook itself (called directly, on a fresh list)
    c = SM(True).count(); c.build()
    e = c.alloc(0x30); c.u.mem_write(e, bytes(0x30))
    cost = {}
    for kind in ('m', 'd', 'u'):
        c.setword(e, POINTER_EVT[kind]); c.call(PSYMS['m1plus_scroll_event'], a0=c.sv, a1=e, count=1000); cost[kind] = c.icount
        expect(c.calls == [], f'an idle {kind} event: the hook calls nothing')
    expect(cost['m'] <= 30 and cost['d'] <= 60 and cost['u'] <= 44, f'hook cost per event, instructions: MOVE {cost["m"]}, idle DOWN {cost["d"]}, idle UP {cost["u"]}')
    print(f'  hook cost per event (instructions, incl. call/return): MOVE {cost["m"]}, idle DOWN {cost["d"]}, idle UP {cost["u"]}')
