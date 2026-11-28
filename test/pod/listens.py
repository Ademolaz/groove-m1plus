"""The listening history (patch/listens.c and its caller patch/scrobble.c, docs/modules/listens.md): on by default and apart from Scrobbling; a listen's line (the
play's start, the zone's offset, the seconds heard, the length, the tags, the path) in the local month's file; the seconds heard after it as "+" lines (the track left,
repeat one); local songs only; what writes nothing and is tried again; the switch; the boot hook. Read back through tools/listens_model.py. The compiled payload runs
under Unicorn with the stock calls mocked (scrobble.py's machines)."""
from harness import *   # noqa: F401,F403  (test/patch.py initialises the harness before loading a module)
import listens_model as LM

SC = sibling('scrobble')
MB = sibling('minibar')
podcasts = SC.podcasts
SETTING, LOG, WALL = SC.HISTORY, SC.LOG, SC.WALL
DIR = '/mnt/mmc/.m1plus/listens'
PATH = '/mnt/mmc/Music/Kind of Blue/02 Freddie.flac'
note, play, song, tick = SC.note, SC.play, SC.song, SC.tick


def machine(cls=None, scrobbling=False, history=True, read=True):
    """Scrobbling off unless asked; the history's file absent (its default, on), or "0" when history is False; both read (as the first poll would) unless read
    is False."""
    m = SC.machine(cls, on=scrobbling, history=history)
    if read: m.call(PSYMS['listens_setting'], count=200000); m.calls = []
    return m


