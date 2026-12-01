#!/usr/bin/env python3
"""Translate pinned stock `demo` addresses between two firmware builds (V2.1 -> V2.3). Static analysis only.

  stockmap.py map ADDR...     old address -> new address, method and confidence, both words
  stockmap.py funcs [-a]      function-level changelog by .dynsym name (identical / changed / added / removed)
  stockmap.py inventory       every address literal of the repo's pin files -> out/rebase-v23/demo-map.{json,md}
  stockmap.py apply [--write] rewrite the literals (and the words pinned at them) of the demo pins to V2.3; not idempotent
  stockmap.py verify          every pin table, hook prologue, $gp, FUNCTIONS/DATA symbol and LIBC slot against the V2.3 demo
  stockmap.py residual        out/rebase-v23/residual.md from the last apply
Options (before the subcommand): --old ELF --new ELF (default: the V2.1 demo found by its SHA-256 or $STOCKMAP_OLD, the
current build input's demo; verify reads only the new one).

Method. Both images are cut into functions (.dynsym FUNC symbols plus every .pdr entry), and each
function is normalised to tokens: the $gp prologue immediates are masked; every lui/addiu/ori pair, gp-relative
GOT load and memory operand that resolves into a section is replaced by a description of its target (a function
label + offset, a string's bytes, an OBJECT symbol + offset, a paired data label); jal/j/bal targets likewise.
Named functions pair by .dynsym name; static ones by the order of their normalised bodies (equal hash first,
then the most similar body of a replaced block), iterated since callee labels change callers' tokens. Data without
a symbol pairs by votes: the addresses two aligned, token-equal instructions load. A function whose strict tokens
are equal is "exact"; otherwise its tokens are aligned (difflib) and an address maps only inside an equal block
("changed-function"). Confidence: exact / changed-function / heuristic (weak data evidence) / unmapped.
"""
import sys, os, re, ast, json, struct, bisect, difflib, collections
sys.path.append(os.path.dirname(os.path.abspath(__file__)))   # appended: must not shadow the stdlib
import paths, disasm

M = 0xffffffff
LOADS = {0x20, 0x21, 0x22, 0x23, 0x24, 0x25, 0x26, 0x30}
MEM = LOADS | {0x28, 0x29, 0x2a, 0x2b, 0x2e, 0x38, 0x31, 0x35, 0x39, 0x3d}
CALLER = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 24, 25]
META = {'.interp', '.note.ABI-tag', '.MIPS.abiflags', '.reginfo', '.dynamic', '.hash', '.dynsym', '.dynstr', '.gnu.version',
        '.gnu.version_r', '.rel.dyn', '.rel.plt', '.eh_frame_hdr', '.eh_frame', '.gcc_except_table'}
EXEC = {'.init', '.fini', '.plt'}
OUT = os.path.join(paths.OUT, 'rebase-v23')

def sx(v): return v - 0x10000 if v & 0x8000 else v

def dest(x):
    """The general register an instruction writes (None for none)."""
    op, rs, rt, rd, f = x >> 26, (x >> 21) & 31, (x >> 16) & 31, (x >> 11) & 31, x & 63
    if op == 0: return None if f in (8, 0xc, 0xd, 0xf, 0x11, 0x13, 0x18, 0x19, 0x1a, 0x1b) or f >= 0x30 else rd
    if op == 1: return 31 if rt in (0x10, 0x11) else None
    if op == 3: return 31
    if 8 <= op <= 0xf: return rt
    if op in (0x10, 0x11): return rt if rs in (0, 2, 3) else None
    if op == 0x1c: return rd if f in (2, 0x20, 0x21) else None
    if op == 0x1f: return rt if f in (0, 4, 0x20, 0x3b) else None
    if op in LOADS or op == 0x38: return rt
    return None

class F:
    def __init__(s, start, end, words, names):
        s.start, s.end, s.names, s.words = start, end, names, words
        n = len(words)
        while n and not words[n - 1]: n -= 1
        s.n = n; s.T = s.A = s.SL = None

