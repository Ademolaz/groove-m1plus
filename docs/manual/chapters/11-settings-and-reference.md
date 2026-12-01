# Settings Reference & Troubleshooting

Find any setting quickly, configure General options, review every special file and folder on your microSD card, and troubleshoot common issues.

## Quick settings finder

Open **Extras → Settings**, then follow the path below. Grey text on the right side of each row shows the current value. **All System Settings** at the bottom opens Shanling's full stock settings list (including Firmware Update, Regulatory, Format Storage and Factory Reset). Click any blue label below to jump straight to its section:

<!-- callouts: settings | Back to previous page @ 10,54 | Jump to Now Playing -> 03-playback-and-queue.md @ 310,54 | Wi-Fi -> 10-connectivity-display-power.md#wi-fi @ 20,114 | Bluetooth -> 10-connectivity-display-power.md#bluetooth @ 302,166 | Network Services -> 10-connectivity-display-power.md#airplay-dlna-and-synclink @ 20,218 | Home Screen -> 02-home-and-control-center.md#customize-home-and-extras @ 302,290 | Library -> 04-browse-your-music.md @ 20,342 | Now Playing -> 03-playback-and-queue.md @ 302,394 | Playback & EQ -> 07-equalizer-and-audio.md @ 12,445 -->

| To change… | Open Settings → |
|---|---|
| Wi-Fi or Bluetooth | **Wi-Fi** or **Bluetooth** |
| AirPlay, DLNA, SyncLink or Wi-Fi Transfer | **Network Services** |
| Main menu, Extras, Daily Mix or Recent Albums | **Home Screen** |
| Pull-down tiles and labels | **Appearance → Control Center** |
| Library scan, covers, artist photos, Split Artists/Genres, Index Rail, Cover Flow | **Library** |
| Listening Stats, Podcast discovery or Scrobbling | **Library → Listening Stats / Podcasts / Scrobbling** |
| Display modes, Idle Display, Lyrics size, Cover Shrink or Center Info | **Now Playing** |
| Equalizer, 10-Band EQ or AutoEq presets | **Playback → EQ** |
| Play Mode, Crossfade, Gapless, Continue Playing, Volume & Sound or Output | **Playback → Playback Settings** |
| Brightness, timeout, Lock Screen, Rotation or LED Light | **Display** |
| Button Lock, Tap to Wake, Hold to Seek, Auto-Shutdown or Car Mode | **Buttons & Power** |
| Background, Accent colour or Control Center | **Appearance** |
| Battery Percentage, Charge Limit or Battery History | **Battery** |
| About, Software Update, Date & Time, Keyboards or Language | **General** |

## Status bar indicators

The status bar at the top of every screen shows the time, volume, active audio indicators and battery level. Tap it to open **Volume**.

| Indicator | What it means |
|---|---|
| **EQ** | The Equalizer is active for the current output (shown next to the volume). |
| **LO** | Line Out is enabled (shown in amber). |
| **Moon icon** | A Sleep Timer is running (shown when the status bar has room). |
| **Sync icon** | Home is preparing album covers, track lengths and artist photos in the background (shown on every page while it runs; see [The first visit to Home](01-getting-started.md#the-first-visit-to-home)). |
| **Battery %** | Exact battery charge inside the battery icon, when enabled in **Settings → Battery**. |

## General settings

Open **Settings → General**:

- **About:** Displays M1+ Music version, stock firmware version, device, network and storage details.
- **Software Update:** Check for, review release notes and install M1+ Music updates over Wi-Fi (see [Getting Started](01-getting-started.md)).
- **Date & Time:** Enable **Set Automatically** to sync over Wi-Fi, choose your **Time Zone**, set Date/Time manually when automatic sync is off, and toggle **24-Hour Time**.
- **Keyboards:** Enable **English**, **French (AZERTY)** and **Chinese (Pinyin)**.
- **Language:** Lists all **13 supported languages** in their native scripts; selecting one switches the interface and returns to Home.

## MicroSD card folder and file map

Every special file or folder M1+ Music reads or writes on your microSD card:

| Path on card | Purpose |
|---|---|
| `update.bin` | Firmware package installed via **TF card update** or **Software Update**. |
| `m1plus-off` | Empty file that disables M1+ Music and boots stock firmware until deleted. |
| `boot-logo.jpg` | Custom 2:3 portrait boot logo, JPG only (under 2 MB; imported on first boot, shown from second boot). After you delete it, the next power-on removes the custom logo and the M1+ logo returns on the power-on after that. |
| `EQ/` | Equalizer APO / AutoEq parametric `.txt` presets (up to 64 files, 64 bands each). |
| `Podcasts/<Show>/` | Local podcast episodes and downloaded subscription episodes. |
| `Audiobooks/<Book>/` | Local audiobooks (`cover.jpg` / `folder.jpg` optional) and LibriVox downloads. |
| `Radio/` | Saved stations (`favourites.m3u`) and `.m3u` / `.m3u8` / `.pls` files to import. |
| `Subsonic/` | Offline tracks downloaded from your Subsonic server. |
| `lockscreenimage/` | Up to five 320 × 480 JPG/PNG lock screen wallpapers (under 1 MB each). |
| `screenshots/` | Screen captures saved using the Screenshot Control Center tile. |
| `scrobble.ini` | ListenBrainz token and/or Last.fm credentials for on-device scrobbling. |
| `.scrobbler.log` | Pending offline scrobble queue (`.sent` and `.rejected` store processed entries). |
| `artist-exceptions.txt` | Protected artist names that **Split Artists** must never split (one per line). |
| `genre-exceptions.txt` | Protected genre names that **Split Genres** must never split (one per line). |
| `.m1plus/` | Internal M1+ Music data: `home-pins`, `listens`, `subsonic.conf`, `scrobble-uploads`. |

## Troubleshooting and recovery

| Problem | What to try |
|---|---|
| **Player boots into stock Shanling Home** | Check that `m1plus-off` is not on the card root, and verify **Settings → Developer → Startup → Boot to M1+ Music** is on. If a startup failure triggered the boot guard, restart once more. |
| **New music does not appear** | Run **Extras → Update Library → Update Now** (or **Choose Folders** for new folders). |
| **Playlist tracks say "File not found"** | After moving files on the card, run **Update Library**, then open the playlist and choose **… → Clean Up Playlist**. |
| **Pinned item says "Not found" or "Can't play"** | Unpin and re-pin the item. For a guest artist pin, ensure **Settings → Library → Split Artists** is on. To reset pins completely, delete `.m1plus/home-pins`. |
| **Downloads stall in Podcasts or Audiobooks** | Keep Podcasts or Audiobooks open while downloading so the player stays awake, and verify Wi-Fi is connected with free space on the card. |
| **Bluetooth audio stutters** | Turn off Wi-Fi while listening over Bluetooth, or switch **Settings → Bluetooth → Audio Codec** to **LDAC Connection** or **AAC**. |
| **Something else is wrong** | Search or open an issue on [GitHub](https://github.com/imfing/m1plus-music/issues) with your version from **Settings → General → About**. |
| **Need to disable or uninstall M1+ Music** | Create an empty `m1plus-off` file at the card root to disable temporarily, or flash official Shanling V2.3 `update.bin` via TF card update to restore stock firmware. |