def files(m): return sorted(p for p in m.fs if p.startswith(DIR + '/'))
def plays(m, month): return LM.parse(m.fs.get(f'{DIR}/{month}', b''))
def month(t=WALL, tz=0): return LM.month_name(t, tz // 60)
def heard(m, r, ln=300, upto=160):
    note(m, r, 0, ln); play(m, r, 1, upto, ln)


def line_tests(ctx):
    """On by default; the line at the listen; the rest heard as a "+" line; Scrobbling's log untouched."""
    expect = ctx.expect
    m = machine(); r = song(m)
    expect(m.call(PSYMS['listens_setting'], count=200000) == 1, 'no setting file: on (the default)')
    note(m, r, 0, 300); play(m, r, 1, 149, 300)
    expect(not files(m), '149 s of 300: nothing yet')
    note(m, r, 150, 300, 1000)
    f = f'{DIR}/{month()}'
    expect(files(m) == [f] and m.fs[f].decode() == f'M1L1\n{WALL}\t0\t150\t300\tMiles Davis\tKind of Blue\tFreddie Freeloader\t{PATH}\t2\t0\n',
           f'at the listen (half of it): the magic line, then the line in the start\'s month ({files(m)}, {m.fs.get(f)!r})')
    expect(LOG not in m.fs, 'Scrobbling off: no scrobble log')
    play(m, r, 151, 300, 300)
    expect(m.fs[f].decode().count('\n') == 2, 'the rest of the track: nothing written while it plays')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next'); note(m, r2, 0, 200, 1000)
    expect(m.fs[f].decode().endswith(f'\n+{WALL}\t150\n') and [(p.heard, p.title) for p in plays(m, month())] == [(300, 'Freddie Freeloader')],
           f'the next track: the 150 s heard after the line as one "+" line; the model sums 300 ({m.fs[f]!r})')
    # repeat one: the play before is over at the start again
    m = machine(); r = song(m); heard(m, r, 300, 200)
    note(m, r, 0, 300, 1000); again = m.wall; play(m, r, 1, 151, 300)
    ps = plays(m, month())
    expect([(p.start, p.heard) for p in ps] == [(WALL, 200), (again, 150)], f'back to the start mid-track: the first play gets its 50 s more, the second its own line ({ps})')
    m = machine(); r = song(m); heard(m, r, 300, 200); play(m, r, 201, 291, 300, step=10)
    note(m, r, 1, 300, 15000); again = m.wall - 1; play(m, r, 2, 151, 300)
    ps = plays(m, month())
    expect([(p.start, p.heard) for p in ps] == [(WALL, 300), (again, 150)], f'repeat one, looked at 9 s before the end and 1 s into the next play: the first play heard to its end ({ps})')
    # scrobbling on too: both, each once
    m = machine(scrobbling=True); r = song(m); heard(m, r)
    expect(len(SC.lines(m)) == 1 and len(plays(m, month())) == 1, 'Scrobbling on as well: one log line and one history line')
    # a seek, a pause: not heard
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 150, 300); note(m, r, 290, 300, 1000); m.status = 3; note(m, r, 290, 300, 600000)
    r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 200, 1000)
    expect([p.heard for p in plays(m, month())] == [150] and m.fs[f'{DIR}/{month()}'].decode().count('+') == 0,
           'a seek to the end and ten minutes paused there: nothing more heard, no "+" line')
    # a pause, the queue's end: what was heard so far goes to the card then (a player switched off from there loses nothing)
    m = machine(); r = song(m); heard(m, r, 300, 200); f = f'{DIR}/{month()}'
    m.status = 3; note(m, r, 200, 300, 1000)
    expect(m.fs[f].decode().endswith(f'\n+{WALL}\t50\n'), f'a pause 50 s after the line: a "+" line with them ({m.fs[f]!r})')
    note(m, r, 200, 300, 60000); note(m, r, 200, 300, 60000)
    expect(m.fs[f].decode().count('+') == 1, 'still paused: nothing more written')
    m.status = 2; play(m, r, 201, 250, 300); note(m, 0, dt=1000)
    expect([p.heard for p in plays(m, month())] == [250] and m.fs[f].decode().count('+') == 2, f'played on, then no track (the queue\'s end): one more "+" line, 250 s in all ({m.fs[f]!r})')
    r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 200, 1000)
    expect(m.fs[f].decode().count('+') == 2, 'the next track after that: nothing left to add')
    # the queue's end with only Home's bar ticking (patch/minibar.c): its tick passes no track on too
    class HM(MB.BM, podcasts.PM): pass
    m = machine(HM); m.status = 2; r = song(m); m.start(); m.first(); heard(m, r, 300, 200); f = f'{DIR}/{month()}'
    m.play([], 0); tick(m, 1000); m.tick()
    expect(m.fs[f].decode().endswith(f'\n+{WALL}\t50\n'), f'Home\'s bar at the queue\'s end: the 50 s after the line go to the card ({m.fs.get(f)!r})')
    m = machine(); r = song(m); heard(m, r, 300, 200); f = f'{DIR}/{month()}'
    m.fail.add(('write', f)); m.status = 3; note(m, r, 200, 300, 1000); m.fail.discard(('write', f))
    m.status = 2; play(m, r, 201, 220, 300); m.status = 3; note(m, r, 220, 300, 1000)
    expect([p.heard for p in plays(m, month())] == [220] and m.fs[f].decode().endswith(f'\n+{WALL}\t70\n'), f'a "+" line that could not be written: its seconds go with the next one ({m.fs[f]!r})')
    # the track number and the CUE track's start: a CUE image's tracks share one path
    m = machine(); r = song(m, track=5, cue=1234); heard(m, r)
    expect([(p.track, p.cue) for p in plays(m, month())] == [(5, 1234)], f'track 5 of a CUE image: its number and its start in the line ({plays(m, month())})')
    m = machine(); r = song(m, track=0); heard(m, r)
    expect([(p.track, p.cue) for p in plays(m, month())] == [(0, 0)], 'no track number, a plain file: 0 and 0')
    # a file left without its last newline (a cut write): the next line still stands alone
    m = machine(); f = f'{DIR}/{month()}'; m.dirs.update(('/mnt/mmc/.m1plus', DIR)); m.fs[f] = b'M1L1\n123\t0\t15'
    r = song(m); heard(m, r)
    expect(m.fs[f].startswith(b'M1L1\n123\t0\t15\x18\n') and [p.heard for p in plays(m, month())] == [150], f'a cut line before: closed with the mark and a newline first, the listen kept ({m.fs[f]!r})')
    m = machine(); m.dirs.update(('/mnt/mmc/.m1plus', DIR)); m.fs[f] = b'M1L'
    r = song(m); heard(m, r)
    expect(m.fs[f].startswith(b'M1L\x18\n') and [p.heard for p in plays(m, month())] == [150], f'a cut magic line: closed the same way, the listens after it read ({m.fs[f]!r})')
    # the tag reader's start: the track before it extrapolated to its end (scrobble.py's rule) and its rest added
    m = machine(podcasts.ID3); pa, pb = '/mnt/mmc/Music/a/1.flac', '/mnt/mmc/Music/a/2.flac'
    ra = song(m, path=pa); m.parse(pa, record=ra, title='A', artist='Art', album='Alb'); note(m, ra, 150, 300, 150000)
    f = f'{DIR}/{month()}'; before = m.fs[f]; m.calls = []
    rb = song(m, path=pb); tick(m, 300000); m.parse(pb, record=rb, title='B', artist='Art', album='Alb')
    expect(m.fs[f] == before and not [c for c in m.calls if c[0] == 'open' and c[1] == f], 'the tag reader\'s start: its "+" line is left for the next poll (no file written under the hook)')
    note(m, rb, 0, 200, 1000)
    ps = plays(m, month())
    expect([(p.title, p.heard, p.path) for p in ps] == [('A', 300, pa)], f'first seen at 150 s, the next start 300 s later: the line at 150 s, then at the next poll 150 s to its end ({ps})')


