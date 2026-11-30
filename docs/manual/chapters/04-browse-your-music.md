# Browse Your Music

Explore your local library through Cover Flow, album grids and lists, artists with photos, A–Z song lists, folders and instant keyboard search.

## Cover Flow

Cover Flow lets you flip visually through your album artwork in portrait or landscape, making it effortless to browse large libraries by cover.

<!-- shots: coverflow, cf-scrub, cf-menu | From left: Cover Flow at rest with the Slider ticks, dragging along the ticks to jump by letter, and the … menu. -->

- Drag through covers, tap a side cover to centre it, and tap the centre cover to open the album.
- Drag along the **Slider** ticks below the covers (in portrait or landscape) to jump quickly across a large library—a large letter or year shows your position.
- Tap **…** to search, jump straight to the currently playing album, or change the sort order (shared with Albums).
- Configure Cover Flow in **Settings → Library → Cover Flow**: enable landscape orientation, browse with the **Volume Buttons**, choose **Start At** (playing album, last position or first album), or turn **Slider** ticks off.

## Albums

Open **Albums** from Home to view your collection as a dense artwork grid or a detailed list with artist and year metadata.

<!-- shots: albums-grid, albums-wall, albums-list | From left: Albums in the 2-column grid, the 4-column wall of covers, and the list view. -->

1. Tap an album to open its track list.
2. Tap a song to start there, tap **Play all** to play from track 1, or tap the **Shuffle** button beside Play all.
3. Below the last track, a footer shows the number of tracks and the total length, such as `13 tracks, 49 minutes`. The length is measured in the background, so the footer appears once every track's duration is known.

Tap **…** on the Albums page to customize the view (choices are remembered):

- **Grid / List:** Switch between list and grid. Tap **Grid** again to cycle between 2, 3 or 4 covers per row (3- and 4-column grids show covers alone, with the title drawn on albums that have no cover art).
- **Sort:** Order by **Title**, **Artist**, **Recently Added** or **Year**. Year order groups the list by year (with a **Decades** rail on the right) and the grid by decade; albums without a year appear under **Unknown**.
- **Search Albums:** Search by album title.

<!-- shots: albums-card:Albums … menu, albums-year:Year order | From left: the … menu (Search Albums, Grid or List, the sort order), and the grid in Year order, grouped by decade. -->

**Multi-disc albums:** Tracks with disc-number tags are automatically grouped under **Disc 1**, **Disc 2**, and so on, numbered from 1 per disc. Run **Update Library** after editing tags.

## Artists and artist photos

Open **Artists** to browse by performer, with circular artist photos and quick album access. Tap **…** to switch between **Artists** and **Album Artists**, toggle grid or list view, and choose the album sort order. Open an artist to play or shuffle all of their songs, or pick one of their albums.

Artists are listed alphabetically. Chinese names file under their pinyin initial, Japanese kana under their romaji initial and accented letters under their base letter (Ólafur Arnalds files under O); numbers in names sort by value.

<!-- shots: artists, artist-albums, genres | From left: Artists list with A–Z rail, an artist's album page, and Genres. -->

### Find an artist photo online

