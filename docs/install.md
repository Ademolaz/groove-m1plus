# Install and update Groove

You need a **Shanling M1 Plus**, a working microSD (TF) card and the `update.bin` from the
[latest Groove release](https://github.com/Ademolaz/groove-m1plus/releases/latest).

Groove updates only the kernel and system files. The bootloader and recovery stay unchanged. Keep the
battery charged and leave the card in until the update finishes.

## First install

1. **Back up your card**, then turn the player off before taking the card out.
2. Copy the release's **`update.bin`** to the **root** of the card (not inside a folder).
3. Put the card back in with the player off, then turn it on.
4. Open **System settings → System Update → TF card update** and confirm.
5. Wait for the restart. The vinyl boot animation means Groove is running.
6. Open **Music**; the library is scanned from your card. Covers are built once in the background.

Your music stays on the card. You can delete `update.bin` afterwards, or leave it: the next update
overwrites it.

## Updating

**Over Wi-Fi (easiest):** turn Wi-Fi on in **Settings → Wi-Fi & Bluetooth**, then open
**Settings → System → Software Update**. Groove checks this page for a newer release, downloads it to
the card and starts the install for you.

**From a computer:** download the newer `update.bin`, copy it to the card root over the old one, and
install it with **Settings → System → All System Settings → System Update → TF card update**.

## Good to know

- **Lyrics:** **Extras → Download Lyrics** fetches synced lyrics for every song that has none
  (Wi-Fi on). Existing `.lrc` files are never overwritten.
- **Your own boot logo:** put a JPG named `boot-logo.jpg` at the card root (2:3 portrait, under 2 MB).
  It shows as a still picture from the second power-on, in place of the animation. Delete it to get
  the animation back.
- **Back:** swipe in from the left edge. **Home:** swipe up from the bottom edge.

## Turn Groove off for a while

Create an empty file named exactly `m1plus-off` at the card root and restart: the player starts in
Shanling's own interface. Delete the file and restart to come back to Groove.

## Go back to Shanling's firmware

Download the official **M1 Plus V2.3** firmware from [Shanling](https://shanling.com/download/134),
copy the package to the card root as `update.bin` and install it through the same
**System Update → TF card update** menu.

## Something went wrong?

- **The update doesn't start:** check that the file is named exactly `update.bin` and sits at the
  card root, and that the battery is above half.
- **Covers are missing:** give the first cover pass a few minutes, or run
  **Settings → Library → Rebuild Covers**.
- **Still stuck:** open an issue on [GitHub](https://github.com/Ademolaz/groove-m1plus/issues) with what
  you see on the screen.

Developers: building and packaging are described in [workflow.md](workflow.md#integration-and-restore).
