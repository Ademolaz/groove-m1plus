/* M1+ Music offline scrobbling: every listen appended to /mnt/mmc/.scrobbler.log in Rockbox's AudioScrobbler portable player format, for any
 * .scrobbler.log uploader (Last.fm, ListenBrainz) once the card is in a computer (docs/modules/scrobble.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 * The listen rule, the log line and the header follow q2-pod (patch/scrobble.c, docs/internals.md "Play counts" and "Scrobbling").
 *
 * No hook of its own. Two entry points:
 *   scrobble_note     the poll: the page timers that already look at the playing track call it, lit and dark (Now Playing and the mini bar
 *                     through recent_note; the Podcasts, iPod, Cassette and Vinyl pages). It asks the player at most every SC_POLL_MS and reads the player's position and counts a step forward as heard when the step is no longer than the
 *                     wall time since the last look plus SC_SLACK_S: a seek or a resume jump adds nothing, a pause adds nothing, and the period
 *                     does not matter (500 ms, 1 s dark, a page left for minutes and come back to on the same track). A main-loop poll would
 *                     call the same function.
 *   scrobble_started  the tag reader's hook (pc_id3_path, every fresh parse: a track start, Memory Playback at boot included) for a path that is not
 *                     a podcast: the file's tags stock has just parsed are kept, and the track starts at second 0 now. The track it replaces gets
 *                     the time since its last look, at most up to its length, when that look saw the player playing (sc.run: a track left paused or stopped gets nothing), before it is judged. Only time_now_ms is called (the player is not asked); a log write only for that
 *                     track, so never at boot.
 * A track longer than SC_MIN_S is a listen once SC_MAX_S or half its length has been heard; it is logged then (so the last track is not lost when
 * the player is switched off), once per play; a line that could not be written (no clock yet, no card, the kill switch, the log not opened) is tried again at the next look.
 * A play starts again when the position falls back under SC_SLACK_S from SC_SLACK_S or more (repeat one, the start again); its start time is its
 * second 0, pinned to the wall clock at the first look with a set clock (a pause does not move it). Not logged: podcasts, a track without an artist (or "Unknown"), a length the player never gave (a track no timer saw), a clock
 * before SC_CLOCK_MIN (until it is set).
 * The setting (Settings > Library > Scrobbling, SCROBBLE_FILE: "1" on, anything else or no file OFF, the default) is read once, by the first poll, and kept in RAM; the hook (which never reads a file) does nothing until a poll has read it.
 * The same listens go into the listening history (patch/listens.c, Settings > Library > Listening Stats, LISTENS_FILE, ON by default), local songs only (no stream
 * address, audiobook or server track), with every second heard: its line at the listen, then a line with the seconds heard since at every pause or stop and when the play is over (left for the
 * next poll when the tag reader's start ends it). A switch changed during a play leaves that play out of its record. The two
 * settings are read by the same first poll and each is judged on its own (sc.done's bits).
 * Queue History (patch/qhist.c, docs/modules/qhist.md) has no setting: a local song heard QH_MIN_S seconds is appended to the play log by the poll, which so runs (and asks the player) whatever the two switches are; the
 * hook parks the line of a play it ends before a poll wrote it (sc_qhist). A switch turned on while no switch was on for the play (sc.live) starts the play over at the next look, as the poll standing still did.
 *
 * The automatic upload (sa_*, docs/modules/scrobble.md "Automatic upload") has two clocks, the poll and the status bar's tick (scrobble_auto_tick, from bp_capacity): sc_line
 * counts the listens it writes, and while any are counted (or the log of earlier boots has not been looked at) a look every SA_EVAL at most starts an upload
 * (patch/scrobup.c, owner SCROBUP_AUTO) as soon as the Wi-Fi is connected, and collects its result. Nothing of it runs in the main loop or from the tag reader's hook.
 */
#include "offsets.inc"
#include "stock.h"
#include "covercache.h"
#include "home.h"
#include "common.h"
#include "podcasts.h"
#include "scrobble.h"
#include "scrobup.h"
#include "listens.h"
#include "qhist.h"
#include "sbapi.h"