def zone_tests(ctx):
    """The local calendar month and the zone's offset."""
    expect = ctx.expect
    jan31 = 1801436400   # 2027-01-31 23:00 UTC
    for tz, name, off in ((8 * 3600, '2027-02', 480), (-5 * 3600, '2027-01', -300), (0, '2027-01', 0), (int(5.5 * 3600), '2027-02', 330), (-12 * 3600, '2027-01', -720), (14 * 3600, '2027-02', 840)):
        m = machine(); m.wall = jan31; m.tz = tz; r = song(m); heard(m, r)
        ps = plays(m, name)
        expect(files(m) == [f'{DIR}/{name}'] and [(p.start, p.offset) for p in ps] == [(jan31, off)] and LM.month_name(jan31, off) == name,
               f'2027-01-31 23:00 UTC at UTC{off / 60:+g}: the file {name}, offset {off} min ({files(m)}, {ps})')
    m = machine(); m.wall = jan31 + 3540; r = song(m)   # 23:59 UTC
    note(m, r, 0, 300); play(m, r, 1, 160, 300)
    r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 300, 200000)
    expect(files(m) == [f'{DIR}/2027-01'] and [p.heard for p in plays(m, '2027-01')] == [300], 'a play over the month\'s end: its "+" line goes to the month of its start')


