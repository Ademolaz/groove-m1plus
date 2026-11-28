"""Manual shots, chapter 1 (Getting Started): Home, the mini player, Software Update (tools/preview/preview_manual.py)."""
import manual_sample as M


def home_menu(c):
    import preview as P
    return c.bar(P.menu_page(c.s, None, home=True))


def minibar(c):
    import preview as P
    title, artist, _album, rgb, _len, _pos = M.NOW
    return c.bar(P.minibar_page(c.s, title, artist, rgb, scroll=0))


def software_update(c):
    import preview_update as U
    U.VERSION, U.TAG = '1.10.0', '1.11.0'
    U.OFFER = ('pod_es_download', 'Version %s available' % U.TAG, 'Current version: %s' % U.VERSION, None, None)
    U.VERSIONED.update({'Version %s': U.VERSION, 'Version %s available': U.TAG, 'Current version: %s': U.VERSION})
    page = U.Page(c.work, 'en_US')
    return c.bar(page.panel((U.OFFER[:3] + ('Download and Install', 'Release Notes'), None)))


def update_library(c):
    import preview_settings as PS
    st = {'values': {'pod_value0': '1,284', 'pod_value1': 'Today 9:38 AM'}, 'switches': {'pod_switch4': True}}
    return c.bar(PS.draw_page(c.s, 'm1plus_libupdate', state=st))


def library_build(c):
    """Home on the first visit after a scan (patch/homecover.c): the cache pill at the top, "Preparing covers 336/840" with its bar
    and the stop x, the list moved down by HC_H; nothing playing yet."""
    import preview as P, preview_icons as PI
    from PIL import Image, ImageDraw
    O = PI.offsets()
    menu = P.menu_page(c.s, None, home=True).convert('RGBA')
    im = Image.new('RGBA', menu.size, (0, 0, 0, 255))
    im.paste(menu.crop((0, 0, 320, menu.height - O['HC_H'])), (0, O['HC_H']))
    x0, y0, ph = O['HC_X'], O['HC_Y'], O['HC_PH']
    ImageDraw.Draw(im).rounded_rectangle((x0, y0, x0 + O['HC_W'] - 1, y0 + ph - 1), radius=ph // 2, fill=(0x1C, 0x1C, 0x1E))
    c.s.text(im, x0 + O['HC_TX'], y0 + O['HC_TY'] + O['HC_TH'] // 2, 'Preparing covers 336/840', O['HC_PX'], (0xAA,) * 3)
    bx, by, bw, bh = x0 + O['HC_TX'], y0 + O['HC_BY'], O['HC_BW'], O['HC_BH']
    ov = Image.new('RGBA', im.size, (0, 0, 0, 0)); od = ImageDraw.Draw(ov)
    od.rounded_rectangle((bx, by, bx + bw - 1, by + bh - 1), radius=bh // 2, fill=(255, 255, 255, 0x33))
    od.rounded_rectangle((bx, by, bx + bw * 4 // 10 - 1, by + bh - 1), radius=bh // 2, fill=(0xEB, 0xEB, 0xEC, 255))
    im.alpha_composite(ov)
    x = c.s.img('pod_cache_x')
    if x is not None:
        im.alpha_composite(x, (x0 + O['HC_XX'] + (O['HC_XW'] - x.width) // 2, y0 + O['HC_XY'] + (ph - x.height) // 2))
    return c.bar(im)


def _extras(c):
    """The whole default Extras page (every item not on Home, in its groups), the navbar on top; tall."""
    import preview as P, preview_icons as PI, pod_pages as PG
    ids, off = PG.parse_menu_full(None)
    im = PI.pod_page(c.s, 'm1plus_extras', 24, order=P.extras_names(PG.extras_display(ids, off)[0]))
    return im.crop((0, 0, im.width, im.convert('RGB').getbbox()[3] + 1))


def extras(c):
    """Extras at the top: Play, Library."""
    return c.bar(_extras(c).crop((0, 0, 320, 450)))


def _scrolled(c, y):
    """Extras scrolled so content row y (from the navbar's bottom) is at the top; y None: to the end."""
    im = _extras(c); out = im.crop((0, 0, 320, 450))
    y = im.height - 50 - 400 if y is None else y
    out.paste(im.crop((0, 50 + y, 320, 50 + y + 400)), (0, 50))
    return c.bar(out)


def extras_mid(c):
    """Extras scrolled one screen down: the rest of Library, the start of Collections."""
    return _scrolled(c, 380)


def extras_end(c):
    """Extras scrolled to its end: Collections, Streaming, Tools."""
    return _scrolled(c, None)


SHOTS = {'extras': extras, 'extras-mid': extras_mid, 'extras-end': extras_end, 'library-build': library_build,'home-menu': home_menu, 'minibar': minibar, 'software-update': software_update, 'update-library': update_library}