1. Connect to Wi-Fi and open the artist's page.
2. Tap **… → Find Artist Photo** (searches [Deezer](https://www.deezer.com) and [NetEase Cloud Music](https://music.163.com)).
3. Tap a result, then tap **Use This Photo**.

Your chosen online photo is kept until you pick another; rebuilding photos or adding a card file will not overwrite it.

### Add an artist photo from the card

1. Name the image `artist.jpg`, `artist.jpeg` or `artist.png` (square images fit best; other shapes are cropped).
2. Place it inside an album folder, or in a parent folder containing only that artist's albums (for example, `Music/Adele/artist.jpg` beside `21/` and `25/`). Mixed-artist folders such as `Music/` or `Various Artists/` and disc folders such as `CD1` are ignored.
3. Open the artist's page, or run **Settings → Library → Rebuild Artist Photos** to scan every artist.

## Songs, Recently Added and Composers

- **Songs:** Lists every track on your card with an **A–Z** jump rail on the right. Favourite songs show a subtle grey star right after their title. Tap **…** to change the sort order or enter multi-select mode.
- **Recently Added:** Lists your newest tracks so freshly copied music is easy to find; tap **…** to switch to the **Recently Added** album grid.
- **Composers:** Available under **Extras** for classical and soundtrack libraries.

<!-- shots: songs, recent-songs, recent-albums | From left: Songs with A–Z rail, Recently Added songs, and Recently Added albums. -->

> **Tip:** Toggle **Index Rail** and **Section Headers** under **Settings → Library** (both are on by default).

## Folders

Open **Extras → Folders** to browse the microSD card's directory structure directly—useful when your music is organized by folder rather than ID3 tags.

<!-- shots: folders-browser:Folders Browser | Browse the microSD card's directory tree with Folder Album Covers. -->

- Tap a song to play the folder in order from that track (even when Shuffle is on; playlist files keep Shuffle).
- Touch and hold a folder to **Play**, **Shuffle**, **Add to Playlist**, **Play Next**, **Play After** or **Pin Folder**. Folder actions apply to songs directly inside that folder (not subfolders), and **Play** / **Shuffle** also open the folder.
- **Folder Album Cover:** Enabled by default under **Settings → Library → Folder Album Cover**, showing cached album art on folders (using the first library song inside, including subfolders) and audio files.

## Search and the on-screen keyboard

Tap the magnifying glass in the **Songs** top bar (or enable **Search** on Home via **Settings → Home Screen → Main Menu**) to search titles, artists and albums as you type. Tap a song to play just that song; to keep the music going, open an artist, album or playlist from the results, or add songs with **Play Next** and **Play After**. Touch and hold any search result to open its action menu (**Play Next**, **Add to Playlist**, **Pin**, etc.).

<!-- shots: search | Instant library search with the on-screen QWERTY / AZERTY / Pinyin keyboard. -->

M1+ Music includes a full on-screen keyboard used across Library Search, Podcasts, Radio, Subsonic and Tidal:

- **Layouts:** Enable **English**, **French (AZERTY)** and **Chinese (Pinyin)** under **Settings → General → Keyboards**. At least one layout must stay on (enabling French alone gives an AZERTY-only keyboard). With multiple layouts enabled, tap the language key next to `123` to cycle; the keyboard remembers your last layout even after a restart.
- **Accents:** On English and French layouts, touch and hold a letter such as `e`, `a`, `c`, `u`, `i`, `o`, `y` or `n` for half a second, slide to the accented character and lift.
- **Chinese Pinyin:** Candidate characters appear above the keys; swipe sideways to browse or tap **space** to pick the first candidate.
- **Cursor control:** To fix a typo, touch and hold **space** and slide left or right to move the cursor, or tap directly in the text field.

## Split Artists and Split Genres

Songs tagged with multiple artists or genres can appear under every individual name instead of one combined entry.

<!-- shots: split-artists, split-genres | From left: Split Artists listing featured performers separately, and Split Genres separating multi-genre tags. -->

### Split Artists

Enable **Settings → Library → Split Artists** and choose which separators to split on (defaults: `;`, `/`, `&` and `feat.`; word separators require spaces around them).

- Built-in exceptions protect names such as `AC/DC` and `Simon & Garfunkel`.
- Add your own protected names (one per line; `#` comments and blank lines ignored) in `artist-exceptions.txt` at the card root.
- After changing the switch, reopen the Artists page and run **Rebuild Artist Photos**. Album Artist view, Genres, Composers, Subsonic, Pod and Continue Playing order are not split.

### Split Genres

Enable **Settings → Library → Split Genres** to list multi-genre tags such as `Rock; Pop` under each genre.

- Choose separators from `;`, `/`, `&`, `,` and `+` (only `;` is on by default).
- Common compound genres such as `R&B`, `Drum & Bass`, `Rock & Roll`, `Stage & Screen`, `Singer/Songwriter` and `Folk, World, & Country` are never split.
- Add custom protected genres (case-insensitive, one per line) to `genre-exceptions.txt` at the card root.

## Multi-select mode

On **Songs**, **Folders**, **Playlists**, **Podcasts** or an **Album** page, choose **Select** (in **…** on an album) to act on many tracks at once:

<!-- shots: multiselect:Multi-Select Mode | Mark multiple items and use the bottom pill to add to a playlist or delete. -->

1. Tap rows to mark them, or tap **Select All** at the top right.
2. Use the bottom action pill to **Add to Playlist** or **Delete** (inside a playlist, deleting removes songs from that playlist only, not from the card). Icons stay dim until at least one item is marked.
3. Tap **×** to exit selection mode.