/* The log's lock (scrobble.h): a zeroed pthread mutex (24 bytes on MIPS glibc), as the cover worker's. */
static unsigned sc_mutex[8] __attribute__((section(".scratch"), aligned(8)));

void scrobble_lock(void) { pthread_mutex_lock(sc_mutex); }
void scrobble_unlock(void) { pthread_mutex_unlock(sc_mutex); }

static struct {
    unsigned key; /* the track: FNV-1a of its path with the CUE start mixed in, 0 none */
    int len; /* seconds, the player's; 0 unknown */
    int pos; /* the position at the last look; -1 none yet (the first look only sets it) */
    unsigned seen_ms; /* time_now_ms of the last look (or of the start) */
    unsigned start_ms; /* time_now_ms of this play's second 0 (the start, or the first look less its position) */
    unsigned
        start; /* this play's start on the wall clock, pinned at the first look with a set clock; 0 not yet (the log line then takes start_ms) */
    unsigned heard; /* seconds heard in this play */
    int done; /* SC_DONE_LOG: this play is in the scrobble log (or judged not to be); SC_DONE_LS: the same for the listening history */
    int run; /* the last look saw the player playing this track (mclGetPlayStatus); 0 paused, stopped, or a look that found no track or no position */
    int track; /* the record's track number, 0 none, -1 not looked at yet (the first timer look reads it: the tag reader's hook asks stock nothing) */
    int set; /* the setting: 0 not read yet, 1 off, 2 on */
    int lset; /* the listening history's setting (LISTENS_FILE, on unless "0"): 0 not read yet (read with set, by the same poll), 1 off, 2 on */
    int cue; /* the CUE track's start (REC_CUE_START), 0 for a plain file: the history's line carries it */
    int local; /* a local song (the history keeps only those): 1 yes, 0 no, -1 not looked at yet (the first timer look: it needs the record) */
    int lw; /* this play has a line in the listening history, at lstart, in the file of lmonth; lheard seconds are on the card (the line and its "+" lines) */
    unsigned lheard, lstart;
    int lmonth;
    int pend; /* a "+" line the tag reader's hook left for the next poll to write (the hook writes no file for it): pstart, pextra, pmonth */
    unsigned pstart, pextra;
    int pmonth;
    int hook; /* the tag reader's hook is running: sc_flush leaves its "+" line pending */
    int lfail; /* the history's line could not be written: not tried again before lfail_ms + LS_RETRY seconds */
    unsigned lfail_ms;
    unsigned
        ckey; /* the cover key of the track (cc_album_key of its record; the first timer look sets it with local): Queue History's line carries it */
    int live; /* a switch (Scrobbling or Listening Stats) was on when this play started or at a look of it: a switch changed after that leaves the play out; else the play starts at the first look after */
    int qkeep; /* SC_DONE_QH of the play a switch started over at its first look (sc.live 0): that play is in Queue History already */
    int qfail; /* Queue History's line could not be written: not tried again before qfail_ms + LS_RETRY seconds */
    unsigned qfail_ms;
    char artist[SC_STR], album[SC_STR], title[SC_TITLE];
    char path[LS_PATH]; /* the track's path for the history; "" when it was too long or had a control byte */
} sc __attribute__((section(".scratch")));

/* A play's judged bits. The two listens (the scrobble log, the listening history) are judged together at the listen; Queue History (patch/qhist.c) has its own rule, QH_MIN_S seconds heard. */
#define SC_DONE_LOG 1
#define SC_DONE_LS 2
#define SC_DONE_QH 4
#define SC_DONE_LISTEN 3

/* The Queue History line the tag reader's hook parks for the next poll, a copy of what the poll would have written (the next play's fields replace sc.* as soon as the hook begins it). Filled by the
 * hook only while set is 0, read and cleared by the poll only: the hook sets it last, the poll clears it after the write, so neither touches the fields while the other may. */
static struct {
    int set;
    unsigned ckey;
    int cue;
    char artist[SC_STR], album[SC_STR], title[SC_TITLE], path[LS_PATH];
} qhp __attribute__((section(".scratch")));

/* ---------------------------------------------------------------------------
 * The setting
 */
