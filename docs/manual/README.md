# User manual

`make manual [BUILD=latest]` writes `out/manual/M1Plus-Music-User-Guide.pdf` from `chapters/`
(`tools/manual.py`, WeasyPrint, styled by `manual.css`). It needs a tested dev build, so run
`make dev` first. `make publish` builds it the same way and attaches it to the release.

## Screenshots

`make manual` first redraws every screenshot into `out/manual/shots/` from that build's tree
(`tools/preview/preview_manual.py`; the whole run takes about 10 s), so the pictures always match the build.
`uv run python -I tools/preview/preview_manual.py --build latest NAME ...` redraws only some.

- A screenshot is a `SHOTS` function in `tools/preview/manual_shots_*.py`, named in a chapter's
  `<!-- shots: NAME[:Label], ... | caption -->` or `<!-- callouts: NAME | ... -->` marker.
- A device capture `shots/NAME.png` (here, committed) wins over the mock; a name with neither
  gets a placeholder card.
- Callout points (`@ x,y[,b|t]`) are screen pixels; put them on an icon or an edge, not on text.

## Sample library and artwork

`tools/preview/manual_sample.py` holds the sample albums, the playing track, podcasts, books and
stations, with their real artwork (Cover Art Archive, iTunes Search, LibriVox, station sites,
Deezer). The first run downloads the art and the Source Sans 3 font into `work/manual/` (needs
network); later runs read that cache and download nothing. Offline, a shot falls back to drawn art.
