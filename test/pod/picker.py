"""The Add to Playlist picker (patch/picker.c, patch/playlists.c pick mode, docs/modules/picker.md): opened over a page that owns the stock list, it copies the list
and the marks, shows the Playlists page as a list with "New playlist" and "Favorites" first and right-side checkboxes (selected / unselect / partial minus), keeps the
caller's browsing record through its own stock queries; taps toggle pending adds and removes (showing × and ✓ in the navbar), ✓ commits all changes (batch_add_file
for adds, so_remove_ids for playlist removes, deleteMusicFromFav for Favourites removes), toasts once and closes; Back closes directly when clean or asks
"Discard changes?" when dirty; New playlist creates the playlist and auto-checks it in the open picker; where the page cannot open the caller gets -1 (fallback)."""
import importlib.util, os, sys
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)


def playlists_module():
    """test/pod/playlists.py's helpers (its machine, page opener, loader and tap), loaded as test/patch.py loads it."""
    mod = sys.modules.get('podtest_playlists')
    if mod is None:
        spec = importlib.util.spec_from_file_location('podtest_playlists', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'playlists.py'))
        mod = importlib.util.module_from_spec(spec)
        sys.modules['podtest_playlists'] = mod
        spec.loader.exec_module(mod)
    return mod


LIB, CLS = 0xf001, 0xf001
NAV_TITLE, G_CLASS, CLASSINFO = pod.DATA['NAV_TITLE'][0], pod.DATA['G_CLASS_TYPE'][0], pod.DATA['CLASSINFO'][0]
SHOWLIST, SEL_VEC = pod.DATA['PDEQ_SHOWLIST'][0], pod.DATA['SEL_VEC'][0]
LISTS = [(1, 'Road Trip', [0, 1, 2, 3]), (2, 'Late Night', [1, 4]), (3, 'Focus', [5])]


def caller(PL, windows=None):
    """The machine with a Songs-like caller: six songs in *pdeq_showlist, rows 1 and 3 marked, the browsing record the page would have."""
    m = PL.PM(LISTS)
    if windows: m.windows.update(windows)
    m.songs = [m.record(title=f'S{i}', path=f'/mnt/mmc/s/{i}.flac', rid=100 + i) for i in range(6)]
    m.setword(SHOWLIST, m.new_deque(m.songs))
    m.u.mem_write(NAV_TITLE, b'Songs title\0'); m.setword(G_CLASS, CLS); m.setword(CLASSINFO, CLS); m.setword(CLASSINFO + 4, 77)
    m.setword(SEL_VEC, m.alloc(8))   # the stock vector exists
    m.class_lists[0xf00a] = []   # Favourites empty (the picker reads it for its checkbox)
    m.sel = m.alloc(8); m.u.mem_write(m.sel, bytes([0b00001010]))
    return m


def record_ok(m):
    return m.word(G_CLASS) == CLS and m.read_cstr(NAV_TITLE) == 'Songs title' and m.word(CLASSINFO) == CLS and m.word(CLASSINFO + 4) == 77


def open_picker(m, count=6):
    r = m.call(PSYMS['picker_open'], a0=CLS, a1=count, a2=m.sel, count=60000000)
    return r, list(m.calls)


def destroy(m):
    fn, c = m.bound[(m.window, O['EVT_DESTROY'])]
    m.call(fn, a0=c, a1=0, count=20000000)