/* Both settings at once (the hook judges with both and reads neither): Scrobbling off unless "1", the listening history on unless "0". */
static void sc_read(void) {
    if (!sc.set) sc.set = set_read(SCROBBLE_FILE, 0) == '1' ? 2 : 1;
    if (!sc.lset) sc.lset = set_read(LISTENS_FILE, '1') == '0' ? 1 : 2;
}

static int sc_on(void) {
    sc_read();
    return sc.set == 2;
}

static int ls_on(void) {
    sc_read();
    return sc.lset == 2;
}

int scrobble_setting(void) { return sc_on(); }

static void sc_flush(void);
static void sc_unpark(void);
static void sc_catch(unsigned now);

/* A switch changed during a play leaves that play out of its record (its seconds heard count time from before the change), whatever the other switch is: the play
 * is kept (sc.key) with its bit done; the next play is in it. */
int scrobble_toggle(void) {
    int next = !sc_on(), fresh = next && !sc.live;
    if (home_write_atomic(SCROBBLE_FILE, next ? "1\n" : "0\n") != 0) return -1;
    sc.set = next ? 2 : 1;
    if (fresh)
        sc.qkeep = sc.done & SC_DONE_QH,
        sc.pos =
            -1; /* no switch was on for this play: nothing counted it for the two listens (the poll runs for Queue History, which has no switch), so it starts at the first look after, as it did when the poll stood still */
    else
        sc.done |= SC_DONE_LOG;
    return next;
}

int listens_setting(void) { return ls_on(); }

int listens_toggle(void) {
    int next = !ls_on();
    if (home_write_atomic(LISTENS_FILE, next ? "1\n" : "0\n") != 0) return -1;
    if (!next) {
        sc_unpark();
        sc_catch(time_now_ms()); /* the time since the last look */
        sc_flush(); /* the seconds heard while it was on (one that cannot be written is not tried again) */
    }
    if (next && !sc.live)
        sc.qkeep = sc.done & SC_DONE_QH, sc.pos = -1; /* as scrobble_toggle */
    else
        sc.done |= SC_DONE_LS;
    sc.lset = next ? 2 : 1;
    sc.lw = 0;
    return next;
}

/* ---------------------------------------------------------------------------
 * The automatic upload
 */
static struct {
    int set; /* Auto Upload: 0 not read yet, 1 off, 2 on */
    int job; /* an upload this file started whose result is not collected yet */
    int stop; /* no more automatic uploads this boot: one had listens refused and none taken */
    int fail; /* the last one failed, or could not start: none before fail_ms + SA_RETRY */
    unsigned
        pending; /* the listens written since the last automatic upload that went through, plus one for a log earlier boots left (sa_old) */
    unsigned took; /* pending at the job's start */
    int old; /* the log earlier boots left has been looked at (once a boot, at the first look with the Wi-Fi connected and a card mounted) */
    int none; /* the last look found no usable account: scrobble.ini is not read again before none_ms + SA_ACCOUNT */
    unsigned eval_ms, fail_ms,
        none_ms; /* the last look at the conditions, the last failure, the last look that found no account */
} sau __attribute__((used, section(".scratch"))); /* (used: kept as one object, the tests read it) */

static int sa_on(void) {
    if (!sau.set) sau.set = set_read(SCROBBLE_AUTO_FILE, 0) == '1' ? 2 : 1;
    return sau.set == 2;
}

int scrobble_auto_setting(void) { return sa_on(); }

int scrobble_auto_toggle(void) {
    int next = !sa_on();
    if (home_write_atomic(SCROBBLE_AUTO_FILE, next ? "1\n" : "0\n") != 0) return -1;
    sau.set = next ? 2 : 1;
    return next;
}

/* An automatic upload that is over: its result is taken (the worker is free again) and applied, without a word. Also called by the settings pages (patch/scrobpage.c), so
 * that a job nobody collected (the music stopped) never blocks the user's own start. Somebody else's job is left alone. */
