/* M1+ Music Bluetooth Sync Volume: the headset's own volume is the volume (docs/modules/btsync.md).
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * Stock's Bluetooth volume is digital attenuation inside hciplayer: set_devicevolume (0x4d75f0) sends mclSetVol(vol, vol), and the headset's own volume is never touched. With Settings > Bluetooth > Sync Volume
 * on (the default) and a headset whose transport reports a Volume (libbtctl btctl_transport_get_volume: 0..127, -1 when AVRCP absolute volume is not negotiated) the volume keys, the dialog's slider and DLNA's
 * setter write that volume (btctl_transport_set_volume), and the player's digital volume stays at unity (stock's own function with 100: mclSetVol(100, 100), which hciplayer takes as no gain). btsource_volume
 * (0x981198, the number the dialog, the status bar and [PLAYSET] BTVOLUME show) holds the headset level as 0..100; the callers store their value before the call and read it back after, so the rewrite is what they save.
 *
 * The hook (btsync_devicevolume, payload hook 47) replaces set_devicevolume's PIC prologue and is reached at boot (config_init). It does work only for a caller inside demo's text other than config_init's, with
 * headset_output 2, the output way 1 (Bluetooth), no receiver page (btrecv_pageflag 2), no AirPlay (airplayGetFlag 2), the setting on and the kill switch /mnt/mmc/m1plus-off absent; anything else is stock's function through the
 * trampoline (and ends sync mode, since stock then owns the digital volume). Every other output costs one word compare.
 *   - Because the digital volume is unity while sync is active, the loudness follows the headset alone: there is no attenuation to keep or to release. The one switch to unity is the adoption (bsy_adopt): the headset's
 *     own level is shown and the digital volume goes to unity. It happens at connect (stock's call at 0x4d6630), in the first caller or status bar tick that finds the Volume readable (it can appear a moment after the
 *     link; until then stock's attenuation of the saved volume stands) and when the switch is turned on.
 *   - Key up / down: 8 of 127 from the level the user last asked for (the cache lags our own write); the slider and DLNA's setter: the percentage as a headset level; all capped by Max Volume, which stock applies to the jacks
 *     only. A request that already maps to the shown percentage writes nothing (the slider's echo of the number, no 0..100 / 0..127 rounding ping-pong). Any other stock caller: nothing is written, the number is the level.
 *   - btctl_transport_set_volume only queues the write; the cached Volume changes when BlueZ answers. Our write stays pending (the target is the level, the number shows it) until the cache equals it or BSY_CONFIRM
 *     ticks pass; only without a pending write is a cache that differs from the number a change made on the headset, and the number follows it (btsync_tick, from bp_capacity, the status bar's 1 s call).
 *   - Off, the kill switch, a receiver page, AirPlay, a vanished Volume, a refused write: stock's function with btsource_volume, the number shown, as the attenuation. The digital volume then is that percentage of the
 *     headset's own, so the loudness can only fall.
 */
#include "offsets.inc"
#include "stock.h"
#include "home.h"
#include "btsync.h"
#include "entries.h"

extern int stock_devicevolume_trampoline(int vol);

static struct {
    int setting; /* BTSYNC_FILE, read once: 0 unread, 1 off, 2 on */
    int active; /* the headset's volume is in charge: the digital volume is unity, btsource_volume shows the headset level */
    int pend; /* our latest write has not been seen in the cache yet */
    int tgt; /* ... its headset level */
    int wait; /* ... and the ticks it may still wait */
    long last; /* time() of the last tick that ran */
} bsy __attribute__((section(".scratch")));

int btsync_disp(int h) { return (h * 100 + BSY_MAX / 2) / BSY_MAX; }

int btsync_hs(int d) { return (d * BSY_MAX + 50) / 100; }

int btsync_on(void) {
    if (!bsy.setting) bsy.setting = set_read(BTSYNC_FILE, '1') != '0' ? 2 : 1;
    return bsy.setting == 2;
}

/* Max Volume as a headset level (stock's setting is 0..100; 100 is no cap). */
static int bsy_hmax(void) {
    int m = *(int *)MAX_VOLUME;
    return m >= 100 ? BSY_MAX : btsync_hs(m < 0 ? 0 : m);
}

static int bsy_readable(int h) { return h >= 0 && h <= BSY_MAX; }

/* Bluetooth is the active output and nothing else owns the volume (the receiver page scales by the phone's volume, AirPlay sends it to the speaker). */
static int bsy_state_ok(void) {
    return *(int *)HEADSET_OUTPUT == 2 && mclGetOutputWay() == 1 && *(int *)BT_RECV_PAGE != 2 && airplayGetFlag() != 2;
}

/* Take up the headset's own level: it is the number, the digital volume goes to unity (stock's function with 100). */
static int bsy_adopt(int h) {
    bsy.active = 1, bsy.pend = 0;
    *(int *)BT_VOLUME = btsync_disp(h);
    return stock_devicevolume_trampoline(100);
}

