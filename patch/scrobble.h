/* M1+ Music offline scrobbling (patch/scrobble.c, docs/modules/scrobble.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 */
#pragma once

/* The poll: the track the player is on (cc_playing(), NULL when none). Called by the page timers that already look at the playing track
 * (recent_note: Now Playing's and the mini bar's; the Podcasts, iPod, Cassette and Vinyl pages'); any period works (the player is asked at most every
 * SC_POLL_MS), so a main-loop poll could call it too. */
void scrobble_note(void *track);
/* A track starts (the tag reader's hook, pc_id3_path, for a path that is not a podcast): info is stock's freshly parsed id3 struct. */
void scrobble_started(const char *info, const char *path);
/* Settings > Library > Scrobbling: the switch's state (off unless SCROBBLE_FILE holds "1"), and a flip of it (the new state, -1 when it could not be saved). */
int scrobble_setting(void);
int scrobble_toggle(void);
/* Settings > Library > Listening Stats: on unless LISTENS_FILE holds "0" (patch/listens.c keeps the local songs' listens on the card), and a flip of it, as above. */
int listens_setting(void);
int listens_toggle(void);

/* The automatic upload (Settings > Library > Scrobbling > Auto Upload, SCROBBLE_AUTO_FILE, off by default): the switch's state and a flip of it, as above. While it is on,
 * an upload (patch/scrobup.c, owner SCROBUP_AUTO) starts as soon as a listen waits (one logged this boot, or the log earlier boots left), with an account and the Wi-Fi
 * connected, and its result is collected; nothing is ever shown. Its clocks are scrobble_note and scrobble_auto_tick, the status bar's tick (bp_capacity, patch/battery.c).
 * scrobble_auto_collect: an automatic upload that is over is polled and its result applied, silently (nothing happens while it runs, or for somebody else's job). The
 * settings pages call it before they look at the worker, so that a job the poll did not collect (the music stopped) does not block the user's upload. */
int scrobble_auto_setting(void);
int scrobble_auto_toggle(void);
void scrobble_auto_collect(void);
void scrobble_auto_tick(void);

/* The log, and the lock every writer of it holds: the UI thread's append of one line (open to close, nothing else), and the upload thread's reads and its one rewrite
 * (patch/scrobup.c). Never held across a network call. */
#define SC_LOG "/mnt/mmc/.scrobbler.log"
#define SC_UPLOADS \
    "/mnt/mmc/.m1plus/scrobble-uploads" /* one line for each upload that sent a request (patch/scrobup.c, docs/modules/scrobble.md "Upload record") */
#define SC_HEADER "#AUDIOSCROBBLER/1.1\n#TZ/UTC\n#CLIENT/M1+ Music\n"
void scrobble_lock(void);
void scrobble_unlock(void);