void scrobble_auto_collect(void) {
    int sent = 0, r;
    if (!scrobup_busy() || scrobup_owner() != SCROBUP_AUTO) {
        sau.job = 0;
        return;
    }
    /* (a refused account: the poll keeps Invalid Token, or Last.fm's refusal, and sa_tick starts nothing while no other service is usable; with one, the next upload
     * leaves the refused service out) */
    r = scrobup_poll(&sent);
    if (!r) return;
    sau.job = 0, sau.fail = 0;
    if (!sent && scrobup_rejected() > 0)
        sau.stop = 1; /* the service takes nothing: the log is not drained into .rejected run after run */
    if (r == SCROBUP_OK) /* what was logged meanwhile still waits */
        sau.pending = sau.pending > sau.took ? sau.pending - sau.took : 0;
    else if (r != SCROBUP_AUTH)
        sau.fail = 1, sau.fail_ms = time_now_ms();
}

/* The log earlier boots left (listens logged without Wi-Fi, or before a switch-off): one open a boot, and it waits as one listen when it holds more than its header. */
static void sa_old(void) {
    int fd;
    if (!m1_card_mounted())
        return; /* no card yet: looked for again at the next look, so a card put in later has its log found */
    sau.old = 1;
    if (sau.pending) return;
    fd = open(SC_LOG, O_RDONLY, 0);
    if (fd < 0) return;
    if (lseek(fd, 0, 2) > (int)sizeof SC_HEADER - 1) sau.pending = 1;
    close(fd);
}

/* The automatic upload's clock: the poll (scrobble_note, lit and dark) and the status bar's tick (scrobble_auto_tick: any page, playing or not, and at once at a wake). With
 * Auto Upload off the tick costs one compare; on, with nothing waiting and the old log looked at, three (the poll calls only while a listen waits or a job runs). Otherwise once SA_EVAL at most: SA_RETRY since a failure, SA_ACCOUNT since
 * a look that found no account, the Wi-Fi connected (it is never switched on), no USB mode, no job, a service that is set up and not refused (ListenBrainz or Last.fm). There is no wait for more listens: a
 * connection seen is used at once, as the Wi-Fi may be gone when the screen is. scrobup_start looks at the kill switch and the card. */
static void sa_tick(void) {
    unsigned now;
    if (sau.job) {
        scrobble_auto_collect();
        return;
    }
    if (sau.stop || !sa_on() || (!sau.pending && sau.old)) return;
    now = time_now_ms();
    if (now - sau.eval_ms < SA_EVAL * 1000u) return;
    sau.eval_ms = now;
    if ((sau.fail && now - sau.fail_ms < SA_RETRY * 1000u) || (sau.none && now - sau.none_ms < SA_ACCOUNT * 1000u))
        return;
    if (get_wifisignal() <= 0 || navigator_window_is_exist(SCROBUP_USB_PAGE))
        return; /* (in USB mode the computer has the card) */
    if (!sau.old) sa_old();
    if (!sau.pending || scrobup_busy()) return;
    /* the card's scrobble.ini as it is now (it may have been written on a computer since it was last read): one read a look that gets this far, so one every SA_ACCOUNT at
     * most and only while there is no usable account (with one the upload starts here). No card is no account */
    scrobup_forget();
    sau.none = !scrobup_usable(), sau.none_ms = now;
    if (sau.none) return;
    sau.took = sau.pending;
    if (scrobup_start(SCROBUP_AUTO) == 1)
        sau.job = 1;
    else
        sau.fail = 1, sau.fail_ms = now; /* the kill switch, no card, no thread: not at every look */
}

void scrobble_auto_tick(void) { sa_tick(); }

/* ---------------------------------------------------------------------------
 * The listens
 */
static unsigned sc_key(const char *path, int cue) {
    unsigned h = FNV_SEED;
    for (; *path; ++path) h = (h ^ (unsigned char)*path) * 16777619u;
    h = (h ^ (unsigned)cue) * 16777619u; /* a CUE image's tracks share one path */
    return h | !h;
}

static int sc_eq(const char *a, const char *b) {
    while (*a && *a == *b) ++a, ++b;
    return *a == *b;
}

