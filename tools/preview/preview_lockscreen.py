#!/usr/bin/env python3
"""Approximate PIL mock-up of the 320x480 lock screen (ui/screensaver_page.bin); not pixel-exact AWTK.

  preview_lockscreen.py RAW_DIR OUT.png LABEL=UI.bin[,pct=N][,charging][,number][,idle][,mini][,radio][,radio_logo][,stopped][,lang=LOCALE][,raw=DIR] ...  [--wallpaper KIND]

RAW_DIR is rootfs/release/assets/default/raw (images/, fonts/default.ttf, styles/); raw=DIR overrides it
for one panel (e.g. a "before" tree). Text is sized like AWTK's stb font backend (font_size = ascender -
descender) and placed by its middle/left/right rules. Button icons come from the page theme
(styles/screensaver_page.bin, then default.bin) like AWTK's window theme lookup.
App-driven content is sample data: the cover is a synthetic picture, title/artist sample strings;
`number` shows the Battery Percentage's label (pod_pct_lk, hidden in the asset; patch/battery.c);
`accent=teal` (a name in tools/palette.py ACCENTS) draws the clock and the date in that accent (patch/lockscreen.c lk_tint);
`lang=zh_CN` (a locale of tools/pod_i18n.py) draws the date as that language shows it (its format and names; English by default);
`idle` draws the nothing-queued state (the app hides view_bottomview); `mini` gives the tree the mini player layout
(mod_lockscreen.apply_mini, the model of what patch/lockscreen.c does when /mnt/data/m1plus/lockscreen-layout is 1). The wallpaper is app-driven too;
by default a plain gradient stands in for it; --wallpaper busy draws a synthetic busy picture (to show
a translucent card, docs/modules/lockscreen.md "Glass card"); --wallpaper stock uses the tree's screensaver_default (the stock picture, handy locally and not
for committing, or the mod's drawn bokeh field). A bg_color with alpha (#RRGGBBAA) is blended, as demo's canvas fill does.
"""
import argparse, datetime, os, sys
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import awtk_ui, awtk_style, mod_lockscreen, preview_minibar
import palette, pod_i18n
from awtk_text import MONTHS, WEEKDAYS as WDAYS

W, H = 320, 480
NOW = datetime.datetime(2026, 10, 19, 9, 41, 7)

def fmt_time(fmt, t, wdays=WDAYS, months=MONTHS):
    """digit_clock formatting as implemented by the M1 Plus AWTK build (see mod_lockscreen.py)."""
    out, i = '', 0
    while i < len(fmt):
        c = fmt[i]; n = 1
        while i + n < len(fmt) and fmt[i + n] == c: n += 1
        h12 = t.hour % 12 or 12
        v = {'Y': (t.year % 100 if n == 2 else t.year), 'M': t.month, 'D': t.day, 'h': t.hour, 'H': t.hour,
             'm': t.minute, 's': t.second, 'T': t.minute, 'w': (t.weekday() + 1) % 7}.get(c)
        if c == 'H' and n == 2: out += f'{h12:02d}'
        elif c == 'T' and n == 2: out += f'{t.minute:02d} ' + ('AM' if t.hour < 12 else 'PM')
        elif c == 'M' and n == 3: out += months[t.month - 1]
        elif c == 'W': out += wdays[(t.weekday() + 1) % 7]
        elif v is not None: out += f'{v:02d}' if n == 2 and c != 'w' else str(v)
        else: out += c * n
        i += n
    return out

TITLE, ARTIST = 'Harvest Moon', 'Neil Young'
RADIO_TITLE, RADIO_LIVE, RADIO_STOPPED = 'FIP Radio', 'Live', 'Stopped'


