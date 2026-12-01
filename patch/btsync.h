/* Bluetooth Sync Volume (patch/btsync.c, docs/modules/btsync.md): constants the payload and test/pod/btsync.py share.
 * The test parses the #defines in this file, so a change cannot leave the mocks behind.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 */
#pragma once

#define BTSYNC_FILE \
    "/mnt/data/m1plus/bluetooth-sync-volume" /* "0" = off, anything else or missing = on (the default); docs/modules/btsync.md */

#define BSY_MAX 127 /* the AVRCP absolute volume range, 0..127 (btctl_transport_set_volume rejects 128 and over) */
#define BSY_STEP \
    8 /* a volume key moves the headset by 8 of 127: 16 steps from 0 to the top, whatever the headset rounds to */
#define BSY_CONFIRM \
    3 /* ticks (about 3 s) our own write may wait for the cached Volume to show it; then the cache is the level again (a headset that rounds it, or a lost write) */

/* The return addresses of the stock calls to set_devicevolume (0x4d75f0) that tell the paths apart (each is the word after the jalr's / bal's delay slot). */
#define BSY_RA_UP 0x47e9c0 /* the volume key, Bluetooth branch of the up handler 0x47e968 */
#define BSY_RA_DOWN 0x47eb20 /* ... of the down handler 0x47eacc */
#define BSY_RA_SLIDER 0x47ec8c /* ... of the dialog slider's value handler 0x47ec18 */
#define BSY_RA_CONNECT 0x4d6630 /* checkBluetoothStatus: the headset's A2DP link came up */
#define BSY_RA_DLNA 0x50f5e4 /* responseSetVolume (DLNA): the requested volume */
#define BSY_RA_BOOT 0x4e6f54 /* config_init (boot) */
#define BSY_TEXT_LO \
    0x400000 /* a caller inside demo's own text; anything else (the payload, unknown code) is left to stock */
#define BSY_TEXT_HI 0x740000

int btsync_dispatch(
    int vol, unsigned ra); /* the hook's body (public so that the test calls it with the return addresses it wants) */
int btsync_disp(int h); /* the headset level 0..127 as stock's 0..100 */
int btsync_hs(int d); /* stock's 0..100 as a headset level */
int btsync_on(void); /* Sync Volume (BTSYNC_FILE): 1 on (the default), 0 off */
int btsync_toggle(void); /* flip it and apply it now; the new state, or -1 when it could not be saved */
void btsync_tick(int killed); /* from bp_capacity (patch/battery.c) every status bar tick */