/* A tag into a field: control bytes (a tab or a newline would break the line) become spaces, cut before a UTF-8 continuation byte. */
static void sc_copy(char *out, unsigned size, const char *s) {
    unsigned n = 0;
    while (n + 1 < size && s[n]) {
        unsigned char c = (unsigned char)s[n];
        out[n] = c < 0x20 || c == 0x7f ? ' ' : (char)c;
        ++n;
    }
    if (s[n])
        while (n && ((unsigned char)s[n] & 0xc0) == 0x80) --n;
    out[n] = 0;
}

/* The file name of a path less its extension: the title of a track without one. */
static void sc_name(char *out, unsigned size, const char *path) {
    const char *b = path, *dot = 0, *p;
    unsigned n = 0;
    for (p = path; *p; ++p)
        if (*p == '/')
            b = p + 1, dot = 0;
        else if (*p == '.')
            dot = p;
    if (!dot || dot == b) dot = p;
    while (b + n < dot && n + 1 < size) ++n;
    sc_copy(out, n + 1, b);
}

/* Appends the listen; 0 when it is on the card (or cannot be finished: a short write is not repeated, which would leave the half line twice), -1 to try again
 * at the next look (no clock yet, no card, the kill switch, the log not opened or nothing written). */
static int sc_line(unsigned now_ms) {
    char buf[SC_LINE], num[12];
    unsigned now = (unsigned)time((long *)0), n;
    int fd, w;
    if (now < SC_CLOCK_MIN || !m1_card_mounted() || home_off()) return -1;
    scrobble_lock(); /* the upload's rewrite holds it too: the line goes into the log that stays, whole (patch/scrobup.c) */
    fd = open(SC_LOG, O_WRONLY | O_CREAT | O_APPEND, 0644);
    if (fd < 0) {
        scrobble_unlock();
        return -1;
    }
    num[0] = 0;
    if (sc.track > 0) snprintf(num, sizeof num, "%d", sc.track);
    n = (unsigned)snprintf(buf, sizeof buf, "%s%s\t%s\t%s\t%s\t%d\tL\t%u\t\n", lseek(fd, 0, 2) == 0 ? SC_HEADER : "",
                           sc.artist, sc.album, sc.title, num, sc.len,
                           sc.start ? sc.start : now - (now_ms - sc.start_ms) / 1000);
    w = n < sizeof buf ? write(fd, buf, n) : (int)n; /* (the fields are bounded: never too long) */
    fsync(fd);
    close(fd);
    scrobble_unlock();
    if (w > 0) ++sau.pending; /* the automatic upload's count */
    return w > 0 ? 0 : -1;
}

/* The listen into the listening history (patch/listens.c); 0 when it is there, -1 to try again later (LS_RETRY). */
static int sc_history(unsigned now_ms) {
    unsigned now = (unsigned)time((long *)0), start = sc.start ? sc.start : now - (now_ms - sc.start_ms) / 1000;
    if (now < SC_CLOCK_MIN || listens_add(start, sc.heard, sc.len, sc.artist, sc.album, sc.title, sc.path,
                                          sc.track > 0 ? sc.track : 0, sc.cue, &sc.lmonth) != 0)
        return -1;
    sc.lw = 1, sc.lheard = sc.heard, sc.lstart = start;
    return 0;
}

/* Queue History: a local song heard QH_MIN_S seconds, skipped or not, is one line in the play log, once per play (a repeat is a new play; the reader keeps the newest of a song). No setting and
 * no clock. The poll writes it (a failed line waits LS_RETRY seconds between tries, and has a last one when the play is over); the tag reader's hook writes no file, so a play that it ends
 * before a poll wrote the line is parked, copied whole, for the next poll. That happens: a poll sees the play playing (sc.run, the only way a hook-ended play has seconds heard), then none
 * runs for a while (a page with no timer, the screen off) and the hook's start of the next track extrapolates the rest of the track (sc_catch), crossing QH_MIN_S. A second park cannot
 * find the first still there: the next play needs a poll to be heard at all, and a poll unparks first. */
