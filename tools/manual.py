#!/usr/bin/env python3
"""Build the user manual PDF (out/manual/M1Plus-Music-User-Guide.pdf) from docs/manual/chapters/.

  uv run python -I tools/manual.py [--build latest|DIR] [--out PDF] [--html]

Each file in docs/manual/chapters/ (sorted by name, e.g. 01-getting-started.md) is one chapter: its `#`
heading is the chapter opener and its `##` headings are the blue section heads and Contents entries.
A line `<!-- shots: NAME[:Label], ... | Caption -->` places a row of screen pictures. Each NAME resolves to:
  1. docs/manual/shots/NAME.png (a committed device screenshot),
  2. out/manual/shots/NAME.png, the mock tools/preview/preview_manual.py draws (redrawn first with --build), or
  3. a styled 2:3 device placeholder card (so missing captures never block the build).
A line `<!-- callouts: NAME | Label [-> target.md#section] @ x,y[,b|t] | ... -->` draws a single screen with
labelled leader lines ending in a dot at x,y (put it on an icon or an edge, not on text): beside the screen on
its point's side, or in a row under (b) or over (t) it; labels with `-> target` become clickable internal PDF links.
Images are JPEG-compressed before embedding so a richly illustrated manual stays compact.
Layout and type: docs/manual/manual.css (WeasyPrint: Contents page numbers, running chapter footers).
"""
import argparse, html, os, re, subprocess, sys, tempfile
from pathlib import Path
from PIL import Image
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build

ROOT = Path(build.ROOT)
DOCS = ROOT / 'docs'
MANUAL = DOCS / 'manual'
CHAPTERS_DIR = MANUAL / 'chapters'
REPO = 'https://github.com/imfing/m1plus-music/blob/main/docs/'
MOCKS = ROOT / 'out/manual/shots'   # tools/preview/preview_manual.py's output (gitignored)


# The print face: Adobe's Source Sans 3 (SIL OFL), the free humanist sans closest to the Myriad of the player
# guides, from its pinned release zip (downloaded once into work/manual/, read in place).
FONT_URL = 'https://github.com/adobe-fonts/source-sans/releases/download/3.052R/TTF-source-sans-3.052R.zip'
FONT_SHA = '1b0dd1ec44b39f1dd98bbd153a1a3815f083639874ddee02c842bd601bad3d21'
FACES = ((400, 'normal', 'Regular'), (400, 'italic', 'It'), (500, 'normal', 'Medium'), (600, 'normal', 'Semibold'),
         (600, 'italic', 'SemiboldIt'), (700, 'normal', 'Bold'))


def fonts(tmp):
    """@font-face rules for FACES (family "Source Sans 3")."""
    import urllib.request, zipfile
    from modlib import sha256
    z = ROOT / 'work/manual' / FONT_URL.rsplit('/', 1)[1]
    if not z.is_file():
        z.parent.mkdir(parents=True, exist_ok=True)
        urllib.request.urlretrieve(FONT_URL, z.with_suffix('.part')); z.with_suffix('.part').rename(z)
    if sha256(z.read_bytes()) != FONT_SHA: raise SystemExit(f'{z}: not the pinned Source Sans 3 release; delete it')
    rules = []
    with zipfile.ZipFile(z) as zf:
        for weight, style, name in FACES:
            dst = Path(tmp) / f'SourceSans3-{name}.ttf'; dst.write_bytes(zf.read(f'TTF/SourceSans3-{name}.ttf'))
            rules.append(f'@font-face {{ font-family: "Source Sans 3"; font-weight: {weight}; font-style: {style}; src: url("{dst.as_uri()}"); }}')
    return '\n'.join(rules)


def wordmark():
    """The "M1+" of assets/boot-logo.svg as an inline SVG in the text colour, the cover's mark."""
    svg = (ROOT / 'assets/boot-logo.svg').read_text()
    paths = ''.join(re.findall(r'<path d="[^"]+"\s*/?>', svg)).replace('/>', '>').replace('>', '/>')
    return f'<svg class="mark" viewBox="104 168 164 80"><g fill="#231F20">{paths}</g></svg>'


def resolve_target(target, chapter_map, current_cid):
    """Turn `04-browse-your-music.md#cover-flow` or `#section` into an internal PDF anchor `#cN-slug`."""
    if not target: return None
    if target.startswith('#'):
        return f'#{current_cid}-{slug(target[1:])}' if current_cid else target
    base, _, frag = target.partition('#')
    if base in chapter_map:
        cid = chapter_map[base]
        return f'#{cid}-{slug(frag)}' if frag else f'#{cid}'
    return f'{REPO}{target}'


