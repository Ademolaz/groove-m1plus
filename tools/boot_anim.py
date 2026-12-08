#!/usr/bin/env python3
"""Boot animation frames (docs/modules/boot.md "Animation"): a record spins up, the tonearm swings
over and drops onto the groove, the wordmark fades in, then the record keeps spinning until the
player starts.

Writes assets/boot-anim/iNN.jpg (the intro, shown once) and lNN.jpg (the loop, shown again and
again until demo runs), and the same frames turned 180 degrees in assets/boot-anim180/ for
ROTATEMODE=1. Every frame is a 320x480 8-bit RGB baseline JPEG like the stock splash
(display_logo draws 1:1). The wordmark is NAME in the menus' pixel font. The last intro frame is also
written as the still logo, assets/boot-logo.jpg and boot-logo180.jpg (tools/boot_logo.py, the old
M1+ splash from boot-logo.svg, is superseded).

Usage: uv run python tools/boot_anim.py [--preview OUT.gif]
"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
W, H = 320, 480
S = 3                                   # supersampling
INTRO, LOOP = 10, 8                     # frames: about 1.6 s on the player (156 ms a display_logo call) before demo starts
SPIN = 90 / LOOP                        # degrees a loop frame: the label is 4-fold symmetric
CX, CY, R = 160, 196, 120               # the record
AMBER = (255, 176, 0)
PIVOT = (284, 58)                       # tonearm pivot
ARM_LEN = 205
REST, PLAY = 6.0, -13.5                 # tonearm angle from straight down (+ = right): off the record, on the groove

def ease(x):
    x = min(1.0, max(0.0, x))
    return 1 - (1 - x) ** 3

def smooth(x):
    x = min(1.0, max(0.0, x))
    return x * x * (3 - 2 * x)

NAME = 'Groove'
FONT = os.path.join(ROOT, 'assets', 'fonts', 'Pixelify-m1plus.ttf')   # the pixel face of the menus
FONT_PX, TRACK = 40, 2                                                  # at 1x

def wordmark():
    """NAME in the menus' pixel font, as an alpha mask at the supersampled size."""
    f = ImageFont.truetype(FONT, FONT_PX * S)
    im = Image.new('L', (int(f.getlength(NAME)) + (TRACK * len(NAME) + 20) * S, FONT_PX * S * 2))
    d, x = ImageDraw.Draw(im), 10 * S
    for c in NAME:
        d.text((x, FONT_PX * S // 3), c, font=f, fill=255)
        x += f.getlength(c) + TRACK * S
    return im.crop(im.getbbox())

def p(*xy):
    return [v * S for v in xy]

def record(img, angle, alpha):
    d = ImageDraw.Draw(img)
    d.ellipse(p(CX - R, CY - R, CX + R, CY + R), fill=(14, 14, 14))
    for r in range(R - 4, 44, -3):                                  # grooves
        shade = 24 if (r // 3) % 4 else 32
        d.ellipse(p(CX - r, CY - r, CX + r, CY + r), outline=(shade,) * 3, width=S)
    d.ellipse(p(CX - R, CY - R, CX + R, CY + R), outline=(40, 40, 40), width=2 * S)
    # a fixed sheen: light on the grooves stays where it is while the record turns
    sheen = Image.new('L', img.size, 0)
    sd = ImageDraw.Draw(sheen)
    for a0 in (-60, 120):
        sd.pieslice(p(CX - R + 6, CY - R + 6, CX + R - 6, CY + R - 6), a0 - 9, a0 + 9, fill=38)
    sd.ellipse(p(CX - 46, CY - 46, CX + 46, CY + 46), fill=0)
    sheen = sheen.filter(ImageFilter.GaussianBlur(6 * S))
    img.paste((255, 255, 255), (0, 0), sheen)
    d = ImageDraw.Draw(img)
    # the label: amber, a darker ring, four dots that show it turning
    d.ellipse(p(CX - 40, CY - 40, CX + 40, CY + 40), fill=AMBER)
    d.ellipse(p(CX - 33, CY - 33, CX + 33, CY + 33), outline=(196, 128, 0), width=S)
    for k in range(4):
        a = math.radians(angle + 90 * k)
        x, y = CX + 24 * math.cos(a), CY + 24 * math.sin(a)
        d.ellipse(p(x - 3.2, y - 3.2, x + 3.2, y + 3.2), fill=(120, 72, 0))
        a2 = math.radians(angle + 90 * k + 45)
        x, y = CX + 24 * math.cos(a2), CY + 24 * math.sin(a2)
        d.ellipse(p(x - 1.4, y - 1.4, x + 1.4, y + 1.4), fill=(150, 92, 0))
    d.ellipse(p(CX - 4, CY - 4, CX + 4, CY + 4), fill=(0, 0, 0))
    d.ellipse(p(CX - 4, CY - 4, CX + 4, CY + 4), outline=(90, 90, 90), width=S)
    if alpha < 1:
        img.paste(Image.new('RGB', img.size), (0, 0), Image.new('L', img.size, int(255 * (1 - alpha))))

def tonearm(img, deg, lift):
    """deg: angle from straight down; lift 1 = raised (a soft shadow far below), 0 = on the record."""
    a = math.radians(deg)
    px, py = PIVOT
    tx, ty = px + ARM_LEN * math.sin(a), py + ARM_LEN * math.cos(a)
    ux, uy = (tx - px) / ARM_LEN, (ty - py) / ARM_LEN
    def head(d, ox, oy, col):
        # headshell: a short block across the end of the arm, angled like a real one
        hx, hy = tx + ox, ty + oy
        nx, ny = -uy, ux
        pts = [(hx - nx * 7 - ux * 4, hy - ny * 7 - uy * 4), (hx + nx * 5 - ux * 4, hy + ny * 5 - uy * 4),
               (hx + nx * 5 + ux * 14, hy + ny * 5 + uy * 14), (hx - nx * 7 + ux * 14, hy - ny * 7 + uy * 14)]
        d.polygon([v * S for pt in pts for v in pt], fill=col)
    # shadow
    sh = Image.new('L', img.size, 0)
    sd = ImageDraw.Draw(sh)
    off = 3 + 9 * lift
    sd.line(p(px + off, py + off, tx + off, ty + off), fill=150, width=7 * S)
    head(sd, off, off, 150)
    sh = sh.filter(ImageFilter.GaussianBlur((2 + 4 * lift) * S))
    img.paste((0, 0, 0), (0, 0), sh)
    d = ImageDraw.Draw(img)
    # counterweight behind the pivot
    cw = 30
    d.line(p(px, py, px - ux * cw, py - uy * cw), fill=(110, 110, 110), width=8 * S)
    cx, cy = px - ux * cw, py - uy * cw
    d.ellipse(p(cx - 11, cy - 11, cx + 11, cy + 11), fill=(70, 70, 70), outline=(130, 130, 130), width=S)
    # base and arm
    d.ellipse(p(px - 18, py - 18, px + 18, py + 18), fill=(34, 34, 34), outline=(70, 70, 70), width=S)
    d.line(p(px, py, tx, ty), fill=(205, 205, 205), width=5 * S)
    d.line(p(px - 1, py, tx - 1, ty), fill=(245, 245, 245), width=2 * S)
    d.ellipse(p(px - 8, py - 8, px + 8, py + 8), fill=(190, 190, 190))
    head(d, 0, 0, (225, 225, 225))

def frame(t, angle):
    """t: intro time 0..1 (>= 1 for the loop)."""
    img = Image.new('RGB', (W * S, H * S))
    record(img, angle, ease(t / 0.12 + 0.35))
    swing = smooth((t - 0.1) / 0.42)                 # over the record
    drop = smooth((t - 0.5) / 0.18)                  # then down onto it
    tonearm(img, REST + (PLAY - REST) * swing, 1 - drop)
    a = ease((t - 0.6) / 0.32)
    if a > 0:
        wm = wordmark()
        x, y = (W * S - wm.width) // 2, 400 * S - wm.height // 2
        img.paste((242, 242, 242), (x, y), wm.point(lambda v: int(v * a)))
    return img.resize((W, H), Image.LANCZOS)

def build():
    # the label's speed: from rest up to SPIN a frame, the last intro frame one step before the loop's first
    speeds = [SPIN * ease(i / (INTRO * 0.7)) for i in range(INTRO)]
    angles, a = [], 0.0
    for s in speeds:
        a += s; angles.append(a)
    shift = -SPIN - angles[-1]
    frames = [frame(i / (INTRO - 1), angles[i] + shift) for i in range(INTRO)]
    frames += [frame(1.0, k * SPIN) for k in range(LOOP)]
    names = [f'i{i:02d}' for i in range(INTRO)] + [f'l{k:02d}' for k in range(LOOP)]
    for sub, rot in (('boot-anim', False), ('boot-anim180', True)):
        d = os.path.join(ROOT, 'assets', sub)
        os.makedirs(d, exist_ok=True)
        for f in os.listdir(d):
            if f.endswith('.jpg'): os.remove(os.path.join(d, f))
        for n, im in zip(names, frames):
            (im.rotate(180) if rot else im).save(os.path.join(d, n + '.jpg'), 'JPEG', quality=88, progressive=False, optimize=True)
    # the still logo (shown when the frames are missing) is the animation's last picture
    for n, rot in (('boot-logo.jpg', False), ('boot-logo180.jpg', True)):
        im = frames[INTRO - 1]
        (im.rotate(180) if rot else im).save(os.path.join(ROOT, 'assets', n), 'JPEG', quality=92, subsampling=0, progressive=False, optimize=True)
    return frames

if __name__ == '__main__':
    frames = build()
    if '--preview' in sys.argv:
        out = sys.argv[sys.argv.index('--preview') + 1]
        seq = frames + frames[INTRO:] * 4
        seq[0].save(out, save_all=True, append_images=seq[1:], duration=110, loop=0)
    print(f'{len(frames)} frames')
