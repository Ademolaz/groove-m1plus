#!/usr/bin/env python3
"""The listening history's reader (patch/listens.c, docs/modules/listens.md): one month file's text into plays, in Python.

A file is the magic line, then one line a listen and "+" lines with the seconds heard after it:
    <start>\\t<zone offset, minutes>\\t<heard s>\\t<length s>\\t<artist>\\t<album>\\t<title>\\t<path>\\t<track>\\t<CUE start>
    +<start>\\t<more heard s>
A "+" line adds to the latest listen of that start before it; a play has any number of them. A listen is a line of eight fields or more: the fields after the
path may be missing (0), and fields this reader does not know, added at the end later, are ignored. Anything else (a cut last line, a line the writer closed after a cut write, a broken line, a "+" without its listen) is skipped, so a
reader always gets the whole lines.
"""
import dataclasses, datetime

MAGIC = 'M1L1'


@dataclasses.dataclass
class Play:
    start: int          # Unix time of the play's second 0
    offset: int         # the zone's offset at the start, minutes east of UTC
    heard: int          # seconds heard, the "+" lines added
    length: int         # the track's length, seconds
    artist: str
    album: str
    title: str
    path: str           # '' when it was too long or had a control byte
    track: int = 0      # the track number, 0 none
    cue: int = 0        # the CUE track's start as the library holds it, 0 for a plain file (a CUE image's tracks share one path)

    def local(self):
        """The play's start on the local wall clock of its zone."""
        return datetime.datetime.fromtimestamp(self.start, datetime.timezone(datetime.timedelta(minutes=self.offset)))


def month_name(start, offset):
    """The file a play goes into: its local calendar month, "2026-11"."""
    t = datetime.datetime.fromtimestamp(start, datetime.timezone(datetime.timedelta(minutes=offset)))
    return f'{t.year:04d}-{t.month:02d}'


def broken(line):
    """A line the writer closed after a cut write ("\\x18" and the newline): no field holds a control byte but the tab."""
    return any(c < ' ' and c != '\t' for c in line)


def parse(data):
    """The plays of one month file (bytes or str), in file order; [] without the magic line."""
    text = data.decode('utf-8', 'replace') if isinstance(data, bytes) else data
    lines = text.split('\n')
    if not lines or (lines[0] != MAGIC and not broken(lines[0])): return []   # (a magic line cut by the power going off: the lines after it still stand)
    plays = []
    for line in lines[1:-1]:   # (the last piece follows the last newline: empty, or a cut line)
        f = line.split('\t')
        if broken(line): continue
        try:
            if line.startswith('+') and len(f) == 2:
                start, more = int(f[0][1:]), int(f[1])
                p = next((p for p in reversed(plays) if p.start == start), None)
                if p and more > 0: p.heard += more
            elif len(f) >= 8 and not line.startswith('+'):
                plays.append(Play(int(f[0]), int(f[1]), int(f[2]), int(f[3]), *f[4:8], *(int(x) for x in f[8:10])))
        except ValueError:
            pass
    return plays