class Img:
    def __init__(s, path, tag):
        s.tag = tag; b = s.b = disasm.Bin(path); e = b.elf; u = lambda va: struct.unpack('<I', b.read(va, 4))[0]
        s.secs = sorted((x['sh_addr'], x['sh_size'], x.name, x['sh_flags']) for x in e.iter_sections() if x['sh_flags'] & 2 and x['sh_size'])
        s.sa = [x[0] for x in s.secs]; s.got_sec = next(x for x in s.secs if x[2] == '.got')
        s.t0, tsz = b.text; s.t1 = s.t0 + tsz
        s.fname, s.fnames, s.fsize, od = {}, collections.defaultdict(set), {}, {}
        for y in e.get_section_by_name('.dynsym').iter_symbols():
            if y['st_shndx'] == 'SHN_UNDEF' or not y['st_value'] or not y.name: continue
            t, v = y['st_info']['type'], y['st_value']
            if t == 'STT_FUNC': s.fname[y.name] = v; s.fnames[v].add(y.name); s.fsize[y.name] = y['st_size']
            elif t in ('STT_OBJECT', 'STT_NOTYPE'):
                if v not in od or y.name < od[v][1]: od[v] = (y['st_size'], y.name)
        s.objs = sorted((a, z, n) for a, (z, n) in od.items()); s.oa = [o[0] for o in s.objs]
        s.oname = {o[2]: o for o in s.objs}; s.symaddr = set(s.oa)
        pdr = e.get_section_by_name('.pdr').data(); st = {a for a in s.fname.values() if s.t0 <= a < s.t1} | {s.t0}
        st |= {w for w in struct.unpack('<%dI' % (len(pdr) // 32 * 8), pdr[:len(pdr) // 32 * 32])[::8] if s.t0 <= w < s.t1}
        s.starts = sorted(st); W = struct.unpack('<%dI' % ((s.t1 - s.t0) // 4), b.read(s.t0, s.t1 - s.t0))
        s.funcs = []
        for k, a in enumerate(s.starts):
            z = s.starts[k + 1] if k + 1 < len(s.starts) else s.t1
            s.funcs.append(F(a, z, W[(a - s.t0) // 4:(z - s.t0) // 4], s.fnames.get(a, set())))
        s.fat = {f.start: f for f in s.funcs}
        gps = collections.Counter(); bad = 0
        for f in s.funcs:
            w = f.words
            if len(w) > 2 and w[0] >> 16 == 0x3c1c and w[1] >> 16 == 0x279c and w[2] == 0x0399e021: gps[((w[0] & 0xffff) << 16) + sx(w[1] & 0xffff) + f.start & M] += 1
            elif len(w) > 2 and (w[0] >> 16 == 0x3c1c): bad += 1
        s.gp, s.gps, s.gp_odd = gps.most_common(1)[0][0], gps, bad
        s.dsyms = None; s.gp_got = s.got_sec[0] + 0x7ff0; s.u = u
        s.end = max(x['p_vaddr'] + x['p_memsz'] for x in e.iter_segments() if x['p_type'] == 'PT_LOAD')   # the first address above the image
        s.clab, s.dlab, s.dc, s.tc = {}, {}, {}, {}
        for f in s.funcs: s.scan(f)
    def isaddr(s, a): return s.sec_of(a) is not None or a in s.symaddr or a > 0 and s.sec_of(a - 1) is not None   # the end of a section is one too
    def sec_of(s, a):
        i = bisect.bisect_right(s.sa, a) - 1
        if i >= 0 and a < s.secs[i][0] + s.secs[i][1]: return s.secs[i]
    def func_at(s, a):
        return s.fat[s.starts[bisect.bisect_right(s.starts, a) - 1]]
    def obj_at(s, a):
        i = bisect.bisect_right(s.oa, a) - 1
        if i >= 0 and (s.objs[i][0] == a or a < s.objs[i][0] + s.objs[i][1]): return s.objs[i]
    def fname_of(s, f): return min(f.names) if f.names else f'sub_{f.start:x}'
    def sym(s, a):
        """name+offset: function or OBJECT symbol (a static function is sub_<start>)."""
        if s.t0 <= a < s.t1: f = s.func_at(a); return f'{s.fname_of(f)}+{a - f.start:#x}'
        o = s.obj_at(a); sec = s.sec_of(a)
        return f'{o[2]}+{a - o[0]:#x}' if o else f'{sec[2]}+{a - sec[0]:#x}' if sec else None
    def scan(s, f):
        w, gp = f.words, s.gp; regs, pend = {}, {}; T = list(w); A = [None] * len(w); SL = [None] * len(w)
        done, lwl, after = set(), [], None
        for i, x in enumerate(w):
            op, rs, rt, imm = x >> 26, (x >> 21) & 31, (x >> 16) & 31, x & 0xffff; si = sx(imm); nv, np = None, ()
            cur, after = after, None
            if op == 0xf:
                if rt == 28: T[i] = ('gp', 'hi')
                else: nv, np = imm << 16, (i,)
            elif op == 9 and rt == 28 and rs == 28: T[i] = ('gp', 'lo')
            elif op in (9, 0xd):
                imm2 = si if op == 9 else imm
                if rs == 0: nv = imm2 & M
                elif rs in regs:
                    nv = (regs[rs] + imm2) & M
                    if s.isaddr(nv): T[i] = ('ai', op, rt, rs); A[i] = nv; done.update(pend.get(rs, ()))
            elif op in MEM:
                if rs == 28:
                    v = (gp + si) & M
                    if op == 0x23 and s.got_sec[0] <= v < s.got_sec[0] + s.got_sec[1]:
                        nm = s.b.got.get(v); c = s.u(v)
                        if nm: T[i] = ('gg', rt, nm)
                        else: T[i] = ('gl', rt); SL[i] = v; np = (i,); lwl.append(i)
                        nv = c if s.isaddr(c) else None
                    elif s.isaddr(v): T[i] = ('m', op, rt, 28); A[i] = v
                elif rs in regs:
                    v = (regs[rs] + si) & M
                    if s.isaddr(v): T[i] = ('m', op, rt, rs); A[i] = v; done.update(pend.get(rs, ()))
            elif op in (2, 3):
                T[i] = ('j', op); A[i] = (((f.start + 4 * i + 4) & 0xf0000000) | ((x & 0x3ffffff) << 2)) & M
                after = 'call' if op == 3 else 'kill'
            elif op == 1 and rt in (0x10, 0x11):
                tg = f.start + 4 * i + 4 + (si << 2); after = 'call'
                if rs == 0 and rt == 0x11 and not f.start <= tg < f.end: T[i] = ('bal',); A[i] = tg
            elif op == 0 and (x & 63) == 9: after = 'call'
            elif op == 0 and (x & 63) == 8 or op == 4 and rs == rt: after = 'kill'
            elif op == 0 and (x & 63) in (0x21, 0x25) and rt == 0 and rs in regs: nv, np = regs[rs], pend.get(rs, ())
            if T[i] == x and (op in (4, 5, 6, 7, 0x14, 0x15, 0x16, 0x17) or op == 1 or op == 0x11 and rs == 8):   # a branch out of the function
                tg = f.start + 4 * i + 4 + (si << 2)
                if not f.start <= tg < f.end: T[i] = ('br', x >> 16); A[i] = tg
            d = dest(x)
            if d:
                if nv is not None: regs[d], pend[d] = nv, np
                else: regs.pop(d, None); pend.pop(d, None)
            if cur == 'call':
                for r in CALLER: regs.pop(r, None); pend.pop(r, None)
        for i in done:
            if w[i] >> 26 == 0xf: T[i] = ('hi', (w[i] >> 16) & 31)
        for i in lwl:
            if i not in done:
                c = s.u(SL[i]); T[i] = T[i] + ('page',)
                if c & 0xffff: T[i] = T[i][:2] + ('full',); A[i] = c
        f.T, f.A, f.SL = T, A, SL
    def cstr(s, a):
        d = s.b.read(a, 300); e = d.find(0)
        if e < 0 and len(d) == 300: e = 300
        if e < 1: return None
        try: t = d[:e].decode('utf-8')
        except UnicodeDecodeError: return None
        if all(c >= ' ' or c in '\t\n\r' for c in t) and '\x7f' not in t: return d[:e]
    def stub(s, a):
        """The imported symbol a lazy-binding stub (lw t9, got(gp); move t7, ra; jalr t9; li t8, dynsym index) calls."""
        base = s.secs[bisect.bisect_right(s.sa, a) - 1][0]; e = base + ((a - base) // 16) * 16; w = s.u(e); w3 = s.u(e + 12)
        if w >> 16 == 0x8f99 and w3 >> 16 == 0x2418:
            if s.dsyms is None: s.dsyms = s.b.elf.get_section_by_name('.dynsym')
            return s.dsyms.get_symbol(w3 & 0xffff).name
        return hex(w)
    def desc(s, a, strict):
        k = (a, strict); r = s.dc.get(k)
        if r is None: r = s.dc[k] = s._desc(a, strict)
        return r
    def _desc(s, a, strict):
        sec = s.sec_of(a)
        if sec is None: return ('O', s.objs[bisect.bisect_right(s.oa, a) - 1][2], 0) if a in s.symaddr else ('E', s.sec_of(a - 1)[2], a - s.sec_of(a - 1)[0]) if a and s.sec_of(a - 1) else ('Z', a)
        nm = sec[2]
        if nm == '.text':
            f = s.func_at(a); l = s.clab.get(f.start)
            if l is None: l = '?'   # a callee with no counterpart: reported by Map.stray, it does not make its callers differ
            return ('C', l, a - f.start)
        if nm == '.MIPS.stubs': return ('S', s.stub(a))
        if nm in EXEC or nm in META: return ('X', nm, a - sec[0])
        l = s.dlab.get(a); o = s.obj_at(a)
        if l is None and o: return ('O', o[2], a - o[0])
        ro = not sec[3] & 1
        if ro:
            c = s.cstr(a)
            if c is not None: return ('STR', c)
        if l is None: l = ('RO', s.b.read(a, 8)) if ro and strict else ('?', s.tag, a) if strict else nm
        return ('D', l)
    def tok(s, f, strict):
        k = (f.start, strict); r = s.tc.get(k)
        if r is None:
            T, A, de = f.T, f.A, s.desc
            r = s.tc[k] = [T[i] if A[i] is None else T[i] + (de(A[i], strict),) for i in range(f.n)]
        return r
    def relabel(s): s.dc.clear(); s.tc.clear()
    def sec(s, n): return next(x for x in s.secs if x[2] == n)
    def stubmap(s):
        z = s.sec('.MIPS.stubs'); return {s.stub(x): x for x in range(z[0], z[0] + z[1] - 15, 16)}

def blocks(a, b):
    if a == b: return [(0, 0, len(a))]
    return [m for m in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks() if m[2]]

class Map:
    def __init__(s, old, new, hide=()):
        s.O, s.N = Img(old, 'o'), Img(new, 'n'); O, N = s.O, s.N
        s.fp, s.meth, s.nlab, s.bc = {}, {}, 0, {}   # old start -> new start; how; labels made; blocks cache
        for a, f in O.fat.items():   # named functions pair by name
            for n in sorted(f.names - set(hide)):
                if n in N.fname and N.fname[n] in N.fat and N.fname[n] not in s.fp.values() and a not in s.fp:
                    s.pair(f, N.fat[N.fname[n]], 'symbol', 'N:' + n)
        for rep in (False, False, False, True, False, False):
            s.align(rep)
        s.vote(); s.relabel_all()
    def pair(s, fo, fn, how, lab=None):
        if lab is None: s.nlab += 1; lab = f'F{s.nlab}'
        s.fp[fo.start] = fn.start; s.meth[fo.start] = how; s.O.clab[fo.start] = s.N.clab[fn.start] = lab
    def relabel_all(s): s.O.relabel(); s.N.relabel(); s.bc.clear()
    def align(s, rep):
        O, N = s.O, s.N; s.relabel_all()
        ou = [f for f in O.funcs if f.start not in O.clab and f.n]; nu = [f for f in N.funcs if f.start not in N.clab and f.n]
        key = lambda im, f: hash((tuple(im.tok(f, False)), f.n))
        sm = difflib.SequenceMatcher(None, [key(O, f) for f in ou], [key(N, f) for f in nu], autojunk=False); new = 0
        for tag, i1, i2, j1, j2 in sm.get_opcodes():
            if tag == 'equal':
                for fo, fn in zip(ou[i1:i2], nu[j1:j2]): s.pair(fo, fn, 'hash'); new += 1
        if rep: new += s.pair_gaps(ou, nu)
        return new
    def pair_gaps(s, ou, nu):
        """Unpaired functions between two paired neighbours (kept in order) pair by body similarity."""
        ps = sorted(s.fp.items()); tails = []; idx = []   # longest increasing run of new starts
        for a, b in ps:
            k = bisect.bisect_left(tails, b)
            if k == len(tails): tails.append(b); idx.append(None)
            else: tails[k] = b
            idx[k] = (a, b, idx[k - 1] if k else None)
        anc = []; node = idx[-1] if idx else None
        while node: anc.append(node[:2]); node = node[2]
        anc.reverse(); ao = [x[0] for x in anc]; an = [x[1] for x in anc]; gaps = collections.defaultdict(lambda: ([], []))
        for f in ou: gaps[bisect.bisect_right(ao, f.start)][0].append(f)
        for f in nu: gaps[bisect.bisect_right(an, f.start)][1].append(f)
        n = sum(s.pair_replace(A, B) for A, B in gaps.values() if A and B)
        ou = [f for f in ou if f.start not in s.fp]; nu = [f for f in nu if f.start not in s.fp.values()]
        return n + s.pair_replace(ou, nu)   # moved functions: any leftover pairs with any leftover
    def pair_replace(s, A, B):
        cand = []
        for i, fo in enumerate(A):
            ta = s.O.tok(fo, False)
            for j, fn in enumerate(B):
                tb = s.N.tok(fn, False)
                if 2 * min(len(ta), len(tb)) < 0.5 * (len(ta) + len(tb)): continue
                sm = difflib.SequenceMatcher(None, ta, tb, autojunk=False)
                if sm.real_quick_ratio() < 0.5 or sm.quick_ratio() < 0.5: continue
                r = sm.ratio()
                if r >= 0.5: cand.append((r, i, j))
        used, n = set(), 0
        for r, i, j in sorted(cand, reverse=True):
            if i in used or ('b', j) in used: continue
            used.add(i); used.add(('b', j)); s.pair(A[i], B[j], 'order'); n += 1
        return n
    def blk(s, fo, strict):
        k = (fo.start, strict); r = s.bc.get(k)
        if r is None: r = s.bc[k] = blocks(s.O.tok(fo, strict), s.N.tok(s.N.fat[s.fp[fo.start]], strict))
        return r
    def vote(s):
        O, N = s.O, s.N; s.votes = collections.defaultdict(lambda: [0, 0]); s.relabel_all()
        for a, b in s.fp.items():
            fo, fn = O.fat[a], N.fat[b]; same = O.tok(fo, False) == N.tok(fn, False)
            for i, j, n in s.blk(fo, False):
                for k in range(n):
                    ao, an = fo.A[i + k], fn.A[j + k]; so, sn = fo.SL[i + k], fn.SL[j + k]
                    if ao is not None and an is not None and O.sec_of(ao) and N.sec_of(an) and O.sec_of(ao)[2] != '.text': s.votes[(ao, an)][0 if same else 1] += 1
                    if so is not None and sn is not None: s.votes[(so, sn)][0 if same else 1] += 1
        by, rb = collections.defaultdict(list), collections.defaultdict(list)
        for (a, b), c in s.votes.items(): by[a].append((sum(c), b)); rb[b].append((sum(c), a))
        s.best = {}   # old data addr -> (new, exact votes, changed votes, conflict)
        for a, l in by.items():
            l.sort(reverse=True); b = l[0][1]; c = s.votes[(a, b)]
            s.best[a] = (b, c[0], c[1], len(l) > 1 or len(rb[b]) > 1)
        k = 0
        for a, (b, c0, c1, bad) in sorted(s.best.items()):
            if bad or O.obj_at(a) and N.obj_at(b) and O.obj_at(a)[2] == N.obj_at(b)[2] and a - O.obj_at(a)[0] == b - N.obj_at(b)[0] or O.sec_of(a)[3] & 1 == 0 and (O.cstr(a) is not None or N.cstr(b) is not None): continue
            k += 1; O.dlab[a] = N.dlab[b] = f'D{k}'
        s.relabel_all()
    def same(s, fo):
        fn = s.N.fat[s.fp[fo.start]]; return s.O.tok(fo, True) == s.N.tok(fn, True) and fo.n == fn.n
    def status(s, fo):
        return 'unmatched' if fo.start not in s.fp else 'identical' if s.same(fo) else 'changed'
    # ---- translation
    def words(s, a, b):
        r = []
        for im, v in ((s.O, a), (s.N, b)):
            d = im.b.read(v, 4) if v is not None else b''
            r.append(f'{struct.unpack("<I", d)[0]:#010x}' if len(d) == 4 else None)
        return r
    def translate(s, a):
        r = dict(new=s.N.gp, method='gp', confidence='exact') if a == s.O.gp else dict(new=s.N.end, method='image-end', confidence='exact') if a == s.O.end else s._translate(a); r['old'] = a; r['sym'] = s.O.sym(a)
        r['old_word'], r['new_word'] = s.words(a, r.get('new')); r['new_sym'] = s.N.sym(r['new']) if r.get('new') else None
        return r
    def _translate(s, a, deep=True):
        O = s.O; sec = O.sec_of(a)
        if sec is None: return dict(confidence='non-address', method='outside sections', reason='not inside any section')
        if sec[2] in META: return dict(confidence='non-address', method='metadata', reason=f'inside {sec[2]}')
        if sec[2] == '.text': return s.tr_code(a)
        return s.tr_data(a, sec, deep)
    def tr_code(s, a):
        O, N = s.O, s.N; fo = O.func_at(a); st = s.status(fo)
        if a & 3 and st == 'unmatched': return dict(confidence='non-address', method='odd address', reason='unaligned address inside .text')
        if st == 'unmatched': return dict(confidence='unmapped', method='function', reason=f'no counterpart of {O.fname_of(fo)} in V2.3')
        fn = N.fat[s.fp[fo.start]]; how = s.meth[fo.start]; i = (a - fo.start) // 4; to, tn = O.tok(fo, True), N.tok(fn, True)
        if a & 3: return dict(confidence='non-address', method='odd address', reason='unaligned address inside .text')
        if st == 'identical':
            new = fn.start + 4 * i
            if i < len(to) and to[i] != tn[i]: return dict(confidence='unmapped', method=how, reason='self-check failed')
            return dict(new=new, method=how, confidence='exact' if new < fn.end else 'unmapped')
        if i >= len(to): return dict(confidence='unmapped', method=how, reason='padding of a changed function')
        for bi, bj, n in s.blk(fo, True):
            if bi <= i < bi + n:
                j = i - bi + bj
                if to[i] != tn[j]: break
                return dict(new=fn.start + 4 * j, method=how + '+align', confidence='changed-function', func=O.fname_of(fo), func_delta=(fn.n - fo.n) * 4)
        return dict(confidence='unmapped', method=how, reason=f'inside a changed block of {O.fname_of(fo)}')
    def tr_data(s, a, sec, deep=True):
        O, N = s.O, s.N; nm = sec[2]; v = s.best.get(a); o = O.obj_at(a)
        res = dict(confidence='unmapped', method='-', reason='no symbol, string or unique vote')
        vt = (v[0], 'exact' if v[1] else 'heuristic', 'xref-vote') if v and not v[3] else None
        if nm == '.got':
            ng = {n: x for x, n in N.b.got.items()}; g = O.b.got.get(a)
            if g in ng: return dict(new=ng[g], method='got-symbol', confidence='exact')
            c = O.u(a) if a + 4 <= sec[0] + sec[1] else 0   # a local slot: it holds a function or page address; the slot of the translated content is the one
            if c and not g and c & 3 == 0 and O.sec_of(c) and O.sec_of(c)[2] == '.text':
                r = s._translate(c, False)
                if r.get('confidence') in ('exact', 'changed-function'):
                    hits = [x for x in range(N.sec('.got')[0], N.sec('.got')[0] + N.sec('.got')[1], 4) if N.u(x) == r['new'] and x not in N.b.got]
                    if len(hits) == 1: return dict(new=hits[0], method='got-content', confidence='exact')
        elif nm == '.MIPS.stubs':
            base = sec[0]; ent = base + (a - base) // 16 * 16; ns = N.stubmap()
            if O.stub(ent) in ns: return dict(new=ns[O.stub(ent)] + a - ent, method='stub-symbol', confidence='exact')
            res = dict(confidence='unmapped', method='stub', reason='stub symbol not in V2.3')
        elif o and o[2] in N.oname:
            no = N.oname[o[2]]; new = no[0] + a - o[0]
            ok = o[1] == no[1] and (a - o[0] < no[1] or no[1] == 0)
            res = dict(new=new, method='symbol', confidence='exact' if ok else 'heuristic', reason=None if ok else f'object size {o[1]} -> {no[1]}')
            if vt and vt[0] != new: res.update(confidence='heuristic', reason=f'vote says {vt[0]:#x}')
            return res
        elif o: res = dict(confidence='unmapped', method='symbol', reason=f'object {o[2]} gone')
        if nm == '.rodata':
            rs, rz, _, _ = N.sec('.rodata'); d = N.b.read(rs, rz); os_ = O.sec('.rodata'); od = O.b.read(os_[0], os_[1]); i0 = a - os_[0]
            st = i0
            while st > 0 and i0 - st < 255 and od[st - 1] != 0: st -= 1   # the start of the string a is in
            if st < i0 and od[st:i0].isascii() and 0 < od.find(0, i0) - st < 300 and all(32 <= ch < 127 or ch in (9, 10, 13) for ch in od[st:od.find(0, i0)]):
                r = s.tr_data(os_[0] + st, sec, False)   # inside a string: the string's start, plus the offset
                if r.get('confidence') == 'exact' and r.get('new') is not None: return dict(new=r['new'] + i0 - st, method='string+offset', confidence='exact')
            c = O.cstr(a)
            if c is not None:
                hits = []; k = d.find(c + b'\0')
                while k >= 0: hits.append(k); k = d.find(c + b'\0', k + 1)
                if len(hits) > 1:   # the same text several times: the one whose neighbours (the strings before and after) are the same
                    def score(buf, at, ref, rat):
                        bk = 0
                        while bk < 48 and at - bk - 1 >= 0 and rat - bk - 1 >= 0 and buf[at - bk - 1] == ref[rat - bk - 1]: bk += 1
                        e1, e2 = at + len(c) + 1, rat + len(c) + 1; fw = 0
                        while fw < 48 and e1 + fw < len(buf) and e2 + fw < len(ref) and buf[e1 + fw] == ref[e2 + fw]: fw += 1
                        return bk + fw
                    sc = sorted(((score(d, h, od, i0), h) for h in hits), reverse=True)
                    if sc[0][0] >= 6 and sc[0][0] > sc[1][0]: hits = [sc[0][1]]
                if len(hits) == 1:
                    r = dict(new=rs + hits[0], method='string', confidence='exact')
                    if vt and vt[0] != r['new']: r.update(confidence='heuristic', reason=f'vote says {vt[0]:#x}')
                    return r
                res = dict(confidence='unmapped', method='string', reason=f'string occurs {len(hits)}x in V2.3')
            else:
                x = O.b.read(a, 16); k = d.find(x) if len(x) == 16 else -1
                if k >= 0 and d.find(x, k + 1) < 0 and not vt: res = dict(new=rs + k, method='bytes', confidence='heuristic', reason='16 unique bytes')
                else: res = dict(confidence='unmapped', method='-', reason='non-string read-only data without a unique match')
        if vt and vt[1] != 'exact' and nm in ('.bss', '.sbss', '.sdata', '.data') and s.shift_agrees(a, vt[0]): return dict(new=vt[0], method='xref-vote+neighbours', confidence='exact')
        if vt: return dict(new=vt[0], method=vt[2], confidence=vt[1], reason=None if vt[1] == 'exact' else 'votes only from changed functions')
        if res['confidence'] == 'unmapped' and v and v[3]: res['reason'] = 'conflicting votes'
        if res['confidence'] == 'unmapped' and deep and nm in ('.data.rel.ro', '.data'):
            r = s.content_slot(a, sec) or s.ptr_table(a, sec)
            if r: return r
        return res
    def shift_agrees(s, a, b):
        """Both neighbouring symbols of a (exact by name) moved by the same distance as a does."""
        O, N = s.O, s.N; i = bisect.bisect_right(O.oa, a) - 1; ds = []
        for j in (i, i + 1):
            if 0 <= j < len(O.objs) and O.objs[j][2] in N.oname: ds.append(N.oname[O.objs[j][2]][0] - O.objs[j][0])
        return len(ds) == 2 and ds[0] == ds[1] == b - a
    def content_slot(s, a, sec):
        """A word holding a pointer that maps exactly: the slot of the same section in V2.3 that holds the translated pointer, near where the neighbouring symbols moved."""
        O, N = s.O, s.N; c = O.u(a & ~3)
        if not (O.sec_of(c) and O.sec_of(c)[2] not in META and c > 0x1000): return None
        r = s._translate(c, False)
        if r.get('confidence') != 'exact' or r.get('new') is None: return None
        i = bisect.bisect_right(O.oa, a) - 1; deltas = []
        for j in (i, i + 1):
            if 0 <= j < len(O.objs) and O.objs[j][2] in N.oname: deltas.append(N.oname[O.objs[j][2]][0] - O.objs[j][0])
        if not deltas: return None
        ns = N.sec(sec[2]); d = N.b.read(ns[0], ns[1]); want = struct.pack('<I', r['new']); hits = []; k = d.find(want)
        while k >= 0:
            if k % 4 == 0: hits.append(ns[0] + k)
            k = d.find(want, k + 1)
        near = [h for h in hits if any(abs(h - (a & ~3) - dl) <= 0x40 for dl in deltas)]
        if len(near) == 1: return dict(new=near[0] + (a & 3), method='pointer-content', confidence='exact')
    def ptr_table(s, a, sec):
        """A word of a pointer table: the neighbouring words, pointers translated, found once in the same section of V2.3."""
        O, N = s.O, s.N; lo = max(sec[0], (a & ~3) - 8); hi = min(sec[0] + sec[1], (a & ~3) + 16); pat = []; np_ = 0
        for x in range(lo, hi, 4):
            w = O.u(x); sc = O.sec_of(w)
            if sc and sc[2] not in META and w > 0x1000:
                r = s._translate(w, False); ok = r.get('confidence') == 'exact' and r.get('new') is not None
                pat.append(r['new'] if ok else None); np_ += ok
            else: pat.append(w)
        if np_ < 2: return None
        ns = N.sec(sec[2]); d = N.b.read(ns[0], ns[1]); first = next(i for i, w in enumerate(pat) if w is not None); hits = []
        k = d.find(struct.pack('<I', pat[first]))
        while k >= 0 and len(hits) < 2:
            st = k - 4 * first
            if st >= 0 and st % 4 == 0 and st + 4 * len(pat) <= len(d) and all(w is None or struct.unpack_from('<I', d, st + 4 * i)[0] == w for i, w in enumerate(pat)): hits.append(st)
            k = d.find(struct.pack('<I', pat[first]), k + 1)
        if len(hits) == 1: return dict(new=ns[0] + hits[0] + (a - lo), method='pointer-table', confidence='heuristic', reason=f'{np_} translated pointers around it match once')

OLD_SHA = '29e23119bc2a0f153f3ea0ba942a39754d1aab0879c1040fae2269df8bd9b3f1'   # the stock V2.1 demo (before mod_space zeroes .pdr)
NEW_REL = 'rootfs/release/bin/demo'

def default_old():
    """The old demo: $STOCKMAP_OLD, else the V2.1 demo found by its SHA-256 (WORK/stock is the build input, the new one)."""
    import hashlib
    if os.environ.get('STOCKMAP_OLD'): return os.environ['STOCKMAP_OLD']
    for c in (os.path.join(getattr(paths, 'MAIN', paths.ROOT), 'work/stock', NEW_REL), os.path.join(paths.WORK, 'stock', NEW_REL)):
        if os.path.exists(c) and hashlib.sha256(open(c, 'rb').read()).hexdigest() == OLD_SHA: return c
    sys.exit('stockmap: the V2.1 demo (sha256 %s) was not found; pass --old or set STOCKMAP_OLD' % OLD_SHA[:16])

def default_new():
    """The new demo: the unpacked tree of the build's firmware input."""
    stock = paths.find_stock()
    if not stock: sys.exit('stockmap: the build input is not unpacked (run make setup or tools/build.py --tree-only); pass --new')
    return os.path.join(stock, NEW_REL)

def load_end(path):
    """The first address above an ELF's PT_LOAD segments."""
    from elftools.elf.elffile import ELFFile
    with open(path, 'rb') as f: return max(s['p_vaddr'] + s['p_memsz'] for s in ELFFile(f).iter_segments() if s['p_type'] == 'PT_LOAD')

def funcs(m, full):
    O, N = m.O, m.N; c = collections.Counter(); lines = []
    for n, a in sorted(O.fname.items(), key=lambda kv: kv[1]):
        if a not in O.fat: continue
        fo = O.fat[a]; st = m.status(fo)
        if st == 'unmatched': st = 'removed'
        elif n not in N.fname: st += ' (renamed)'
        c[st.split()[0]] += 1
        if st != 'identical': lines.append(f'{st:10s} {n} {O.fsize[n]:#x} -> {N.fsize.get(n, 0):#x} ({N.fsize.get(n, 0) - O.fsize[n]:+d})')
    for n in N.fname:
        if n not in O.fname: c['added'] += 1; lines.append(f'added      {n} {N.fsize[n]:#x}')
    print(f'; old $gp {O.gp:#x} ({O.gp_got:#x} from .got), new $gp {N.gp:#x} ({N.gp_got:#x} from .got); prologues: {dict(O.gps)} / {dict(N.gps)}')
    print(f'; {dict(c)}; static functions in old: {sum(1 for f in O.funcs if not f.names)}, paired: {sum(1 for f in O.funcs if not f.names and f.start in m.fp)}')
    if full or len(lines) < 60: print('\n'.join(lines))

# ---- scope: the repo's demo pins. Addresses of other binaries (hciplayer, bluealsa, uac2, wpa) are not translated.
FILES = ('tools/*.py', 'tools/*.txt', 'patch/*.c', 'patch/*.h', 'patch/*.inc', 'patch/link.ld', 'patch/rows.json', 'test/**/*.py')
SKIP_FILES = {   # whole files about another binary
    'tools/mod_player.py', 'tools/mod_bluealsa.py', 'tools/mod_wpa.py', 'tools/stockmap.py',   # hciplayer, bluealsa, wpa_supplicant (and this tool)
    'patch/peq_player.c', 'patch/xfade.c', 'patch/xfsrc.c', 'patch/xfsrc.h', 'patch/icy.c', 'patch/icy.h', 'patch/btstream.c',   # hciplayer (equalizer, crossfade, ICY tap), bluealsa
    'test/pod/bluealsa.py', 'test/pod/stereo.py', 'test/pod/mqa.py', 'test/pod/wpa.py'}
SKIP_LINES = {   # hciplayer lines inside tests that otherwise pin demo (line numbers: check them before a run)
    'test/pod/crossfade.py': [(28, 40), (1144, 1145), (1228, 1228)], 'test/pod/radio.py': [(2870, 2900)],
    'tools/pod.py': [(543, 549)], 'tools/pod_pins.py': [(1541, 1541)], 'tools/reach.py': [(20, 20)]}   # libcstl, libhardware2, a prose example
HI = 0xa11000   # above every address of both images: main() sets it from their PT_LOAD ends (this default: V2.1's)
TOK = re.compile(r'(?<![0-9a-zA-Z_])(0[xX])([0-9a-fA-F]+)([uUlL]*)(?![0-9a-zA-Z_])')
WORD_ROLE = re.compile(r'(?<![0-9a-zA-Z_])0x(3c1c[0-9a-f]{4})\W+0x(279c[0-9a-f]{4})\W+0x(0399e021)(?![0-9a-zA-Z_])')

def skipped(rel, n):
    return rel in SKIP_FILES or any(a <= n <= b for a, b in SKIP_LINES.get(rel, ()))

def scope():
    """[(rel path, [lines])] of the demo-pinning files, in order."""
    import glob
    fs = sorted({f for p in FILES for f in glob.glob(os.path.join(paths.ROOT, p), recursive=True)})
    return [(os.path.relpath(f, paths.ROOT), open(f, newline='', errors='surrogateescape').read().split('\n')) for f in fs if os.path.relpath(f, paths.ROOT) not in SKIP_FILES]

def table_of(l, tab):
    m = re.match(r'([A-Za-z_]\w*)\s*(?:=|,\s*\w+\s*=)|#define\s+(\w+)', l)
    return (m.group(1) or m.group(2)) if m else tab

def toks(l):
    """[(start, end, digits, value)] of the hex literals of a line."""
    return [(x.start(), x.end() - len(x.group(3)), x.group(2), int(x.group(2), 16)) for x in TOK.finditer(l)]

def is_addr(t): return 6 <= len(t[2]) <= 7 and 0x400000 <= t[3] < HI and t[3] & 0xfff != 0   # a round value is a page or a size in prose

NOT_DEMO_OWNED = {'tools/paths.py', 'tools/build.py', 'tools/doctor.py', 'tools/workflow.py', 'tools/mod_space.py', 'tools/mod_battery.py', 'tools/mod_font.py'}   # another change owns these; their literals are listed, not edited

def colour(rel, l, ts):
    """The line holds colours, not addresses: BGR(...) / RGB(...) calls and rows of 0x......u initialisers in C."""
    return rel.endswith(('.c', '.h')) and (re.search(r'\b(BGR|RGB)\(|_RGB\b', l) is not None or sum(1 for t in ts if len(t[2]) == 6 and l[t[1]:t[1] + 1] == 'u') >= 3)

def lits(sc=None):
    """{value: [(file, line, table)]}: every 6-7 digit hex literal in the demo address range (round page numbers excluded: they are prose)."""
    out = collections.defaultdict(list)
    for rel, ls in (sc or scope()):
        tab = None
        for n, l in enumerate(ls, 1):
            tab = table_of(l, tab)
            if skipped(rel, n) or colour(rel, l, toks(l)): continue
            for t in toks(l):
                if is_addr(t): out[t[3]].append((rel, n, tab))
    return out

def hook_syms(m):
    """{name: old address} of our FUNCTIONS and hook-site functions (best effort: imports tools/pod)."""
    r = {}
    try:
        import pod
        for k, v in pod.FUNCTIONS.items(): r[k] = v[2]
        for k in dir(pod):
            if k.endswith('_PROLOGUE') and isinstance(getattr(pod, k[:-9], None), int): r['hook:' + k[:-9]] = getattr(pod, k[:-9])
    except Exception as e: print('; pod import failed:', e, file=sys.stderr)
    return r

def inventory(m):
    L = lits(); res = {}; where = collections.defaultdict(list)
    for v in sorted(L):
        r = m.translate(v)
        if v & 0xfff == 0 and r['confidence'] != 'exact': r.update(confidence='round', method='page number', reason='a round value is a page or a size in prose, never translated')
        r['uses'] = [f'{f}:{n}' for f, n, _ in L[v]]; res[f'{v:#x}'] = r
        for f, n, t in L[v]: where[(f, t)].append(v)
    os.makedirs(OUT, exist_ok=True)
    json.dump({k: {a: b for a, b in v.items() if a != 'old'} for k, v in res.items()}, open(os.path.join(OUT, 'demo-map.json'), 'w'), indent=1)
    cnt = collections.Counter((r['confidence'], r['method']) for r in res.values()); tot = collections.Counter(r['confidence'] for r in res.values())
    o = ['# demo address map V2.1 -> V2.3 (tools/stockmap.py)\n', f'$gp old {m.O.gp:#x} (.got+0x7ff0 = {m.O.gp_got:#x}; {sum(m.O.gps.values())} prologues, {len(m.O.gps)} distinct value(s), {m.O.gp_odd} off-pattern)',
         f'$gp new {m.N.gp:#x} (.got+0x7ff0 = {m.N.gp_got:#x}; {sum(m.N.gps.values())} prologues, {len(m.N.gps)} distinct value(s), {m.N.gp_odd} off-pattern)\n',
         f'{len(res)} distinct literals in {sum(len(r["uses"]) for r in res.values())} uses (files of other binaries excluded: {", ".join(sorted(SKIP_FILES - {"tools/stockmap.py"}))}; lines {SKIP_LINES})\n', '## Stats\n', '| confidence | count |', '|---|---|']
    o += [f'| {c} | {n} |' for c, n in tot.most_common()] + ['', '| confidence | method | count |', '|---|---|---|']
    o += [f'| {c} | {me} | {n} |' for (c, me), n in sorted(cnt.items())]
    fst = collections.Counter(m.status(f) for f in m.O.funcs if f.n)
    o += ['', f'Functions with a body: {dict(fst)}', '']
    rs = collections.Counter(r.get('reason') for r in res.values() if r['confidence'] == 'unmapped')
    o += ['## Unmapped reasons\n'] + [f'- {n}x {rr}' for rr, n in rs.most_common()] + ['']
    for title, conf in (('Unmapped', 'unmapped'), ('Changed function (mapped inside an equal block)', 'changed-function'), ('Heuristic', 'heuristic')):
        o.append(f'## {title}\n')
        for (f, t), vs in sorted(where.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
            ls = [res[f'{v:#x}'] for v in sorted(set(vs)) if res[f'{v:#x}']['confidence'] == conf]
            if ls: o.append(f'- `{f}::{t}` ({len(ls)}): ' + ', '.join(f'{r["old"]:#x}={r["sym"]}' + (f'->{r["new"]:#x}' if r.get('new') else '') for r in ls))
        o.append('')
    o.append('## Our symbols whose bodies changed (FUNCTIONS, hook sites)\n')
    for n, a in sorted(hook_syms(m).items()):
        sec = m.O.sec_of(a)
        if not sec or sec[2] != '.text': continue
        fo = m.O.func_at(a); st = m.status(fo)
        if st != 'identical': o.append(f'- `{n}` {a:#x} ({m.O.fname_of(fo)}): {st}' + (f' -> {m.N.fat[m.fp[fo.start]].start:#x} ({m.meth[fo.start]}), words {fo.n} -> {m.N.fat[m.fp[fo.start]].n}' if st == 'changed' else ''))
    open(os.path.join(OUT, 'demo-map.md'), 'w').write('\n'.join(o) + '\n')
    print('\n'.join(o[:o.index('## Unmapped reasons\n')])); print(f'; wrote {OUT}/demo-map.json and demo-map.md')

# ---- apply
def eval_text(text, ns, rel='<module>'):
    """Add the module-level names of `text` that evaluate to plain values to ns."""
    try: tree = ast.parse(text)
    except SyntaxError: return ns
    for st in tree.body:
        if isinstance(st, ast.Assign):
            try: v = eval(compile(ast.Expression(st.value), rel, 'eval'), {}, ns)
            except Exception: continue
            if hasattr(v, '__next__'): continue
            for tg in st.targets:
                if isinstance(tg, ast.Name): ns[tg.id] = v
                elif isinstance(tg, ast.Tuple) and isinstance(v, tuple) and len(tg.elts) == len(v):
                    for e, x in zip(tg.elts, v):
                        if isinstance(e, ast.Name): ns[e.id] = x
    return ns

def mod_ns(rel, text, cache={}):
    """Module-level names of a python file that evaluate to plain values (ints, tuples, dicts ...), for the address expressions of pin tuples; `pod` and the pod_pins star import resolve too."""
    if rel in cache: return cache[rel]
    import types
    ns = {}
    if rel == 'tools/pod.py' or rel.startswith('test/'):
        base = mod_ns('tools/pod_pins.py', open(os.path.join(paths.ROOT, 'tools/pod_pins.py'), errors='surrogateescape').read())
        ns.update(base)
        if rel.startswith('test/'): ns['pod'] = types.SimpleNamespace(**{**base, **mod_ns('tools/pod.py', open(os.path.join(paths.ROOT, 'tools/pod.py'), errors='surrogateescape').read())})
    cache[rel] = ns
    return eval_text(text, ns, rel)

def ev(node, ns):
    try: v = eval(compile(ast.Expression(node), '<pin>', 'eval'), {}, ns)
    except Exception: return None
    return v if isinstance(v, int) and not isinstance(v, bool) else None

def word_sources(rel, text, ns):
    """{(line, col): old address} for the word literals a python file pins at an address: (address, word, ...) tuples, {address: word} dicts and (first address, what, (words ...)) runs."""
    out = {}
    try: tree = ast.parse(text)
    except SyntaxError: return out
    lines = text.split('\n'); par = {}
    for x in ast.walk(tree):
        for ch in ast.iter_child_nodes(x): par[ch] = x
    def addrs(e):
        """[address] of an address expression: its value, or its values over the first generator of an enclosing comprehension."""
        a = ev(e, ns)
        if a is not None: return [a]
        p = par.get(e)
        while p is not None and not isinstance(p, (ast.ListComp, ast.GeneratorExp, ast.SetComp)): p = par.get(p)
        if p is None: return []
        g = p.generators[0]
        try: seq = list(eval(compile(ast.Expression(g.iter), '<pin>', 'eval'), {}, ns))
        except Exception: return []
        out = []
        for it in seq:
            env = dict(ns)
            try:
                if isinstance(g.target, ast.Name): env[g.target.id] = it
                else:
                    for t, v in zip(g.target.elts, it): env[t.id] = v
                a = ev(e, env)
            except Exception: a = None
            if a is not None: out.append(a)
        return out
    def put(node, a):
        if a is not None and isinstance(node, ast.Constant) and isinstance(node.value, int) and not isinstance(node.value, bool):
            l = lines[node.lineno - 1]; c = len(l.encode('utf-8', 'surrogateescape')[:node.col_offset].decode('utf-8', 'surrogateescape'))
            if re.match(r'0[xX][0-9a-fA-F]{8}(?![0-9a-zA-Z_])', l[c:]): out[(node.lineno, c)] = a
    for nd in ast.walk(tree):
        if isinstance(nd, ast.Tuple) and len(nd.elts) >= 2:
            a = addrs(nd.elts[0])
            if not a or not all(0x400000 <= x < HI for x in a): continue
            a = a[0] if len(a) == 1 else a
            put(nd.elts[1], a)
            if len(nd.elts) >= 3 and isinstance(nd.elts[2], ast.Tuple):
                for i, w in enumerate(nd.elts[2].elts): put(w, a + 4 * i if isinstance(a, int) else None)
        elif isinstance(nd, ast.DictComp):
            for a in [addrs(nd.key)]:
                if a and all(0x400000 <= x < HI for x in a): put(nd.value, a[0] if len(a) == 1 else a)
        elif isinstance(nd, ast.Assign):   # NAME, NAME_WORDS = address, (words ...): the words of the code at NAME
            names = [t.id for t in nd.targets if isinstance(t, ast.Name)] + [e.id for t in nd.targets if isinstance(t, ast.Tuple) for e in t.elts if isinstance(e, ast.Name)]
            for nm in names:
                base = WORD_RUNS.get((rel, nm)) or (nm[:-6] if nm.endswith('_WORDS') else None)
                a0 = ns.get(base) if base else None
                if isinstance(a0, int) and 0x400000 <= a0 < HI:
                    tup = nd.value if isinstance(nd.value, ast.Tuple) and nm in [t.id for t in nd.targets if isinstance(t, ast.Name)] else (nd.value.elts[[e.id for t in nd.targets if isinstance(t, ast.Tuple) for e in t.elts].index(nm)] if isinstance(nd.value, ast.Tuple) and any(isinstance(t, ast.Tuple) for t in nd.targets) else None)
                    if isinstance(tup, ast.Tuple):
                        for i, w in enumerate(tup.elts): put(w, a0 + 4 * i)
        elif isinstance(nd, ast.Dict):
            for k, v in zip(nd.keys, nd.values):
                a = ev(k, ns) if k is not None else None
                if a is not None and 0x400000 <= a < HI: put(v, a)
    return out

WORD_RUNS = {('tools/savepower.py', 'STOCK_FUNC'): 'FUNC'}   # (file, name of a tuple of words): the name of the address they were read from

def comment_at(rel, l, c):
    if rel.endswith('.py'): return '#' in l[:c]
    if rel.endswith(('.c', '.h', '.inc', '.ld')): return '/*' in l[:c] or '//' in l[:c] or l.lstrip().startswith('*')
    return False

class Translator:
    def __init__(s, m):
        s.m = m; s.c = {}; s.tw = set(); O = m.O
        s.oldwords = set(struct.unpack('<%dI' % ((O.t1 - O.t0) // 4), O.b.read(O.t0, O.t1 - O.t0)))
    def addr(s, v, pinned=False):
        if (v, pinned) not in s.c:
            r = s.m.translate(v)
            if v & 0xfff == 0 and not pinned and r['confidence'] != 'exact': r.update(confidence='round', reason='a round value is a page or a size in prose, never translated')
            s.c[(v, pinned)] = r
        return s.c[(v, pinned)]
    def new(s, v):
        r = s.addr(v, True); return r['new'] if r['confidence'] in ('exact', 'changed-function') and r.get('new') is not None else None
    def word(s, a, w):
        """(new word, why not): the stock word at a, translated through a's counterpart."""
        ow, nw = s.m.words(a, None)[0], None
        if ow is None or int(ow, 16) != w: return None, f'the V2.1 word at {a:#x} is {ow}, not the pinned {w:#010x}'
        n = s.new(a)
        if n is None: r = s.addr(a, True); return None, f'{a:#x} is {r["confidence"]} ({r.get("reason")})'
        nw = s.m.words(None, n)[1]
        return (int(nw, 16), None) if nw else (None, f'no word at {n:#x}')

def fmt(old_digits, v, prefix='0x', suffix=''): return prefix + format(v, 'x').zfill(len(old_digits)) + suffix

def apply(m, write):
    if f'{m.O.gp:#x}' not in open(os.path.join(paths.ROOT, 'tools/pod.py')).read(): sys.exit('stockmap apply: tools/pod.py no longer names the V2.1 $gp; the tree is already translated (apply is not idempotent)')
    T = Translator(m); sc = scope(); gp0, gp1 = m.O.gp, m.N.gp; rep = collections.Counter(); res = []; edits = {}; log = []; changed_files = collections.Counter()
    for rel, ls in sc:
        text = '\n'.join(ls); isjs = rel.endswith('.json'); ws = word_sources(rel, text, mod_ns(rel, text)) if rel.endswith('.py') else {}
        tab = None; fe = collections.defaultdict(list); prev = []
        for n, l in enumerate(ls, 1):
            tab = table_of(l, tab)
            if skipped(rel, n): prev = []; continue
            ts = toks(l)
            if re.search(r"fromhex\(\s*'[0-9a-f ]{24,}", l): res.append(dict(kind='blob', file=rel, line=n, table=tab, old=0, why='machine code as a hex blob (stock code re-emitted or compared): regenerate from V2.3'))
            if colour(rel, l, ts): ts = [t for t in ts if len(t[2]) == 8]   # old addresses of this line, left to right, then up to 2 lines back (json)
            taken = set()
            for mt in WORD_ROLE.finditer(l):   # a PIC prologue triple: the function address is in the words
                hi, lo, ad = (int(x, 16) for x in mt.groups()); a = (gp0 - ((hi & 0xffff) << 16) - sx(lo & 0xffff)) & M
                if not m.O.t0 <= a < m.O.t1: continue   # another image's prologue (libcstl, a prose example)
                ow = [m.words(a + 4 * k, None)[0] for k in range(3)]
                if ow != [f'{x:#010x}' for x in (hi, lo, ad)]: res.append(dict(kind='word-mismatch', file=rel, line=n, table=tab, old=a, why='the prologue words are not those of the V2.1 function they point to')); continue
                nw = [T.word(a + 4 * k, (hi, lo, ad)[k]) for k in range(3)]
                if any(x[0] is None for x in nw): res.append(dict(kind='word-nosrc', file=rel, line=n, table=tab, old=a, why='prologue of an unmapped function: ' + nw[0][1])); continue
                for k, (x, _) in enumerate(nw):
                    st = mt.start(k + 1) - 2; en = mt.end(k + 1)   # include the 0x
                    if x != (hi, lo, ad)[k]: fe[n].append((st, en, '0x' + format(x, 'x').zfill(8), 'word', comment_at(rel, l, st)))
                    taken.add(st)
            for t in ts:
                st, en, dg, v = t
                if st in taken or not (6 <= len(dg) <= 7) and len(dg) != 8: continue
                if len(dg) == 8:   # a word: its address
                    a = ws.get((n, st))
                    if a is None:
                        cands = [(x[3]) for x in ts if is_addr(x) and x[0] < st]   # same line, the address left of the word
                        if isjs: cands = [x for pl in prev[-2:] for x in pl] + cands
                        ok = [c for c in cands[::-1] if m.words(c, None)[0] == f'{v:#010x}']
                        if ok:
                            sh = {T.word(c, v)[0] for c in ok}; a = ok[0] if len(sh) == 1 else None
                            if a is None: res.append(dict(kind='word-ambiguous', file=rel, line=n, table=tab, old=ok[0], why=f'{v:#010x}: several addresses on the line hold it with different new words'))
                    if a is None:
                        if v in T.oldwords and v >> 26 and v != 0xffffffff and not (v >> 26 == 9 and (v >> 21) & 31 == 0) and v != 0x03e00008 and (not rel.startswith('test/') or re.search(r'stock|demo|pin|prologue|jal|nop', l, re.I)): res.append(dict(kind='word-nosrc', file=rel, line=n, table=tab, old=v, why='stand-alone instruction word: no V2.1 address on its line or tuple to translate it through'))
                        continue
                    if isinstance(a, list):   # a comprehension's sites: one word for all, or none
                        rs = [T.word(x, v) for x in a]; ws_ = {x[0] for x in rs}
                        nw, why = (ws_.pop(), None) if len(ws_) == 1 and None not in ws_ else (None, next((x[1] for x in rs if x[0] is None), f'the {len(a)} sites of the comprehension translate to different words'))
                    else: nw, why = T.word(a, v)
                    if nw is None: res.append(dict(kind='word-mismatch' if 'not the pinned' in why else 'word-unmapped', file=rel, line=n, table=tab, old=a, why=why)); continue
                    if nw != v: fe[n].append((st, en, '0x' + format(nw, 'x').zfill(8), 'word', comment_at(rel, l, st)))
                    continue
                if not is_addr(t) and not (6 <= len(dg) <= 7 and 0x400000 <= v < HI and any(m.words(v, None)[0] == f'{x[3]:#010x}' for x in ts if len(x[2]) == 8)):   # a round address counts when its pinned word is on the line
                    if 6 <= len(dg) <= 7 and 0x400000 <= v < HI: res.append(dict(kind='round', file=rel, line=n, table=tab, old=v, why='a round value is a page or a size in prose'))
                    continue
                r = T.addr(v, True)
                if v == gp0: nv = gp1
                elif r['confidence'] in ('exact', 'changed-function'): nv = r['new']
                else:
                    res.append(dict(kind=r['confidence'], file=rel, line=n, table=tab, old=v, why=r.get('reason'), sym=r.get('sym'))); continue
                if nv != v: fe[n].append((st, en, fmt(dg, nv), 'changed' if r['confidence'] == 'changed-function' else 'addr', comment_at(rel, l, st)))
            prev.append([x[3] for x in ts if is_addr(x)])
        # bluetooth runs and other words on their own lines are covered by word_sources; apply the edits
        if fe and rel in NOT_DEMO_OWNED:
            for n, es in fe.items(): res += [dict(kind='not-owned', file=rel, line=n, table=None, old=ls[n - 1][st:en], why=f'would become {tx}') for st, en, tx, kind, cm in es]
            continue
        if fe:
            out = list(ls)
            for n, es in fe.items():
                l = out[n - 1]
                for st, en, tx, kind, cm in sorted(es, reverse=True): l = l[:st] + tx + l[en:]
                out[n - 1] = l
                for st, en, tx, kind, cm in es: rep[kind + ('-comment' if cm else '')] += 1; log.append((rel, n, ls[n - 1][st:en], tx, kind, cm))
            changed_files[rel] = sum(len(e) for e in fe.values()); edits[rel] = '\n'.join(out)
    for rel, txt in edits.items():
        if write: open(os.path.join(paths.ROOT, rel), 'w', newline='', errors='surrogateescape').write(txt)
    os.makedirs(OUT, exist_ok=True)
    json.dump(log, open(os.path.join(OUT, 'apply-edits.json'), 'w'))
    json.dump(res, open(os.path.join(OUT, 'apply-residual.json'), 'w'), indent=1, default=lambda x: f'{x:#x}')
    print(f'{"wrote" if write else "dry run:"} {sum(changed_files.values())} literals in {len(changed_files)} files: {dict(rep)}')
    print('residual records:', dict(collections.Counter(r['kind'] for r in res)))
    return changed_files, res

# ---- residual report
GROUP_ALIAS = {'cover': 'covercache', 'jpeg': 'covercache', 'lcl': 'libload', 'loadpl': 'shuffle', 'setmode': 'shuffle', 'tsdown': 'pulldown', 'usbpoll': 'pulldown', 'usbtake': 'pulldown', 'devvol': 'btsync', 'data': 'core', 'libc': 'core', 'functions': 'core', 'default': 'core', 'rec': 'core', 'row': 'rows', 'query': 'libquery', 'scan': 'libupdate', 'start': 'core', 'idle': 'bigcover'}

def group_of(rel, tab, stems):
    """The feature module a pin belongs to: the patch/test file stem, or the first word of the table / constant name when it names one."""
    base = os.path.basename(rel).rsplit('.', 1)[0]
    if rel.startswith(('patch/', 'test/pod/')) and base not in ('offsets', 'harness', 'shared', 'rows'): return base
    if rel == 'patch/rows.json' or base == 'rows': return 'rows'
    if rel.startswith('tools/mod_'): return base[4:]
    if rel in ('tools/pod_pins.py', 'tools/pod.py', 'patch/offsets.inc') or rel.startswith('test/'):
        toks_ = [t.lower() for t in re.split(r'_+', tab or '') if t and t.lower() not in ('pins', 'site', 'sites', 'prologue', 'words', 'stock')]
        toks_ = [GROUP_ALIAS.get(t, t) for t in toks_]
        for t in toks_:
            if t in stems: return t
        for t in toks_:
            c = [x for x in stems if x.startswith(t) and len(t) >= 4]
            if len(c) == 1: return c[0]
        return toks_[0] if toks_ and toks_[0] not in ('pins', 'site', 'sites') else (base if rel.startswith('test/') else 'core')
    return base

def dis_words(img, start, words):
    return [f'{start + 4 * i:#x}: {x.mnemonic} {x.op_str}'.rstrip() for i, x in enumerate(img.b.md.disasm(struct.pack('<%dI' % len(words), *words), start))]

def residual(m):
    """out/rebase-v23/residual.md from apply-residual.json / apply-edits.json (written by `apply`) and the images."""
    R = json.load(open(os.path.join(OUT, 'apply-residual.json'))); E = json.load(open(os.path.join(OUT, 'apply-edits.json')))
    root = paths.ROOT; stems = {os.path.basename(f).rsplit('.', 1)[0] for f in __import__('glob').glob(os.path.join(root, 'patch/*.c'))} | {os.path.basename(f)[:-3] for f in __import__('glob').glob(os.path.join(root, 'test/pod/*.py'))}
    def old_line(f, n):
        try: return subprocess.run(['git', '-C', root, 'show', f'HEAD:{f}'], capture_output=True, text=True, errors='replace').stdout.split('\n')[n - 1]
        except Exception: return ''
    import subprocess
    def num(x): return int(x, 16) if isinstance(x, str) and x.startswith('0x') else x
    o = ['# V2.1 -> V2.3 pin residual (tools/stockmap.py residual)\n']
    cnt = collections.Counter(r['kind'] for r in R); ed = collections.Counter(k for *_, k, cm in E)
    o += [f'Rewritten by `stockmap.py apply`: {len(E)} literals ({dict(ed)}) in {len({e[0] for e in E})} files. Left for people: {dict(cnt)}.',
          f'Excluded as other binaries (hciplayer, bluealsa, uac2, wpa): {", ".join(sorted(SKIP_FILES - {"tools/stockmap.py"}))}; lines {SKIP_LINES}.', '']
    # groups
    G = collections.defaultdict(lambda: collections.defaultdict(list))
    for r in R:
        G[group_of(r['file'], r.get('table'), stems)][r['kind']].append(r)
    funcs_ = changed_functions(m, E, R)
    FG = collections.defaultdict(list)
    for f in funcs_:
        us = sorted(f['users'] or {GROUP_ALIAS.get(f['group'], f['group'])}); f['text'][0] += f' (also used by: {", ".join(us[1:])})' if len(us) > 1 else ''
        FG[us[0]].append(f)
    kinds = ('unmapped', 'heuristic', 'word-unmapped', 'word-nosrc', 'blob')
    o += ['## Summary by feature module\n', '| module | ' + ' | '.join(kinds) + ' | changed functions |', '|---|' + '---|' * (len(kinds) + 1)]
    for g in sorted(set(G) | set(FG)):
        row = [len(G[g].get(k, [])) for k in kinds]
        if sum(row) or FG.get(g): o.append(f'| {g} | ' + ' | '.join(map(str, row)) + f' | {len(FG.get(g, []))} |')
    o.append('')
    # (a)
    o += ['## (a) Unmapped and heuristic addresses, by module and pin table\n', 'Heuristic ones were not rewritten (the candidate is shown). `word-unmapped` is a pinned word whose address is unmapped, so the word is stale too.\n']
    for g in sorted(G):
        items = [r for k in ('unmapped', 'heuristic', 'word-unmapped') for r in G[g].get(k, [])]
        if not items: continue
        o.append(f'### {g}\n')
        bt = collections.defaultdict(list)
        for r in items: bt[(r['file'], r.get('table'))].append(r)
        for (f, t), rs in sorted(bt.items(), key=lambda kv: (kv[0][0], str(kv[0][1]))):
            o.append(f'- `{f}` `{t}`')
            seen = set()
            for r in sorted(rs, key=lambda r: (r['line'], str(r['old']))):
                a = num(r['old']); key = (r['line'], a, r['kind'])
                if key in seen: continue
                seen.add(key); sym = m.O.sym(a) if isinstance(a, int) else '?'
                cand = ''
                if r['kind'] == 'heuristic': cand = ' candidate ' + (f'{m.translate(a).get("new", 0):#x}' if m.translate(a).get('new') else '-')
                o.append(f'  - {f}:{r["line"]} {a:#x} = {sym} [{r["kind"]}] {r.get("why") or ""}{cand}')
        o.append('')
    # (b)
    o += ['## (b) Our functions and hook sites whose bodies changed\n',
          'Equal word counts with a few differing words are mostly an address low half (`addiu`/`lw` immediate) the normaliser cannot resolve (a hi/lo pair split across basic blocks): those hunks are marked `imm-only`; look at them before trusting the pins around.\n']
    for g in sorted(FG):
        o.append(f'### {g}\n')
        for f in FG[g]: o += f['text']
    # (c)
    o += ['## (c) patch/offsets.inc lines derived from changed functions\n', 'Old offsets.inc (git HEAD) lines that name a changed function, or whose comment addresses lie in one, with what changed in that function.\n']
    allchg = changed_by_name(m)
    base = subprocess.run(['git', '-C', root, 'show', 'HEAD:patch/offsets.inc'], capture_output=True, text=True, errors='replace').stdout.split('\n')
    rows = []
    for n, l in enumerate(base, 1):
        hit = set()
        for w in re.findall(r'[A-Za-z_][A-Za-z_0-9]{3,}', l):
            if w in allchg: hit.add(w)
        for t in toks(l):
            if is_addr(t) and m.O.sec_of(t[3]) and m.O.sec_of(t[3])[2] == '.text':
                fo = m.O.func_at(t[3]); st = m.status(fo)
                if st != 'identical': hit.add(m.O.fname_of(fo))
        if hit: rows.append((n, l.strip()[:150], sorted(hit)))
    for n, l, h in rows: o.append(f'- offsets.inc:{n} `{l}` -> ' + '; '.join(f'{x}: {allchg.get(x, "changed")}' for x in h))
    o.append('')
    # (d)
    o += ['## (d) Stock functions gone from .dynsym\n']
    gone = [n for n in m.O.fname if n not in m.N.fname]
    for n in gone:
        users = subprocess.run(['grep', '-rlw', n, 'tools', 'patch', 'test', 'docs'], cwd=root, capture_output=True, text=True).stdout.split()
        o.append(f'- `{n}`: {"used in " + ", ".join(users) if users else "not referenced anywhere in tools/, patch/, test/ or docs/"}')
    o.append('')
    # (e)
    o += ['## (e) Stand-alone words, code blobs and derived values nobody translated\n']
    for k, title in (('word-nosrc', 'Instruction words with no address to translate them through (replacement words, displaced words, code re-emitted by tools)'), ('blob', 'Machine-code blobs (stock bytes the tool compares or re-emits)'), ('word-mismatch', 'Pinned words that were not the V2.1 word at their address'), ('word-ambiguous', 'Ambiguous words'), ('not-owned', 'Literals in files this change does not own'), ('non-address', 'Literals in the address range that are not addresses (colours, sizes)')):
        rs = [r for r in R if r['kind'] == k]
        if not rs: continue
        o += [f'### {title} ({len(rs)})\n']
        for r in sorted(rs, key=lambda r: (r['file'], r['line'])):
            old = num(r['old']); o.append(f'- {r["file"]}:{r["line"]} `{r.get("table")}` ' + (f'{old:#010x}' if isinstance(old, int) else str(old)) + (f' ({r["why"]})' if k not in ('word-nosrc', 'non-address') and r.get('why') else ''))
        o.append('')
    gpx = []
    for rel, ls in scope():
        for n, l in enumerate(ls, 1):
            if re.search(r'0x[0-9a-f]{2}0000 *[-+] *0x[0-9a-f]{3,4}\b', l) and not skipped(rel, n) and 'GP' in l.upper(): gpx.append(f'- {rel}:{n} `{l.strip()[:140]}`')
    if gpx: o += [f'### $gp derived by hand from a prologue ({len(gpx)}): the arithmetic must use the new prologue words\n'] + gpx + ['']
    rd = [r for r in R if r['kind'] == 'round']
    o += [f'### Round values left alone ({len(rd)}): pages and sizes in prose, e.g. `GOT page 0x750000`, `0xa10000 - 0x5476`', '']
    stale = collections.Counter()
    for rel, ls in scope():
        for n, l in enumerate(ls, 1):
            if skipped(rel, n): continue
            if re.search(r'0xa[01]0000 *[-+] *0x[0-9a-f]{3,4}\b', l): stale[rel] += 1
    o += ['Comments that quote an address as `page - offset` (the page rounded, the offset the low half) are not translated; their count per file: ' + (', '.join(f'{f} {n}' for f, n in sorted(stale.items())) or 'none'), '']
    open(os.path.join(OUT, 'residual.md'), 'w').write('\n'.join(o) + '\n'); print(f'wrote {OUT}/residual.md ({len(o)} lines)')

def changed_by_name(m):
    """{function name: 'changed (n -> m words) ...'} for every changed .dynsym function and static one we know by sub_ name."""
    out = {}
    for f in m.O.funcs:
        st = m.status(f)
        if st == 'identical' or not f.n: continue
        nm = m.O.fname_of(f)
        out[nm] = 'removed' if st == 'unmatched' else f'changed {f.n} -> {m.N.fat[m.fp[f.start]].n} words'
    return out

def changed_functions(m, E, R):
    """The FUNCTIONS and hook-site functions whose bodies changed, with their differing hunks and the pins near them."""
    import subprocess, pod
    root = paths.ROOT; out = []
    old = subprocess.run(['git', '-C', root, 'show', 'HEAD:tools/pod_pins.py'], capture_output=True, text=True, errors='replace').stdout
    oldpod = subprocess.run(['git', '-C', root, 'show', 'HEAD:tools/pod.py'], capture_output=True, text=True, errors='replace').stdout
    ns = eval_text(oldpod, eval_text(old, {}, 'pod_pins'), 'pod')
    syms = {}
    for n in pod.FUNCTIONS:
        if n in m.O.fname: syms[n] = ('FUNCTION', m.O.fname[n])
        else: syms[n] = ('FUNCTION', None)
    for k, v in list(ns.items()):
        if k.endswith('_PROLOGUE') and isinstance(ns.get(k[:-9]), int): syms['hook:' + k[:-9]] = ('HOOK', ns[k[:-9]])
    # pins near hunks: the old address of every literal rewritten (changed) or left (unmapped)
    near = collections.defaultdict(list)
    for f, n, o_, nw, k, cm in E:
        if k == 'changed' and re.fullmatch(r'0x[0-9a-fA-F]{6,7}', o_): near[int(o_, 16)].append(f'{f}:{n}')
    for r in R:
        if r['kind'] in ('unmapped', 'word-unmapped') and isinstance(num_(r['old']), int): near[num_(r['old'])].append(f'{r["file"]}:{r["line"]}')
    srcs = {os.path.basename(f)[:-2]: open(f, errors='replace').read() for f in __import__('glob').glob(os.path.join(root, 'patch/*.c'))}
    seen = set()
    for name, (kind, a) in sorted(syms.items()):
        if a is None or not m.O.sec_of(a) or m.O.sec_of(a)[2] != '.text': continue
        fo = m.O.func_at(a); st = m.status(fo)
        if st == 'identical' or fo.start in seen and kind == 'HOOK': continue
        seen.add(fo.start)
        us = {s for s, t in srcs.items() if re.search(r'\b' + re.escape(name.split(':')[-1]) + r'\b', t)} if kind == 'FUNCTION' else set()
        if kind == 'HOOK': us = {name.split(':')[1].split('_')[0].lower()}
        lines = [f'- `{name}` {fo.start:#x} {m.O.fname_of(fo)}: ' + ('REMOVED in V2.3' if st == 'unmatched' else f'-> {m.N.fat[m.fp[fo.start]].start:#x}, {fo.n} -> {m.N.fat[m.fp[fo.start]].n} words ({m.meth[fo.start]}); used by: {", ".join(sorted(us)) or "?"}')]
        if st != 'unmatched':
            fn = m.N.fat[m.fp[fo.start]]; to, tn = m.O.tok(fo, True), m.N.tok(fn, True)
            sm = difflib.SequenceMatcher(None, to, tn, autojunk=False); ops = [x for x in sm.get_opcodes() if x[0] != 'equal']
            for tag, i1, i2, j1, j2 in ops[:6]:
                ow, nw_ = fo.words[i1:i2], fn.words[j1:j2]; imm = len(ow) == len(nw_) and all(a_ >> 16 == b_ >> 16 for a_, b_ in zip(ow, nw_))
                nb = sorted({x for a_ in range(fo.start + 4 * max(0, i1 - 3), fo.start + 4 * (i2 + 3), 4) for x in near.get(a_, ())})
                lines.append(f'  - hunk old [{i1}:{i2}] new [{j1}:{j2}]' + (' imm-only' if imm else '') + (f'; pins near it: {", ".join(nb[:6])}' if nb else ''))
                for t_, w_, img, st_ in (('old', ow[:6], m.O, fo.start + 4 * i1), ('new', nw_[:6], m.N, fn.start + 4 * j1)):
                    if w_: lines += [f'      {t_} {d}' for d in dis_words(img, st_, list(w_))] + ([f'      {t_} ... {(i2 - i1 if t_ == "old" else j2 - j1) - 6} more'] if (i2 - i1 if t_ == 'old' else j2 - j1) > 6 else [])
            if len(ops) > 6: lines.append(f'  - ... {len(ops) - 6} more hunks')
            ucal = [t for t in to if isinstance(t, tuple) and t[0] in ('j', 'bal') and isinstance(t[-1], tuple) and t[-1][:2] == ('C', '?')]
            if ucal: lines.append(f'  - calls {len(ucal)} static function(s) with no V2.3 counterpart (their targets cannot be translated)')
        out.append(dict(name=name, kind=kind, users=us, group=name.split(':')[-1].lower().split('_')[0], text=lines))
    return out

def num_(x): return int(x, 16) if isinstance(x, str) and x.startswith('0x') else x

# ---- verify
PIN_MODULES = ('pod', 'pod_pins', 'timezones', 'coex', 'savepower', 'themeoff', 'plorder', 'autotime', 'mod_lockscreen', 'mod_nowplaying', 'mod_lists', 'mod_overlays', 'mod_pulldown', 'mod_wallpaper', 'stb_raster', 'statusbar', 'pcregion', 'pod_pages', 'pod_ui', 'pod_plcover', 'pod_i18n')

def pin_pairs(v, depth=0):
    """(address, word) of every pin-shaped value: a tuple (int, int, ...) in demo's range, or a sequence / dict of them; also a (first, what, (words...)) run."""
    out = []
    if isinstance(v, dict):
        for k, x in v.items():
            if isinstance(k, int) and isinstance(x, int) and not isinstance(x, bool) and 0x400000 <= k < HI: out.append((k, x))
    elif isinstance(v, (tuple, list)) and depth < 3:
        if len(v) >= 2 and all(isinstance(x, int) and not isinstance(x, bool) for x in v[:2]) and 0x400000 <= v[0] < HI and (v[1] > HI and v[1] >> 24 or len(v) >= 3 and isinstance(v[2], str)): out.append((v[0], v[1]))   # (addr, word, 'what'): any word, nop / move / movz included; a bare (addr, size) or (call, load) pair is no pin
        elif len(v) >= 2 and isinstance(v[0], int) and not isinstance(v[0], bool) and 0x400000 <= v[0] < HI and isinstance(v[1], bytes): out.append((v[0], v[1]))   # (addr, stock bytes, ...)
        elif len(v) == 3 and isinstance(v[0], int) and 0x400000 <= v[0] < HI and isinstance(v[2], tuple) and v[2] and all(isinstance(x, int) for x in v[2]): out += [(v[0] + 4 * i, x) for i, x in enumerate(v[2])]
        else:
            for x in v: out += pin_pairs(x, depth + 1)
    return out

def verify(newp):
    """Every pin of the repo against the V2.3 demo: (address, word) tables, hook prologues and $gp, FUNCTIONS / DATA symbols, LIBC slots, patch/rows.json."""
    import importlib
    sys.path.insert(0, os.path.join(paths.ROOT, 'tools')); b = disasm.Bin(newp); b.gp = disasm.gp_of(b)
    word = lambda a: struct.unpack('<I', b.read(a, 4))[0] if len(b.read(a, 4)) == 4 else None
    fails = collections.defaultdict(list); checked = collections.Counter(); seen = set()
    def fail(t, msg): fails[t].append(msg)
    mods = {}
    for n in PIN_MODULES:
        try: mods[n] = importlib.import_module(n)
        except Exception as e: fail('import', f'{n}: {type(e).__name__}: {e}')
    pod = mods.get('pod')
    for mn, mod in mods.items():
        for name in sorted(dir(mod)):
            v = getattr(mod, name)
            if name.startswith('__') or isinstance(v, type(sys)) or callable(v) and not isinstance(v, (tuple, list, dict)): continue
            if mn == 'pod' and hasattr(mods.get('pod_pins'), name) and getattr(mods['pod_pins'], name) is v: continue   # the star import
            try: ps = pin_pairs(v)
            except Exception: continue
            for a, w in ps:
                if (mn, name, a, w) in seen: continue
                seen.add((mn, name, a, w)); checked[f'{mn}.{name}'] += 1
                if isinstance(w, bytes):
                    g = b.read(a, len(w))
                    if g != w: fail(f'{mn}.{name}', f'{a:#x}: demo V2.3 has {g!r}, pinned {w!r}')
                    continue
                g = word(a)
                if g != w: fail(f'{mn}.{name}', f'{a:#x}: demo V2.3 has {g if g is None else format(g, "#010x")}, pinned {w:#010x}')
    # hook prologues and $gp
    gp = b.gp
    for mn, mod in mods.items():
        for name in dir(mod):
            if not name.endswith('_PROLOGUE'): continue
            pro = getattr(mod, name); base = name[:-9]; a = getattr(mod, base, None)
            if not (isinstance(pro, tuple) and len(pro) == 3 and isinstance(a, int)): continue
            if (mn, name) in seen: continue
            seen.add((mn, name)); checked['hook prologues'] += 1; got = tuple(word(a + 4 * i) for i in range(3))
            if got != pro: fail('hook prologues', f'{mn}.{name} at {a:#x}: demo V2.3 has {tuple(format(x, "#010x") if x is not None else None for x in got)}, pinned {tuple(format(x, "#010x") for x in pro)}')
            low = pro[1] & 0xffff; calc = ((pro[0] & 0xffff) << 16) + (low if low < 0x8000 else low - 0x10000) + a
            if calc != gp: fail('hook prologues', f'{mn}.{name}: the prologue computes $gp {calc:#x}, demo V2.3 has {gp:#x}')
    if pod:
        checked['$gp'] += 1
        if pod.GP != gp: fail('$gp', f'pod.GP {pod.GP:#x} != demo V2.3 {gp:#x}')
        for mn in ('mod_lockscreen',):
            if hasattr(mods.get(mn), 'GP') and mods[mn].GP != gp: fail('$gp', f'{mn}.GP {mods[mn].GP:#x} != {gp:#x}')
        for at, cases in getattr(pod, 'LCL_TABLES', ()):   # jump tables: word + $gp is the case address
            for i, c in enumerate(cases):
                checked['LCL_TABLES'] += 1; g = word(at + 4 * i)
                if g is None or (g + gp) & 0xffffffff != c: fail('LCL_TABLES', f'{at + 4 * i:#x}: demo V2.3 has {g if g is None else format((g + gp) & 0xffffffff, "#x")}, pinned {c:#x}')
        syms = {n: v[0] for n, v in b.syms.items()}
        for name, (ret, args, a) in pod.FUNCTIONS.items():
            checked['FUNCTIONS'] += 1
            if syms.get(name) != a: fail('FUNCTIONS', f'{name}: pinned {a:#x}, .dynsym {syms.get(name) if syms.get(name) is None else format(syms.get(name), "#x")}')
        for name, (a, sym) in pod.DATA.items():
            checked['DATA'] += 1
            if sym is not None and syms.get(sym) != a: fail('DATA', f'{name} ({sym}): pinned {a:#x}, .dynsym {syms.get(sym) if syms.get(sym) is None else format(syms.get(sym), "#x")}')
            sec = next((x for x in b.elf.iter_sections() if x['sh_flags'] & 2 and x['sh_addr'] <= a < x['sh_addr'] + x['sh_size']), None)
            if sec is None: fail('DATA', f'{name}: {a:#x} is in no section of demo V2.3')
        try:
            slots = pod.got_slots(newp, pod.LIBC); checked['LIBC'] += len(pod.LIBC)
            for nm, sl in slots.items():
                if b.got.get(sl) != nm: fail('LIBC', f'{nm}: slot {sl:#x} holds {b.got.get(sl)}')
        except Exception as e: fail('LIBC', str(e))
        if b.syms.get('g_scroll_view_vtable', (None,))[0] != pod.SCROLL_VTABLE: fail('DATA', f'g_scroll_view_vtable moved: {b.syms.get("g_scroll_view_vtable")}')
    # patch/rows.json
    try:
        rj = json.load(open(os.path.join(paths.ROOT, 'patch/rows.json')))
        def walk(x):
            if isinstance(x, list):
                if len(x) >= 2 and all(isinstance(y, str) and y.startswith('0x') for y in x[:2]):
                    checked['rows.json'] += 1; a, w = int(x[0], 16), int(x[1], 16)
                    if word(a) != w: fail('rows.json', f'{a:#x}: demo V2.3 has {word(a)}, pinned {w:#010x} ({x[2] if len(x) > 2 else ""})')
                else: [walk(y) for y in x]
            elif isinstance(x, dict): [walk(y) for y in x.values()]
        walk(rj)
    except Exception as e: fail('rows.json', f'{type(e).__name__}: {e}')
    tot = sum(checked.values()); nf = sum(len(v) for v in fails.values())
    print(f'verify: {tot} checks in {len(checked)} tables against {newp}: {tot - nf} pass, {nf} fail')
    for t in sorted(fails):
        print(f'\n[{t}] {len(fails[t])} of {checked.get(t, "?")} fail')
        for x in fails[t][:40]: print('  ' + x)
        if len(fails[t]) > 40: print(f'  ... {len(fails[t]) - 40} more')
    os.makedirs(OUT, exist_ok=True)
    json.dump({t: v for t, v in fails.items()}, open(os.path.join(OUT, 'verify.json'), 'w'), indent=1)
    sys.exit(1 if nf else 0)

def main():
    global HI
    a = sys.argv[1:]; op = np = None
    while len(a) > 1 and a[0] in ('--old', '--new'): op, np = (a[1], np) if a[0] == '--old' else (op, a[1]); a = a[2:]
    if not a or a[0] not in ('map', 'funcs', 'inventory', 'apply', 'verify', 'residual'): sys.exit(__doc__)
    np = np or default_new()
    if a[0] == 'verify': HI = load_end(np); return verify(np)
    op = op or default_old(); HI = max(load_end(op), load_end(np))
    m = Map(op, np)
    if a[0] == 'map':
        for x in a[1:]:
            r = m.translate(int(x, 0)); nw = f'{r["new"]:#x}' if r.get('new') else '-'
            print(f'{r["old"]:#x} -> {nw:10s} {r["confidence"]:16s} {r["method"]:14s} {r["old_word"]} -> {r["new_word"]}  {r["sym"]} -> {r["new_sym"]}' + (f'  [{r["reason"]}]' if r.get('reason') else ''))
    elif a[0] == 'funcs': funcs(m, '-a' in a)
    elif a[0] == 'apply': apply(m, '--write' in a)
    elif a[0] == 'residual': residual(m)
    else: inventory(m)

if __name__ == '__main__': main()
