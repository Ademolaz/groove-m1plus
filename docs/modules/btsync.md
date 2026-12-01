# Bluetooth Sync Volume

With a headset that reports AVRCP absolute volume, the volume keys, the volume dialog's slider and
DLNA volume requests set the headset's own volume, and the player's digital volume stays at unity.
The status bar number, the dialog and the saved `BTVOLUME` show the headset's level as 0..100.
Settings > Bluetooth > **Sync Volume** (default on) switches it. It is an approved Bluetooth feature
([bluetooth](bluetooth.md)); `hciplayer` is not touched.

**Sources:** `patch/btsync.c` / `btsync.h`, `patch/btpage.c` (the row), `patch/battery.c` (the tick),
`tools/pod_pins.py` `DEVVOL`, `BTSYNC_PINS`, payload hook 47 ([payload](payload.md)),
`test/pod/btsync.py`.

## Behaviour

- **Sync mode** is active when the setting is on, `headset_output` is 2, the output way is 1, the
  receiver page and AirPlay are not in use, the kill switch `/mnt/mmc/m1plus-off` is absent and the
  transport's Volume is readable (0..127). It adopts the headset's own level and goes to unity at
  three moments only: the connect (stock's call at `0x4d6630`), the first caller or status bar tick
  that finds the Volume readable (it can appear a moment after the link; until then stock's
  attenuation of the saved volume stands), and switching Sync Volume on. At that moment the loudness
  is the headset's real level. With the digital volume constantly unity, the loudness then follows
  the headset alone: there is nothing to release.
- **Keys:** a press moves the headset by 8 of 127 (16 steps from 0 to the top) from the level last
  asked for, clamped to 0 and to Max Volume (stock applies Max Volume to the jacks only). A level above
  Max Volume stays; a key up never lowers it. The step is the headset's level, not stock's +-1 %: a
  headset that rounds to 16 steps still moves on every press.
- **Slider and DLNA:** the requested percentage as a headset level (`(d * 127 + 50) / 100`), capped. A
  request that already maps to the shown percentage writes nothing (the slider's echo of the number;
  no 0..100 / 0..127 rounding ping-pong). Shown = `(h * 100 + 63) / 127`; the percentage survives the
  round trip.
- **Any other stock caller** (reconfig_player, pages, `dmr_serverstart`'s 100): nothing is written,
  the number is the level, the digital volume is unity.
- **The headset's own changes:** the tick (hook 8's 1 s call) copies the cached level into the number
  when the two differ and no write of ours is pending.
- **Off, and everything else** (no absolute volume, a receiver page, AirPlay, USB, the jacks, the
  kill switch, a caller outside demo, boot): stock's function with the caller's value. Turning the
  setting off, the kill switch appearing, the receiver page or AirPlay starting or a vanished Volume
  while active hands back to stock with `btsource_volume`, the shown level, as the digital attenuation,
  so the loudness can only fall. Turning it on adopts at once when a headset is connected.

## Interfaces

- `btsync_devicevolume` (hook 47): `set_devicevolume`'s PIC prologue, `j` into the payload; the
  trampoline resumes at `0x4d75fc`. It reads the caller's `$ra` and runs `btsync_dispatch(vol, ra)`.
  Boot-reachable (`config_init` calls it, `ra` `0x4e6f54`), a paved path: bounded work, stock on any
  doubt; one word compare while the output is not Bluetooth.
- `btsync_tick(killed)`: from `bp_capacity` ([battery](battery.md)), only while `headset_output` is 2:
  adoption of a late Volume, following the headset, handing back. At most once per `time()` second.
- `btsync_on()` / `btsync_toggle()`: the setting, `/mnt/data/m1plus/bluetooth-sync-volume` (`0` off;
  missing or anything else on), read once and cached; listed on Settings Files. The row on the
  Bluetooth page (`bt_row_sync`) is the third row of the first card, shown while Bluetooth is on.
- libbtctl through demo's own imports (`LIBC`): `btctl_transport_get_volume` (the cached `Volume`
  property of the first `MediaTransport1`, -1 without one) and `btctl_transport_set_volume`
  (rejects 128 and over, queues BlueZ's asynchronous property write).
- Caller classification by return address (`btsync.h`): key up `0x47e9c0`, key down `0x47eb20`, slider
  `0x47ec8c`, DLNA `0x50f5e4` are explicit; connect `0x4d6630` adopts; boot `0x4e6f54` is stock's;
  every other address inside demo's text is a restore.

## Constraints

- **The write is asynchronous and the cache lags it.** Our write stays pending (`tgt`, shown as the
  number) until the cache equals it or `BSY_CONFIRM` (3) ticks pass. A cache read after our own write
  is never a headset-side change. Keys step from the pending target, not from the cache. After the
  wait the cache is the level again, so a headset that rounds our value, or a lost write, shows its
  real level and the next key still moves.
- The key handlers store the new number before the call and read it back after it (pinned); the hook
  rewrites `btsource_volume`, so the saved `BTVOLUME` and the dialog show the level.
- Sync mode ends (`active = 0`) at every stock call the hook passes on while the output is Bluetooth,
  since stock then owns the digital volume; the tick adopts again when the conditions return.
- A refused write (no transport) falls to stock with the request as the attenuation; nothing is raised.
- Cost: one compare in the hook and in the tick while the output is not Bluetooth.

## Stock facts

Static disassembly of V2.3 `demo` and `libbtctl.so`.

- `set_devicevolume(vol)` `0x4d75f0` is the one function that applies a volume. With output 2 and
  way 1 (no AirPlay, no receiver page) it ends in `mclSetVol(vol, vol)` (`0x4d7788`); the balance is
  skipped for output 2 (`0x4d7738`), so Bluetooth has none. Way 0 with the Line Out byte set sends
  100/100; `mclSetVol(100, 100)` is no gain in `hciplayer`.
- `btsource_volume` `0x981198` (0..100) is what every volume display reads while `headset_output` is 2;
  `max_volume` `0x981194` is applied to `volume` only.
- Keys: handlers `0x47e968` (up, nothing at a shown 100, `0x47e9a4`) and `0x47eacc` (down, nothing at a
  shown 0, `0x47eb08`); slider `0x47ec18`; each stores the number in the call's delay slot and saves
  `BTVOLUME` from `btsource_volume` after it. `responseSetVolume` `0x50f59c` stores the request into
  `volume` (kept when the controller's limit is below it) and calls `set_devicevolume(volume)`.
- `btctl_transport_get_volume` `0x18a20` reads the cached property; `btctl_transport_set_volume`
  `0x18ac8` queues the write. BlueZ exposes `Volume` only with AVRCP absolute volume, so a readable
  value is the capability test (`adjustA2dpVolume` `0x4d2bdc` uses it so). Stock's only caller is the
  device page's Headset Volume keys.
- The connect (`checkBluetoothStatus`) sets `headset_output = 2`, `set_outputchannel(2, 3, 0)` and calls
  `set_devicevolume(btsource_volume)` between `save_stop_player` and `save_start_player`.

## Limits

- A DLNA request above the controller's limit is ignored by stock but still calls the hook with the
  old `volume`; it is then taken as a request.
- DLNA's own volume notification reports `volume`, not the headset level.
- The Volume page hides its Max mark and text on Bluetooth ([volume](volume.md)); Max Volume still caps
  the headset.
- The adoption raises the loudness to the headset's real level when stock's attenuation was in force.
- AVRCP and the headset's own rounding cannot be run in the emulator; the test mocks libbtctl as
  BlueZ behaves (a queued write, a cache that changes when delivered).
