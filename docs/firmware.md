# Shanling M1 Plus V2.3 firmware notes

Stock pins (SHA-256):

```
eddbec78d1994e64973461fe46ebcfad5022a448bde529fd0cbadbf6e183aef4  M1 Plus Firmware V2.3.bin
e7e305152ee0c4815c9399fe56b2773affef287ad6b7dd2723f2e45df2004498  recovery-update/xImage
0480da674700f9fc7039711832f7bf683af1e3b75a6bdc5daff20e23cb719de2  recovery-update/rootfs.squashfs
```

## 1. Stock format and updater

| Item | Shanling M1 Plus V2.3 |
|---|---|
| SoC / arch | Ingenic X2000, MIPS32r2 LE |
| Kernel | Linux 5.10.21+ uImage (xImage), 5,419,072 bytes, shipped untouched |
| Userland | Buildroot 2020.02.1, glibc, BusyBox, AWTK UI |
| Main app | `/release/bin/demo` (AWTK, dynamic symbols kept, spare PT_NULL phdr) |
| Audio daemon | `/usr/bin/hciplayer` (MPlayer 1.3.0 modified, spare PT_NULL phdr; patched only for the [EQ and stereo stage](modules/peq.md)) |
| Package | the official `M1 Plus Firmware V2.3.bin` (no zip; the card file is `update.bin`) = plain GNU tar: `firmware_v20.info`, `recovery-update/xImage`, `recovery-update/rootfs.squashfs` |
| rootfs | squashfs 4.0, LZO, 128 KiB blocks, 55,885,824 bytes (the size limit `fwtool` enforces) |
| Signing | none, MD5 only |

Stock V2.3 adds `usr/bin/uac2_loopback`, `usr/bin/arecord`, `usr/lib/libQMDecryption.so` and
`release/assets/default/raw/ui/dialog/playlist_sort_dialog.bin`. Its USB DAC runs on the upstream UAC2 gadget stack, so
no tool patches a kernel module.

The unsigned, unencrypted package is handled by `demo`'s `update_firmware`
(disassembled with `tools/disasm.py`):

1. `tar xvf /mnt/mmc/update.bin -C <tmp>` ; `sync`
2. read 4 lines of `firmware_v20.info`
3. line 1 must `strcmp` equal `"Shanling M1 Plus"`
4. line 2 must contain the letter `V` (`strchr`) and must NOT equal the built-in `"V2.3"`
   (identical version is refused with error -14; there is no "newer than" check). The mod points this
   compare at another string, so official V2.3 installs too ([version](modules/version.md)). Our package
   tags are `V2.1-<semver>` / `V2.1R` / `V2.1z...` (`PKG_PREFIX` in `tools/workflow.py`, `STOCK_VERSION`
   in `tools/build.py`); installed builds accept any `V<n>.<n>` prefix over the air
5. MD5 of `recovery-update/xImage` and `rootfs.squashfs` must match lines 3 and 4
6. `flash_erase /dev/mtd6` ; write marker `ota:kernel2` to mtd6 with `nandwrite` ; reboot

The separate `kernel2` recovery system performs the flash. **The recovery kernel and bootloader
are absent from `update.bin` and remain unchanged.** The M1 Plus recovery button combination is
unknown.

**Device flash layout** (`/proc/mtd`): 128 MiB NAND, 128 KiB erase blocks.

| mtd | name | size | what it is |
|---|---|---|---|
| 0 | uboot | 1 MiB | the bootloader |
| 1 | kernel | 6 MiB | the kernel `update.bin` replaces |
| 2 | rootfs | 75 MiB | the rootfs `update.bin` replaces: squashfs, read-only (`root=/dev/mtdblock_bbt_ro2`); our last build fills 53.17 MiB of it |
| 3 | kernel2 | 6 MiB | the recovery kernel the OTA flag boots (step 6) |
| 4 | rootfs2 | 12 MiB | the recovery kernel's own root file system |
| 5 | userid | 128 KiB | a config blob |
| 6 | ota | 128 KiB | the OTA flag (`ota:kernel2`) |
| 7 | userdata | 24.75 MiB | the UBI volume `userdata`, UBIFS at `/mnt/data` (`/dev/ubi1_0`, mounted `sync`): 17.7 MiB, 16 MiB free with a library database |

Recovery (mtd3/4) is separate from updated partitions (mtd1/2). The device-tree NAND table
(8 MiB kernel, 247 MiB rootfs, alongside a NOR table) is unused. The command line is
`console=ttyS3,115200n8 quiet mem=128M@0x0 init=/linuxrc flashtype=nand root=/dev/mtdblock_bbt_ro2 rootfstype=squashfs ro`:
128 MiB RAM and a UART3 console (board pads unlocated; possible boot-loop access).
Although the partition has ~21 MiB spare above stock, `fwtool` still enforces the stock image-size limit.

## 2. Safety assessment