static void sc_qhist(unsigned now) {
    if ((sc.done & SC_DONE_QH) || sc.heard < QH_MIN_S) return;
    if (sc.local != 1 || !sc.path[0]) { /* a stream, an audiobook, a server track, a path that is too long: no entry */
        sc.done |= SC_DONE_QH;
        return;
    }
    if (sc.hook) {
        if (!qhp.set) {
            qhp.ckey = sc.ckey, qhp.cue = sc.cue;
            memcpy(qhp.artist, sc.artist, sizeof qhp.artist), memcpy(qhp.album, sc.album, sizeof qhp.album);
            memcpy(qhp.title, sc.title, sizeof qhp.title), memcpy(qhp.path, sc.path, sizeof qhp.path);
            __asm__ volatile(
                "" ::
                    : "memory"); /* set last: a poll on another thread never finds it set before the fields */
            qhp.set = 1;
        }
        sc.done |= SC_DONE_QH;
    } else if (!sc.qfail || now - sc.qfail_ms >= LS_RETRY * 1000u) {
        if (qhist_add(sc.ckey, sc.cue, sc.title, sc.artist, sc.album, sc.path) == 0)
            sc.done |= SC_DONE_QH, sc.qfail = 0;
        else
            sc.qfail = 1, sc.qfail_ms = now;
    }
}

/* The parked Queue History line: written now (once, not tried again), before anything the poll writes for the play after it. */
static void sc_unpark_qh(void) {
    if (!qhp.set) return;
    __asm__ volatile("" ::: "memory"); /* the fields read after set, which the hook sets last */
    qhist_add(qhp.ckey, qhp.cue, qhp.title, qhp.artist, qhp.album, qhp.path);
    __asm__ volatile("" ::: "memory");
    qhp.set = 0; /* after the write: the hook never fills the fields while this reads them */
}

/* Heard enough: logged once per play, into each of the scrobble log and the listening history that is on (a local song only for the history); a scrobble line not
 * written is tried again at the next look, a history line LS_RETRY seconds later. */
static void sc_judge(unsigned now) {
    if (!sc.key) return;
    sc_qhist(now);
    if ((sc.done & SC_DONE_LISTEN) == SC_DONE_LISTEN || sc.len <= SC_MIN_S) return;
    if (sc.heard < SC_MAX_S && sc.heard * 2 < (unsigned)sc.len) return;
    if (!(sc.done & SC_DONE_LOG) && (!sc_on() || !sc.artist[0] || sc_eq(sc.artist, "Unknown") || sc_line(now) == 0))
        sc.done |= SC_DONE_LOG;
    if (sc.done & SC_DONE_LS) return;
    if (!ls_on() || sc.local != 1)
        sc.done |= SC_DONE_LS;
    else if (!sc.lfail || now - sc.lfail_ms >= LS_RETRY * 1000u) {
        if (sc_history(now) == 0)
            sc.done |= SC_DONE_LS, sc.lfail = 0;
        else
            sc.lfail = 1, sc.lfail_ms = now; /* (a card that fails is not asked at every look) */
    }
}

/* The "+" line the tag reader's hook left: written now (once, not tried again), while the history is on. */
static void sc_unpark(void) {
    unsigned start, extra;
    int month;
    if (!sc.pend) return;
    __asm__ volatile("" ::: "memory"); /* the fields read after pend, which the hook sets last */
    start = sc.pstart, extra = sc.pextra, month = sc.pmonth;
    __asm__ volatile("" ::: "memory");
    sc.pend = 0;
    if (ls_on()) listens_more(start, extra, month);
}

/* The seconds heard since the play's history line (or its last "+" line), as one more line; one not written is tried again at the next of these. Under the tag
 * reader's hook it is left for the next poll (a second one of the same play before that poll is added to it, one of another play replaces it). */
static void sc_flush(void) {
    if (!sc.lw || sc.heard <= sc.lheard || !ls_on()) return;
    if (sc.hook) { /* (the hook never writes, nor unparks: the poll runs on another thread) */
        if (sc.pend && sc.pstart == sc.lstart)
            sc.pextra += sc.heard - sc.lheard; /* the same play: one line */
        else {
            sc.pstart = sc.lstart, sc.pextra = sc.heard - sc.lheard,
            sc.pmonth = sc.lmonth; /* (an older one of another play is dropped) */
            __asm__ volatile(
                "" ::
                    : "memory"); /* pend last: a poll on another thread never finds it set before the fields */
            sc.pend = 1;
        }
        sc.lheard = sc.heard;
    } else if (listens_more(sc.lstart, sc.heard - sc.lheard, sc.lmonth) == 0)
        sc.lheard = sc.heard;
}

