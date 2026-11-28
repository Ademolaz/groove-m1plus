#!/usr/bin/env python3
"""The user manual's mock screenshots (tools/manual.py): one 320 x 480 PNG per shot name in docs/manual/chapters/,
drawn fresh from a built tree by the look previews' painters with the manual's sample library (manual_sample.py).
Approximate, not AWTK. A committed device capture (docs/manual/shots/NAME.png) still wins over these.

  uv run python -I tools/preview/preview_manual.py (--build latest|DIR | --tree WORKDIR) [--out DIR] [NAME ...]

Default OUT: out/manual/shots (gitignored). Shots live in the manual_shots_*.py group modules, each a
SHOTS = {name: function(ctx) -> Image} table; a name with no function there is listed as needing a capture.
"""
import argparse, glob, importlib, os, sys, traceback
from pathlib import Path
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))
import build, workflow
from awtk_ui import RAW

W, H = 320, 480
OUT = Path(build.ROOT) / 'out/manual/shots'


class Ctx:
    """What a shot function gets: the tree (work), its raw assets (raw) and the shared painter (side, lazily)."""
    def __init__(self, work):
        self.work, self.raw, self._s = work, os.path.join(work, RAW), None

    @property
    def s(self):
        if self._s is None:
            import preview_icons as PI
            self._s = PI.Side(self.work, True); self._s.mark = lambda *a: None
        return self._s

    def bar(self, im, **kw):
        """The tree's own status bar over the top 30 px, one look for every shot (9:41, 86 %; kw: preview_theme.status_bar's).
        A page at most 450 px tall (drawn without the bar) goes under it; a taller one already has room for it."""
        import preview_theme as PT
        from PIL import Image
        if not hasattr(self, '_t'): self._t = PT.Tree(self.work)
        if im.height <= H - PT.BAR:
            full = Image.new('RGBA', (W, H), (0, 0, 0, 255)); full.paste(im.convert('RGBA'), (0, PT.BAR)); im = full
        im = im.convert('RGBA')
        PT.status_bar(im, self._t, **{'clock': '9:41', 'pct': 86, **kw})
        return im


def real_covers():
    """preview_icons.sample_cover(rgb, size) draws the album whose sample colour is rgb with its real front cover
    (manual_sample.cover_file); other colours keep the gradient."""
    import preview_icons as PI, manual_sample as M
    from PIL import Image
    gradient, albums, cache = PI.sample_cover, M.cover_by_rgb(), {}
    def cover(rgb, size):
        path = M.cover_file(albums[tuple(rgb)]) if rgb is not None and tuple(rgb) in albums else None
        if not path: return gradient(rgb, size)
        if path not in cache: cache[path] = Image.open(path).convert('RGB')
        return cache[path].resize((size, size), Image.LANCZOS).convert('RGBA')
    PI.sample_cover = cover


def rounded_cover(rgb, size, r):
    """The album's cover (sample_cover: the real one after real_covers) at size px with r px corners, RGBA."""
    import preview_icons as PI
    from PIL import Image, ImageDraw
    im = PI.sample_cover(rgb, size).convert('RGBA')
    mask = Image.new('L', (size * 4, size * 4), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size * 4 - 1, size * 4 - 1), radius=r * 4, fill=255)
    im.putalpha(mask.resize((size, size), Image.LANCZOS))
    return im


def registry():
    real_covers()
    shots = {}
    for path in sorted(glob.glob(os.path.join(HERE, 'manual_shots_*.py'))):
        mod = importlib.import_module(Path(path).stem)
        for name, fn in mod.SHOTS.items():
            if name in shots: raise SystemExit(f'{name}: defined twice ({mod.__name__})')
            shots[name] = fn
    return shots


def finish(im, tall=False):
    """RGB at the device's 320 px width (a taller page is cut at 480 unless the shot is marked tall, a landscape one kept)."""
    im = im.convert('RGB')
    if im.width == W and im.height > H and not tall: im = im.crop((0, 0, W, H))
    return im


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument('--build', help='dev artifact directory or latest'); g.add_argument('--tree', help='a built work tree')
    ap.add_argument('--out', default=str(OUT)); ap.add_argument('names', nargs='*')
    a = ap.parse_args()
    work = str(workflow.build_dir(a.build) / 'tree') if a.build else a.tree
    workflow.validate_tree(work, current=False)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    shots, ctx, failed = registry(), Ctx(work), []
    for name in a.names or sorted(shots):
        if name not in shots: print(f'{name}: no mock (needs a capture)'); continue
        try:
            finish(shots[name](ctx), getattr(shots[name], 'tall', False)).save(out / f'{name}.png', optimize=True)
        except Exception:
            traceback.print_exc(); failed.append(name)
    print(f'wrote {len(a.names or shots) - len(failed)} shots to {out}' + (f'; failed: {", ".join(failed)}' if failed else ''))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
