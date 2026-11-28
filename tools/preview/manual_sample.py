"""The user manual's sample library (tools/preview/preview_manual.py): well-known albums so the screens read like a real
player, centred on The Dark Side of the Moon. Titles, years, track lengths and the real
front covers (COVER_MBID, the Cover Art Archive), podcast, book and station art (art_image); the lyrics are original placeholder lines.
"""

# (album, artist, year, genre, cover rgb, [(track, seconds)])
DSOTM = ('The Dark Side of the Moon', 'Pink Floyd', 1973, 'Rock', (52, 40, 92),
         [('Speak to Me', 67), ('Breathe (In the Air)', 169), ('On the Run', 225), ('Time', 426),
          ('The Great Gig in the Sky', 284), ('Money', 383), ('Us and Them', 469), ('Any Colour You Like', 206),
          ('Brain Damage', 226), ('Eclipse', 132)])
ALBUMS = [
    DSOTM,
    ('Abbey Road', 'The Beatles', 1969, 'Rock', (60, 120, 170),
     [('Come Together', 259), ('Something', 182), ('Here Comes the Sun', 185), ('Because', 165), ('Golden Slumbers', 91)]),
    ('Rumours', 'Fleetwood Mac', 1977, 'Rock', (170, 130, 80),
     [('Dreams', 254), ('Go Your Own Way', 218), ('The Chain', 270), ('Never Going Back Again', 134), ("Don't Stop", 193)]),
    ('Kind of Blue', 'Miles Davis', 1959, 'Jazz', (70, 110, 190),
     [('So What', 562), ('Freddie Freeloader', 586), ('Blue in Green', 337), ('All Blues', 693), ('Flamenco Sketches', 566)]),
    ('OK Computer', 'Radiohead', 1997, 'Alternative', (90, 150, 160),
     [('Airbag', 284), ('Paranoid Android', 383), ('Karma Police', 261), ('No Surprises', 229), ('Lucky', 259)]),
    ('Wish You Were Here', 'Pink Floyd', 1975, 'Rock', (180, 90, 60),
     [('Shine On You Crazy Diamond (Parts I–V)', 811), ('Welcome to the Machine', 451), ('Have a Cigar', 308), ('Wish You Were Here', 334)]),
    ('Blue', 'Joni Mitchell', 1971, 'Folk', (60, 90, 150),
     [('All I Want', 214), ('My Old Man', 214), ('Little Green', 207), ('Carey', 183), ('River', 244)]),
    ('Random Access Memories', 'Daft Punk', 2013, 'Electronic', (150, 150, 160),
     [('Give Life Back to Music', 274), ('Instant Crush', 337), ('Get Lucky', 369), ('Touch', 498), ('Contact', 381)]),
    ('Thriller', 'Michael Jackson', 1982, 'Pop', (200, 190, 170),
     [('Wanna Be Startin\' Somethin\'', 363), ('Thriller', 357), ('Beat It', 258), ('Billie Jean', 294), ('Human Nature', 246)]),
    ("What's Going On", 'Marvin Gaye', 1971, 'R&B', (110, 140, 90),
     [("What's Going On", 233), ("What's Happening Brother", 163), ('Mercy Mercy Me (The Ecology)', 193), ('Inner City Blues', 326)]),
    ('Nevermind', 'Nirvana', 1991, 'Alternative', (40, 130, 200),
     [('Smells Like Teen Spirit', 301), ('In Bloom', 254), ('Come as You Are', 219), ('Lithium', 257)]),
    ('Pet Sounds', 'The Beach Boys', 1966, 'Pop', (120, 170, 110),
     [("Wouldn't It Be Nice", 153), ("God Only Knows", 171), ('Sloop John B', 178), ('Caroline, No', 172)]),
    ('A Head Full of Dreams', 'Coldplay', 2015, 'Pop', (200, 90, 160),
     [('A Head Full of Dreams', 223), ('Birds', 229), ('Hymn for the Weekend', 258), ('Everglow', 282),
      ('Adventure of a Lifetime', 263), ('Fun', 267), ('Kaleidoscope', 111), ('Army of One', 376), ('Amazing Day', 271),
      ('Colour Spectrum', 60), ('Up&Up', 405)]),
]

