# Install and update

You need a Shanling M1 Plus, a working TF/microSD card and the `update.bin` from the latest
[M1+ Music release](https://github.com/imfing/m1plus-music/releases/latest).

Only kernel and rootfs are updated. The bootloader and recovery kernel stay unchanged. The M1 Plus
recovery button combination is unknown, so try `m1plus-off` (below) first if something fails.
Keep the battery charged and leave the card inserted until the update finishes.

## Install

1. Back up the card and shut down the player before removing it.
2. Copy the release's `update.bin` to the card root.
3. Insert the card with the player off, then turn it on.
4. Open **System settings → System Update → TF card update** and confirm.
5. Wait for the player to restart. Check the **M1+ Music** tag in About, below stock V2.3.
6. Follow the [user guide](guide.md#start-listening) to scan your music and start listening.

Music stays on the card. Overwrite the retained `update.bin` for the next update.

## Update

On the current version, open **Settings → General → Software Update** with Wi-Fi on: it downloads
the newest release to the card and starts the TF card update (see the
[settings guide](settings-guide.md#software-update)). On older versions the setting's location may
differ. Without Wi-Fi, or from 1.0.0, repeat the installation steps with the newer release's `update.bin`.
From 1.12.0 the package brings official V2.3's system along, so there is no need to install V2.3 first.

## Disable M1+ Music

Create an empty file named exactly `m1plus-off` at the card root. Remove it to enable
M1+ Music again.
The boot guard also falls back to stock Home after a failed custom startup.

## Restore stock

Download the official M1 Plus V2.3 firmware from [Shanling](https://shanling.com/download/134),
copy the package to the card root as `update.bin` and install it through the same TF-card menu.

Package builders: see [build and restore instructions](workflow.md#integration-and-restore).
