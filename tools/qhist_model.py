#!/usr/bin/env python3
"""Queue History's reader (patch/qhist.c, docs/modules/qhist.md): the log file's text into entries, in Python.

The file is the magic line, then one line a song played, the oldest first:
    <cover key, 8 hex>\\t<CUE start>\\t<title>\\t<artist>\\t<album>\\t<path>
A line is an entry when it has six fields or more (fields this reader does not know, added at the end later, are ignored), a cover key of eight hex digits, a CUE start of an optional sign and
one to nine digits, and a path that starts with "/". A line with a control byte other than the tab (the mark that closes a cut write, "\\x18"), a cut last line (no newline after it) and a line of
QH_LINE bytes or more is skipped, never the file. A file whose first line is neither the magic line nor one with a control byte (a magic line cut by the power going off) is not ours.
load() is the loader's answer: the newest first, a song (path and CUE start) once, its newest line winning, at most QH_MAX, title, artist and album cut at QH_DISP - 1 bytes on a UTF-8 boundary.
compact() is the file after a rewrite: the same entries, the oldest first, the lines as they were.
"""
import dataclasses, re

MAGIC = 'M1H1'
QH_MAX, QH_LINE, QH_DISP = 100, 2200, 128
_HEX = re.compile(r'[0-9a-fA-F]{8}\Z')
_NUM = re.compile(r'-?[0-9]{1,9}\Z')


@dataclasses.dataclass
class Entry:
    ckey: int
    cue: int
    title: str
    artist: str
    album: str
    path: str
    line: bytes = b''   # the line as written (no newline)


def broken(line):
    """A line with a control byte other than the tab: a cut write closed with "\\x18"."""
    return any(c < 0x20 and c != 9 or c == 0x7f for c in line)


def cut(b, size=QH_DISP):
    """b (bytes) cut at size - 1 bytes, before a UTF-8 continuation byte, as str."""
    if len(b) >= size:
        n = size - 1
        while n and b[n] & 0xc0 == 0x80: n -= 1
        b = b[:n]
    return b.decode('utf-8', 'replace')


def entry(line):
    """One line (bytes, no newline) as an Entry, None when it is not one."""
    if not line or len(line) >= QH_LINE or broken(line): return None
    f = line.split(b'\t')
    if len(f) < 6 or not _HEX.match(f[0].decode('latin-1')) or not _NUM.match(f[1].decode('latin-1')) or not f[5].startswith(b'/'): return None
    return Entry(int(f[0], 16), int(f[1]), *(x.decode('utf-8', 'replace') for x in f[2:6]), line=line)


def entries(data, whole=True):
    """Every entry of the file's bytes (or text), the oldest first; none when the file is not ours."""
    if isinstance(data, str): data = data.encode()
    lines = data.split(b'\n')[:-1]   # (the piece after the last newline is a cut write)
    if not lines: return []
    if whole and lines[0] != MAGIC.encode() and not broken(lines[0]): return []
    return [e for e in map(entry, lines[1:]) if e]


def load(data, whole=True):
    """What qhist_load returns for the file's bytes: the newest first, a song once, at most QH_MAX, the fields cut for display. A file past QH_READ bytes is read from its tail (whole False)."""
    seen, out = set(), []
    for e in reversed(entries(data, whole)):
        if (e.path, e.cue) in seen: continue
        seen.add((e.path, e.cue))
        out.append(e)
        if len(out) == QH_MAX: break
    for e in out: e.title, e.artist, e.album = (cut(x.encode()) for x in (e.title, e.artist, e.album))
    return out


def compact(data):
    """The file text after a rewrite: the magic line, then the newest QH_MAX entries a song, oldest first, as they were."""
    return (MAGIC + '\n').encode() + b''.join(e.line + b'\n' for e in reversed(load(data)))


def line(ckey, cue, title, artist, album, path):
    """A line as the writer makes it (no newline)."""
    return f'{ckey:08x}\t{cue}\t{title}\t{artist}\t{album}\t{path}'