/* Back to stock's mode: the number is the digital volume, on top of the headset's own level. */
static void bsy_leave(void) {
    bsy.active = bsy.pend = 0;
    stock_devicevolume_trampoline(*(int *)BT_VOLUME);
}

static int bsy_pct(int v) { return v < 0 ? 0 : v > 100 ? 100 : v; }

/* The hook's body; ra is the caller's return address (a test calls it with the addresses it wants). */
__attribute__((noinline)) int btsync_dispatch(int vol, unsigned ra) {
    int h, base, n;
    if (*(int *)HEADSET_OUTPUT != 2) { /* the jacks, USB: stock's; a later Bluetooth link starts from nothing */
        bsy.active = bsy.pend = 0;
        return stock_devicevolume_trampoline(vol);
    }
    if (ra < BSY_TEXT_LO || ra >= BSY_TEXT_HI || ra == BSY_RA_BOOT || !bsy_state_ok() || !btsync_on() ||
        access(KILL_SD, F_OK) == 0) {
        bsy.active = bsy.pend = 0; /* stock's call sets the digital volume */
        return stock_devicevolume_trampoline(vol);
    }
    h = btctl_transport_get_volume();
    if (!bsy_readable(h)) { /* no absolute volume (yet): stock's attenuation of the saved volume */
        bsy.active = bsy.pend = 0;
        return stock_devicevolume_trampoline(vol);
    }
    if (ra == BSY_RA_CONNECT) return bsy_adopt(h);
    if (!bsy.active) { /* a Volume that came late: this call adopts it (the number is set below, unity at the end) */
        bsy.active = 1;
        bsy.pend = 0;
    }
    base = bsy.pend ? bsy.tgt : h;
    n = base;
    if (ra == BSY_RA_UP) {
        n = base + BSY_STEP;
        if (n > bsy_hmax()) n = bsy_hmax();
        if (n < base) n = base; /* a level above Max Volume stays: a key up never lowers it */
    } else if (ra == BSY_RA_DOWN) {
        n = base - BSY_STEP;
        if (n < 0) n = 0;
    } else if ((ra == BSY_RA_SLIDER || ra == BSY_RA_DLNA) && btsync_disp(base) != bsy_pct(vol)) {
        n = btsync_hs(bsy_pct(vol));
        if (n > bsy_hmax()) n = bsy_hmax();
    }
    if (n != base) {
        if (btctl_transport_set_volume(n) !=
            0) { /* the transport is gone: stock's behaviour, the request as the attenuation */
            bsy.active = bsy.pend = 0;
            return stock_devicevolume_trampoline(vol);
        }
        bsy.pend = 1, bsy.tgt = n, bsy.wait = BSY_CONFIRM;
    }
    *(int *)BT_VOLUME = btsync_disp(bsy.pend ? bsy.tgt : h);
    return stock_devicevolume_trampoline(100);
}

/* The payload hook on set_devicevolume (tools/pod.py, DEVVOL). */
int btsync_devicevolume(int vol) { return btsync_dispatch(vol, (unsigned)__builtin_return_address(0)); }

/* Sync Volume (BTSYNC_FILE, ours): on at once (a connected headset with a readable Volume is adopted now), off at once (stock's mode with the number as the attenuation). */
int btsync_toggle(void) {
    int h, v = home_set_digit(BTSYNC_FILE, !btsync_on(), 1);
    if (v < 0) return v;
    bsy.setting = v ? 2 : 1;
    if (!v) {
        if (bsy.active) bsy_leave();
    } else if (*(int *)HEADSET_OUTPUT == 2 && bsy_state_ok() && access(KILL_SD, F_OK) != 0) {
        h = btctl_transport_get_volume();
        if (bsy_readable(h)) bsy_adopt(h);
    }
    return v;
}

/* From bp_capacity, after stock's get_battery_capacity, while headset_output is 2: nothing when the setting is off; else at most once per second. Adopts a Volume that came late, follows a change made on the
 * headset, and ends sync mode when its conditions are gone. */
void btsync_tick(int killed) {
    long t;
    int h, d;
    if (!btsync_on()) return;
    t = time((long *)0);
    if (t == bsy.last) return;
    bsy.last = t;
    if (killed || !bsy_state_ok()) {
        if (bsy.active) bsy_leave();
        return;
    }
    h = btctl_transport_get_volume();
    if (!bsy_readable(h)) {
        if (bsy.active) bsy_leave();
        return;
    }
    if (!bsy.active) {
        bsy_adopt(h);
        return;
    }
    if (bsy.pend) {
        if (h != bsy.tgt && --bsy.wait > 0)
            return; /* our write has not shown in the cache yet: not a change of the headset's */
        bsy.pend = 0;
    }
    d = btsync_disp(h);
    if (*(int *)BT_VOLUME != d) *(int *)BT_VOLUME = d;
}