def skip_tests(ctx):
    """Local songs only; a short track; what is kept that the scrobble log refuses; what writes nothing and is tried again."""
    expect = ctx.expect
    for what, path in (('a podcast', '/mnt/mmc/Podcasts/Show/ep.mp3'), ('an audiobook', '/mnt/mmc/Audiobooks/Book/01.mp3'), ('a stream address', 'http://host/rest/stream.view?id=1&t=x'),
                       ('a downloaded Subsonic song', '/mnt/mmc/Subsonic/Artist/Album/01 Song.flac')):
        m = machine(); r = song(m, path=path); heard(m, r)
        expect(not files(m), f'{what}: not kept ({files(m)})')
    m = machine(); r = song(m); note(m, r, 0, 30); play(m, r, 1, 30, 30)
    expect(not files(m), 'a 30 s track heard to its end: not a listen')
    m = machine(); f = f'{DIR}/{month()}'; m.fail.add(('write', f)); r = song(m); tries = 0
    for p in range(0, 159):
        note(m, r, p, 300, 1000); tries += len([c for c in m.calls if c[0] == 'open' and c[1] == f])
        if p == 155: seen = tries
    expect(1 <= seen <= 2 and tries == seen, f'a line that cannot be written: not tried at every look ({seen} tries by 155 s, {tries} by 158 s)')
    m.fail.discard(('write', f)); play(m, r, 159, 175, 300)
    expect([p.heard for p in plays(m, month())] and len(plays(m, month())) == 1, 'LS_RETRY seconds later it is written, once')
    m = machine(); m.fail.add(('write', f)); r = song(m); note(m, r, 0, 300); play(m, r, 1, 155, 300)
    m.fail.discard(('write', f)); r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 200, 1000)
    expect([p.heard >= 155 for p in plays(m, month())] == [True], f'the play over before LS_RETRY has passed: a last try then ({plays(m, month())})')
    m = machine(); m.fail.add(('write', f)); r = song(m); note(m, r, 0, 300); play(m, r, 1, 155, 300); m.status = 3; note(m, r, 155, 300, 1000)
    m.fail.discard(('write', f)); m.status = 2; r2 = song(m, path='/mnt/mmc/Music/b.flac'); note(m, r2, 0, 200, 1000)
    expect([p.heard for p in plays(m, month())] == [155], f'paused, then the next track before LS_RETRY: a last try too, nothing added for the pause ({plays(m, month())})')
    for a in ('', 'Unknown'):
        m = machine(); r = song(m, artist=a); heard(m, r)
        expect([p.artist for p in plays(m, month())] == [a], f'artist {a!r}: kept (only scrobblers refuse it)')
    m = machine(); r = song(m, path='/mnt/mmc/Music/x\ty.flac', title='', artist='A\tB'); heard(m, r)
    expect([(p.artist, p.title, p.path) for p in plays(m, month())] == [('A B', 'x y', '')], f'a tab in a tag is a space; a path with one is written as "" ({plays(m, month())})')
    long = '/mnt/mmc/' + 'd/' * 600 + 'x.flac'
    m = machine(); r = song(m, path=long); heard(m, r)
    expect([p.path for p in plays(m, month())] == [''], 'a path over LS_PATH: ""')
    m = machine(); m.wall = 1000000; r = song(m); heard(m, r)
    expect(not files(m), 'a clock before 2020: nothing')
    m.wall = WALL; note(m, r, 161, 300, 11000)
    expect([p.start for p in plays(m, month())] == [WALL - 160], 'the clock set: the next look writes it, the start the wall clock less the time since second 0')
    for what in ('the kill switch', 'no card', 'the file cannot be opened', 'nothing written'):
        m = machine(); f = f'{DIR}/{month()}'
        if what == 'the kill switch': m.present.add('/mnt/mmc/m1plus-off')
        if what == 'no card': m.card_mounted = False
        if what == 'the file cannot be opened': m.fail.add(('open', f))
        if what == 'nothing written': m.fail.add(('write', f))
        r = song(m); heard(m, r)
        expect(not plays(m, month()), f'{what}: nothing kept, nothing crashes')
        m.present.discard('/mnt/mmc/m1plus-off'); m.card_mounted = True; m.fail.discard(('open', f)); m.fail.discard(('write', f))
        note(m, r, 161, 300, 11000); note(m, r, 162, 300, 1000)
        expect([p.heard for p in plays(m, month())] == [161], f'{what}, then fixed: written at the next look after LS_RETRY, once ({plays(m, month())})')


