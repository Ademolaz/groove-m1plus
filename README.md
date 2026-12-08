<p align="center">
  <img src="docs/groove/hero.png" alt="Groove on the Shanling M1 Plus: Home, Now Playing, Music and Settings" width="100%">
</p>

<h1 align="center">Groove</h1>

<p align="center">
  <b>A fast, simple, retro interface for the Shanling M1 Plus.</b><br>
  Fewer taps, no waiting, and a warm old-LCD look that gets out of the way of your music.
</p>

<p align="center">
  <a href="https://github.com/Ademolaz/groove-m1plus/releases/latest"><b>Download the latest release</b></a> ·
  <a href="https://ademolaz.github.io/groove-m1plus/">Website</a> ·
  <a href="docs/install.md">Install guide</a> ·
  <a href="#whats-inside">What's inside</a>
</p>

---

## Why Groove

The M1 Plus is a great-sounding player. Groove makes it just as nice to *use*:

- **Fast.** Pages open instantly with no slide animations, the screen wakes and sleeps at once with no
  fade, and the things that redraw all the time were trimmed so the player stays responsive.
- **Simple.** Home has four entries: **Now Playing**, **Music**, **Extras** and **Settings**. Every
  setting is at most two taps deep, grouped into eight clear pages.
- **Convenient.** Swipe in from the **left edge** to go back from anywhere, swipe **up from the
  bottom** to go Home. Shuffle and Repeat show their state at a glance, and your Repeat choice
  sticks: whatever you play next, and after a restart.
- **Your music, front and centre.** Album covers on every page, tinted to match the screen, and a
  **Most Listened** wall on Home that updates every time you come back to it.
- **Lyrics that just appear.** *Download Lyrics* fetches synced `.lrc` lyrics for your whole library
  in one go (from LRCLIB) and saves them next to your songs.
- **Updates over Wi-Fi.** *Settings → System → Software Update* downloads and installs new Groove
  releases from this page, no computer needed.

<p align="center">
  <img src="docs/groove/boot.gif" alt="The Groove boot animation: a record spins up and the tonearm drops" width="220"><br>
  <sub>Even the boot screen grooves: a record spins up and the needle drops while the player starts.</sub>
</p>

## What's inside

<p align="center">
  <img src="docs/groove/screens.png" alt="Extras, Display, Sound, Library, Themes and Buttons & Power pages" width="85%">
</p>

| | |
|---|---|
| **Looks** | Four themes: **Retro Tan** (old LCD), **Retro Amber**, Tinted and Black, with a crisp pixel font and matching icons |
| **Home** | Now Playing, Music, Extras, Settings, and your **Most Listened** albums below |
| **Music** | Albums, Artists, Songs, Playlists, Favorites, Recently Added, Recently Played, Most Played, Hi-Res, Daily Mix, Shuffle All, Search |
| **Now Playing** | Big tinted cover, Shuffle · Previous · Play · Next · Repeat in one row, queue and favourite one tap away |
| **Display modes** | Cassette, Vinyl and VU Meter players, plus a lyrics view |
| **Extras** | Download Lyrics, Listening Stats and scrobbling |
| **Settings** | Wi-Fi & Bluetooth · Sound (with EQ) · Display · Library · Buttons & Power · Battery · System · About, with every Shanling system setting included |
| **Covers** | Built once from your files and cached, fixed so every song shows its own album's cover |

**Left out on purpose**, to keep things quick and clean: Tidal, AirPlay, DLNA, Wi-Fi Transfer,
Internet Radio, Subsonic, Cover Flow, Podcasts, Audiobooks, Genres, Folders, Composers, Sleep Timer,
CD Ripper and the pull-down panel. Wi-Fi stays for lyrics and updates.

## Install in two minutes

1. Download **`update.bin`** from the [latest release](https://github.com/Ademolaz/groove-m1plus/releases/latest).
2. Copy it to the **root of your microSD card** and put the card in the player.
3. On the player open **System settings → System Update → TF card update** and confirm.
4. Wait for the restart: the record spins, and you're in Groove.

Full steps, updating, and how to go back to stock: **[docs/install.md](docs/install.md)**.

> Groove replaces the player's system software (kernel and system files; the bootloader and recovery are
> untouched). Keep the battery charged and back up your card first. You can always return to
> Shanling's official firmware.

## Credits

Groove is built on **[M1+ Music](https://github.com/imfing/m1plus-music)** by imfing and its
contributors, a custom interface for the Shanling M1 Plus, released under the MIT License. Groove keeps
that license and its copyright notice ([LICENSE](LICENSE)). Lyrics come from [LRCLIB](https://lrclib.net).
Fonts: Pixelify Sans and Inter (SIL Open Font License, see `assets/fonts/`).

Groove is an independent community project. It is not made or endorsed by Shanling, and Shanling's own
firmware is not included in this repository.

For developers: how the mod works and how to build it is in [docs/architecture.md](docs/architecture.md)
and [docs/workflow.md](docs/workflow.md).
