# Retro

**Sources:** `patch/palette.c` (`retro_map`, `retro_image`, `pal_retro`),
`patch/offsets.inc` (`RETRO_*`), `tools/palette.py` (`retro`, `retro_art`, `retro_image`),
`tools/font_pixelify.py`, `tools/mod_font.py`, `tools/mod_retroicons.py`, `tools/mod_boot.py` (`apply_anim` off).
**Tests:** `test/pod/palette.py` (`retro_tests`).

A look of an old CD player or adding machine display: one lit tan surface with dark brown characters, a pixel font
and pixel icons, album art tinted in the same two colours, no wallpaper, pages that open at once and a
backlight that switches on and off at once.

## The tan LCD (Settings > Appearance > Background > Retro)

Background `4` in `/mnt/data/m1plus/appearance-background` ([accent](accent.md)). It rides on the Light
machinery (the three painter hooks), with its own mapping:

- **Every colour**, neutral or not, goes by its lightness Y (0.299 r + 0.587 g + 0.114 b): at or below
  `RETRO_LO` (0x40) it is `RETRO_PAPER` `#CFA66A` (old LCD tan), at or above `RETRO_HI` (0xB0) `RETRO_INK` `#2B1D0E`
  (dark brown), linearly between. Page black, cards and plates are therefore the one tan; white text and glyphs are dark; greys and
  anti-aliased edges fall between. Alpha is kept.
- **No accent** in Retro (two colours), and **no exempt page**: the lock screen, the full-screen cover, Pod and
  Cassette Mode take the same mapping.
- **Theme images**: every pixel by the same ramp (no glyph heuristics).
- **Pictures**: the default wallpaper (`screensaver_default`) and chosen ones (`/lockscreenimage/`) are made
  clear everywhere. Album art and photos (names with `/` or `:`) are shown on every page, the lock screen too,
  **tinted** like a photo on the LCD: by their full lightness, dark is `RETRO_INK` and light is `RETRO_PAPER`
  (`tools/palette.py retro_art`). Every page shows them alike, so the image cache needs no flush.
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
- Wallpapers are decoded and then blanked: they cost what they cost before, but show nothing.

## Backlight

No fade: the screen goes dark and lights up at once (the first Retro build ramped the backlight, which felt slow on
this player).

Screen Timeout (Never) and Auto-Shutdown / Auto-Standby (Off) are stock settings ([settings guide](../settings-guide.md)).