def setting_tests(ctx):
    """Settings > Library > Listening Stats: on by default, off writes nothing, saved atomically, read with Scrobbling's by the first poll."""
    expect = ctx.expect
    expect(pod_pages.ACT_LISTENS in pod_pages.SWITCH_ACTIONS and 'listening-history' in pod_pages.SETTING_FILES, 'a switch row, its file listed on Settings Files')
    m = machine(history=False); r = song(m)
    expect(m.call(PSYMS['listens_setting'], count=200000) == 0, '"0": off')
    m.calls = []; heard(m, r)
    expect(not files(m) and LOG not in m.fs, 'both off: no listen is written (the poll still asks the player, for Queue History: test/pod/qhist.py)')
    expect(m.call(PSYMS['listens_toggle'], count=3000000) == 1 and m.fs.get(SETTING) == b'1\n' and ('rename', SETTING + '.tmp', SETTING) in m.calls, 'the switch: on, saved atomically')
    note(m, r, 200, 300, 1000); play(m, r, 201, 351, 300)
    expect(len(plays(m, month())) == 1, 'on: from the first look after it, a listen')
    expect(m.call(PSYMS['listens_toggle'], count=3000000) == 0 and m.fs.get(SETTING) == b'0\n', 'again: off, saved as "0"')
    for data, on in ((b'0', 0), (b'0\n', 0), (b'1\n', 1), (b'', 1), (b'x', 1), (b'00', 1)):
        m = machine(read=False); m.fs[SETTING] = data
        expect(m.call(PSYMS['listens_setting'], count=200000) == on, f'{data!r}: {"on" if on else "off"} (only "0" or "0\\n" is off)')
    # off while Scrobbling is on: the play goes on for the log; the history writes nothing
    m = machine(scrobbling=True); r = song(m); note(m, r, 0, 300); play(m, r, 1, 100, 300)
    m.call(PSYMS['listens_toggle'], count=3000000); play(m, r, 101, 160, 300)
    expect(len(SC.lines(m)) == 1 and not files(m), 'History off mid-track, Scrobbling on: the track is still logged for scrobbling, nothing in the history')
    # off after the line, on again: only the seconds heard while it was on
    m = machine(scrobbling=True); r = song(m); heard(m, r, 300, 200); f = f'{DIR}/{month()}'
    m.call(PSYMS['listens_toggle'], count=3000000)
    expect(m.fs[f].decode().endswith(f'\n+{WALL}\t50\n'), f'History off 50 s after the line: those 50 s written first ({m.fs[f]!r})')
    play(m, r, 201, 260, 300); m.call(PSYMS['listens_toggle'], count=3000000); play(m, r, 261, 280, 300); m.status = 3; note(m, r, 280, 300, 1000)
    r2 = song(m, path='/mnt/mmc/Music/b.flac'); m.status = 2; note(m, r2, 0, 200, 1000)
    expect([p.heard for p in plays(m, month())] == [200] and m.fs[f].decode().count('+') == 1, f'off for 60 s, on again for 20 s, a pause, the next track: none of them added ({m.fs[f]!r})')
    # off with a stretch since the last look: that stretch is heard too (the next look would have counted it)
    m = machine(); r = song(m); heard(m, r, 300, 200); f = f'{DIR}/{month()}'
    tick(m, 30000); m.call(PSYMS['listens_toggle'], count=3000000)
    expect(m.fs[f].decode().endswith(f'\n+{WALL}\t80\n'), f'History off 30 s after the last look: the 30 s are in the "+" line ({m.fs[f]!r})')
    # off before the listen, on again: that play stays out, the next one is in
    m = machine(scrobbling=True); r = song(m); note(m, r, 0, 300); play(m, r, 1, 100, 300)
    m.call(PSYMS['listens_toggle'], count=3000000); play(m, r, 101, 140, 300); m.call(PSYMS['listens_toggle'], count=3000000); play(m, r, 141, 300, 300)
    expect(not files(m) and len(SC.lines(m)) == 1, 'History off and on again before the listen: that play is not in the history (its seconds count the time off)')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next'); note(m, r2, 0, 200); play(m, r2, 1, 100, 200)
    expect([p.title for p in plays(m, month())] == ['Next'], 'the next track: in the history')
    # the same with Scrobbling off (the default): the play is kept, not counted again from the first look
    m = machine(); r = song(m, path='/mnt/mmc/Music/long.flac'); note(m, r, 0, 1200); play(m, r, 1, 250, 1200); f = f'{DIR}/{month()}'
    m.call(PSYMS['listens_toggle'], count=3000000); note(m, r, 260, 1200, 10000)
    m.call(PSYMS['listens_toggle'], count=3000000); play(m, r, 300, 600, 1200, step=10)
    ps = plays(m, month())
    expect([p.heard for p in ps] == [250], f'Scrobbling off, 1200 s: the line at 240 s, off at 250, on at 300, on to 600: one play of 250 s, no second line ({m.fs.get(f)!r})')
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 20, 300)
    m.call(PSYMS['listens_toggle'], count=3000000); play(m, r, 21, 40, 300); m.call(PSYMS['listens_toggle'], count=3000000); play(m, r, 41, 300, 300)
    expect(not files(m), 'Scrobbling off, History off at 20 s and on at 40: that play is not in the history (as with Scrobbling on)')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next'); note(m, r2, 0, 200); play(m, r2, 1, 100, 200)
    expect([p.title for p in plays(m, month())] == ['Next'], 'the next track: in the history')
    # Scrobbling on mid-play with the history on: that play is not logged, the next one is
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 180, 300)
    m.call(PSYMS['scrobble_toggle'], count=3000000); play(m, r, 181, 300, 300)
    expect(not SC.lines(m) and len(plays(m, month())) == 1, 'Scrobbling on at 180 s of 300: no log line for that play')
    r2 = song(m, path='/mnt/mmc/Music/b.flac', title='Next'); note(m, r2, 0, 200); play(m, r2, 1, 100, 200)
    expect(len(SC.lines(m)) == 1 and 'Next' in SC.lines(m)[0], 'the next track: logged')
    m = machine(); r = song(m); note(m, r, 0, 300); play(m, r, 1, 60, 300)
    m.call(PSYMS['scrobble_toggle'], count=3000000); play(m, r, 61, 200, 300)
    expect(not SC.lines(m), 'Scrobbling on at 60 s, the listen at 150 s: not logged either (the seconds count the time before)')
    # Scrobbling off mid-track with the history on: the play goes on
    m = machine(scrobbling=True); r = song(m); note(m, r, 0, 300); play(m, r, 1, 100, 300)
    m.call(PSYMS['scrobble_toggle'], count=3000000); play(m, r, 101, 160, 300)
    expect(not SC.lines(m) and [p.heard for p in plays(m, month())] == [150], 'Scrobbling off mid-track, the history on: the play keeps its seconds, no log line')
    m = machine(); r = song(m); note(m, r, 0, 300); m.calls = []; play(m, r, 1, 20, 300)
    expect(not [c for c in m.calls if c[0] == 'open' and c[1] == SETTING], 'the file is read once, not by every poll')
    # the boot hook before any poll: nothing at all
    m = machine(podcasts.ID3, read=False); ra = song(m)
    m.parse('/mnt/mmc/Music/a/1.flac', record=ra, title='A', artist='Art', album='Alb')
    expect(not [c for c in m.calls if c[0] == 'open' and c[1] in (SETTING, SC.SETTING)] and not files(m), 'the tag reader\'s hook reads no file and writes nothing (it runs at boot)')