# The album and track shown playing (Now Playing, the mini player, Control Center, the lock screen): a colourful cover
# so the tinted backgrounds show; 1:42 into Adventure of a Lifetime
NOW_ALBUM = ALBUMS[-1]
NOW = (NOW_ALBUM[5][4][0], NOW_ALBUM[1], NOW_ALBUM[0], NOW_ALBUM[4], NOW_ALBUM[5][4][1], 102)   # (title, artist, album, rgb, length, position)

# Lyrics: original placeholder lines (no real lyrics), timed like a synced .lrc
LYRICS = ['The lines of the song scroll here', 'in time with the music,', 'the current line lit up', 'and the next ones waiting below.',
          'Tap a line to jump to it,', 'or let it carry on', 'until the last verse fades.']

PLAYLISTS = [('Road Trip', [1, 2, 7, 10]), ('Late Night', [3, 6, 0]), ('Focus', [4, 7]), ('Favorites', [0, 5, 2, 9, 11]), ('Sunday Morning', [6, 11, 1])]


def tracks():
    """Every track as (title, artist, album, year, genre, rgb, seconds, track number), album order."""
    return [(t, ar, al, y, g, rgb, s, i + 1) for al, ar, y, g, rgb, tl in ALBUMS for i, (t, s) in enumerate(tl)]


def mmss(seconds):
    return f'{seconds // 60}:{seconds % 60:02d}'


# Two more Pink Floyd albums for an artist page (not part of ALBUMS)
PINK_FLOYD_MORE = [
    ('Animals', 'Pink Floyd', 1977, 'Rock', (100, 120, 80),
     [('Pigs on the Wing 1', 85), ('Dogs', 1024), ('Pigs (Three Different Ones)', 684), ('Sheep', 622), ('Pigs on the Wing 2', 85)]),
    ('The Wall', 'Pink Floyd', 1979, 'Rock', (150, 150, 150),
     [('In the Flesh?', 199), ('Another Brick in the Wall, Part 2', 239), ('Mother', 332), ('Comfortably Numb', 382)]),
]

# Three more Coldplay albums: the artist page's example (with A Head Full of Dreams in ALBUMS)
COLDPLAY_MORE = [
    ('Parachutes', 'Coldplay', 2000, 'Alternative', (210, 180, 60),
     [("Don't Panic", 137), ('Shiver', 304), ('Spies', 318), ('Sparks', 227), ('Yellow', 269), ('Trouble', 273)]),
    ('A Rush of Blood to the Head', 'Coldplay', 2002, 'Alternative', (120, 110, 100),
     [('Politik', 318), ('In My Place', 228), ('God Put a Smile upon Your Face', 297), ('The Scientist', 309), ('Clocks', 307)]),
    ('Viva la Vida or Death and All His Friends', 'Coldplay', 2008, 'Alternative', (180, 120, 90),
     [('Life in Technicolor', 149), ('Cemeteries of London', 201), ('Lost!', 235), ('42', 237), ('Viva la Vida', 242)]),
]


