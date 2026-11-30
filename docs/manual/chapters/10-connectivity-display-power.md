# Connectivity, Display, Power & Battery

Configure wireless audio, turn on AirPlay and DLNA, manage the card over Wi-Fi, customize the look and LED lighting of your M1 Plus, fine-tune hardware buttons and protect battery longevity with charge limits and usage charts.

## Wi-Fi

Open **Settings → Wi-Fi** and switch Wi-Fi on:

- Tap any nearby network to connect, or choose **Other…** for a hidden SSID. **WPA3** and **Enhanced Open** are supported.
- Tap a network's info icon (`i`) to see its full name, toggle **Auto-Join** or choose **Forget This Network**.
- Legacy WEP networks require the stock Wi-Fi page with the `m1plus-off` kill switch enabled.

## Bluetooth

Open **Settings → Bluetooth** to pair headphones, speakers or car audio systems.

<!-- shots: wifi-settings:Wi-Fi Settings, bluetooth-settings:Bluetooth Settings | From left: Wi-Fi network list, and Bluetooth pairing with codec and Sync Volume controls. -->

- **Audio Codec:** Choose **LDAC HQ**, **LDAC Standard**, **LDAC Connection**, **aptX HD**, **aptX**, **AAC**, **SBC HQ** or **SBC**. Changing the codec while connected asks before reconnecting.
- **Sync Volume:** On by default. The hardware volume keys, volume slider and DLNA control the headset's own volume directly (keeping the player's internal output at full scale), and changes made on the headset reflect on screen. Turn off to scale volume inside the player instead. Headsets that do not report their volume always use player volume.
- **My Devices & Other Devices:** Tap a paired device to connect or disconnect; tap its info icon (`i`) to adjust **Headset Volume**, see its full name or **Forget This Device**. Tap **Search Again** to scan for nearby devices.

> **Note:** Wi-Fi and Bluetooth can run simultaneously, though Bluetooth audio may occasionally stutter when Wi-Fi is heavily active.

## AirPlay, DLNA and SyncLink

Open **Settings → Network Services** to toggle **AirPlay** and **DLNA**, or open stock **SyncLink**. AirPlay and DLNA can also be added as Control Center tiles.

## Wi-Fi Transfer

Manage every file on your microSD card wirelessly from a computer or phone browser—no USB cable required.

1. Connect to Wi-Fi and open **Settings → Network Services → Wi-Fi Transfer** (or tap the **Wi-Fi Transfer** tile in Control Center). Playback pauses while the server is active.
2. Open the displayed address (`http://<ip>:8888`) in any browser on the same network, or tap **Show QR Code** to scan it with your phone camera.
3. Upload files or folders by dragging them onto the page, download selected files, create folders, rename, move or delete items (tap the eye icon in the header to reveal hidden files like `.m1plus/`).
   The browser page can sort and filter the file list and offers light and dark themes.
4. Leave the Wi-Fi Transfer page on the player to turn the server off.

<!-- shots: wifi-transfer:Wi-Fi Transfer & QR Code | Open the address or scan the QR code to manage the card in a browser. -->

## Display and LED light

Open **Settings → Display** to adjust screen and LED behaviour:

- **Brightness & Screen Timeout:** Choose **Never**, **15 s**, **30 s**, **1 min** or **5 min**.
- **Lock Screen:** Enable the lock screen, choose **Large Cover** or **Mini Player**, show the clock and pick a custom wallpaper from `lockscreenimage/` (see [Home Screen & Control Center](02-home-and-control-center.md#lock-screen)).
- **Screen Rotation:** Flip the display 180° upside down (remembered across restarts).
- **LED Light:** Choose **Off**, **Green**, **Blue** or **Dynamic**, and toggle **Follow Screen** to turn the LED off whenever the screen sleeps. **Dynamic** reacts to playing music with six themes: **Reference** (colour by sample rate), **Gentle Breathe**, **Heartbeat**, **Lighthouse**, **Candle** and **Wave**. The LED fades on pause and replaces the charging indicator during playback.

## Appearance and boot logo

Open **Settings → Appearance**:

- **Background:** Choose **Black** (pure OLED-style black) or **Tinted** (washes dark greys with your chosen accent colour).
- **Accent:** Choose **Neutral**, **Red**, **Orange**, **Green**, **Teal**, **Purple** or **Champagne**. Applies immediately across menus, active controls and the lock screen clock.
- **Control Center & Control Labels:** Customize your pull-down tiles and their labels.

<!-- shots: appearance, accent-picker, led-settings:Dynamic LED Themes | From left: Appearance settings, the seven Accent colour choices, and Dynamic LED Light themes. -->

### Custom boot logo

Place a JPG named `boot-logo.jpg` at the root of the microSD card (JPG only; under 2 MB, at most 4096 px per side and 8 megapixels; use a 2:3 portrait image such as 320 × 480). The first power-on imports the image, and it appears from the second power-on onward. To go back, delete `boot-logo.jpg` and power on once to remove the custom logo; the M1+ logo returns on the power-on after that.

## Buttons and power

Open **Settings → Buttons & Power**:

| Setting | What it does |
|---|---|
| **Button Lock** | Locks physical keys while the screen is off (synced with the Control Center key-lock tile). |
| **Tap to Wake** | Choose **Off**, **Single Tap** (hardware wake) or **Double Tap** (software double-tap while the screen is off, outside deep standby). |
| **Swap Prev / Next** | Makes the upper track button skip forward and the lower one skip back (Bluetooth remotes are unaffected). |
| **Hold to Seek** | On by default. While music is playing, hold the Previous or Next button to rewind or fast-forward, including on the Lock Screen, Idle Display and with the screen off (respects Button Lock). It does not apply to Internet Radio, DLNA, Bluetooth receiver mode or Wi-Fi Transfer. |
| **Tap for Volume** | Toggles tapping the top status bar to open the Volume page; hardware volume keys always work. |
| **Auto-Shutdown** | Powers off after **1, 3, 5, 10, 20, 30 or 60 minutes** of no playback or input. Cannot be enabled at the same time as the **Auto-Standby** switch (also on this page). |
| **Car Mode** | Resumes the last track at startup, disables automatic sleep/shutdown and ignores USB data connections. |

## Battery, Charge Limit and Battery History

Open **Settings → Battery**:

- **Battery Percentage:** Displays the exact percentage inside the status-bar and lock-screen battery icons (off by default).
- **Charge Limit:** Stops charging at **80%, 85%, 90% or 95%** while the player is powered on and resumes roughly 5% lower (even with the screen off; after pausing, charging resumes on the next screen wake). **100%** disables the limit; a powered-off player always charges to full.
  > **Note:** Charge Limit is best-effort. M1+ Music deliberately never cuts charging power off completely, since a player that cannot charge at all could be left unable to start. The battery level may therefore still overshoot the chosen limit, especially when left plugged in for a long time.
- **Battery History:** Off by default. Turn it on to record the last 24 hours of battery level and activity (turning it off clears the log). Once at least one 15-minute interval has completed, the page displays:
  - **Since Last Charge:** Unplugged time, starting and current level, time on battery, and a breakdown bar estimating **Screen On**, **Playing with Screen Off** and **Standby** usage.
  - **Last 24 Hours:** Half-hour battery level bars (green while charging, red at 20% or below).
  - **Activity:** Hourly screen-on and screen-off playback bars, with charging hours marked.

<!-- shots: battery-history, battery-activity | From left: Battery History showing Since Last Charge, and the Last 24 Hours and Activity charts. -->