def model_tests(ctx):
    """tools/listens_model.py reads whole lines only."""
    expect = ctx.expect
    good = f'{WALL}\t60\t150\t300\tA\tB\tC\t/p\n'
    expect(LM.parse('') == [] and LM.parse('M1L2\n' + good) == [], 'no magic line: nothing')
    expect([p.path for p in LM.parse('M1L1\n' + good[:-3] + '\x18\n' + f'+{WALL}\t1\x18\n' + good)] == ['/p'] and [p.heard for p in LM.parse('M1\x18\n' + good)] == [150],
           'a line closed with the mark after a cut write (a listen, a "+"): skipped, however many fields it kept; a cut magic line: the lines after it read')
    expect([p.heard for p in LM.parse('M1L1\n' + good + f'+{WALL}\t20\n+{WALL + 1}\t5\nbroken\n+x\t1\n' + good[:-5])] == [170],
           'a "+" adds to its listen; one without a listen, a broken line and a cut last line are skipped')
    ps = LM.parse('M1L1\n' + good + good[:-1] + '\t7\t4410\n' + good[:-1] + '\t7\t4410\tlater\tfields\n')
    expect([(p.path, p.track, p.cue) for p in ps] == [('/p', 0, 0), ('/p', 7, 4410), ('/p', 7, 4410)], f'eight fields or more: the track and CUE start default to 0, later fields are ignored ({ps})')
    p = LM.parse('M1L1\n' + good)[0]
    expect(p.local().hour == (WALL // 3600 + 1) % 24 and LM.month_name(WALL, 60) == '2027-01', 'the start on the zone\'s wall clock')


SECTIONS = [line_tests, zone_tests, skip_tests, setting_tests, model_tests]