SCREEN = 1.9        # inches: a callout figure's screen width
FIG_W = 5.75        # inches: the text column (docs/manual/manual.css @page)
CHAR = 9.4          # screen pixels: an 8 pt label character, roughly


def spread(xs, widths):
    """Centres for labels in one row, as near their points xs (sorted) as they can be without overlapping:
    overlapping neighbours merge into a block centred on their points' mean."""
    blocks = []   # [sum of desired offsets, n, total width, first index]
    for i, (x, wd) in enumerate(zip(xs, widths)):
        blocks.append([x - wd / 2, 1, wd, i])
        while len(blocks) > 1:
            a, b = blocks[-2], blocks[-1]
            if a[0] / a[1] + a[2] <= b[0] / b[1]: break
            # merge: b's desired left edges, shifted back by a's width, join a's
            blocks[-2:] = [[a[0] + b[0] - b[1] * a[2], a[1] + b[1], a[2] + b[2], a[3]]]
    out = []
    for s, n, _, i in blocks:
        left = s / n
        for wd in widths[i:i + n]:
            out.append(left + wd / 2); left += wd
    return out


CALLOUT_SIZE = {'home-shelf': (320, 660), 'control-center': (320, 344), 'now-playing': (320, 480), 'settings': (320, 450)}
def callouts(name, src, spec, chapter_map, current_cid):
    """One screen (capture, preview or placeholder) with labelled leader lines. `Label [-> target] @ x,y[,b]`:
    the label goes on the side its point is on, nudged apart from neighbours; optional `-> target` makes the
    label a clickable PDF link."""
    w, h = Image.open(src).size if src is not None else CALLOUT_SIZE.get(name, (320, 480))
    px = FIG_W * w / SCREEN   # the figure's width in screen pixels
    x0 = (px - w) / 2; gap, step, stub, drop = 22, 20, 8, 16
    items = []
    for part in spec:
        head, _, at = part.rpartition('@')
        label, _, target = head.partition('->')
        x, y, *flag = (v.strip() for v in at.split(','))
        href = resolve_target(target.strip(), chapter_map, current_cid)
        side = flag[0] if flag else 'l' if float(x) < w / 2 else 'r'
        items.append([label.strip(), float(x), float(y), side, href])
    for side in 'lr':
        last = -99
        for it in sorted((it for it in items if it[3] == side), key=lambda it: it[2]):
            it.append(max(it[2], last + step)); last = it[5]
    for side in 'bt':   # one row of labels under / over the screen, spread apart around their points
        row = sorted((it for it in items if it[3] == side), key=lambda it: it[1])
        for it, cx in zip(row, spread([it[1] for it in row], [len(it[0]) * CHAR + 16 for it in row])):
            it.append(cx)
    oy = stub + drop + 24 if any(it[3] == 't' for it in items) else 0   # room over the screen for top labels
    H = oy + h + (stub + drop + 24 if any(it[3] == 'b' for it in items) else 0)
    top = lambda y: f'top: {y / H * 100:.2f}%'
    def fmt_label(text, href):
        esc = html.escape(text)
        return f'<a class="colink" href="{href}">{esc}</a>' if href else esc
    lines, labels = [], []
    inner = '#fff' if src is not None else '#9AA5AD'
    def leader(pts, n_in):
        """The first n_in points lie on the screen (light), the rest on the page (ink); a dot marks the target."""
        p = lambda ps: ' '.join(f'{x:.1f},{y:.1f}' for x, y in ps)
        (tx, ty) = pts[0]
        return (f'<polyline points="{p(pts[:n_in])}" stroke="{inner}" /><polyline points="{p(pts[n_in - 1:])}" stroke="#231F20" />'
                f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="2.2" fill="{inner}" stroke="none" />')
    for label, x, y, side, href, cx in (it for it in items if it[3] in 'bt'):
        sx, d = x0 + x, 1 if side == 'b' else -1
        e = oy + (h if side == 'b' else 0)
        lines.append(leader([(sx, oy + y), (sx, e), (sx, e + d * stub), (x0 + cx, e + d * (stub + drop - 4)), (x0 + cx, e + d * (stub + drop))], 2))
        ly = e + d * (stub + drop + 12)
        labels.append(f'<span class="co b" style="left: {(x0 + cx - 80) / px * 100:.2f}%; width: {160 / px * 100:.2f}%; {top(ly)}">{fmt_label(label, href)}</span>')
    for label, x, y, side, href, ly in (it for it in items if it[3] in 'lr'):
        edge = x0 - 6 if side == 'l' else x0 + w + 6
        end = edge - gap if side == 'l' else edge + gap
        ix = x0 if side == 'l' else x0 + w
        lines.append(leader([(x0 + x, oy + y), (ix, oy + y), (edge, oy + y), (end, oy + ly)], 2))
        pos = f'right: {(px - end + 4) / px * 100:.2f}%' if side == 'l' else f'left: {(end + 4) / px * 100:.2f}%'
        labels.append(f'<span class="co {side}" style="{pos}; {top(oy + ly)}">{fmt_label(label, href)}</span>')
    if src is not None:
        screen = f'<img src="{src.as_uri()}" style="left: {x0 / px * 100:.2f}%; top: {oy / H * 100:.2f}%; width: {w / px * 100:.2f}%" alt="">'
    else:
        title = name.replace('-', ' ').title()
        screen = (f'<div class="placeholder co-ph" style="left: {x0 / px * 100:.2f}%; top: {oy / H * 100:.2f}%; width: {w / px * 100:.2f}%; height: {h / H * 100:.2f}%">'
                  f'<span class="ph-badge">SCREENSHOT</span>'
                  f'<span class="ph-title">{html.escape(title)}</span>'
                  f'<span class="ph-file">{html.escape(name)}.png</span></div>')
    return (f'<figure class="callouts" style="height: {H * SCREEN / w:.3f}in">'
            f'{screen}'
            f'<svg viewBox="0 0 {px:.0f} {H}" preserveAspectRatio="none"><g fill="none" stroke-width="1.1">{"".join(lines)}</g></svg>{"".join(labels)}</figure>')


def placeholder_html(name, label):
    """A styled 2:3 device-screen placeholder box when neither a capture nor a preview exists."""
    title = label or name.replace('-', ' ').title()
    return (f'<span class="placeholder">'
            f'<span class="ph-badge">SCREENSHOT</span>'
            f'<span class="ph-title">{html.escape(title)}</span>'
            f'<span class="ph-file">{html.escape(name)}.png</span>'
            f'</span>')


class Shots:
    """Resolves a shot name to an optimized JPEG: a committed capture, else a mock, else None (placeholder)."""
    def __init__(self, tmp):
        self.tmp, self.encoded, self.used = Path(tmp), {}, {}

    def get(self, name, allow_placeholder=True):
        if name in self.encoded:
            return self.encoded[name]
        for kind, src in (('capture', MANUAL / 'shots' / f'{name}.png'), ('capture', MANUAL / 'shots' / f'{name}.jpg'), ('mock', MOCKS / f'{name}.png')):
            if src.is_file(): break
        else:
            if not allow_placeholder:
                raise SystemExit(f'manual: no capture docs/manual/shots/{name}.png and no mock for "{name}"')
            self.used[name] = 'placeholder'; return None
        self.used[name] = kind
        dst = self.tmp / f'img-{name}.jpg'
        Image.open(src).convert('RGB').save(dst, format='JPEG', quality=88, optimize=True, subsampling=0)
        self.encoded[name] = dst
        return dst


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')


def to_html(md_text, shots, chapter_map, current_cid):
    """Markdown to HTML: shot rows, callouts, internal chapter links and GitHub links for external docs."""
    import markdown
    def row(m):
        names_part, _, caption = m[1].partition('|')
        items = []
        for entry in names_part.split(','):
            entry = entry.strip()
            if not entry: continue
            name, _, label = entry.partition(':')
            name, label = name.strip(), label.strip()
            src = shots.get(name, allow_placeholder=True)
            if src is None:
                items.append(placeholder_html(name, label))
            else:
                w, h = Image.open(src).size
                cls = ' class="wide"' if w > h * 1.15 else ''
                items.append(f'<img{cls} src="{src.as_uri()}" alt="">')
        cap = f'<figcaption>{html.escape(caption.strip())}</figcaption>' if caption.strip() else ''
        return f'\n<figure class="shots">{"".join(items)}{cap}</figure>\n'
    md_text = re.sub(r'<!--\s*shots:\s*(.*?)\s*-->', row, md_text)
    def co(m):
        parts = m[1].split('|')
        name = parts[0].strip()
        src = shots.get(name, allow_placeholder=True)
        return '\n' + callouts(name, src, parts[1:], chapter_map, current_cid) + '\n'
    md_text = re.sub(r'<!--\s*callouts:\s*(.*?)\s*-->', co, md_text, flags=re.S)
    body = markdown.markdown(md_text, extensions=['tables', 'sane_lists', 'attr_list', 'fenced_code'])
    def rewrite_href(m):
        href = m[1]
        if href.startswith('#'):
            tgt = f'#{current_cid}-{slug(href[1:])}' if current_cid and not re.match(r'#c\d+', href) else href
            return f'<a class="xref" href="{tgt}"'
        base, _, frag = href.partition('#')
        if base in chapter_map:
            cid = chapter_map[base]
            tgt = f'#{cid}-{slug(frag)}' if frag else f'#{cid}'
            return f'<a class="xref" href="{tgt}"'
        return f'<a href="{REPO}{href}"'
    body = re.sub(r'<a href="(?!https?:)([^"]+)"', rewrite_href, body)
    body = re.sub(r'<p><img [^>]*src="screenshots/[^"]+"[^>]*></p>\s*<p><em>From left:[^<]*</em></p>', '', body)
    return body


def load_chapters():
    """Load chapters from docs/manual/chapters/*.md (one chapter per file, `#` title, `##` sections),
    or fall back to docs/guide.md (`##` chapters, `###` sections) if no chapters directory exists."""
    if CHAPTERS_DIR.is_dir():
        files = sorted(CHAPTERS_DIR.glob('*.md'))
        if files:
            out = []
            for f in files:
                text = f.read_text()
                m = re.match(r'^# (.+)$', text, flags=re.M)
                title = m[1].strip() if m else f.stem
                body = re.sub(r'^# .+\n?', '', text, count=1, flags=re.M)
                body = re.sub(r'^(#{2,5}) ', lambda hm: '#' + hm[1] + ' ', body, flags=re.M)
                out.append((f.name, title, body))
            return out
    md_text = (DOCS / 'guide.md').read_text()
    parts = re.split(r'^## (.+)$', md_text, flags=re.M)
    return [(None, title, body) for title, body in zip(parts[1::2], parts[2::2])]


def document(shots):
    """Cover, Contents (page numbers on the left), then the chapters: an opener (title left, the big number right),
    a running footer "Chapter N  Title" from the second page of a chapter on."""
    chaps = load_chapters()
    chapter_map = {fname: f'c{n}' for n, (fname, _, _) in enumerate(chaps, 1) if fname}
    toc, body = [], []
    for n, (_, title, text) in enumerate(chaps, 1):
        cid, t = f'c{n}', html.escape(title)
        subs = re.findall(r'^### (.+)$', text, flags=re.M)
        toc.append(f'<li class="ch"><a href="#{cid}">Chapter {n}: {t}</a></li>'
                   + ''.join(f'<li class="sec"><a href="#{cid}-{slug(s)}">{html.escape(s)}</a></li>' for s in subs))
        text = re.sub(r'^### (.+)$', lambda m: f'### {m[1]} {{#{cid}-{slug(m[1])}}}', text, flags=re.M)
        body.append(f'<section class="chapter" id="{cid}"><div class="runfoot">Chapter {n}<span>{t}</span></div>'
                    f'<div class="opener"><div class="num">{n}</div><h1>{t}</h1></div>{to_html(text, shots, chapter_map, cid)}</section>')
    return f'''<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>M1+ Music User Guide</title>
<style>{fonts(shots.tmp)}</style><link rel="stylesheet" href="{(MANUAL / 'manual.css').as_uri()}"></head><body>
<section class="cover">{wordmark()}<h1>M1+ Music<br><span>User Guide</span></h1><p class="ver">Version {build.VERSION}</p></section>
<section class="toc"><h1>Contents</h1><ul>{''.join(toc)}</ul></section>
{''.join(body)}
</body></html>'''


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--build', help='dev build directory or latest: redraw the mock shots from its tree first')
    ap.add_argument('--out', help='PDF path (default out/manual/M1Plus-Music-User-Guide.pdf)')
    ap.add_argument('--html', action='store_true', help='also keep the HTML beside the PDF')
    a = ap.parse_args()
    if a.build:
        subprocess.run([sys.executable, '-I', str(ROOT / 'tools/preview/preview_manual.py'), '--build', a.build, '--out', str(MOCKS)], check=True)
    out = Path(a.out or ROOT / 'out/manual/M1Plus-Music-User-Guide.pdf')
    out.parent.mkdir(parents=True, exist_ok=True)
    from weasyprint import HTML
    with tempfile.TemporaryDirectory() as t:
        shots = Shots(t)
        doc = document(shots)
        if a.html: out.with_suffix('.html').write_text(doc)
        HTML(string=doc, base_url=str(MANUAL)).write_pdf(out)
    by = {k: sorted(n for n, v in shots.used.items() if v == k) for k in ('capture', 'mock', 'placeholder')}
    print(f'wrote {out}')
    print(f'pictures: {len(by["capture"])} captures, {len(by["mock"])} mocks, {len(by["placeholder"])} placeholders')
    if by['placeholder']: print(f'  placeholders (add docs/manual/shots/NAME.png): {", ".join(by["placeholder"])}')

if __name__ == '__main__':
    main()