- Only kernel and rootfs are flashed; bootloader + recovery kernel stay stock.
- The rootfs is read-only squashfs, so a mod cannot corrupt itself at runtime.
- The watchdog script in the stock rootfs reboots the device if `demo` is not running, so a
  crashing UI can cause a reboot loop. The recovery button path remains unverified.
- Keep the rebuilt `rootfs.squashfs` no larger than stock (fwtool enforces this).
- Charge the battery first and do not pull the card during the update.
- Repacking changes compressed bytes; packing checks stock metadata, allowed file changes and
  size. Restore packages reuse stock squashfs unchanged. The space step is described
  below.

## 3. Battery and version string

The battery fill and percentage: [battery](modules/battery.md).

The installed version string stays "V2.3" (the online check and About read it), but
`update_firmware`'s own compare is repointed ([version](modules/version.md)). So:

- the TF-card updater accepts any package tag, including Shanling's official V2.3, which is the
  user's way back to stock; `V2.1R` (`build.py --restore`) stays a developer tool;
- any future official release installs normally.

The lock screen page is owned by [lockscreen](modules/lockscreen.md). Stock behaviour it relies
on: `demo` calls `digit_clock_set_format` only for the date-time settings row and for the status
bar clock (`hh:mm` 24 h, `HH:TT` 12 h). The statically linked `wstr_format_date_time` takes these
tokens, which are not portable to other AWTK builds (`HH:TT` renders `05:PM` on the Q2):

| token | output | token | output |
|---|---|---|---|
| `Y` / `YY` | 2026 / 26 | `h` / `hh` | hour 0-23 / 00-23 |
| `M` / `MM` / `MMM` | 1-12 / 01-12 / month name | `H` / `HH` | hour unpadded / 01-12 (1-12 in the build) |
| `D` / `DD` | 1-31 / 01-31 | `m` / `mm`, `s` / `ss` | minute, second |
| `w` / `W` | weekday 0-6 / name | `T` / `TT` | minute / minute + ` AM` or ` PM` |

## 4. Space recovery (`mod_space.py`)

A plain fwtool rebuild of stock is 16 KB under the stock size, which fwtool enforces as the limit.
`build.py` therefore applies a space step to the release (not to `--restore`):

| step | rootfs.squashfs | saved | headroom |
|---|---|---|---|
| stock image | 55,885,824 | | |
| fwtool rebuild, no change | 55,869,440 | | 16,384 |
| + `mksquashfs -tailends` (`fwtool repack --tailends`) | 55,844,864 | 24,576 | 40,960 |
| + `.pdr` zeroed in `demo` | 55,783,424 | 61,440 | 102,400 |
| + 10 unused files removed (**default result**) | 53,284,864 | 2,498,560 | 2,600,960 |

(mksquashfs pads to 4 KiB.) The release step also deletes stock's whole `release/assets/theme1` tree
(271 files, 1.7 MB uncompressed; `remove_theme1`, safe only with the `config_init` clamp of
[theme](modules/theme.md)), which shrinks the rootfs.squashfs of that last row by 389,120 bytes (53,284,864 -> 52,895,744).

- **-tailends** packs the last partial block of every file into fragments. Data layout only; names,
  modes, owners and times are unchanged. Directory sizes in a listing change (squashfs directory-table
  length follows the inode layout).
- **.pdr** (MIPS procedure descriptors, a debugger table) is zeroed in `/release/bin/demo` only
  (417,984 bytes); every other ELF ships untouched. The section is found by name in the section headers and must be `PROGBITS`, without
  `SHF_ALLOC`, address 0, outside every program header, not overlapping another section or the
  headers, with no relocations against it. The loader only maps program headers, so these bytes are
  never mapped; `.pdr` is used by debuggers (gdb), and nothing on the rootfs is known to read it from
  disk. File size, section headers and every other byte are unchanged (cross-checked with
  pyelftools). `demo` is pinned by its stock SHA-256.
- **removed**, each pinned by SHA-256: `usr/bin/strace`, `strace-log-merge`, `sqlite3`, `hcidump`;
  `usr/lib/libdbus-1.so.3.19.8`; `usr/lib/lib{gio,glib,gmodule,gobject,gthread}-2.0.so.0.5400.3`
  (6,438,409 bytes). Nothing on the rootfs references them: the sonames resolve to newer copies,
  and no script or binary invokes the tools. fwtool accepts the missing inodes only via an
  explicit `--allow-removed PATH` list.

The checkappprocess.sh watchdog (`usr/bin/checkappprocess.sh`, started by `demo`) polls
`pgrep /release/bin/demo` every 2 s and reboots if it is gone; the release leaves it as it is.

The space step is part of every package. `fwtool diff` against stock lists exactly `demo` (content), the removed files and
the mod's own files.

## 5. Rebuilding

Commands: [development guide](workflow.md); the pipeline: [pipeline](modules/pipeline.md).

## 6. The code payload

Appended at va `0xb00000` through pinned sites in the spare `PT_NULL` program header of `demo`
(`ET_EXEC`): [payload](modules/payload.md).
