#!/usr/bin/env python3
"""Retro icons: every glyph-like theme image is redrawn on a coarse pixel grid, so icons, chevrons, switches and
buttons read as chunky pixel art beside the pixel font (tools/font_pixelify.py). Asset-only; runs after every
step that adds or replaces images.

For each PNG under the theme's image folders (raw/images/*/):
  - skipped: wallpapers and big pictures (SKIP, or more than BIG pixels on a side and mostly opaque), and
    translucent surfaces (fades, scrims, glass: under SOLID of the visible pixels opaque),
    whose soft alpha is the point of them;
  - otherwise every BLOCK x BLOCK cell becomes one solid cell: clear when its mean alpha is under CUT, else
    opaque in the alpha-weighted mean colour of the cell. Size, file name and PNG colour mode stay, so every
    layout and 9-slice margin is unchanged.
The colours themselves are left to the palette (Retro: patch/palette.c retro_image puts them on the amber LCD).

Usage: mod_retroicons.py SRC_WORKDIR OUT_WORKDIR     (OUT == SRC edits in place)
"""
import io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from modlib import clone_workdir, write_keep_mode

IMAGES = 'rootfs/release/assets/default/raw/images'
BLOCK = 2        # device pixels per retro pixel
CUT = 100        # mean alpha (0..255) at or above which a cell is drawn
SOLID = 0.10     # a translucent surface (fades, scrims, glass) has under this share of its visible pixels opaque (alpha 240 and up): kept as it is
BIG = 200        # a side longer than this, mostly opaque: a picture, kept
SKIP = ('screensaver_default', 'screensaver_default1', 'logo', 'shutdown', 'poweroff', 'bg_', 'wallpaper')


def wanted(name, im):
    if name.startswith(SKIP): return False
    a = im.getchannel('A').getdata()
    vis = [v for v in a if v > 8]
    if not vis: return False
    if max(im.size) > BIG and len(vis) > 0.6 * len(a): return False
    solid = sum(1 for v in vis if v >= 240)
    return solid >= SOLID * len(vis)   # thin anti-aliased glyphs still have opaque cores


def pixelate(im, block=BLOCK, cut=CUT):
    from PIL import Image
    w, h = im.size
    src = im.load()
    out = Image.new('RGBA', (w, h))
    dst = out.load()
    for by in range(0, h, block):
        for bx in range(0, w, block):
            cells = [(x, y) for y in range(by, min(by + block, h)) for x in range(bx, min(bx + block, w))]
            ta = r = g = b = 0
            for x, y in cells:
                pr, pg, pb, pa = src[x, y]
                ta += pa; r += pr * pa; g += pg * pa; b += pb * pa
            px = (0, 0, 0, 0) if ta < cut * len(cells) else (r // ta, g // ta, b // ta, 255)
            for x, y in cells: dst[x, y] = px
    return out


def apply(work):
    from PIL import Image
    root = os.path.join(work, IMAGES)
    done = kept = 0
    for dp, _, files in os.walk(root):
        for f in sorted(files):
            if not f.endswith('.png'): continue
            p = os.path.join(dp, f)
            src = Image.open(p); mode = src.mode
            im = src.convert('RGBA')
            if not wanted(f[:-4], im):
                kept += 1
                continue
            out = pixelate(im)
            if mode not in ('RGBA', 'RGB'): out = out.convert(mode) if mode in ('LA', 'L') else out
            buf = io.BytesIO(); out.save(buf, 'PNG', optimize=True)
            write_keep_mode(p, buf.getvalue())
            done += 1
    print(f'retroicons: {done} images on a {BLOCK} px grid, {kept} pictures and translucent surfaces kept')


def main():
    if len(sys.argv) != 3: sys.exit(__doc__)
    src, out = sys.argv[1:]
    clone_workdir(src, out)
    apply(out)


if __name__ == '__main__': main()