def synthetic_radio_logo(size=192):
    """A sample circular station emblem on white (matches pv_shrink's 192 px white-ground logo cache)."""
    im = Image.new('RGBA', (size, size), (255, 255, 255, 255))
    d = ImageDraw.Draw(im)
    m = size // 10
    d.ellipse([m, m, size - m - 1, size - m - 1], fill=(226, 0, 122, 255))
    r2 = size // 4
    d.ellipse([r2, r2, size - r2 - 1, size - r2 - 1], outline=(255, 255, 255, 255), width=max(4, size // 24))
    c = size // 2
    d.ellipse([c - size // 12, c - size // 12, c + size // 12, c + size // 12], fill=(255, 255, 255, 255))
    return im

class Theme:
    """Button styles from the page theme (styles/screensaver_page.bin), then default.bin."""
    def __init__(self, raw):
        self.sets = [awtk_style.parse(open(p, 'rb').read()).items for p in
                     (os.path.join(raw, 'styles', f) for f in ('screensaver_page.bin', 'default.bin')) if os.path.exists(p)]
    def get(self, wtype, style, state, prop):
        for items in self.sets:
            hit = [it for it in items if it.widget == wtype and it.style == style and it.state == state]
            if hit: return hit[0].get(prop)          # the first theme that defines the style wins (as AWTK)
        return None

def busy_wallpaper():
    """A synthetic photo-like busy picture: bright sky bands, sun, hills, stripes (no stock asset)."""
    im = Image.new('RGBA', (W, H)); d = ImageDraw.Draw(im)
    for y in range(H): d.line([(0, y), (W, y)], fill=(250 - y // 3, 180 - y // 5, 90 + y // 4))
    d.ellipse([170, 40, 300, 170], fill=(255, 240, 200))
    for i in range(12): d.line([(-40 + 40 * i, 480), (60 + 40 * i, 150)], fill=(255, 255, 255), width=5)
    d.polygon([(0, 300), (90, 210), (190, 280), (320, 190), (320, 480), (0, 480)], fill=(40, 120, 70))
    for i in range(9): d.ellipse([20 + 34 * i, 330 + (i % 3) * 30, 56 + 34 * i, 366 + (i % 3) * 30], fill=(230, 60 + 20 * i, 40))
    d.rectangle([0, 425, 320, 480], fill=(40, 70, 120))
    for i in range(4): d.line([(0, 436 + 12 * i), (320, 432 + 12 * i)], fill=(150, 190, 230), width=2)
    return im

def synthetic_cover(w, h):
    im = Image.new('RGBA', (w, h)); d = ImageDraw.Draw(im)
    for y in range(h): d.line([(0, y), (w, y)], fill=(20 + y * 60 // h, 30 + y * 20 // h, 70 + y * 90 // h))
    d.ellipse([w * .18, h * .2, w * .82, h * .84], outline=(240, 200, 120), width=max(2, w // 60))
    d.polygon([(w * .5, h * .3), (w * .72, h * .7), (w * .28, h * .7)], fill=(250, 250, 245))
    return im

class Painter:
    def __init__(self, raw, wallpaper='gradient'):
        self.raw, self.wallpaper, self.theme = raw, wallpaper, Theme(raw)
        self.font_path = os.path.join(raw, 'fonts', 'default.ttf')
        a, d = ImageFont.truetype(self.font_path, 1000).getmetrics()
        self.k = 1000 / (a + d)                     # PIL size per AWTK font_size px
        self.fonts = {}
    def font(self, px):
        if px not in self.fonts: self.fonts[px] = ImageFont.truetype(self.font_path, px * self.k)
        return self.fonts[px]
    def icon(self, name):
        if not name: return None
        for d in ('xx', 'x1', 'x2', 'x3'):
            p = os.path.join(self.raw, 'images', d, name + '.png')
            if os.path.exists(p): return Image.open(p).convert('RGBA')
    def text(self, im, clip, r, s, wd, rgb=None):
        px = int(wd.get('style:normal:font_size', '18'))
        f = self.font(px); tw = f.getlength(s)
        ah, av = wd.get('style:normal:text_align_h', 'center'), wd.get('style:normal:text_align_v', 'middle')
        x = r[0] if ah == 'left' or tw > r[2] else r[0] + r[2] - tw if ah == 'right' else r[0] + (r[2] - tw) / 2
        top = r[1] if av == 'top' else r[1] + r[3] - px if av == 'bottom' else r[1] + (r[3] - px) // 2
        layer = Image.new('RGBA', (W, H)); ImageDraw.Draw(layer).text((x, top + f.getmetrics()[0]), s, font=f,
                                                                   fill=rgb or wd.get('style:normal:text_color', '#FFFFFF'), anchor='ls')
        im.alpha_composite(layer.crop(clip), clip[:2])
    def radio_art(self, size, logo=False):
        if logo:
            if size >= 200:
                card = Image.new('RGBA', (size, size), (255, 255, 255, 255))
                em = synthetic_radio_logo(192)
                card.alpha_composite(em, ((size - em.width) // 2, (size - em.height) // 2))
                return card
            return synthetic_radio_logo(size)
        card = Image.new('RGBA', (size, size), (0x2c, 0x2c, 0x2e, 255))
        g = self.icon('pod_ic_rd_art')
        if g:
            if size < 100: g = g.resize((16, 16), Image.LANCZOS)
            card.alpha_composite(g, ((size - g.width) // 2, (size - g.height) // 2))
        return card

    def render(self, root, pct, charging, idle, mini=False, number=False, lang='en_US', radio=None, playing=True, accent=None):
        self.number, self.accent = number, palette.ACCENT_RGB.get(accent); self.date = pod_i18n.lock_date(lang)
        self.radio, self.playing = radio, playing
        if self.wallpaper == 'stock':
            im = self.icon('screensaver_default').resize((W, H))
        elif self.wallpaper == 'busy':
            im = busy_wallpaper()
        else:
            im = Image.new('RGBA', (W, H))
            for y in range(H):
                ImageDraw.Draw(im).line([(0, y), (W, y)], fill=(30 + y // 12, 45 + y // 10, 90 + y // 8))
        self.mini = mini
        self.walk(im, root, 0, 0, (0, 0, W, H), pct, charging, idle)
        if mini and not idle:   # the bar is drawn as the Home bar's (tools/preview/preview_minibar.py: blur model, glass, rounded cover, Home glyphs) over the wallpaper
            x, y = mod_lockscreen.MINI_RECT['view_bottomview'][:2]
            if radio:
                art = self.radio_art(36, logo=(radio == 'logo'))
                sub = RADIO_LIVE if playing else RADIO_STOPPED
                preview_minibar.draw(im, x, y, self.icon, self.line, self.cut, RADIO_TITLE, sub, art, playing=playing, radio=True)
            else:
                preview_minibar.draw(im, x, y, self.icon, self.line, self.cut, TITLE, ARTIST, synthetic_cover(36, 36), playing=playing)
        return im
    def cut(self, s, px, room):
        f = self.font(px)
        while s and f.getlength(s) > room: s = s[:-2] + '…' if not s.endswith('…') else s[:-2] + '…'
        return s
    def line(self, im, x, cy, s, px, rgb=None):
        f = self.font(px); top = round(cy - px / 2)
        layer = Image.new('RGBA', (W, H)); ImageDraw.Draw(layer).text((x, top + f.getmetrics()[0]), s, font=f, fill=rgb or (255, 255, 255), anchor='ls')
        im.alpha_composite(layer)
    def walk(self, im, wd, ox, oy, clip, pct, charging, idle):
        if wd.get('visible') == 'false' and not (self.number and wd.name in (mod_lockscreen.PCT_WIDGET, 'pod_pct_bg' + mod_lockscreen.PCT_SUFFIX)) or (idle or self.mini) and wd.name == 'view_bottomview': return
        r = (ox + wd.x, oy + wd.y, wd.w or W, wd.h or H)
        c = (max(clip[0], r[0]), max(clip[1], r[1]), min(clip[2], r[0] + r[2]), min(clip[3], r[1] + r[3]))
        if c[0] >= c[2] or c[1] >= c[3]: return
        dr = ImageDraw.Draw(im); t, name = wd.type, wd.name
        bg = wd.get('style:normal:bg_color')
        if t == 'view' and bg and (len(bg) == 7 or len(bg) == 9 and bg[7:] != '00'):
            rad = int(wd.get('style:normal:round_radius', '0'))
            layer = Image.new('RGBA', (W, H)); ld = ImageDraw.Draw(layer)
            fill = tuple(int(bg[i:i + 2], 16) for i in range(1, len(bg), 2))
            if rad: ld.rounded_rectangle([r[0], r[1], r[0] + r[2] - 1, r[1] + r[3] - 1], radius=rad, fill=fill)
            else: ld.rectangle([c[0], c[1], c[2] - 1, c[3] - 1], fill=fill)
            im.alpha_composite(layer)
        bgi = self.icon(wd.get('style:normal:bg_image')) if t == 'view' else None      # a glass card: drawn 1:1 at the widget's origin, straight alpha
        if bgi: im.alpha_composite(bgi.crop((c[0] - r[0], c[1] - r[1], c[2] - r[0], c[3] - r[1])), c[:2])
        if t == 'image' and name != 'img_screensaver':
            if name == 'view_img_icon':
                img = self.radio_art(r[2], logo=(self.radio == 'logo')) if self.radio else synthetic_cover(r[2], r[3])
            else:
                img = self.icon('screens_charge' if name == 'img_battery' and charging else wd.get('image'))
            if img:
                if wd.get('draw_type') == 'scale_auto': img = img.resize((r[2], r[3]), Image.LANCZOS)
                im.alpha_composite(img.crop((c[0] - r[0], c[1] - r[1], c[2] - r[0], c[3] - r[1])), c[:2])
        elif t == 'digit_clock':
            self.text(im, c, r, fmt_time(self.date[0] if wd.get('format') == pod_i18n.LOCK_DATE_KEY else wd.get('format', 'hh:mm:ss'), NOW, *self.date[1:]), wd, self.accent)   # the payload translates our asset's format (lk_date); any other tree's format (a stock "before" panel) is drawn as it is
        elif t == 'label' and name == mod_lockscreen.PCT_WIDGET:
            import preview_theme; preview_theme.face_text(im, self.raw, wd, str(pct), r[0] - wd.x, r[1] - wd.y)
        elif t == 'hscroll_label':
            if self.radio:
                txt = {'view_scrlabel_title': RADIO_TITLE, 'view_scrlabel_artist': RADIO_LIVE if self.playing else RADIO_STOPPED}.get(name, wd.get('text', ''))
            else:
                txt = {'view_scrlabel_title': TITLE, 'view_scrlabel_artist': ARTIST}.get(name, wd.get('text', ''))
            self.text(im, c, r, txt, wd)
        elif t == 'progress_bar':
            if wd.get('show_text') == 'true': self.text(im, c, r, wd.get('format', '%d%%') % pct, wd)
            else: dr.rectangle([r[0], r[1], r[0] + r[2] * pct // 100 - 1, r[1] + r[3] - 1], fill=wd.get('style:normal:fg_color', '#FFFFFF'))
        elif t == 'button':
            if self.radio and name == 'btn_play':
                ic_name = 'np_stop' if self.playing else 'np_play'
            elif self.radio and name == 'btn_next':
                ic_name = 'np_next_off'
            else:
                ic_name = wd.get('style:normal:bg_image') or self.theme.get('button', wd.get('style', 'default'), 'normal', 'icon')
            img = self.icon(ic_name)
            if img: im.alpha_composite(img, (r[0] + (r[2] - img.width) // 2, r[1] + (r[3] - img.height) // 2))
        for ch in wd.children: self.walk(im, ch, r[0], r[1], c, pct, charging, idle)

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('raw'); ap.add_argument('out'); ap.add_argument('panels', nargs='+')
    ap.add_argument('--wallpaper', choices=['gradient', 'busy', 'stock'], default='gradient')
    a = ap.parse_args()
    painters, shots = {}, []
    for spec in a.panels:
        label, rest = spec.split('=', 1); path, *opts = rest.split(',')
        pct = next((int(o[4:]) for o in opts if o.startswith('pct=')), 86); charging, idle, mini, number = 'charging' in opts, 'idle' in opts, 'mini' in opts, 'number' in opts
        radio = 'logo' if 'radio_logo' in opts else ('glyph' if 'radio' in opts else None)
        playing = 'stopped' not in opts
        raw = next((o[4:] for o in opts if o.startswith('raw=')), a.raw)
        p = painters.setdefault(raw, Painter(raw, a.wallpaper))
        state = ('nothing queued, ' if idle else '') + f'{pct}%{", charging" if charging else ""}'
        root = awtk_ui.parse(open(path, 'rb').read())
        if mini: mod_lockscreen.apply_mini(root)
        shots.append((f'{label}  ({state})', p.render(root, pct, charging, idle, mini, number, next((o[5:] for o in opts if o.startswith('lang=')), 'en_US'), radio=radio, playing=playing,
                                                         accent=next((o[7:] for o in opts if o.startswith('accent=')), None))))
    top, pad = 18, 10
    out = Image.new('RGB', (len(shots) * (W + pad) + pad, H + top + 18), (40, 40, 40)); d = ImageDraw.Draw(out)
    for i, (label, im) in enumerate(shots):
        x = pad + i * (W + pad); out.paste(im.convert('RGB'), (x, top)); d.text((x, 3), label, fill=(220, 220, 220))
    d.text((pad, H + top + 3), f'approximate PIL mock-up, not AWTK; sample time {NOW:%Y-%m-%d %H:%M}, synthetic cover; wallpaper '
           + {'stock': "the tree's default picture (screensaver_default)", 'busy': 'a synthetic busy picture (app-driven)', 'gradient': 'replaced by a gradient (app-driven)'}[a.wallpaper],
           fill=(160, 160, 160))
    out.save(a.out, optimize=True); print('wrote', a.out)

if __name__ == '__main__': main()
