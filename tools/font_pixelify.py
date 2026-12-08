#!/usr/bin/env python3
"""Make assets/fonts/Pixelify-m1plus.ttf and Pixelify-Bold-m1plus.ttf, the retro UI and lyrics faces that
tools/mod_font.py merges into default.ttf in place of Inter. Offline tool (needs fontTools); the build only reads
the committed outputs.

Input: Pixelify Sans, the variable font of Google Fonts (OFL-1.1, pinned by SHA-256):
  https://github.com/google/fonts/raw/main/ofl/pixelifysans/PixelifySans%5Bwght%5D.ttf
Steps: instance the wght axis at the chosen weight (fontTools.varLib.instancer), then the same steps as
tools/font_inter.py build (the code points of mod_font.INTER_RANGES it has, no hinting or layout tables,
composites decomposed, outlines scaled to EM units per em, one format-4 cmap). Pixelify has no tabular
digits; its own digits are kept.

EM: the em in the stock font's 256-unit grid. 240 with 12 units of tracking (mod_font) makes Pixelify, a wide face,
read as wide as the Inter it replaces on the UI's English texts (0.95), so every fit test still holds; its cap height is 151 stock units (Inter's 183).

Usage: font_pixelify.py PIXELIFY_TTF [--weight 400..700] [--em N] [--out PATH]
"""
import argparse, io, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import font_inter
from modlib import sha256

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_URL = 'https://github.com/google/fonts/raw/main/ofl/pixelifysans/PixelifySans%5Bwght%5D.ttf'
SRC_SHA = '9ba86cd010a4de309d263ceff8e8044092c9db7efda869620cb9ff1c4389e8a5'   # google/fonts ofl/pixelifysans, fetched 2026-12-07
EM = 240
UI_WEIGHT, LYRIC_WEIGHT = 500, 700


def instance(ttf, weight):
    from fontTools.ttLib import TTFont
    from fontTools.varLib import instancer
    f = TTFont(io.BytesIO(ttf), recalcTimestamp=False)
    f = instancer.instantiateVariableFont(f, {'wght': weight}, updateFontNames=False)
    for t in ('STAT', 'fvar', 'gvar', 'avar', 'HVAR', 'MVAR'):
        if t in f: del f[t]
    out = io.BytesIO(); f.save(out)
    return out.getvalue()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('src'); ap.add_argument('--weight', type=int, default=UI_WEIGHT)
    ap.add_argument('--em', type=int, default=EM)
    ap.add_argument('--out', default=os.path.join(ROOT, 'assets', 'fonts', 'Pixelify-m1plus.ttf'))
    a = ap.parse_args()
    src = open(a.src, 'rb').read()
    print(f'{a.src}: sha256 {sha256(src)}')
    if SRC_SHA and sha256(src) != SRC_SHA: raise SystemExit(f'{a.src}: not the pinned Pixelify Sans ({SRC_URL})')
    data, ncp, ng, ndec = font_inter.build(instance(src, a.weight), a.em)
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    open(a.out, 'wb').write(data)
    print(f'{a.out}: Pixelify Sans wght {a.weight}, em {a.em}/256, {ncp} code points, {ng} glyphs ({ndec} decomposed), '
          f'{len(data)} bytes, sha256 {sha256(data)}')


if __name__ == '__main__': main()