/* A look now at a track the last look saw playing: the time since it, as far as the track's end, is heard. */
static void sc_catch(unsigned now) {
    if (sc.key && sc.run && sc.len > 0 && sc.pos >= 0) {
        unsigned gap = (now - sc.seen_ms) / 1000, left = sc.pos < sc.len ? (unsigned)(sc.len - sc.pos) : 0;
        if (gap > left) gap = left;
        sc.heard += gap, sc.pos += (int)gap, sc.seen_ms += gap * 1000u; /* (the next look counts from here) */
    }
}

/* The play is over: what was heard since goes to the card, a last time. */
static void sc_more(void) {
    sc_flush();
    sc.lw = 0;
}

/* A look that does not see the player playing (paused, stopped, no track: the queue's end). The first one after a playing look puts the seconds heard so far
 * on the card: a player switched off from here loses none of them. */
static void sc_still(void) {
    if (!sc.run) return;
    sc.run = 0;
    sc_flush();
}

static void sc_forget(void) {
    sc_more();
    sc.key = 0;
}

/* The track is over: the time since its last look, as far as its end, when that look saw it playing (a track paused or stopped then was not heard since, however long
 * ago that was), then judged, paused or not (a last try at a line not written); a play already in the history gets the time heard since. */
static void sc_leave(unsigned now) {
    if (sc.key && sc.len > 0 && sc.pos >= 0) {
        sc_catch(now); /* (only when the last look saw it playing) */
        sc.lfail = sc.qfail = 0; /* the last look at this play: its history lines are tried whatever the wait */
        sc_judge(now);
    }
    sc_forget();
}

/* A play from second pos (0 or more) of the track now, or from the first look's position (pos -1); the play before it of the same track is over. */
static void sc_play(int pos, unsigned now) {
    sc_more();
    sc.live = sc.set == 2 || sc.lset == 2;
    sc.lfail = sc.qfail = 0, sc.heard = 0, sc.done = sc.qkeep, sc.qkeep = 0, sc.start = 0,
    sc.start_ms = now - (unsigned)(pos > 0 ? pos : 0) * 1000u;
}

/* A file under the Subsonic download folder (the stock library scans them in, so the queue map does not know them as server tracks). */
static int sc_downloaded(const char *path) {
    static const char dir[] = SBA_MUSIC_DIR "/";
    unsigned i = 0;
    while (i + 1 < sizeof dir && path[i] == dir[i]) ++i;
    return i + 1 == sizeof dir;
}

/* The path for the history: "" when it does not fit or has a control byte (a tab or a newline would break the line). */
static void sc_path(const char *path) {
    unsigned n = 0;
    while (path[n] && n + 1 < sizeof sc.path) {
        unsigned char c = (unsigned char)path[n];
        if (c < 0x20 || c == 0x7f) break;
        sc.path[n] = (char)c;
        ++n;
    }
    sc.path[path[n] ? 0 : n] = 0;
}

static void sc_begin(unsigned key, int pos, unsigned now, const char *path, int cue) {
    sc.qkeep = 0, sc.cue = cue, sc.key = key, sc.len = 0, sc.pos = pos, sc.seen_ms = now, sc.track = -1, sc.run = 0,
    sc.local = -1;
    sc_play(pos, now);
    sc_path(path);
}

/* The tags: stock's parsed struct (the file's tags, or the record's for a CUE track) when it is this track's, else the record's (rec). */
static void sc_tags(const char *info, void *rec, const char *path) {
    const char *title = info ? info + 0x684 : cc_str(rec, REC_TITLE);
    sc_copy(sc.artist, sizeof sc.artist, info ? info + 0x504 : cc_str(rec, REC_ARTIST));
    sc_copy(sc.album, sizeof sc.album, info ? info + 0x404 : cc_str(rec, REC_ALBUM));
    if (*title)
        sc_copy(sc.title, sizeof sc.title, title);
    else
        sc_name(sc.title, sizeof sc.title, path);
}

