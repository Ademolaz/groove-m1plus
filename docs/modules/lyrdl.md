# Download Lyrics

**Sources:** `patch/lyrdl.c`, `patch/m1plus.c` (`on_row`, `info_text`, `page_refresh`, `sw_tab`),
`patch/home.c` (`home_menu_opened`), `patch/pcnet.c` (`pnw_json_api`, `PN_KIND_LYRICS`), `tools/pod_pages.py` (`LYRDL_PAGE`),
`tools/pod_i18n.py`. **Tests:** `test/pod/lyrdl.py`, `test/pod/settings.py`, `test/pod/cardrun.py`.

Settings > Library > **Download Lyrics** saves [LRCLIB](https://lrclib.net)'s lyrics as `<song>.lrc` beside every library
song that has none, so Now Playing's lyrics ([lyrics](lyrics.md)) show them with no network afterwards. It is the
batch form of Find Cover & Lyrics ([onlineart](onlineart.md)): the same service, the same parser (`pj_lrc_each`).

## The page

Cards page, no glyphs on any row (`NOGLYPH_ACTIONS`):

| Card | Row | Kind | What it does |
|---|---|---|---|
| 1 | Status (`INFO_LDSTATUS`) | info | Ready, Preparing (the list is being copied), `120/812` (songs looked at / songs in the list), then Done, Stopped or why the run ended (No Wi-Fi, Can't connect, Lyrics Service Busy, Storage unavailable, Not enough memory). |
| 1 | Saved (`INFO_LDSAVED`) | info | Lyrics saved by the last (or running) run; empty before any run. |
| 1 | Not Found (`INFO_LDMISS`) | info | Songs in the not-found list (its lines). |
| 2 | Download Missing Lyrics (`ACT_LDRUN` 229) | action, no chevron | Starts a run; reads **Stop** while one is on. While a run started here is on, the player does not go to standby (`reset_poweroptions_timer`, every 500 ms). |
| 3 | Auto Download (`ACT_LDAUTO` 230) | switch | `/mnt/data/m1plus/lyrics-auto`: `1` on, anything else or missing off (the default). |
| 4 | Retry Not Found (`ACT_LDRETRY` 231) | action | Deletes the not-found list, so the next run asks LRCLIB again for those songs. Refused (a toast) during a run. |

## A run

1. **The list (UI thread).** Stock's Songs query (`cc_songs`, a deque of our own) runs once, on the page's tap or Home's
   timer, with that page in front ([payload](payload.md) "Stock list queries are page state"). A 30 ms timer copies 400
   records a tick into one packed heap block (path, title, artist, album, each NUL-terminated). Left out: CUE tracks
   (one `.lrc` per file), songs with no path or title, and songs whose artist is empty or Unknown (an exact match needs
   one). An album of Unknown is sent as none.
2. **The worker (`PN_KIND_LYRICS`).** One job in the network slot (`pnw_spawn`): no other network job runs meanwhile,
   and a run does not start while one does. For each song in the list:
   - skipped when `<song>.lrc` or `<song>.LRC` exists (**an existing file is never replaced**) or when the song's
     path key (`dur_key`) is in the not-found list;
   - its length is read with TagLib (`dur_probe`);
   - `https://lrclib.net/api/get?track_name=&artist_name=&album_name=&duration=` is asked once (`pnw_json_api`).
     LRCLIB only answers a record within 2 s of the length; the record's own length is checked again;
   - the record's **synced** lyrics are saved when it has them, its plain lyrics otherwise (`m1_save`, mode 0644);
   - a 404, or a record with neither (an instrumental), is *not found*: the key is appended to the list.
3. **Pacing and failures.** Requests are at least 1 s apart. A busy answer (HTTP 503 or 429) waits 30 s and asks again,
   3 times, then ends the run (Lyrics Service Busy). A network failure, a card that went away or a failed save ends the
   run at once; what was saved stays. Stop is heard between requests and within a wait (100 ms steps).

## Files

| File | What |
|---|---|
| `<song>.lrc` | The lyrics, beside the song (same name, `.lrc`). |
| `/mnt/mmc/.m1plus/lyrics-missing` | The not-found list: one 8-digit hex path key per line. Read whole (up to 1 MiB) at the start of a run, sorted, searched by halves. |
| `/mnt/mmc/.m1plus/lyrics-auto-done` | The `library-updated` time of the last automatic run that finished. |
| `/mnt/data/m1plus/lyrics-auto` | Auto Download (a Settings Files row). |

## Auto Download

The Home window registers foreground, background and destroy handlers (`lyrdl_home_start`, beside
`homecover_start`). Each time Home comes to the front with the switch on, an 8 s timer is armed; going to the
background disarms it. When it fires, a run starts if the card is there, the screen is lit, Wi-Fi is connected, no
network job runs, and the library was updated ([libupdate](libupdate.md): `/mnt/mmc/.m1plus/library-updated`) since the
last automatic run finished. Only songs with no `.lrc` that are not in the not-found list are asked, so an automatic
run costs requests only for new songs. An automatic run does not keep the player awake, and one that ends early
(Wi-Fi gone, standby, Stop) writes no stamp: the next Home foreground tries again.