# The real front covers: MusicBrainz release groups, art from the Cover Art Archive (downloaded once into work/manual/covers/)
COVER_MBID = {
    'The Dark Side of the Moon': 'f5093c06-23e3-404f-aeaa-40f72885ee3a', 'Abbey Road': '9162580e-5df4-32de-80cc-f45a8d8a9b1d',
    'Rumours': '416bb5e5-c7d1-3977-8fd7-7c9daf6c2be6', 'Kind of Blue': '8e8a594f-2175-38c7-a871-abb68ec363e7',
    'OK Computer': 'b1392450-e666-3926-a536-22c65f834433', 'Wish You Were Here': '1a272023-10d3-38ee-bab3-317b55fcc21d',
    'Blue': '42d725fb-a8b7-388c-8866-3b02789af326', 'Random Access Memories': 'aa997ea0-2936-40bd-884d-3af8a0e064dc',
    'Thriller': 'f32fab67-77dd-3937-addc-9062e28e4c37', "What's Going On": 'c1fa4d2c-ec62-37d5-b01d-6df7f8fd2c90',
    'Nevermind': '1b022e01-4da6-387b-8658-8678046e4cef', 'Pet Sounds': 'fdd96703-7b21-365e-bdea-38029fbeb84e',
    'Animals': '20c77fb4-1c9f-33c8-9d7e-c4977f11e847', 'The Wall': 'f2026101-945b-3d05-9ef4-aa718fc3feef',
    'Parachutes': '1dc4c347-a1db-32aa-b14f-bc9cc507b843', 'A Rush of Blood to the Head': '120c786d-a3b2-3c19-b4ff-2b7b3b4435bf',
    'Viva la Vida or Death and All His Friends': 'a1084754-8bb5-3ebc-bbd2-6a27d48e798a',
    'A Head Full of Dreams': '27da3ef8-f3b0-47bf-898d-9bdf4af7fc04',
}


def _root():
    import os
    return os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _download(path, url, headers=None, params=None):
    """Fetch url once into path (an image, written atomically; a page that is not an image is refused), pausing a second after a
    download. Returns path, or None offline or on any failure."""
    import io, os, time, urllib.request
    from PIL import Image
    if os.path.isfile(path): return path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': 'm1plus-manual/1.0', **(headers or {})})
    try:
        data = urllib.request.urlopen(req, timeout=30).read()
        Image.open(io.BytesIO(data)).load()
    except (OSError, ValueError):
        return None
    with open(path + '.part', 'wb') as f: f.write(data)
    os.replace(path + '.part', path)
    time.sleep(1)
    return path


def cover_file(album):
    """The album's front cover (500 px JPEG) from the Cover Art Archive, cached in work/manual/covers/; None if unknown or offline."""
    import os
    mbid = COVER_MBID.get(album)
    if not mbid: return None
    return _download(os.path.join(_root(), 'work/manual/covers', mbid + '.jpg'), f'https://coverartarchive.org/release-group/{mbid}/front-500')


# Real show, book and station art, cached in work/manual/art/. Podcasts: the iTunes Search API's artworkUrl600 for (search term,
# collection name); books: the LibriVox cover on archive.org; stations: the logo from the station's own site (radio-browser.info's favicon field)
PODCAST_ART = {
    'radiolab': ('Radiolab', 'Radiolab'), '99pi': ('99% Invisible', '99% Invisible'), 'hardcore': ('Hardcore History', "Dan Carlin's Hardcore History"),
    'planetmoney': ('Planet Money', 'Planet Money'), 'sysk': ('Stuff You Should Know', 'Stuff You Should Know'),
    'tal': ('This American Life', 'This American Life'), 'freak': ('Freakonomics Radio', 'Freakonomics Radio'),
}
BOOK_ART = {   # LibriVox catalogue titles
    'Pride and Prejudice': 'https://archive.org/download/pride_and_prejudice_librivox/Pride_Prejudice_1104.jpg',
    "Alice's Adventures in Wonderland": 'https://archive.org/download/alice_in_wonderland_librivox/Alice_in_Wonderland.jpg',
    'Moby-Dick': 'https://archive.org/download/moby_dick_librivox/Moby_Dick_1002.jpg',
    'Treasure Island': 'https://archive.org/download/treasureisland_librivox/treasure_island_1.jpg',
    'Frankenstein': 'https://archive.org/download/frankenstein_shelley/Frankenstein_1109.jpg',
    'The Adventures of Sherlock Holmes': 'https://www.archive.org/download/LibrivoxCdCoverArt4/Adventures_of_Sherlock_Holmes_1003.jpg',
    'The Odyssey (Butler translation)': 'https://www.archive.org/download/librivox_cd_covers/odyssey.jpg',
}
STATION_ART = {
    'BBC Radio 3': 'https://cdn-radiotime-logos.tunein.com/s24941q.png',
    'Radio Paradise': 'https://radioparadise.com/apple-touch-icon.png',
    'FIP': 'https://upload.wikimedia.org/wikipedia/commons/thumb/1/16/FIP_logo_2021.svg/960px-FIP_logo_2021.svg.png',
    'SWR3': 'https://swr3.de/assets/swr3/icons/apple-touch-icon.png',
    'Triple J': 'https://live-production.wcms.abc-cdn.net.au/c170c3d8b69f13bf43865be27b027687',
    'SomaFM Groove Salad': 'https://somafm.com/img3/groovesalad-400.jpg',
}


