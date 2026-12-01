"""A playlist's songs in insertion order (docs/modules/playlists.md "The stock database calls").

Stock V2.3 loads the songs of a playlist (class 0xff13, and the Memory Playback resume at boot) through
`get_sorted_playlist_music(id)` (0x4ee3ec): `... where id > 100 and cd_num=%d ORDER BY id DESC` (newest first), then
`toolsQueryDbTable(db, sql, 0x4e9698, playlist_sort_by_alphabet())`, so the rows are sorted by name when the sort setting is on.
Our pages, Reorder, Remove and Clean Up assume the order of stock V2.1: ascending row id, no sorting. `getMusicByPlayList(id)`
(0x4ee474) is still in demo and answers exactly that. Same call, so two pinned word edits, no payload code and no boot hook:
the `lw t9, GOT` before the `jalr` at each of the two call sites loads `getMusicByPlayList`'s slot instead.

Both functions take the playlist id in a0, build the statement with `sprintf(buf, fmt, "playlist", id)`, and return
`toolsQueryDbTable("/mnt/data/database.db", buf, 0x4e9698, flag)` as it is; they differ in the statement's ORDER BY and in the flag
(sorted: the sort setting, plain: 0). Both callers leave only a0 = the id (a1..a3 are set by the callee).
"""
import struct

LCL_SITE = 0x4eee10      # loadLocalClassList (class 0xff13): lw t9, GOT get_sorted_playlist_music
RESUME_SITE = 0x4e3b80   # memeory_startplayer (the playlist resume at boot): the same word
SORTED_GOT, PLAIN_GOT = 0xa03ed8, 0xa04048   # the two GOT slots: -0x4678(gp) and -0x4508(gp), gp = 0xa08550
SORTED, PLAIN = 0x4ee3ec, 0x4ee474
OLD, NEW = 0x8f99b988, 0x8f99baf8           # lw t9, -0x4678(gp) -> lw t9, -0x4508(gp)

# (address, stock word, new word, what)
EDITS = ((LCL_SITE, OLD, NEW, 'loadLocalClassList, class 0xff13: lw t9, GOT get_sorted_playlist_music -> getMusicByPlayList'),
         (RESUME_SITE, OLD, NEW, 'memeory_startplayer, playlist resume: lw t9, GOT get_sorted_playlist_music -> getMusicByPlayList'))
# (address, stock word, what it proves)
PINS = (
    (SORTED_GOT, SORTED, 'GOT slot -0x4678(gp): get_sorted_playlist_music'), (PLAIN_GOT, PLAIN, 'GOT slot -0x4508(gp): getMusicByPlayList'),
    (LCL_SITE + 4, 0x8c440004, 'loadLocalClassList: lw a0, 4(v0): the playlist id (the only argument)'), (LCL_SITE + 8, 0x0320f809, 'loadLocalClassList: jalr t9'),
    (LCL_SITE + 12, 0x00000000, 'loadLocalClassList: nop (the delay slot sets no argument)'),
    (RESUME_SITE + 4, 0x8fa40620, 'memeory_startplayer: lw a0, 0x620(sp): the playlist id (the only argument)'), (RESUME_SITE + 8, 0x0320f809, 'memeory_startplayer: jalr t9'),
    (RESUME_SITE + 12, 0x00000000, 'memeory_startplayer: nop (the delay slot sets no argument)'),
    (SORTED, 0x3c1c0052, 'get_sorted_playlist_music prologue'), (SORTED + 4, 0x279ca164, 'get_sorted_playlist_music prologue'), (SORTED + 8, 0x0399e021, 'get_sorted_playlist_music prologue'),
    (0x4ee41c, 0x24c60b00, 'get_sorted_playlist_music: a2 = "... ORDER BY id DESC" 0x750b00'), (0x4ee428, 0x0320f809, 'get_sorted_playlist_music: jalr snprintf(buf, 0x100, fmt, "playlist", id)'),
    (0x4ee438, 0x0411a3be, 'get_sorted_playlist_music: bal playlist_sort_by_alphabet'), (0x4ee448, 0x00403825, 'get_sorted_playlist_music: a3 = the sort flag'),
    (0x4ee45c, 0x0320f809, 'get_sorted_playlist_music: jalr toolsQueryDbTable(db, buf, 0x4e9698, flag), its result is returned'),
    (PLAIN, 0x3c1c0052, 'getMusicByPlayList prologue'), (PLAIN + 4, 0x279ca0dc, 'getMusicByPlayList prologue'), (PLAIN + 8, 0x0399e021, 'getMusicByPlayList prologue'),
    (0x4ee488, 0x00803825, 'getMusicByPlayList: a3 = a0: the id is the statement\'s argument'), (0x4ee4d4, 0x24a50b40, 'getMusicByPlayList: a1 = the statement without ORDER BY 0x750b40'),
    (0x4ee4d8, 0x00003825, 'getMusicByPlayList: a3 = 0: no sorting'), (0x4ee4f0, 0x24c69698, 'getMusicByPlayList: a2 = the song row callback 0x4e9698'),
    (0x4ee4f4, 0x0320f809, 'getMusicByPlayList: jalr toolsQueryDbTable(db, buf, 0x4e9698, 0), its result is returned'),
)


def _word(patched, fileoff, a):
    return struct.unpack_from('<I', patched, fileoff(patched, a))[0]


def apply(patched, fileoff):
    """Check every stock word, then write the new ones into the bytearray `patched`; a mismatch changes nothing."""
    for a, old, _, what in EDITS:
        got = _word(patched, fileoff, a)
        if got != old: raise ValueError(f'{a:#x} ({what}): {got:#010x} != pinned {old:#010x}')
    for a, old, what in PINS:
        got = _word(patched, fileoff, a)
        if got != old: raise ValueError(f'{a:#x} ({what}): {got:#010x} != pinned {old:#010x}')
    for a, _, new, _ in EDITS:
        struct.pack_into('<I', patched, fileoff(patched, a), new)
