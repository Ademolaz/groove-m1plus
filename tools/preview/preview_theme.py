#!/usr/bin/env python3
"""Shared drawing helpers of the PIL previews: the tree's own styles and images (Tree), the status bar, navbar, row backgrounds, text and glyph pasting, and the System
settings list (settings). Approximate (not AWTK): fonts use AWTK's size rule, layouts are simplified. A library: no command line."""
import os, struct, sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import awtk_style, awtk_ui

from awtk_ui import RAW
W, H, BAR, NAV = 320, 480, 30, 50

def rgba(s):
    h = s.lstrip('#'); h = h + 'FF' if len(h) == 6 else h
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4, 6))

class Tree:
    def __init__(self, root):
        self.raw = os.path.join(root, RAW)
        self.th = awtk_style.parse(open(f'{self.raw}/styles/default.bin', 'rb').read())
        self.bar = awtk_ui.parse(open(f'{self.raw}/ui/system_bar.bin', 'rb').read())
        self.home = awtk_ui.parse(open(f'{self.raw}/ui/home_page.bin', 'rb').read())
        ttf = f'{self.raw}/fonts/default.ttf'; d = open(ttf, 'rb').read()
        n = struct.unpack_from('>H', d, 4)[0]
        t = {d[12 + 16 * i:16 + 16 * i]: struct.unpack_from('>I', d, 20 + 16 * i)[0] for i in range(n)}
        em = struct.unpack_from('>H', d, t[b'head'] + 18)[0]
        asc, desc = struct.unpack_from('>hh', d, t[b'hhea'] + 4)
        self.ttf, self.k, self.fonts = ttf, em / (asc - desc), {}
    def font(self, px):     # AWTK (stb) font_size = ascender - descender in px
        if px not in self.fonts: self.fonts[px] = ImageFont.truetype(self.ttf, round(px * self.k))
        return self.fonts[px]
    def img(self, name):
        p = f'{self.raw}/images/xx/{name}.png'
        return Image.open(p).convert('RGBA') if os.path.exists(p) else None
    def style(self, widget, style, state, key):
        it = self.th.find(widget, style, state) or self.th.find(widget, style, 'normal')
        v = it[0].color(key) if it else None
        return rgba(v) if v else None

def text(dr, t, xy, s, px, col, anchor='lm'):
    dr.text(xy, s, font=t.font(px), fill=col, anchor=anchor)

def paste(im, ic, x, y):
    if ic: im.alpha_composite(ic, (int(x), int(y)))

def face_text(im, raw, lab, s, ox=0, oy=0):
    """The text s in the label widget lab (centred both ways, its style's face, size and colour), glyph by glyph at the pens AWTK uses (awtk_text.StbText)."""
    from awtk_text import Ttf, StbText
    path = os.path.join(raw, 'fonts', (lab.get('style:normal:font_name') or 'default') + '.ttf'); px = int(lab.get('style:normal:font_size'))
    d = open(path, 'rb').read(); n = struct.unpack_from('>H', d, 4)[0]
    t = {d[12 + 16 * i:16 + 16 * i]: struct.unpack_from('>I', d, 20 + 16 * i)[0] for i in range(n)}
    em = struct.unpack_from('>H', d, t[b'head'] + 18)[0]; asc, desc = struct.unpack_from('>hh', d, t[b'hhea'] + 4)
    f = ImageFont.truetype(path, round(px * em / (asc - desc)))
    pens, width = StbText(Ttf(path), px).layout(s)
    x0 = ox + lab.x + (lab.w - width) // 2; base = oy + lab.y + (lab.h - px) // 2 + int(asc * px / (asc - desc))   # AWTK's baseline: int(ascender * scale) below the line's top
    layer = Image.new('RGBA', im.size); dr = ImageDraw.Draw(layer)
    for ch, pen in pens: dr.text((x0 + pen, base), ch, font=f, fill=rgba(lab.get('style:normal:text_color')), anchor='ls')
    im.alpha_composite(layer)

