# Streaming & Online Services

Stream internet radio stations, connect to your self-hosted Subsonic music server, log listening history to ListenBrainz and Last.fm, and reach Tidal.

## Internet Radio

Open **Extras → Radio** over Wi-Fi (or add Radio to Home via **Settings → Home Screen → Main Menu**). Bluetooth audio output is supported.

<!-- shots: radio, radio-np | From left: My Stations list, and Radio Now Playing with live station metadata. -->

1. Choose **My Stations**, **Recently Played** or **Radio Browser** (browse top stations, countries and genres, or search [radio-browser.info](https://www.radio-browser.info) by name).
2. Tap a station to play. When a station sends ICY metadata as `Artist - Title`, Radio Now Playing, the mini player and the lock screen display it cleanly as a song title over the artist; otherwise they show the station's name and stream line.
3. Tap **…** on Radio Now Playing to add or remove the station in **My Stations**.

### Manage My Stations

Open **My Stations → …** to organize your saved stations (stored in `Radio/favourites.m3u`):

- **Edit:** Press and drag the **three-bar handle** on the right of a station to reorder it immediately, or tick stations and tap the trash can to remove them. Tap the top-left checkmark when done. (In grid view, Edit temporarily switches to a list and restores the grid on Done.)
- **Add by URL:** Enter a stream URL (`http://` or `https://`) and station name.
- **Import from Card:** Copy `.m3u`, `.m3u8` or `.pls` files into `Radio/` on the card, then choose **Import from Card** to merge new stations without modifying your source files.
- **Grid / List & Sort by Name:** Switch views or sort A–Z. You can also touch and hold any station to **Remove from My Stations**.

## Subsonic (Navidrome, Gonic, Airsonic)

Open **Extras → Subsonic** to browse, stream and cache music from any Subsonic-compatible server, such as [Navidrome](https://www.navidrome.org), [Gonic](https://github.com/sentriz/gonic) or [Airsonic-Advanced](https://github.com/airsonic-advanced/airsonic-advanced).

<!-- shots: subsonic-root, subsonic-folders, subsonic-signin | From left: Subsonic library hub, server folder browser, and Add Server sign-in card. -->

### Connect a server

1. Connect to Wi-Fi and open **Extras → Subsonic → Add Server**.
2. Enter your server address (`http://` or `https://`, ports and subpaths supported), username and password, then tap **Sign In**.
3. Browse right away while the library, covers and artist photos sync in the background.

> **Note:** Self-signed or untrusted HTTPS certificates are not supported. Use trusted HTTPS whenever possible, and use a dedicated server account—the sign-in token is stored on the card in `.m1plus/subsonic.conf`. Leave the password field blank when editing the address or username to keep the existing token.

### Browse, stream and download offline

- Browse **Albums**, **Artists**, **Songs**, **Playlists**, **Folders** (the server's own directory tree, with instant cached views that refresh in the background) and **Favorites** (two-way synced with server stars), or tap the magnifier to search.
- Streams play the original file with no transcoding. Tapping a DSD track asks **Download to Play?**.
- Songs played for half their length or four minutes are reported back to the server (updating play counts and server-side scrobblers while Wi-Fi is connected).
- **Download for offline listening:** Choose **… → Download Album** on an album or **… → Download** on a song. Files save to `Subsonic/<artist>/<album>/` and also appear in your local library. Open **Downloaded** to view finished tracks and the **Downloading** queue (resumes automatically across restarts).
- Open the main Subsonic page's **…** menu for **Sync Now** and **Server Settings** (edit account or **Sign Out**—signing out clears the cache while keeping finished downloads).

> **Limits:** Subsonic lists hold up to 10,000 songs; playlists and favourites hold up to 3,000 songs; a single play queue holds up to 500 songs.

## Listening Stats and Scrobbling

### Listening Stats

By default, M1+ Music records every local song you listen to (half its length or four minutes heard, plus actual listening time) in `.m1plus/listens` on the card. Podcasts, audiobooks, radio and Subsonic streams are excluded. Toggle this in **Settings → Library → Listening Stats** (turning it off preserves existing history).

### Scrobbling (ListenBrainz & Last.fm)

Send your plays to [ListenBrainz](https://listenbrainz.org) or [Last.fm](https://www.last.fm). Enable **Settings → Library → Scrobbling → Scrobbling** (off by default) to log local plays longer than 30 seconds to `.scrobbler.log` at the card root once half the song or four minutes have been heard.

1. On a computer, create `scrobble.ini` at the card root (UTF-8, under 4 KB) with the section(s) you use. The ListenBrainz token is on your [ListenBrainz settings](https://listenbrainz.org/settings/) page; a Last.fm key and secret come from [Last.fm API accounts](https://www.last.fm/api/account/create).

```ini
[LISTENBRAINZ]
TOKEN=your-listenbrainz-user-token

[LASTFM]
USER=your-username
PASSWORD=your-password
API_KEY=your-lastfm-api-key
API_SECRET=your-lastfm-api-secret
```

> **Note:** From 1 December 2026, creating a new Last.fm API key requires a **Last.fm Pro** subscription. Keys created before then keep scrobbling, and a key created with Pro keeps scrobbling after the subscription ends. ListenBrainz needs only a free account.

2. Reinsert the card and open **Settings → Library → Scrobbling** with Wi-Fi connected to verify your account status (no restart needed).
3. Tap **Upload Scrobbles** to send manually, or enable **Auto Upload** (off by default) to send waiting listens in the background within about 10 seconds of Wi-Fi connecting, whether music is playing or not. It never turns Wi-Fi on.

Sent listens archive to `.scrobbler.log.sent` and permanently rejected entries to `.scrobbler.log.rejected`. Recent upload summaries are recorded in `.m1plus/scrobble-uploads`.

<!-- shots: scrobble-settings:Scrobbling Accounts & Upload | Check ListenBrainz / Last.fm account status, upload manually or enable Auto Upload. -->

## Tidal

Tidal remains available from the menu and uses M1+ Music's on-screen keyboard in Tidal Search.