def _podcast_url(term, name):
    import json, urllib.parse, urllib.request
    q = urllib.parse.urlencode({'media': 'podcast', 'limit': 5, 'term': term})
    req = urllib.request.Request('https://itunes.apple.com/search?' + q, headers={'User-Agent': 'm1plus-manual/1.0'})
    try:
        for r in json.load(urllib.request.urlopen(req, timeout=30))['results']:
            if r.get('collectionName') == name: return r['artworkUrl600']
    except (OSError, ValueError, KeyError):
        pass
    return None


def artist_photo(name):
    """The artist's photo (Deezer's picture_xl, the source Find Artist Photo searches) as a square RGB image, cached in
    work/manual/art/; None offline."""
    import json, os, re, urllib.parse, urllib.request
    from PIL import Image
    path = os.path.join(_root(), 'work/manual/art', f'artist-{re.sub("[^a-z0-9]+", "-", name.lower())}.img')
    if not os.path.isfile(path):
        try:
            req = urllib.request.Request('https://api.deezer.com/search/artist?q=' + urllib.parse.quote(name), headers={'User-Agent': 'm1plus-manual/1.0'})
            hits = json.load(urllib.request.urlopen(req, timeout=30)).get('data') or []
        except (OSError, ValueError):
            return None
        hit = next((h for h in hits if h.get('name', '').lower() == name.lower()), hits[0] if hits else None)
        if not hit or not _download(path, hit['picture_xl']): return None
    return Image.open(path).convert('RGB')


def art_image(kind, key):
    """The real art as a square RGB image (kind 'podcast', 'book' or 'station'; transparent logos go on white, a wider one is cropped
    to its middle); None if the key is unknown or the download failed, so the caller keeps its drawing."""
    import os, re
    from PIL import Image
    path = os.path.join(_root(), 'work/manual/art', f'{kind}-{re.sub("[^a-z0-9]+", "-", key.lower())}.img')
    if not os.path.isfile(path):
        if kind == 'podcast': url = _podcast_url(*PODCAST_ART[key]) if key in PODCAST_ART else None
        else: url = {'book': BOOK_ART, 'station': STATION_ART}[kind].get(key)
        if not url or not _download(path, url): return None
    im = Image.open(path).convert('RGBA')
    flat = Image.new('RGBA', im.size, (255, 255, 255, 255)); flat.alpha_composite(im)
    w, h = flat.size; n = min(w, h)
    return flat.crop(((w - n) // 2, (h - n) // 2, (w - n) // 2 + n, (h - n) // 2 + n)).convert('RGB')


def cover_by_rgb():
    """{cover rgb: album}: the previews key their stand-in covers by colour, so a colour names its album."""
    return {a[4]: a[0] for a in ALBUMS + PINK_FLOYD_MORE + COLDPLAY_MORE}