def status_bar(im, t, pct=86, shot=False, clock='12:59 PM', label=None, state='bar_power', synclink=False, sleep=False):
    """shot: the Screenshot countdown's camera shown (pod_shot, the last child of the right-aligned group, so the rightmost).
    sleep: the Sleep Timer's moon shown (pod_sleep, between Bluetooth and Wi-Fi).
    label: the Battery Percentage shown (pod_pct: the number in the battery's body, over the lighter grey pod_pct_bg; patch/battery.c)."""
    dr = ImageDraw.Draw(im); b = t.bar
    dr.rectangle((0, 0, W - 1, BAR - 1), fill=rgba(b.get('style:normal:bg_color', '#000000')))
    left = b.find('view_bar_left'); lay = left.get('children_layout')
    x = int(lay.split('x=')[1].split(',')[0]); gap = int(lay.split('s=')[1].rstrip(')'))
    vol = b.find('label_volume'); vpx = int(vol.get('style:normal:font_size'))
    for name in ('bar_play', 'bar_vol3'):
        ic = t.img(name); paste(im, ic, x, (BAR - ic.height) // 2); x += ic.width + gap
    text(dr, t, (x, BAR / 2), '50', vpx, (255, 255, 255, 255))
    c = b.find('bar_dclock'); text(dr, t, (c.x + c.w / 2, BAR / 2), clock, int(c.get('style:normal:font_size')), (255, 255, 255, 255), 'mm')
    right = b.find('view_bar_right'); s = int(right.get('children_layout').split('s=')[1].rstrip(')'))
    x = right.x + right.w
    for name, img in ((('pod_shot', 'pod_bar_shot'),) if shot else ()) + (('img_wifi', 'bar_wifi3'),) + ((('img_synclink', 'bar_synclinkcon'),) if synclink else ()) + ((('pod_sleep', 'pod_bar_sleep'),) if sleep else ()) + (('img_btclass', 'bar_btcon'),):
        ic = t.img(img); w = right.find(name).w; x -= w; paste(im, ic, x + w - ic.width, (BAR - ic.height) // 2); x -= s
    battery(im, t, b, pct, state, label)

def battery(im, t, b, pct=86, state='bar_power', label=None):
    """img_battery and pgbar_battery of a status bar (system_bar or the pull-down's): the number
    (show_text) or the gauge: the fill under the state image (stock: bottom-up
    in 14x17; mod_battery: left to right in the 12x7 interior)."""
    dr = ImageDraw.Draw(im)
    pg, bat = b.find('pgbar_battery'), b.find('img_battery')
    if pg.get('show_text') == 'true':
        paste(im, t.img(state), bat.x, bat.y)
        text(dr, t, (pg.x + pg.w, pg.y + pg.h / 2), f'{pct}%', int(pg.get('style:normal:font_size')), (255, 255, 255, 255), 'rm')
        return
    fg, bg = rgba(pg.get('style:normal:fg_color', '#FFFFFF')), rgba(pg.get('style:normal:bg_color', '#00000000'))
    if bg[3]: dr.rectangle((pg.x, pg.y, pg.x + pg.w - 1, pg.y + pg.h - 1), fill=bg)
    for v in (b.find('pod_bat_bg'), b.find('pod_pct_bg') if label is not None else None):   # the body's grey; the lighter one under the number
        if v is not None: dr.rectangle((v.x, v.y, v.x + v.w - 1, v.y + v.h - 1), fill=rgba(v.get('style:normal:bg_color')))
    if pg.get('vertical') == 'true':
        fh = pg.h * pct // 100
        if fh: dr.rectangle((pg.x, pg.y + pg.h - fh, pg.x + pg.w - 1, pg.y + pg.h - 1), fill=fg)
    else:
        fw = pg.w * pct // 100
        if fw: dr.rectangle((pg.x, pg.y, pg.x + fw - 1, pg.y + pg.h - 1), fill=fg)
    paste(im, t.img(state), bat.x, bat.y)
    if label is not None and b.find('pod_pct') is not None: face_text(im, t.raw, b.find('pod_pct'), label.rstrip('%'))

def navbar(im, t, title):
    dr = ImageDraw.Draw(im)
    paste(im, t.img('return'), 14, BAR + 14)
    text(dr, t, (36, BAR + 25), title, 22, t.style('label', 'navbar_label_white', 'normal', 'text_color'))
    paste(im, t.img('back_to_player'), 278, BAR + 13)

def row_bg(dr, t, widget, style, y, h, pressed=False):
    st = 'pressed' if pressed else 'normal'
    dr.rectangle((0, y, W - 1, y + h - 1), fill=t.style(widget, style, st, 'bg_color'))
    it = (t.th.find(widget, style, st) or t.th.find(widget, style, 'normal'))[0]
    bw, bc = it.get('border_width', 0), t.style(widget, style, st, 'border_color')
    if bc and bc[3] and bw and it.get('border', 15) & 8:          # 8 = bottom
        dr.rectangle((0, y + h - bw, W - 1, y + h - 1), fill=bc)

def settings(t):
    im = Image.new('RGBA', (W, H), (0, 0, 0, 255)); dr = ImageDraw.Draw(im)
    status_bar(im, t); navbar(im, t, 'System Settings')
    rows = [('sset_about', 'About'), ('sset_display', 'Display'), ('system_language', 'Language'),
            ('system_time', 'Date & Time'), ('sset_screenlock', 'Screen lock'), ('sset_theme', 'Theme'),
            ('sset_powermanager', 'Power')]
    col = t.style('hscroll_label', 'srlabel_leftwhite21_style', 'normal', 'text_color')
    for i, (ic, label) in enumerate(rows):
        y = BAR + NAV + i * 64
        row_bg(dr, t, 'list_item', 'list_item_style', y, 64, pressed=(i == 1))
        paste(im, t.img(ic), 12, y + 12)
        text(dr, t, (64, y + 32), label, 21, col)
        paste(im, t.img('right_arrow'), 292, y + 21)
    return im
