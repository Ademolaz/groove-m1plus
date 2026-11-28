# Equalizer & Audio

Shape the sound with a 10-band graphic EQ, full parametric presets, built-in [AutoEq](https://autoeq.app) downloads and independent EQ profiles remembered per output.

## Equalizer overview

Open **Settings → Playback → EQ** (or use the Equalizer shortcut in Control Center or on the Volume page).

- **Per-output memory:** **Headphones**, **Line Out** and **USB DAC** each remember their own EQ state (on/off and chosen preset) and switch automatically when you plug or unplug outputs. The grey subtitle under the switch names the output currently being configured.
- **Bit-perfect bypass:** When the EQ switch is off, audio passes untouched. When on, **EQ** appears next to the volume in the status bar. EQ works at every PCM sample rate on every output; DSD plays without EQ.

<!-- shots: eq-page, eq-10band, eq-autoeq:AutoEq Preset Download | From left: Equalizer hub with per-output profile, 10-Band EQ editor, and downloading a headphone curve from AutoEq. -->

## 10-Band EQ

1. Connect the output you want to tune and open **Settings → Playback → EQ**.
2. Turn the EQ switch on, select **10-Band EQ**, then open **Edit 10-Band EQ**.
3. Drag vertically anywhere inside a band's column to adjust it from **−12 dB to +12 dB** in 0.5 dB steps; the response curve and audio update live.

- **Curve:** Choose **Flat**, a genre curve or **Custom** (adjusting any slider on a genre curve copies it into Custom).
- **Preamp:** Leave on **Auto** (automatically attenuates by the largest boost to prevent clipping) or set a fixed cut.
- **Reset:** Returns all bands to Flat.
- **Save as Preset:** Saves your current 10-band curve as a preset file in `EQ/` on the card.

## Parametric presets and AutoEq

M1+ Music supports full parametric EQ (PEQ) presets in [Equalizer APO](https://sourceforge.net/projects/equalizerapo/) / AutoEq format.

### Download headphone corrections from AutoEq

1. Connect to Wi-Fi and open **Settings → Playback → EQ → Presets → Download from AutoEq**.
2. Search the AutoEq database by headphone or IEM model name.
3. Tap a result to save its correction to the card, then tap it again to activate it.

### Inspect, edit and import presets

Your saved presets appear under **AutoEq** and **On Card**:

- Open any preset to view its frequency-response curve and individual filter bands.
- Tap a band to edit its **type** (peak or shelf), **frequency**, **gain** or **Q** using the on-screen number keypad.
- Leaving with unsaved edits prompts you to **Save**, **Save As New…** or **Don't Save**. Choose **Delete Preset** to remove the file.
- **Import your own files:** Copy Equalizer APO `.txt` files into the `EQ/` folder on the microSD card (up to **64 files** of up to **64 bands** each, supporting `Preamp`, `Channel` and `Filter` lines with peak and shelf filters).

## Sound and output settings

Open **Settings → Playback → Playback Settings** for **Volume & Sound** and **Output** controls:

| Setting | What it does |
|---|---|
| **Gain** | Switch **Low** or **High** gain (unavailable on Line Out). |
| **Max Volume** | Cap volume from 0 to 100. Hardware keys stop at this limit, and a higher current volume is lowered immediately. |
| **Default Volume** | Set the startup volume, or turn on **Volume Memory** to restore your last level instead. |
| **ReplayGain** | Apply loudness normalization by **Off**, **Track** or **Album**. |
| **Channel Balance** | Shift left/right stereo balance (not applied to Line Out or USB audio). |
| **Mono Audio** | Mix both stereo channels equally on every output, even with EQ off. |
| **Crossfeed** | Choose **Off**, **Low**, **Medium** or **High** to blend a subtle amount of each channel into the opposite ear for a natural speaker-like stage (for headphones and Bluetooth; not applied to Line Out, USB DAC or DSD). |
| **Digital Filter** | Choose the DAC's reconstruction filter. |
| **DSD Output Mode** | Choose **D2P**, **DoP** or **Native**. On a USB DAC, changing this restarts the track at the current position. |
| **USB Mode & USB Volume** | Configure USB DAC/storage mode and choose **Fixed** or **Variable** USB volume. |
| **Digital Output** | Configure S/PDIF / coaxial digital output options. |
