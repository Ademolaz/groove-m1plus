# Retro

**Sources:** `patch/palette.c` (`retro_map`, `retro_image`, `retro_lock_seen`, `retro_flush`, `pal_retro`),
`patch/battery.c` (`bp_fade`), `patch/offsets.inc` (`RETRO_*`), `tools/palette.py` (`retro`, `retro_image`),
`tools/font_pixelify.py`, `tools/mod_font.py`, `tools/mod_retroicons.py`, `tools/mod_boot.py` (`apply_anim` off).
**Tests:** `test/pod/palette.py` (`retro_tests`).

A look of an old CD player or adding machine display: one lit amber surface with dark characters, a pixel font
and pixel icons, no wallpaper and no pictures but the lock screen's album art, pages that open at once and a
backlight that glows up and fades down.

## The amber LCD (Settings > Appearance > Background > Retro)

Background `4` in `/mnt/data/m1plus/appearance-background` ([accent](accent.md)). It rides on the Light
machinery (the three painter hooks), with its own mapping:

- **Every colour**, neutral or not, goes by its lightness Y (0.299 r + 0.587 g + 0.114 b): at or below
  `RETRO_LO` (0x40) it is `RETRO_PAPER` `#FFB000`, at or above `RETRO_HI` (0xB0) `RETRO_INK` `#140C00`, linearly
  between. Page black, cards and plates are therefore the one amber; white text and glyphs are dark; greys and
  anti-aliased edges fall between. Alpha is kept.
- **No accent** in Retro (two colours), and **no exempt page**: the lock screen, the full-screen cover, Pod and
  Cassette Mode take the same mapping.
- **Theme images**: every pixel by the same ramp (no glyph heuristics).
- **Pictures**: the default wallpaper (`screensaver_default`) and chosen ones (`/lockscreenimage/`) are made
  clear everywhere; album art and photos (names with `/` or `:`) are clear on every page but the lock screen
  (`screensaver_page`). The image cache keys pictures by path, so when the lock screen comes or goes and the
  cache holds the other kind, a 0 ms one-shot timer (never inside a paint) empties it and repaints.
- The kill switch and the bad-boot note turn Retro off with the rest of the palette.

## Font

`assets/fonts/Pixelify-m1plus.ttf` (Pixelify Sans, wght 500, OFL-1.1, `assets/fonts/OFL-PixelifySans.txt`) replaces
Inter in `default.ttf` for Latin, Latin-1, Latin Extended-A and the Greek and Cyrillic it has; the lyrics face is
the wght 700 instance. Em 290 of the stock 256 (the capital H matches the cap height of the text it replaces);
no tracking. CJK, kana, Hangul and Thai keep their faces. Code points Pixelify lacks keep stock's.

## Icons

`tools/mod_retroicons.py`, the last build step: every glyph-like PNG of the theme is redrawn on a 2 px grid
(a cell is clear under a mean alpha of 100, else opaque in its alpha-weighted colour); pictures and translucent
surfaces (fades, scrims, glass) stay. Sizes, names and colour modes are unchanged.

## Lite

- Settings pages open and close at once (`mod_boot.apply_anim` is not run).
- Hidden pictures are decoded and then blanked: they cost what they cost before, but show nothing.

## Backlight

With Retro on, a wake (`bp_light_on` after `bp_light_off`) ramps the backlight up in `RETRO_FADE_STEPS` (8) steps
25 ms apart, and going dark ramps down from the last level in 8 steps 50 ms apart, on the UI thread as stock's
own `screen_action`.

Screen Timeout (Never) and Auto-Shutdown / Auto-Standby (Off) are stock settings ([settings guide](../settings-guide.md)).