void scrobble_started(const char *info, const char *path) {
    unsigned key, now;
    if (!sc.set)
        return; /* the settings are not read yet (the first poll reads them; no file is read here: this runs at boot) */
    key = sc_key(path, I(info, 0x400));
    if (key == sc.key) return;
    now = time_now_ms();
    sc.hook = 1;
    sc_leave(now);
    sc.hook = 0;
    sc_begin(key, 0, now, path, I(info, 0x400));
    sc_tags(info, (void *)0, path);
}

void scrobble_note(void *t) {
    const char *path, *info = (const char *)PLAYSONG_ID3INFO;
    unsigned key, now;
    int pos = 0, len = 0, cue;
    if (sau.job || sau.pending)
        sa_tick(); /* the automatic upload: nothing but these two compares while no listen waits (the log of earlier boots is the status bar tick's to look at) */
    sc_unpark();
    sc_unpark_qh();
    if (!t) { /* (for a moment between two tracks the player has none) */
        sc_still(); /* nothing is playing as far as this look can tell */
        return;
    }
    sc_read(); /* both settings, once, at the first look at a track (Queue History has none: the poll runs with both off) */
    path = cc_str(t, REC_PATH);
    now = time_now_ms();
    if (!*path || pc_is_path(path)) { /* a podcast (or a stream): not scrobbled, and the track before it is over */
        sc_leave(now);
        return;
    }
    cue = I(t, REC_CUE_START);
    key = sc_key(path, cue);
    if (key !=
        sc.key) { /* a start the tag reader did not report (its cache, or a start before the payload looked): from the first look on */
        sc_leave(now);
        sc_begin(key, -1, now, path, cue);
        sc_tags(sc_eq(info, path) && I(info, 0x400) == cue ? info : (const char *)0, t, path);
    } else if (sc.pos >= 0 && now - sc.seen_ms < SC_POLL_MS)
        return; /* looked a moment ago */
    if (sc.track < 0) sc.track = I(t, REC_TRACK);
    if (sc.local <
        0) /* a file on the card or the flash: not a stream address, an audiobook or a server track (streamed, or downloaded: under SBA_MUSIC_DIR) */
        sc.local = *path == '/' && !bk_is_path(path) && !sc_downloaded(path) && !*sba_rec_track(I(t, REC_ID)),
        sc.ckey = cc_album_key(t);
    if (get_playtimeandlength(&pos, &len) != 1 || len <= 0 || pos < 0) {
        sc_still(); /* the player has no time (stopped) */
        return;
    }
    sc.len = len;
    if (sc.pos < 0)
        sc_play(pos, now); /* the first look: the play began pos seconds ago */
    else {
        int step = pos - sc.pos;
        if (step > 0 && (unsigned)step <= (now - sc.seen_ms) / 1000 + SC_SLACK_S)
            sc.heard += (unsigned)step;
        else if (pos < SC_SLACK_S &&
                 sc.pos >= SC_SLACK_S) { /* back to the start: repeat one, or the start again; a new play */
            unsigned gap = (now - sc.seen_ms) / 1000, left = sc.pos < len ? (unsigned)(len - sc.pos) : 0;
            if (sc.run && gap >= (unsigned)pos && gap - (unsigned)pos + SC_SLACK_S >= left) {
                sc.heard +=
                    left; /* the time since the last look less the new play's reached the end: the play before was heard to it (repeat one) */
                sc.lfail = sc.qfail = 0; /* (its last look, as sc_leave) */
                sc_judge(now);
            }
            sc_play(pos, now);
        }
    }
    if (!sc.start) { /* the wall clock of second 0, once the clock is set: a pause after it does not move it */
        unsigned wall = (unsigned)time((long *)0);
        if (wall >= SC_CLOCK_MIN) sc.start = wall - (now - sc.start_ms) / 1000;
    }
    sc.pos = pos, sc.seen_ms = now;
    if (sc.set == 2 || sc.lset == 2) sc.live = 1;
    sc_judge(now);
    if (mclGetPlayStatus() == MB_PLAYING)
        sc.run = 1;
    else
        sc_still();
}