def run(ctx):
    expect = ctx.expect
    PL = playlists_module()
    ROW = O['LIST_ROW_H']
    MARK = O['SG_MARK']
    MARK_X = 320 - 16 - MARK
    vis = PL.vis

    def marks(m):
        """Returns ({row: kind}, widths) from painting the picker: kind is 'on' (selected), 'off' (unselect), or 'part' (partial minus)."""
        blits, texts, styles = PL.paint(m)
        got = {}
        for b in blits:
            if b[2][0] == MARK_X and b[2][2:] == (MARK, MARK) and b[0] in m.bitmaps:
                row = (b[2][1] - PL.TOP) // ROW
                px_mid = PL.pixel(m, b[0], MARK // 2, MARK // 2)
                px_top = PL.pixel(m, b[0], MARK // 2, 6)
                if px_mid == 0xff2222ee:
                    got[row] = 'on'
                elif px_mid == 0xff111111:
                    got[row] = 'off'
                elif (px_mid & 0xffffff) == 0 and (px_top & 0xffffff) == 0x938e8e:
                    got[row] = 'part'
        widths = {t: w for (t, (x, y, w, h)), s in zip(texts, styles) if s == 'label_row_title'}
        return got, widths

    # 1. Opening: the page, the copies, the navbar
    m = caller(PL)
    r, calls = open_picker(m)
    t, back, done = m.widgets['label_title'], m.widgets['btn_return'], m.widgets['btn_backtoplayer']
    expect(r == 1 and ('window_open', 'm1plus_playlists') in calls and not [c for c in calls if c[0] == 'navigator_to_with_context'],
           'picker_open opens our Playlists page (1); the stock playlist_page is not opened')
    expect(('widget_set_text_utf8', m.widgets['pl_title'], 'Add to Playlist') in calls, 'the large title reads Add to Playlist too')
    expect(('widget_set_tr_text', t, 'Add to Playlist') in calls and all(vis(m, n) == (0, 0) for n in ('btn_plactions', 'btn_more', 'btn_backtoplayer'))
           and vis(m, 'btn_return')[0] == 1 and ('widget_resize', t, O['SG_SELALL_X'] - O['NAV_TITLE_X'], 22) in calls,
           'the title is Add to Playlist; list-plus, "..." and Done (btn_backtoplayer) are hidden at rest; Back stays')
    expect(m.props.get((done, 'style:normal:icon')) == 'ah_nav_done' and m.props.get((done, 'style:pressed:icon')) == 'ah_nav_done_down',
           'Done (btn_backtoplayer) carries the ah_nav_done check icon')
    blits, texts, styles = PL.settle(m)
    titles = [x for x, s in zip(texts, styles) if s == 'label_row_title']
    subs = [x for x, s in zip(texts, styles) if s == 'label_row_sub']
    expect([x[0] for x in titles] == ['playlist_create', 'Favorites', 'Focus', 'Late Night', 'Road Trip'] and [x[0] for x in subs] == ['1 track', '2 tracks', '4 tracks'],
           f'a list: playlist_create (New playlist) and Favorites pinned first (no count), then the playlists in the page\'s name order (A-Z) with their counts ({[x[0] for x in titles]}, {[x[0] for x in subs]})')
    expect(m.word(m.widgets['view_grid'] + 0xc) == PL.TOP + 5 * ROW, 'five rows high, under the title block')
    got, widths = marks(m)
    expect(got == {1: 'off', 2: 'off', 3: 'off', 4: 'off'} and widths['playlist_create'] == O['LIST_TEXT_W']
           and widths['Favorites'] == widths['Road Trip'] == MARK_X - 10 - O['LIST_TEXT_X'],
           f'rows 1..4 show unchecked circles at MARK_X and clip text before them; New playlist has no circle ({got}, {widths})')
    for saved, want in ((b'1\n', ['Focus', 'Late Night', 'Road Trip']), (b'b\n', ['Road Trip', 'Late Night', 'Focus']), (b'a\n', ['Road Trip', 'Late Night', 'Focus'])):
        m2 = caller(PL); m2.fs['/mnt/data/m1plus/playlists-sort'] = saved
        open_picker(m2); blits, texts, styles = PL.settle(m2)
        got_t = [x[0] for x, s in zip(texts, styles) if s == 'label_row_title'][2:]
        expect(got_t == want, f'the saved order {saved!r} orders the picker\'s playlists ({got_t})')
    m2 = caller(PL); m2.fs['/mnt/data/m1plus/playlists-sort'] = b'1\n'; m2.fs['/mnt/data/m1plus/playlists-meta'] = b'M1PLMETA 1\n1 5 5 0 Road Trip\n'
    open_picker(m2); blits, texts, styles = PL.settle(m2)
    got_t = [x[0] for x, s in zip(texts, styles) if s == 'label_row_title'][2:]
    expect(got_t[0] == 'Road Trip', f'Date Added: the picker follows the Playlists page\'s date order too, the stamped playlist first ({got_t})')
    expect(record_ok(m), 'the browsing class, classinfo[0..1] and the navigation title are the caller\'s after the picker\'s own stock queries')

    # 2. Tapping a playlist row toggles it, shows × + ✓ in navbar, and ✓ commits the stock add and closes
    m.setword(CLASSINFO + 4, 5); m.u.mem_write(NAV_TITLE, b'x\0')
    calls = PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    expect(not [c for c in calls if c[0] in ('batch_add_file', 'window_close', 'toast')],
           'a tap on Late Night toggles pending state without adding or closing yet')
    expect(vis(m, 'btn_backtoplayer') == (1, 1) and m.props.get((back, 'style:normal:icon')) == 'ah_nav_close',
           'pending change: Back turns into × (ah_nav_close) and ✓ (btn_backtoplayer) appears')
    expect(marks(m)[0][3] == 'on', 'Late Night now shows the checked mark')
    m.calls = []
    m.click('btn_backtoplayer')
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(len(add) == 1 and add[0][1:3] == (CLS, O['CLASS_PLAYLISTS']) and add[0][5] == 2 and add[0][6] == [1, 3] and add[0][4] == m.word(SEL_VEC),
           f'Done: batch_add_file({CLS:#x}, 0xf00b, list, the stock vector, 2) with rows 1 and 3 selected ({add})')
    expect(add and add[0][3] != m.word(SHOWLIST) and [m.deques[add[0][3]][i] for i in range(6)] == m.songs,
           'the list is the picker\'s copy of the songs (the page\'s own queries replaced *pdeq_showlist)')
    expect([c for c in m.calls if c[0] == 'select_recordinit'] == [('select_recordinit', 6)] and [c[1] for c in m.calls if c[0] == 'set_selectindex'] == [1, 3],
           'the stock vector is filled from the marks just before')
    expect(('toast', 'msg_addplaylistsuccess', 1, 2000) in m.calls and ('window_close', m.window) in m.calls and not [c for c in m.calls if c[0] == 'navigator_back'],
           'the stock "Added To Playlist" message, then the picker\'s window is closed')
    expect(m.fs.get('/mnt/data/m1plus/playlists-meta') == b'M1PLMETA 1\n2 0 %d 0 Late Night\n' % m.wall, f'the playlist is stamped as updated ({m.fs.get("/mnt/data/m1plus/playlists-meta")})')
    m.calls = []
    m.click('btn_backtoplayer')
    expect(not [c for c in m.calls if c[0] == 'batch_add_file'], 'a second tap on Done commits nothing again')
    destroy(m)
    expect(record_ok(m), 'the page gone: the caller\'s browsing record is back')
    m.setword(SHOWLIST, m.new_deque(m.songs))
    r, calls = open_picker(m)
    expect(r == 1, 'and a new picker opens')
    destroy(m)

    # 2b. The Favourites row: toggle + Done calls batch_add_file(class, 0xf00a, list, vector, 0), msg_addfavsuccess
    m = caller(PL)
    open_picker(m); PL.settle(m)
    PL.tap(m, 100, PL.TOP + ROW + 20)
    expect(marks(m)[0][1] == 'on' and vis(m, 'btn_backtoplayer') == (1, 1), 'tapping Favorites checks it and shows Done')
    m.calls = []
    m.click('btn_backtoplayer')
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(len(add) == 1 and add[0][1:3] == (CLS, 0xf00a) and add[0][5] == 0 and add[0][6] == [1, 3] and add[0][4] == m.word(SEL_VEC),
           f'Favorites + Done: batch_add_file({CLS:#x}, 0xf00a, list, the stock vector, 0) with rows 1 and 3 selected ({add})')
    expect(('toast', 'msg_addfavsuccess', 1, 2000) in m.calls and ('window_close', m.window) in m.calls
           and not [c for c in m.calls if c[0] == 'toast' and c[1] != 'msg_addfavsuccess'],
           'the stock "Added To Fav" message, then the picker\'s window is closed')
    destroy(m)
    expect(record_ok(m), 'the page gone: the caller\'s browsing record is back')

    # 3. New playlist: our keyboard; its Done creates the playlist, reloads keeping existing pending marks, and auto-checks the new playlist
    m = caller(PL)
    open_picker(m); PL.settle(m)
    PL.tap(m, 100, PL.TOP + ROW + 20)   # check Favorites before creating a new playlist
    m.calls = []
    calls = PL.tap(m, 100, PL.TOP + 20)
    expect(('window_open', 'm1plus_keyboard') in calls and not [c for c in calls if c[0] in ('batch_add_file', 'createPlayListItem', 'window_close')],
           'the New playlist row opens the keyboard; nothing is made or added yet')
    for ret, key in ((-1, 'msg_playlistfull'), (-2, 'msg_playlistexist')):
        m.create_ret = ret
        m.call(PSYMS['pl_named'], a0=m.cstr('Mix'), count=40000000)
        expect([c for c in m.calls if c[0] == 'toast'] == [('toast', key, 1, 2000)] and not [c for c in m.calls if c[0] in ('batch_add_file', 'window_close')],
               f'{key}: the stock message, nothing added, the picker stays')
    m.create_ret = 9
    m.playlists.append(PL.PM.rec(m, 9, 'Mix', 0))
    m.playlist_songs[9] = []
    m.calls = []
    m.call(PSYMS['pl_named'], a0=m.cstr('Mix'), count=40000000)
    expect(('createPlayListItem', 'Mix', 4) in m.calls and not [c for c in m.calls if c[0] in ('batch_add_file', 'window_close')],
           'New playlist Done creates the playlist and keeps the picker open (no immediate add or close)')
    PL.settle(m)
    # Order A-Z: New(0), Favorites(1), Focus(2), Late Night(3), Mix(4), Road Trip(5)
    got = marks(m)[0]
    expect(got.get(1) == 'on' and got.get(4) == 'on' and vis(m, 'btn_backtoplayer') == (1, 1),
           f'New playlist "Mix" (row 4) is auto-checked and existing pending Favorites (row 1) is preserved ({got})')
    m.calls = []
    m.click('btn_backtoplayer')
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(len(add) == 2 and (add[0][2], add[0][5]) == (0xf00a, 0) and (add[1][2], add[1][5]) == (O['CLASS_PLAYLISTS'], 9)
           and ('toast', 'Playlists updated', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'Done commits both Favorites and the new playlist Mix, toasts "Playlists updated", and closes ({add})')
    expect(record_ok(m), 'the browsing record is the caller\'s after the creating queries')
    destroy(m)

    # New playlist & Favorites row artwork (plus and star)
    m = caller(PL)
    open_picker(m); PL.settle(m)
    blits, texts, styles = PL.paint(m)
    white = sorted((f[3], f[4]) for f in m.fills if f[0] == 0xffffffff)
    expect([f for f in m.fills if f[0] == 0xff2e2c2c and f[3] == O['LIST_ART'] and f[4] == O['LIST_ART'] - 4] and white == [(2, 20), (20, 2)],
           f'the New playlist row paints a dark square and a white plus (two bars, {white})')
    title0 = next(x for x, s in zip(texts, styles) if s == 'label_row_title')
    expect(title0[1][1] == PL.TOP + (ROW - O['LIST_TITLE_H']) // 2, f'the New playlist title is centred in the row ({title0})')
    ay = PL.TOP + ROW + O['LIST_ART_Y']
    star = [b for b in blits if b[2][2] == 24 and b[2][3] == 24 and b[2][1] == ay + (O['LIST_ART'] - 24) // 2]
    expect(len([f for f in m.fills if f[0] == 0xff2e2c2c and f[3] == O['LIST_ART'] and f[4] == O['LIST_ART'] - 4]) == 2 and len(star) == 1
           and star[0][2][0] == O['LIST_ART_X'] + (O['LIST_ART'] - 24) // 2, f'the Favorites row paints the dark square and the star centred in it ({star})')
    if star:
        a = lambda x, y: PL.pixel(m, star[0][0], x, y) >> 24
        rgb = {PL.pixel(m, star[0][0], x, y) & 0xffffff for x in range(24) for y in range(24)}
        expect(a(12, 12) == 255 and a(12, 4) > 200 and a(0, 0) == 0 and a(23, 0) == 0 and a(1, 9) == 0 and a(12, 0) == 0 and a(5, 20) == 0 and a(7, 19) > 0 and a(12, 19) == 0 and rgb == {0xffffff},
               'the star: opaque at its centre and top point, empty at the corners, white')
    title1 = [x for x, s in zip(texts, styles) if s == 'label_row_title'][1]
    expect(title1[0] == 'Favorites' and title1[1][1] == PL.TOP + ROW + (ROW - O['LIST_TITLE_H']) // 2, f'the Favorites title is centred in its row ({title1})')
    destroy(m)

    # 4. Back / Discard confirm: clean closes directly; dirty asks "Discard changes?"
    m = caller(PL)
    open_picker(m); PL.settle(m)
    m.calls = []
    m.click('btn_return')
    expect(('navigator_back',) in m.calls and not [c for c in m.calls if c[0] in ('confirm', 'batch_add_file', 'toast')],
           'Back when clean closes directly with no confirm dialog')
    destroy(m)

    m = caller(PL)
    open_picker(m); PL.settle(m)
    back = m.widgets['btn_return']
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    expect(m.props.get((back, 'style:normal:icon')) == 'ah_nav_close' and vis(m, 'btn_backtoplayer') == (1, 1),
           'dirty state: Back becomes × and Done appears')
    # Toggling back to original restores clean state
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    expect(m.props.get((back, 'style:normal:icon')) == 'ah_nav_back' and vis(m, 'btn_backtoplayer') == (0, 0),
           'toggling back to original restores < and hides Done')
    # Make dirty again, tap × with confirm=No -> stays; confirm=Yes -> navigator_back, nothing committed
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    m.confirm_yes = False; m.calls = []
    m.click('btn_return')
    expect([c for c in m.calls if c[0] == 'confirm'] == [('confirm', 'Discard changes?', O['CONFIRM_KIND_WRAP'])]
           and ('navigator_back',) not in m.calls and marks(m)[0][3] == 'on',
           'Discard confirm No: asks "Discard changes?", stays in picker with selection intact')
    m.confirm_yes = True; m.calls = []
    m.click('btn_return')
    expect([c for c in m.calls if c[0] == 'confirm'] == [('confirm', 'Discard changes?', O['CONFIRM_KIND_WRAP'])]
           and ('navigator_back',) in m.calls and not [c for c in m.calls if c[0] in ('batch_add_file', 'toast')],
           'Discard confirm Yes: closes with navigator_back and nothing committed')
    m.u.mem_write(NAV_TITLE, b'x\0')
    destroy(m)
    expect(record_ok(m), 'and the browsing record is put back')

    # 5. Where it cannot open: -1 and nothing left behind (the caller falls back to the stock picker)
    m = caller(PL)
    r, calls = open_picker(m, count=5)
    expect(r == 0xffffffff and not [c for c in calls if c[0] == 'window_open'], 'a list that is not the one the marks are of: -1, no window')
    m.setword(SHOWLIST, 0)
    r, calls = open_picker(m)
    expect(r == 0xffffffff, 'no stock list: -1')
    m = caller(PL, {'m1plus_playlists': 0})
    r, calls = open_picker(m)
    expect(r == 0xffffffff and record_ok(m), 'a window that does not open: -1')
    m.windows.clear()
    r, calls = open_picker(m)
    expect(r == 1, 'and the state it left lets a picker open afterwards')
    destroy(m)
    m.calls = []
    r, calls = open_picker(m, count=6)
    expect(r == 1, 'a picker opens again after the last one went')
    r2, calls = open_picker(m)
    expect(r2 == 0xffffffff, 'but not twice')
    destroy(m)

    # 6. Over our own Songs page of a playlist (the Playlists page is below it): that page's state comes back when the picker goes
    m = caller(PL)
    PL.open_page(m); PL.settle(m)
    first_bound = m.bound[(m.window, O['EVT_DESTROY'])]
    m.setword(SHOWLIST, m.new_deque(m.songs))
    m.u.mem_write(NAV_TITLE, b'Songs title\0'); m.setword(G_CLASS, CLS); m.setword(CLASSINFO, CLS); m.setword(CLASSINFO + 4, 77)
    r, calls = open_picker(m)
    expect(r == 1, 'the picker opens over a Playlists page that is already open')
    blits, texts, styles = PL.settle(m)
    expect([x[0] for x, s in zip(texts, styles) if s == 'label_row_title'][:2] == ['playlist_create', 'Favorites'], 'the picker is the list with New playlist and Favorites first')
    destroy(m)
    blits, texts, styles = PL.paint(m)
    expect([x[0] for x, s in zip(texts, styles) if s == 'label_grid_title'][:3] == ['Focus', 'Late Night', 'Road Trip'] and first_bound,
           'the Playlists page below is as it was: its grid, its tiles')
    expect(record_ok(m), 'and the caller\'s record is back')

    # 7. One record that is in no shown list (Now Playing's Add to playlist): toggle + Done
    m = caller(PL)
    rec = m.record(title='Playing', path='/mnt/mmc/p/1.flac', rid=900)
    m.setword(SHOWLIST, 0); m.calls = []
    r = m.call(PSYMS['picker_open_rec'], a0=CLS, a1=rec, count=60000000)
    expect(r == 1 and ('window_open', 'm1plus_playlists') in m.calls and not [c for c in m.calls if c[0] == 'navigator_to_with_context'],
           'picker_open_rec opens our Playlists page (1) with no stock list at all')
    r2 = m.call(PSYMS['picker_open_rec'], a0=CLS, a1=rec, count=60000000)
    expect(r2 == 0xffffffff, 'but not twice')
    PL.settle(m)
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    m.calls = []
    m.click('btn_backtoplayer')
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(len(add) == 1 and add[0][1:3] == (CLS, O['CLASS_PLAYLISTS']) and add[0][5] == 2 and add[0][6] == [0] and m.deques[add[0][3]] == [rec]
           and [c for c in m.calls if c[0] == 'select_recordinit'] == [('select_recordinit', 1)] and ('toast', 'msg_addplaylistsuccess', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'Now Playing record: toggle Late Night + Done adds row 0 and closes ({add})')
    destroy(m)
    expect(record_ok(m), 'the page gone: the browsing record is as it was')
    r = m.call(PSYMS['picker_open_rec'], a0=CLS, a1=0, count=60000000)
    expect(r == 0xffffffff and not [c for c in m.calls[-3:] if c[0] == 'window_open'], 'no record: -1')
    m = caller(PL, {'m1plus_playlists': 0})
    r = m.call(PSYMS['picker_open_rec'], a0=CLS, a1=m.record(rid=901), count=60000000)
    expect(r == 0xffffffff and record_ok(m), 'a window that does not open: -1, nothing left behind')
    m.windows.clear()
    r, calls = open_picker(m)
    expect(r == 1, 'and a picker opens afterwards')
    destroy(m)

    # 8. Membership states, removing from playlists & Favorites, partial 3-state cycle, multi-playlist commit, folders
    def there(fav=True, marks_bits=0b00001010, folder=None):
        m = caller(PL)
        m.songs = [m.record(title=f'S{i}', path=f'/mnt/mmc/m/{i}/1.flac', rid=100 + i) for i in range(6)]
        if folder is not None: m.setword(m.songs[folder] + O['REC_TYPE'], 4)
        m.setword(SHOWLIST, m.new_deque(m.songs)); m.u.mem_write(m.sel, bytes([marks_bits]))
        if fav: m.fav_rows = [('1.flac', f'/mnt/mmc/m/{i}/1.flac', f'S{i}') for i in (1, 3, 5)]
        open_picker(m); PL.settle(m)
        return m

    # 8a. Initial states: Favorites (1) & Road Trip (4) checked; Late Night (3) partial (1 of 2); Focus (2) unchecked
    m = there()
    got, _ = marks(m)
    expect(got == {1: 'on', 2: 'off', 3: 'part', 4: 'on'}, f'initial marks: Favorites & Road Trip checked, Late Night partial, Focus unchecked ({got})')
    expect(record_ok(m), 'the browsing record is put back after the Favourites query')
    # Partial 3-state cycle on Late Night (row 3): part -> on -> off -> part
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    expect(marks(m)[0][3] == 'on' and vis(m, 'btn_backtoplayer') == (1, 1), 'partial tap 1 -> checked (add remaining)')
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    expect(marks(m)[0][3] == 'off' and vis(m, 'btn_backtoplayer') == (1, 1), 'partial tap 2 -> unchecked (remove existing)')
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    expect(marks(m)[0][3] == 'part' and vis(m, 'btn_backtoplayer') == (0, 0), 'partial tap 3 -> back to partial (clean)')
    # Tap 1 + Done on partial Late Night: adds and says "Added 1 of 2 songs"
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    m.calls = []
    m.click('btn_backtoplayer')
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(len(add) == 1 and add[0][5] == 2 and add[0][6] == [1, 3] and ('toast', 'Added 1 of 2 songs', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'partial row + Done: adds remaining and toasts "Added 1 of 2 songs" ({add})')
    destroy(m)

    # 8b. Uncheck already-checked playlist (Road Trip, id 1: holds [0, 1, 2, 3] with rids 1000..1003; marked are 1 and 3 -> rids 1001, 1003)
    m = there()
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)
    expect(marks(m)[0][4] == 'off' and vis(m, 'btn_backtoplayer') == (1, 1), 'unchecking Road Trip clears its mark and enables Done')
    m.calls = []
    m.click('btn_backtoplayer')
    del_ids = [c[3] for c in m.calls if c[0] == 'toolsDeleteItemById' and c[1] == 'playlist']
    expect(del_ids == [1001, 1003] and not [c for c in m.calls if c[0] in ('batch_add_file', 'batch_delete_file')]
           and ('toast', 'Removed from Playlist', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'uncheck Road Trip + Done: removes ONLY matching row ids [1001, 1003] via toolsDeleteItemById, toasts "Removed from Playlist", closes ({del_ids})')
    expect(m.fs.get('/mnt/data/m1plus/playlists-meta') == b'M1PLMETA 1\n1 0 %d 0 Road Trip\n' % m.wall, 'removed playlist is stamped updated')
    destroy(m)

    # 8c. Uncheck already-checked Favorites (row 1): deleteMusicFromFav per marked song, "Removed from Favorites"
    m = there()
    has = lambda i: m.call(PSYMS['fs_has'], a0=m.cstr('1.flac'), a1=m.cstr(f'/mnt/mmc/m/{i}/1.flac'), count=4000000) & 0xff   # the favourites set (patch/favset.c): the Songs pages' stars
    expect([has(1), has(3), has(5), has(2)] == [1, 1, 1, 0], 'the favourites set has the three favourites')
    PL.tap(m, 100, PL.TOP + ROW + 20)
    m.calls = []
    m.click('btn_backtoplayer')
    dfav = [c for c in m.calls if c[0] == 'deleteMusicFromFav']
    expect(len(dfav) == 2 and len(m.fav_rows) == 1 and m.fav_rows[0][2] == 'S5'
           and ('toast', 'Removed from Favorites', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'uncheck Favorites + Done: deleteMusicFromFav called for rows 1 & 3 (S5 stays), toasts "Removed from Favorites" ({dfav}, {m.fav_rows})')
    expect([has(1), has(3), has(5)] == [0, 0, 1], 'removing favourites makes the set dirty: the next lookup has the two songs gone')
    destroy(m)
    # 8c2. Check Favorites on: batch_add_file (stubbed here: the test adds the rows itself); the set is read again, so the new favourite is in it
    m = there(fav=False, marks_bits=0)
    has = lambda i: m.call(PSYMS['fs_has'], a0=m.cstr('1.flac'), a1=m.cstr(f'/mnt/mmc/m/{i}/1.flac'), count=4000000) & 0xff
    expect(has(1) == 0, 'no favourites yet')
    PL.tap(m, 100, PL.TOP + ROW + 20)
    m.click('btn_backtoplayer')
    m.fav_rows.append(('1.flac', '/mnt/mmc/m/1/1.flac', 'S1'))
    expect(any(c[0] == 'batch_add_file' for c in m.calls) and has(1) == 1, 'adding to Favorites makes the set dirty: the next lookup has the song')
    destroy(m)

    # 8d. Multi-playlist mix: remove from Road Trip (row 4) + add to Focus (row 2) in one Done
    m = there()
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # uncheck Road Trip
    PL.tap(m, 100, PL.TOP + 2 * ROW + 20)   # check Focus
    m.calls = []
    m.click('btn_backtoplayer')
    del_ids = [c[3] for c in m.calls if c[0] == 'toolsDeleteItemById']
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(del_ids == [1001, 1003] and len(add) == 1 and add[0][5] == 3
           and ('toast', 'Playlists updated', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'multi-playlist commit: adds to Focus (3) and removes from Road Trip ([1001, 1003]), toasts "Playlists updated" ({add}, {del_ids})')
    destroy(m)

    # 8e. Folder among marks: all unchecked initially, toggle + Done adds with stock message (never partial/remove)
    m = there(folder=3)
    got, _ = marks(m)
    expect(got == {1: 'off', 2: 'off', 3: 'off', 4: 'off'}, f'a folder among marks: all rows start unchecked ({got})')
    PL.tap(m, 100, PL.TOP + 3 * ROW + 20)
    m.calls = []
    m.click('btn_backtoplayer')
    expect(('toast', 'msg_addplaylistsuccess', 1, 2000) in m.calls and [c for c in m.calls if c[0] == 'batch_add_file'],
           'folder among marks + Done adds with the stock message, not "Added 1 of 2 songs"')
    destroy(m)

    # 8f. Now Playing single song (picker_open_rec): Road Trip and Late Night both start checked
    m = caller(PL)
    m.setword(SHOWLIST, 0)
    m.call(PSYMS['picker_open_rec'], a0=CLS, a1=m.record(title='Playing', path='/mnt/mmc/m/1/1.flac', rid=900), count=60000000)
    PL.settle(m)
    got, _ = marks(m)
    expect(got == {1: 'off', 2: 'off', 3: 'on', 4: 'on'}, f'one record (Now Playing): Road Trip and Late Night start checked ({got})')
    destroy(m)

    # 9. Unscanned rows (P1): no checkbox before scan; tapping an unscanned row that holds songs reveals its real mark without queueing a removal
    m = caller(PL)
    m.songs = [m.record(title=f'S{i}', path=f'/mnt/mmc/m/{i}/1.flac', rid=100 + i) for i in range(6)]
    m.setword(SHOWLIST, m.new_deque(m.songs)); m.u.mem_write(m.sel, bytes([0b00001010]))
    open_picker(m)
    expect(marks(m)[0] == {}, f'before membership scan finishes, rows show no checkbox ({marks(m)[0]})')
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # Road Trip (unscanned, holds both marked songs)
    expect(marks(m)[0].get(4) == 'on' and vis(m, 'btn_backtoplayer') == (0, 0),
           f'first tap on unscanned Road Trip reveals its checked mark without queueing a removal ({marks(m)[0]}, {vis(m, "btn_backtoplayer")})')
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # second tap now intentionally unchecks it
    expect(marks(m)[0].get(4) == 'off' and vis(m, 'btn_backtoplayer') == (1, 1),
           'second tap on now-scanned Road Trip queues removal and shows Done')
    PL.tap(m, 100, PL.TOP + 2 * ROW + 20)   # Focus (unscanned, holds 0 marked songs) -> non-destructive add works in one tap
    expect(marks(m)[0].get(2) == 'on', 'tapping unscanned empty Focus adds it in one tap')
    destroy(m)

    # 10. Failed saves (P2): failures toast an error, keep the picker open, and retain failed edits for retry
    # 10a. Two failed adds (SEL_VEC cleared -> so_selection fails)
    m = there(fav=False)
    PL.tap(m, 100, PL.TOP + ROW + 20)       # Favorites
    PL.tap(m, 100, PL.TOP + 2 * ROW + 20)   # Focus
    saved_sel = m.word(SEL_VEC)
    m.setword(SEL_VEC, 0); m.calls = []
    m.click('btn_backtoplayer')
    expect(('toast', 'msg_addfailed', 1, 2000) in m.calls and ('window_close', m.window) not in m.calls
           and vis(m, 'btn_backtoplayer') == (1, 1) and marks(m)[0][1] == 'on' and marks(m)[0][2] == 'on',
           'two failed adds: toasts msg_addfailed, keeps picker open and retains both pending edits')
    # Retry once SEL_VEC is available: both succeed and close
    m.setword(SEL_VEC, saved_sel); m.calls = []
    m.click('btn_backtoplayer')
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(len(add) == 2 and ('toast', 'Playlists updated', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'retry after failed adds succeeds, toasts "Playlists updated", and closes ({add})')
    destroy(m)

    # 10b. Single removal failure (no matching rows removed -> picker_remove returns 0)
    m = there()
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # uncheck Road Trip
    m.playlist_songs[1] = []                 # simulate removal failure (0 rows deleted)
    m.calls = []
    m.click('btn_backtoplayer')
    expect(('toast', "Can't remove from playlist", 1, 2000) in m.calls and ('window_close', m.window) not in m.calls
           and vis(m, 'btn_backtoplayer') == (1, 1) and marks(m)[0][4] == 'off',
           'failed playlist removal: toasts "Can\'t remove from playlist", keeps picker open and retains pending removal')
    destroy(m)

    # 10c. Partial removal failure: row 1001 deleted, row 1003 fails -> picker stays open with removal pending; retry deletes 1003 and closes
    m = there()
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # uncheck Road Trip (rows 1001 and 1003)
    fail_id = [1003]
    orig_hook = m._hook
    def partial_del_hook(u, address, size, ud):
        if m.handlers.get(address) == 'toolsDeleteItemById' and fail_id and u.reg_read(UC_MIPS_REG_A2) == fail_id[0]:
            fail_id.pop()
            m.calls.append(('toolsDeleteItemById_fail', u.reg_read(UC_MIPS_REG_A2)))
            u.reg_write(UC_MIPS_REG_V0, 0); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
            return
        return orig_hook(u, address, size, ud)
    m._hook = partial_del_hook
    m.calls = []
    m.click('btn_backtoplayer')
    rem_ids = [m.word(r + O['REC_ID']) for r in m.playlist_songs[1]]
    expect(('toolsDeleteItemById_fail', 1003) in m.calls and 1001 not in rem_ids and 1003 in rem_ids
           and ('toast', "Can't remove from playlist", 1, 2000) in m.calls and ('window_close', m.window) not in m.calls
           and vis(m, 'btn_backtoplayer') == (1, 1) and marks(m)[0][4] == 'off',
           f'partial removal failure (1001 deleted, 1003 failed): toasts error, keeps picker open with pending removal ({rem_ids})')
    m.calls = []
    m.click('btn_backtoplayer')   # retry: deletes remaining 1003, succeeds and closes
    rem_ids = [m.word(r + O['REC_ID']) for r in m.playlist_songs[1]]
    expect(1003 not in rem_ids and ('toast', 'Removed from Playlist', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'retry after partial removal deletes remaining 1003, toasts "Removed from Playlist", and closes ({rem_ids})')
    destroy(m)

    # 10d. After partial removal failure (1001 deleted, 1003 kept), membership is refreshed so re-checking shows partial and lets the user re-add 1001
    m = there()
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # uncheck Road Trip
    fail_id = [1003]
    orig_hook = m._hook
    def partial_del_hook2(u, address, size, ud):
        if m.handlers.get(address) == 'toolsDeleteItemById' and fail_id and u.reg_read(UC_MIPS_REG_A2) == fail_id[0]:
            fail_id.pop()
            u.reg_write(UC_MIPS_REG_V0, 0); u.reg_write(UC_MIPS_REG_PC, u.reg_read(UC_MIPS_REG_RA))
            return
        return orig_hook(u, address, size, ud)
    m._hook = partial_del_hook2
    m.click('btn_backtoplayer')   # 1001 deleted, 1003 failed -> Road Trip now holds 1 of 2 songs (partial), want stays -1
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # tap 1: reverts pending removal to refreshed partial state (NOT fully checked)
    expect(marks(m)[0][4] == 'part' and vis(m, 'btn_backtoplayer') == (0, 0),
           f'after partial failure, tapping Road Trip reveals refreshed partial mark, not full check ({marks(m)[0]})')
    PL.tap(m, 100, PL.TOP + 4 * ROW + 20)   # tap 2: queues adding missing 1001 back
    expect(marks(m)[0][4] == 'on' and vis(m, 'btn_backtoplayer') == (1, 1),
           'second tap queues adding missing song back and enables Done')
    m.calls = []
    m.click('btn_backtoplayer')
    add = [c for c in m.calls if c[0] == 'batch_add_file']
    expect(len(add) == 1 and add[0][5] == 1 and ('toast', 'Added 1 of 2 songs', 1, 2000) in m.calls and ('window_close', m.window) in m.calls,
           f'Done re-adds missing song to Road Trip and toasts "Added 1 of 2 songs" ({add})')
    destroy(m)

