"""Stock-firmware pin data for tools/pod.py: addresses, hook sites, prologues and the *_PINS tables.

A pin is (address, stock word, what it proves): the word the stock demo binary holds at that address,
which a hook or a payload assumption depends on. pod.py checks every table against the stock image before it
patches anything (check_pins); a different stock build fails there. pod.py imports this module with
`from pod_pins import *`, so pod.X_PINS and the address constants keep their names.
"""

# The timed cover page (patch/bigcover.c, docs/modules/bigcover.md, payload hook 23): bigcover_page_init, built by the navigator's page-init dispatcher whenever the page opens (Now Playing's
# 500 ms timer after ~10 s is the only opener). m1plus_bigcover_init runs the stock init, then gives the page a 320 px cover of its own.
VOLKEYS_PINS = (   # (address, stock word, what it proves): the hardware volume keys patch/coverflow.c on_volkey takes on its own page (docs/modules/coverflow.md "Volume buttons")
    (0x674b74, 0x2403010f, 'widget_on_keydown: ordinary KEY_DOWN is 0x10f'),
    (0x603cf8, 0x2405010f, 'short key injection: key_event_init uses KEY_DOWN 0x10f'),
    (0x6a8b7c, 0x24050110, 'held-key timer: key_event_init uses KEY_LONG_PRESS 0x110'),
    (0x536bbc, 0x24050113, 'home_page_init: widget_on(wm, 0x113 EVT_KEY_UP, on_wm_keyup_fun)'), (0x536bd8, 0x24050110, 'home_page_init: widget_on(wm, 0x110 KEY_LONG_PRESS, on_wm_keylong_fun)'),
    (0x4cdc98, 0x8f82ab50, 'on_wm_keyup_fun: lw v0, GOT ROTATEMODE (0xa0a1bc)'), (0x4cdca4, 0x14620007, 'on_wm_keyup_fun: ROTATEMODE != 1 skips the swap'),
    (0x4cdcac, 0x8ca20018, 'on_wm_keyup_fun: the key code is the event field 0x18'), (0x4cdd90, 0x240300dc, 'on_wm_keyup_fun: 0xdc (volume up)'),
    (0x4cdd98, 0x240500dd, 'on_wm_keyup_fun: 0xdd (volume down)'), (0x4cdda0, 0x240200dd, 'on_wm_keyup_fun: 0xdc becomes 0xdd under ROTATEMODE'),
    (0x47eda0, 0x8f82ab50, 'volume dialog handler 0x47ed90: reads ROTATEMODE the same way'), (0x47ee28, 0x2402000b, 'volume dialog handler: returns RET_STOP (0xb) after stepping the volume'),
    (0x47eef4, 0x24050113, 'dialog_volume_dialog_init: widget_on(window, 0x113, handler 0x47ed90)'),
)
BIGCOVER_PINS = (   # (address, stock word, what it proves)
    (0x52b630, 0x10800046, 'bigcover_page_init: beqz a0 (the trampoline resumes here)'),
    (0x4d13fc, 0x0320f809, 'page-init dispatcher: jalr strcmp(name, "bigcover_page")'), (0x4d1400, 0x24a5e43c, 'its delay slot: a1 = "bigcover_page"'),
    (0x4d140c, 0x8f99b5dc, 'page-init dispatcher: lw t9, GOT bigcover_page_init'), (0x4d1414, 0x0320f809, 'page-init dispatcher: jalr bigcover_page_init(window, ctx)'),
    (0x52b12c, 0x3c1c004e, 'bigcover_show_info: PIC prologue (lui gp)'), (0x52b130, 0x279cd424, 'bigcover_show_info: PIC prologue (addiu gp)'),
    (0x52b2f8, 0x3c1c004e, 'bigcover_show_cover: PIC prologue (lui gp)'), (0x52b2fc, 0x279cd258, 'bigcover_show_cover: PIC prologue (addiu gp)'),
)
# The idle view (patch/bigcover.c bc_timed_open, docs/modules/bigcover.md "Idle view", payload hook 24): the timed open's `jalr navigator_to("bigcover_page")` in Now Playing's page timer callback
# 0x53eb48 becomes `jal bc_timed_open`; the delay slot still loads the name, and everything round it is stock's: the Cover mode byte test, the playing_page window test, the countdown
# (0x981350: decremented before the call, reset to 20 after it). The Settings row's other stock side is the Cover mode row's handler (on_playsetback_onclick 0x4a0af8), whose toggle
# idle_cover_mode repeats: [SYSSET] COVERMODE saved with write_int_config, the byte 0xa0a1c5 stored.
IDLE_SITE = 0x53ecec
IDLE_PINS = (   # (address, stock word, what it proves)
    (0x53eb48, 0x3c1c004d, 'the timer callback 0x53eb48: PIC prologue (lui gp)'), (0x53eb4c, 0x279c9a08, 'the timer callback: addiu gp'), (0x53eb50, 0x0399e021, 'the timer callback: addu gp, gp, t9'),
    (0x53ec08, 0x8f82ae4c, 'the timer callback: lw v0, GOT 0xa0a1c5 (Cover mode)'), (0x53ec0c, 0x90420000, 'the timer callback: lbu v0, (v0)'), (0x53ec10, 0x1040003c, 'the timer callback: beqz v0 (Cover mode off: no timed open)'),
    (0x53ecbc, 0x8f858020, 'the timer callback: lw a1, GOT (the string page)'), (0x53ecc4, 0x0320f809, 'the timer callback: jalr strcmp(top window name, "playing_page")'),
    (0x53ecc8, 0x24a59e94, 'its delay slot: a1 = "playing_page"'), (0x53eccc, 0x1440000c, 'bnez v0: the timed open only with Now Playing on top'),
    (0x53ecd4, 0x8e221350, 'the countdown: lw v0, 0x981350'), (0x53ecd8, 0x2442ffff, 'addiu v0, v0, -1'), (0x53ecdc, 0x14400008, 'bnez: not yet'), (0x53ece0, 0xae221350, 'sw v0, countdown (in the branch delay slot)'),
    (0x53ece4, 0x8f848020, 'the timed open: lw a0, GOT (the string page)'), (0x53ece8, 0x8f99a700, 'the timed open: lw t9, GOT navigator_to'),
    (IDLE_SITE, 0x0320f809, 'the timed open: jalr navigator_to'), (0x53ecf0, 0x2484e43c, 'its delay slot: a0 = "bigcover_page"'),
    (0x53ecf4, 0x24020014, 'addiu v0, zero, 20: the countdown restarts'), (0x53ecf8, 0x8fbc0010, 'lw gp, 0x10(sp): stock restores $gp after the call'), (0x53ecfc, 0xae221350, 'sw v0, countdown'),
    # Cover mode's own row (on_playsetback_onclick's case, 0x4a0af8): the byte is flipped, saved as [SYSSET] COVERMODE with write_int_config and stored; the Settings row does the same and saves first
    (0x4a0af8, 0x8f92ae4c, 'cover mode row: lw s2, GOT 0xa0a1c5'), (0x4a0b0c, 0x92440000, 'cover mode row: lbu a0, (s2)'), (0x4a0b10, 0x24c6b7dc, 'cover mode row: a2 = "COVERMODE"'),
    (0x4a0b14, 0x24a58810, 'cover mode row: a1 = "SYSSET"'), (0x4a0b1c, 0x38840001, 'cover mode row: xori a0, a0, 1'), (0x4a0b20, 0x0320f809, 'cover mode row: jalr write_int_config'),
    (0x4a0b24, 0xa2440000, 'cover mode row: sb a0, (s2) in the delay slot (the byte is stored)'),
    (0x748810, 0x53535953, 'the string "SYSS(ET)"'), (0x74b7dc, 0x45564f43, 'the string "COVE(RMODE)"'), (0x74b7e0, 0x444f4d52, 'the string "(COVE)RMOD(E)"'),
)
# Now Playing screen-off pause (patch/nowplaying.c np_dark_set): pauses stock's 500 ms timer and title/artist marquees while dark, refreshes synchronously on wake.
NP_IDLE_PINS = (   # (address, stock word, what it proves)
    (0x53de10, 0x3c1c004d, 'player_timer_start: PIC prologue'),
    (0x53de5c, 0x240601f4, 'player_timer_start: a2 = 500 ms (0x1f4)'),
    (0x53de68, 0x0320f809, 'player_timer_start: jalr widget_add_timer'),
    (0x53e358, 0x3c1c004d, 'player_timer_clear: PIC prologue'),
    (0x53d6b4, 0x3c1c004d, 'show_player_face: PIC prologue'),
    (0x60d848, 0x3c1c0040, 'hscroll_label_start: PIC prologue'),
    (0x60d9e8, 0x3c1c0040, 'hscroll_label_stop: PIC prologue'),
)
# Boot cache-dropper thread (patch/power.c m1plus_check_cpumem, payload hook 41): stock's platform_init spawns detached thread check_cpumem (0x50bee0)
# which opens /proc/sys/vm/drop_caches once and writes "3" every ~6 s without checking free memory. On the kill switch the hook falls back to stock.
CHECK_CPUMEM_PINS = (   # (address, stock word, what it proves)
    (0x50beec, 0x27bdffd8, 'check_cpumem: addiu sp, sp, -0x28 (the trampoline resumes here)'),
    (0x50bf00, 0x24843660, 'check_cpumem: a0 = "/proc/sys/vm/drop_caches" (0x753660)'),
    (0x50bf14, 0x0320f809, 'check_cpumem: jalr open64'),
    (0x50bf48, 0x0320f809, 'check_cpumem: jalr write(fd, "3", 1)'),
    (0x50c378, 0x8f86be3c, 'platform_init: lw a2, GOT check_cpumem (0x50bee0)'),
    (0x50c380, 0x0320f809, 'platform_init: jalr pthread_create(..., check_cpumem, NULL)'),
)
LOCKSCREEN_PINS = (   # (address, stock word, what it proves)
    (0x541950, 0x10800054, 'screensaver_page_init: beqz a0 (the trampoline resumes here)'),
    # the lock screen switch (Settings > Lock Screen: the stock systemset/screensaver_page's image_switch click handler 0x4ac494 flips the byte screensaver_mode and saves it): the byte, the order
    # (byte first, then the save) and the save's section and key; config_init and into_standby read the byte (it is read whenever the screen goes dark: 0 = the lock screen never opens)
    (0x4ac504, 0x8f90b000, 'lock switch handler 0x4ac494: lw s0, GOT screensaver_mode (0xa0a1c3)'), (0x4ac508, 0x92020000, 'lock switch handler: lbu v0, (s0): the current state'),
    (0x4ac51c, 0xa2000000, 'lock switch handler: sb zero, (s0): off'), (0x4ac584, 0xa2020000, 'lock switch handler: sb v0 (1), (s0): on'),
    (0x4ac550, 0x24c6cb0c, 'lock switch handler: a2 = "SCREENSAVER"'), (0x4ac558, 0x24a58810, 'lock switch handler: a1 = "SYSSET"'), (0x4ac554, 0x0320f809, 'lock switch handler: jalr write_int_config(state, "SYSSET", "SCREENSAVER")'),
    (0x4e65e8, 0x8f83b000, 'config_init: lw v1, GOT screensaver_mode (the saved value, 0 or 1, is read once at boot)'),
    (0x4e7c28, 0x8f82b000, 'into_standby: lw v0, GOT screensaver_mode'), (0x4e7c2c, 0x90430000, 'into_standby: lbu v1, (v0): 0 = awake_screen instead of the lock screen'),
    # the Wallpaper picker (docs/modules/lockscreen.md "Wallpaper picker"). The picture list: get_screensaver_image 0x4d7e1c (stock's wallpaper page calls it first in its init 0x4ac8a4) fills pdeq_screensaverlist
    # through toolsGetScreenSaverPic(/mnt/mmc/lockscreenimage, 320, 480, 1 MiB, the deque, at most 5), pushes the name screensaver_default in front, and sets an unreadable chosen picture (access R_OK) back to it
    (0x4d7e50, 0x2484ee64, 'get_screensaver_image: a0 = "/mnt/mmc/lockscreenimage"'), (0x4d7e48, 0x24050140, 'get_screensaver_image: a1 = 320'), (0x4d7e40, 0x240601e0, 'get_screensaver_image: a2 = 480'),
    (0x4d7e38, 0x3c070010, 'get_screensaver_image: a3 = 0x100000 (1 MiB)'), (0x4d7e30, 0x24020005, 'get_screensaver_image: v0 = 5'), (0x4d7e54, 0xafa20014, 'get_screensaver_image: the limit 5 is the 6th argument'),
    (0x4d7e70, 0x2605ee80, 'get_screensaver_image: a1 = "screensaver_default"'), (0x4d7e7c, 0x0320f809, 'get_screensaver_image: jalr _deque_push_front (the Default entry first)'),
    (0x4d7e94, 0x2605ee80, 'get_screensaver_image: strcmp(picture, "screensaver_default")'), (0x4d7eac, 0x24050004, 'get_screensaver_image: access(picture, R_OK)'),
    (0x4ac8a4, 0x0320f809, 'wallpaper page init: jalr get_screensaver_image, the first thing'),
    # the grid: three columns (x 12, then + 103), y 0 then 143, 90 x 135 (the cell builder 0x4ac59c: scale_auto = draw type 4, a 26 px mark child)
    (0x4ac930, 0x24020087, 'wallpaper page init: h = 135'), (0x4ac934, 0x2407005a, 'wallpaper page init: w = 90'), (0x4ac96c, 0x26520067, 'wallpaper page init: x += 103'), (0x4ac998, 0x2412000c, 'wallpaper page init: x = 12'),
    (0x4ac95c, 0x2403008f, 'wallpaper page init: y = 143 after the third'), (0x4ac970, 0x2403000c, 'wallpaper page init: x = 12 after the third'), (0x4ac960, 0x3a220002, 'wallpaper page init: xori v0, s1, 2'),
    (0x4ac634, 0x24050004, 'cell builder 0x4ac59c: image_set_draw_type(cell, 4)'), (0x4ac6a8, 0x2402001a, 'cell builder: the mark is 26 px'),
    # the tap handler 0x4abf8c (cell i: a1 = i): nothing to do when it is the chosen one; the old mark off (picture_unselect_style, screensaver_unselect), the new one on (picture_selected_style, screensaver_selected),
    # the global screensaver_picture = the item ("%s", 256), then toolsWriteConfig("/mnt/data/config.ini", "SYSSET", "SCREENSAVERPATH", picture); no refresh flag, no other write
    (0x4abff0, 0x12320084, 'wallpaper tap 0x4abf8c: beq s1, s2: the chosen one again does nothing'), (0x4ac240, 0x8f85b00c, 'wallpaper tap: the chosen one is found by strcmp(item, screensaver_picture)'),
    (0x4ac068, 0x24a5ca6c, 'wallpaper tap: picture_unselect_style'), (0x4ac0d4, 0x24a5ca84, 'wallpaper tap: screensaver_unselect'), (0x4ac13c, 0x24a5ca9c, 'wallpaper tap: picture_selected_style'), (0x4ac1a4, 0x24a5cab4, 'wallpaper tap: screensaver_selected'),
    (0x4ac1d0, 0x8f84b00c, 'wallpaper tap: snprintf(screensaver_picture, 256, "%s", item)'), (0x4ac1d8, 0x24c65a08, 'wallpaper tap: a2 = "%s"'),
    (0x4ac1ec, 0x8f99b010, 'wallpaper tap: lw t9, GOT toolsWriteConfig'), (0x4ac1f0, 0x24c6cacc, 'wallpaper tap: key "SCREENSAVERPATH"'), (0x4ac1f8, 0x24a58810, 'wallpaper tap: section "SYSSET"'),
    (0x4ac200, 0x24848bf4, 'wallpaper tap: file "/mnt/data/config.ini"'), (0x4ac1fc, 0x0320f809, 'wallpaper tap: jalr toolsWriteConfig'),
    # who reads the choice: config_init (boot: the saved path if readable, else the default) and the lock screen's page visitor 0x540dbc (each time the lock screen is built: access R_OK, then "file://%s"), both of the global
    (0x4e6650, 0x8f84b00c, 'config_init: lw a0, GOT screensaver_picture (memset, then toolsReadConfig SCREENSAVERPATH into a buffer, copied when readable)'),
    (0x540e28, 0x8f84b00c, 'lock screen visitor: strcmp(screensaver_picture, "screensaver_default")'), (0x540e30, 0x2625ee80, 'lock screen visitor: a1 = "screensaver_default"'),
    (0x540e58, 0x24050004, 'lock screen visitor: access(screensaver_picture, R_OK)'), (0x540e9c, 0x24c6859c, 'lock screen visitor: "file://%s"'),
    # Show Time (docs/modules/lockscreen.md "Show Time"): stock's img_timeswitch click handler 0x4ac3e4 stores the byte screensaver_timeshow (0xa0a1c2) xor 1 in the delay slot of write_int_config(new, "SYSSET",
    # "SSAVERTIMESHOW"), so the byte is written first and then the save; config_init loads the key once at boot (atoi, 0 or 1: anything above 1 becomes 0) and the lock screen's visitor shows view_timeinfo from the byte
    (0x4ac428, 0x8f91b004, 'show time handler 0x4ac3e4: lw s1, GOT screensaver_timeshow (0xa0a1c2)'), (0x4ac438, 0x92240000, 'show time handler: lbu a0, (s1): the current state'),
    (0x4ac444, 0x38840001, 'show time handler: xori a0, a0, 1: the new state'), (0x4ac43c, 0x24c6cafc, 'show time handler: a2 = "SSAVERTIMESHOW"'), (0x4ac440, 0x24a58810, 'show time handler: a1 = "SYSSET"'),
    (0x4ac448, 0x0320f809, 'show time handler: jalr write_int_config(new, "SYSSET", "SSAVERTIMESHOW")'), (0x4ac44c, 0xa2240000, 'show time handler: sb a0, (s1) in the delay slot: the byte first, then the save'),
    (0x4e661c, 0x24c6cafc, 'config_init: toolsReadConfig(.., "SYSSET", "SSAVERTIMESHOW")'), (0x4e6638, 0x2c430002, 'config_init: sltiu v1, v0, 2'), (0x4e663c, 0x0003100a, 'config_init: movz v0, zero, v1: above 1 is 0'),
    (0x4e6644, 0x8f83b004, 'config_init: lw v1, GOT screensaver_timeshow'),
    # Lock screen 20 ms timer (0x541868) and refresh (0x541120, 0x5415b4) replaced in m1plus_lockscreen_init (patch/lockscreen.c lks_take):
    # stock adds 0x541868 with period 20 ms (0x14) and stores its id in "timer_idex"; while LOCK_DELAY (0x981370) > 0 it runs the wake backlight
    # countdown, then calls 0x541120(win, a1) where a1 = 0 updates img_battery / pgbar_battery only and returns at 0x54124c (bnez s4, 0x541298; b 0x5412bc).
    (0x541a28, 0x24060014, 'screensaver_page_init: a2 = 20 ms for widget_add_timer'),
    (0x541a34, 0x0320f809, 'screensaver_page_init: jalr widget_add_timer'),
    (0x541a38, 0x24a51868, 'screensaver_page_init: a1 = 0x541868 (the 20 ms timer callback)'),
    (0x541868, 0x3c1c004c, 'screensaver timer 0x541868: PIC prologue'),
    (0x541888, 0x8c621370, 'screensaver timer: lw v0, -0x3310(0x980000) = LOCK_DELAY (0x981370)'),
    (0x5418ec, 0x90430000, 'screensaver timer: lbu v1, LOCK_TRACK_DIRTY (0xa0a180)'),
    (0x54191c, 0x8f82b8cc, 'screensaver timer: lw v0, GOT LOCK_COVER_DIRTY (0xa0a17c)'),
    (0x541120, 0x3c1c004c, 'screensaver refresh 0x541120: PIC prologue'),
    (0x54124c, 0x16800012, 'screensaver refresh: bnez s4 (a1), 0x541298 (a1 == 0 skips track/button work)'),
    (0x541254, 0x10000019, 'screensaver refresh: b 0x5412bc (a1 == 0 returns after battery update)'),
    (0x5415b4, 0x3c1c004c, 'screensaver cover reload 0x5415b4: PIC prologue'),
    # Screen Timeout (Settings > Display, patch/display.c disp_light_set; docs/modules/display.md): stock's systemset/lighttime_page. Each of its five rows has a click handler
    # (0x4a9168 row 1 = index 0 .. 0x4a8fd8 row 5 = index 4) that does nothing when the index is the word backlighttime_mode already, else calls the shared 0x4a8e70 (the row images, then the word
    # stored in the delay-slot position before write_int_config(index, "SYSSET", "LIGHTTIME")) and then reset_poweroptions_timer(0, 0, 1), which sets the screen's countdown from the new word.
    (0x4a8f18, 0x8f82afbc, 'backlight time 0x4a8e70: lw v0, GOT backlighttime_mode (0xa0a19c)'), (0x4a8f1c, 0x8c520000, 'backlight time: lw s2, (v0): the current index'),
    (0x4a8f20, 0x12500023, 'backlight time: beq s2, s0: the same index saves nothing'),
    (0x4a8fa0, 0x24c6c488, 'backlight time: a2 = "LIGHTTIME"'), (0x4a8fa4, 0xae700000, 'backlight time: sw s0, (s3): the word first'),
    (0x4a8fa8, 0x0320f809, 'backlight time: jalr write_int_config(index, "SYSSET", "LIGHTTIME")'), (0x4a8fac, 0x24a58810, 'backlight time: a1 = "SYSSET"'),
    (0x4a9014, 0x24060001, 'backlight time row handler 0x4a8fd8: a2 = 1 (the screen countdown)'), (0x4a901c, 0x00002825, 'backlight time row handler: a1 = 0'),
    (0x4a9024, 0x0320f809, 'backlight time row handler: jalr reset_poweroptions_timer'), (0x4a9028, 0x00002025, 'backlight time row handler: a0 = 0'),
    (0x4e6560, 0x24c6c488, 'config_init: toolsReadConfig(.., "SYSSET", "LIGHTTIME")'), (0x4e657c, 0x2c430005, 'config_init: sltiu v1, v0, 5: the saved index is 0 .. 4'),
    # Brightness (Settings > Display, patch/display.c disp_opened): stock's systemset/brightness_page binds two handlers to slider_brightness with the window as their context: 0x4a51a4 on EVT_VALUE_CHANGING (0x11d: the
    # word lightness, backlight_changeflag 1, the refresh 0x4a4eb0, reset_poweroptions_timer(1, 1, 1)) and 0x4a50d8 on EVT_VALUE_CHANGED (0x11c: the flag 0, the word, toolSetBackLight(value + 1), [SYSSET] LIGHTNESS,
    # the refresh, the timers). Both read the slider's value from the event's target and take 0 .. 100 only; the refresh looks up label_brightness and slider_brightness in the window and does nothing without both.
    # Our page binds the same two handlers to its own slider of that name and calls the refresh; none of this is repeated in the payload.
    (0x4a4eb0, 0x3c1c0056, 'brightness refresh 0x4a4eb0: prologue'), (0x4a50d8, 0x3c1c0056, 'brightness changed handler 0x4a50d8: prologue'), (0x4a51a4, 0x3c1c0056, 'brightness changing handler 0x4a51a4: prologue'),
    (0x4a4e0c, 0x2405011d, 'brightness page: widget_on(slider, 0x11d, ..)'), (0x4a4e1c, 0x24c651a4, '... the changing handler 0x4a51a4'),
    (0x4a4e20, 0x2405011c, 'brightness page: widget_on(slider, 0x11c, ..)'), (0x4a4e30, 0x24c650d8, '... the changed handler 0x4a50d8'),
    (0x4a5118, 0x2c430065, 'brightness changed handler: sltiu v1, v0, 0x65: 0 .. 100'), (0x4a51e0, 0x2c430065, 'brightness changing handler: sltiu v1, v0, 0x65'),
    # LED Light and Follow Screen (patch/display.c disp_led_set, disp_follow_toggle): stock's systemset/atmosphereled_page. The byte atmosphereled_mode is 0 off, 1 green, 2 blue. The navbar switch 0x4a2690 stores 0
    # (from non-zero) or 1 (from 0); img_orange 0x4a2874 stores 1 and img_blue 0x4a27ec stores 2 unless it is the mode already; each then saves [SYSSET] ATMOSPHERELEDMODE and calls reset_atmosphereled_rgb.
    # Follow Screen 0x4a23a0 stores the byte ledfollowscreen_flag xor 1 (as 0 / 1) in the delay slot of write_int_config(new, "SYSSET", "LEDFOLLOWSCREEN") and calls nothing else. config_init keeps 0 .. 2 and 0 .. 1.
    (0x4a2708, 0x82220000, 'led switch 0x4a2690: lb v0, (s1): atmosphereled_mode'), (0x4a271c, 0xa2200000, 'led switch: sb zero, (s1): off'), (0x4a27c0, 0xa2220000, 'led switch: sb v0 (1), (s1): on is green'),
    (0x4a2764, 0x24c6bba0, 'led switch: a2 = "ATMOSPHERELEDMODE"'), (0x4a2778, 0x0320f809, 'led switch: jalr reset_atmosphereled_rgb after the save'),
    (0x4a2818, 0x10830011, 'led blue 0x4a27ec: beq a0, v1 (2): the same mode does nothing'), (0x4a2830, 0xa0430000, 'led blue: sb v1 (2), (v0) before the save'),
    (0x4a28a0, 0x10830011, 'led orange 0x4a2874: beq a0, v1 (1): the same mode does nothing'), (0x4a28b8, 0xa0430000, 'led orange: sb v1 (1), (v0) before the save'),
    (0x4a23c4, 0x24c6bb6c, 'follow screen 0x4a23a0: a2 = "LEDFOLLOWSCREEN"'), (0x4a23dc, 0x38420001, 'follow screen: xori v0, v0, 1'), (0x4a23e0, 0x0002202b, 'follow screen: sltu a0, zero, v0: the new state, 0 or 1'),
    (0x4a23e4, 0x0320f809, 'follow screen: jalr write_int_config'), (0x4a23e8, 0xa0640000, 'follow screen: sb a0, (v1) in the delay slot: the byte first'),
    (0x4e6ba4, 0x2c440003, 'config_init: sltiu a0, v0, 3: the saved lamp mode is 0 .. 2'), (0x4e7028, 0x3c1c0052, 'reset_atmosphereled_rgb: prologue'),
    # Screen Rotation (patch/display.c disp_rotate_toggle): stock's systemset/screenrotate_page (0x4abb04). listitem0 is bound to 0x4aba9c (0 degrees), listitem1 to 0x4aba30 (180 degrees). Each returns when rotate_mode is
    # the choice already (0x4ababc, 0x4aba58), else calls the shared 0x4ab8c8(win, choice) (unmarks the old row; stores the word in the delay slot of write_int_config(choice, "SYSSET", "ROTATEMODE") unless it is the
    # word already), then tk_set_lcd_orientation(0 / 0xb4) and stores 1 in the byte scr_rotateflag (0xa0a178). config_init keeps 0 or 1 and awtk_configinit (0x4ccdfc, at 0x4cce74) applies the word at boot.
    (0x4ab838, 0x24c6ba9c, 'rotate page visitor: listitem0 -> handler 0x4aba9c (0 degrees)'), (0x4ab86c, 0x24c6ba30, 'rotate page visitor: listitem1 -> handler 0x4aba30 (180 degrees)'),
    (0x4abaac, 0x8f82ab50, 'rotate 0 handler 0x4aba9c: lw v0, GOT rotate_mode (0xa0a1bc)'), (0x4ababc, 0x1040000e, 'rotate 0 handler: beqz v0: already 0 does nothing'),
    (0x4abacc, 0x0411ff7e, 'rotate 0 handler: bal 0x4ab8c8'), (0x4abad0, 0x00002825, 'rotate 0 handler: a1 = 0'), (0x4abadc, 0x0320f809, 'rotate 0 handler: jalr tk_set_lcd_orientation'),
    (0x4abae0, 0x00002025, 'rotate 0 handler: a0 = 0'), (0x4abaec, 0x8f82a820, 'rotate 0 handler: lw v0, GOT scr_rotateflag (0xa0a178)'), (0x4abae4, 0x24030001, 'rotate 0 handler: v1 = 1'),
    (0x4abaf0, 0xa0430000, 'rotate 0 handler: sb v1 (1), (v0): the flag after the orientation call'),
    (0x4aba40, 0x8f82ab50, 'rotate 180 handler 0x4aba30: lw v0, GOT rotate_mode'), (0x4aba4c, 0x24100001, 'rotate 180 handler: s0 = 1'), (0x4aba58, 0x1050000b, 'rotate 180 handler: beq v0, s0: already 1 does nothing'),
    (0x4aba64, 0x0411ff98, 'rotate 180 handler: bal 0x4ab8c8'), (0x4aba68, 0x24050001, 'rotate 180 handler: a1 = 1'), (0x4aba74, 0x0320f809, 'rotate 180 handler: jalr tk_set_lcd_orientation'),
    (0x4aba78, 0x240400b4, 'rotate 180 handler: a0 = 0xb4 (180)'), (0x4aba80, 0x8f82a820, 'rotate 180 handler: lw v0, GOT scr_rotateflag'), (0x4aba84, 0xa0500000, 'rotate 180 handler: sb s0 (1), (v0): the flag after the orientation call'),
    (0x4ab970, 0x8f82ab50, 'rotate shared 0x4ab8c8: lw v0, GOT rotate_mode'), (0x4ab974, 0x8c520000, 'rotate shared: lw s2, (v0): the old word'), (0x4ab978, 0x12500023, 'rotate shared: beq s2, s0: the same word saves nothing'),
    (0x4ab9ec, 0x02002025, 'rotate shared: a0 = the choice'), (0x4ab9f8, 0x24c6c988, 'rotate shared: a2 = "ROTATEMODE"'), (0x4ab9fc, 0xae700000, 'rotate shared: sw s0, (s3) in the save\'s delay slot: the word first'),
    (0x4aba00, 0x0320f809, 'rotate shared: jalr write_int_config'), (0x4aba04, 0x24a58810, 'rotate shared: a1 = "SYSSET"'),
    (0x5f77e8, 0x3c1c0041, 'tk_set_lcd_orientation: prologue (1/2)'), (0x5f77ec, 0x279c0d68, 'tk_set_lcd_orientation: prologue (2/2)'),
    (0x4e692c, 0x2c430002, 'config_init: ROTATEMODE sltiu v1, v0, 2'), (0x4e6930, 0x0003100a, 'config_init: ROTATEMODE movz v0, zero, v1: 2 and up become 0'), (0x4e6948, 0xac620000, 'config_init: ROTATEMODE stored as a word'),
    (0x4cce7c, 0x10400002, 'awtk_configinit 0x4ccdfc: beqz rotate_mode: 0 keeps orientation 0'), (0x4cce84, 0x240400b4, 'awtk_configinit: a0 = 180 for a non-zero word, then tk_set_lcd_orientation'),
    (0x540f2c, 0x8f82b004, 'lock screen visitor: lw v0, GOT screensaver_timeshow'), (0x540f30, 0x90420000, 'lock screen visitor: lbu v0, (v0): view_timeinfo is shown (and enabled) from the byte'), (0x540f34, 0x1040000b, 'lock screen visitor: beqz v0: hidden'),
)
# The Display page's Lock Screen row (docs/modules/lockscreen.md "The Display row"): systemset_display_page_init (0x4a69b8) installs the row click handler 0x4a6670 (atoi of the row's name: 0 brightness, 1 light time,
# 2 lock screen, 3 atmosphere LED; each a navigator_to). The case for 2 (lw a0, GOT; b 0x4a66e8; addiu a0, "systemset/screensaver_page", reached by the beq v0, 2 at 0x4a6698) is that string's only caller. Its first two
# words become `j pod_lock_site; nop`: the stub calls lk_redirect (our Lock Screen page; 0 on the kill switch or a page that will not open) and then either resumes at the handler's epilogue (0x4a66f4) or does stock's two
# words and jumps to the shared navigator_to call (0x4a66e8). The only other reference to the string, 0x4d17dc, is the navigator's page-init dispatcher (a strcmp), not a caller. Not reachable at boot (a list click).
LOCKROW = 0x4a6708
LOCKROW_NAV, LOCKROW_DONE = 0x4a66e8, 0x4a66f4
LOCKROW_PINS = (   # (address, stock word, what it proves)
    (0x4a667c, 0x27bdffe0, 'Display row handler 0x4a6670: addiu sp, sp, -0x20'), (0x4a6688, 0xafbf001c, 'its sw ra, 0x1c(sp)'), (0x4a6698, 0x1043001b, 'its `beq v0, v1 (2)` to the lock screen case 0x4a6708'),
    (LOCKROW, 0x8f848020, 'Display row, case 2: lw a0, GOT 0x740000'), (LOCKROW + 4, 0x1000fff6, 'its `b 0x4a66e8` (the shared navigator_to call)'), (LOCKROW + 8, 0x2484c0a4, 'its delay slot: a0 = "systemset/screensaver_page"'),
    (LOCKROW_NAV, 0x8f99a700, 'Display row: lw t9, GOT navigator_to'), (LOCKROW_NAV + 4, 0x0320f809, 'its jalr navigator_to'), (LOCKROW_DONE, 0x1000fff2, 'Display row epilogue: b 0x4a66c0'), (LOCKROW_DONE + 4, 0x8fbf001c, 'its delay slot: lw ra, 0x1c(sp)'),
    (0x4a66c0, 0x00001025, 'Display row: move v0, zero'), (0x4a66c8, 0x27bd0020, 'Display row: addiu sp, sp, 0x20'), (0x4a69b8, 0x26526670, 'display page init: the row handler is 0x4a6670 (its one reference)'),
)
# Settings > Buttons & Power (patch/keyspower.c, docs/modules/keyspower.md): the four controls of stock's systemset/keylock_page, the sysset list's row 7 and systemset/powermanager_page, as their click handlers
# do them. Button Lock: the switch 0x4a8464 xors the byte keylock_flag and saves LOCKFLAG after the refresh 0x4a816c (which saves nothing for the unchanged mode); a choice 0x4a84dc / 0x4a8518 / 0x4a8554 calls the
# refresh with 1 / 2 / 3, which stores the word keylock_mode (the store sits in the delay slot of the save) and saves LOCKMODE only when the word differs. Which keys the mode locks is read off the gates: the volume
# keys (0x47ee04, 0x4cdec0) pass only for mode 2, the play / prev / next keys (0x4cdd00) only for mode 1. Tap to Wake: the case of the shared sysset click handler 0x4ae390 saves DOUBLEWAKE with the byte xor 1 stored in
# the call's delay slot. Auto-Standby 0x4aa224 and Auto-Shutdown 0x4aa0cc: the byte, the word, the saves and reset_poweroptions_timer(1, 1, 0) as pinned; a duration choice (0x4aa714 .. 0x4aa5e8) returns for the
# same word, else the refresh 0x4a9d04 stores the word before its save, then reset_poweroptions_timer(0, 1, 0). config_init clamps every value to its range
# (the clamp of SAVEPOWERMODE and the durations themselves are tools/savepower.py's: the words 5 .. 7 are 20, 30 and 60 minutes).
KEYSPOWER_PINS = (   # (address, stock word, what it proves)
    (0x4a8484, 0x8f90a944, 'lock switch 0x4a8464: lw s0, GOT keylock_flag'), (0x4a8494, 0x38420001, 'lock switch: xori v0, v0, 1'), (0x4a8498, 0xa2020000, 'lock switch: sb v0, (s0): the byte first'),
    (0x4a84a0, 0x0411ff32, 'lock switch: bal refresh 0x4a816c (the word as it is: no mode save)'), (0x4a84bc, 0x24c68804, 'lock switch: a2 = "LOCKFLAG"'), (0x4a84c0, 0x0320f809, 'lock switch: jalr write_int_config after the refresh'),
    (0x4a8500, 0x0411ff1a, 'lock choice 0x4a84dc: bal refresh'), (0x4a8504, 0x24050001, 'lock choice 1: a1 = 1 (volume keys)'), (0x4a853c, 0x0411ff0b, 'lock choice 0x4a8518: bal refresh'),
    (0x4a8540, 0x24050002, 'lock choice 2: a1 = 2 (the other keys)'), (0x4a8578, 0x0411fefc, 'lock choice 0x4a8554: bal refresh'), (0x4a857c, 0x24050003, 'lock choice 3: a1 = 3 (both)'),
    (0x4a8360, 0x12330023, 'lock refresh: beq s1, s3: the same mode saves nothing'), (0x4a83e0, 0x24c6c328, 'lock refresh: a2 = "LOCKMODE"'), (0x4a83e4, 0xae910000, 'lock refresh: sw s1, (s4): the word in the save\'s call slot'),
    (0x4a83e8, 0x0320f809, 'lock refresh: jalr write_int_config'),
    (0x47ee08, 0x24030002, 'volume key gate 0x47edec: mode 2 lets the keys through'), (0x47ee10, 0x14a30006, 'volume key gate: bne mode, 2: locked otherwise'),
    (0x4cdd08, 0x24030001, 'play key gate 0x4cdce4: mode 1 lets the keys through'), (0x4cdd0c, 0x1483005e, 'play key gate: bne mode, 1: locked otherwise'),
    (0x4cdec8, 0x24020002, 'volume key gate 0x4cdea4: mode 2'), (0x4cdecc, 0x1462ff98, 'volume key gate: bne mode, 2'),
    (0x4e67a4, 0x2c430002, 'config_init: LOCKFLAG sltiu v1, v0, 2'), (0x4e67c4, 0xa0620000, 'config_init: LOCKFLAG stored as a byte'),
    (0x4e6804, 0x2443ffff, 'config_init: LOCKMODE addiu v1, v0, -1'), (0x4e680c, 0x2c630003, 'config_init: LOCKMODE sltiu v1, v1, 3: 1 .. 3 kept'), (0x4e6810, 0x02a3100a, 'config_init: movz v0, s5 (1): else 1'),
    (0x4ae390, 0x8f92b070, 'tap to wake case 0x4ae390: lw s2, GOT doublewake_flag'), (0x4ae3a4, 0x92440000, 'tap to wake: lbu a0, (s2)'), (0x4ae3a8, 0x24c6cd34, 'tap to wake: a2 = "DOUBLEWAKE"'),
    (0x4ae3b4, 0x38840001, 'tap to wake: xori a0, a0, 1'), (0x4ae3b8, 0x0320f809, 'tap to wake: jalr write_int_config'), (0x4ae3bc, 0xa2440000, 'tap to wake: sb a0, (s2) in the delay slot: the byte first'),
    (0x4e6744, 0x2c430002, 'config_init: DOUBLEWAKE sltiu v1, v0, 2'), (0x4e675c, 0x30420001, 'config_init: DOUBLEWAKE andi v0, v0, 1'), (0x4e6764, 0xa0620000, 'config_init: DOUBLEWAKE stored as a byte'),
    (0x4aa1f4, 0x8f82afdc, 'shutdown switch 0x4aa0cc, from off: lw v0, GOT standbyflag'), (0x4aa1f8, 0x90430000, 'shutdown switch: lbu v1, (v0)'), (0x4aa1fc, 0x1060ffe0, 'shutdown switch: beqz v1: a standby that is off is not saved'),
    (0x4aa210, 0xa0400000, 'shutdown switch: sb zero: Auto-Standby off'), (0x4aa214, 0x0320f809, 'shutdown switch: jalr write_int_config'), (0x4aa218, 0x24c6c6f4, 'shutdown switch: a2 = "STANDBYMODE"'),
    (0x4aa1ec, 0x24020001, 'shutdown switch, from off: v0 = 1'), (0x4aa1f0, 0xae020000, 'shutdown switch: sw v0, (s0): the word 1 before the standby save'),
    (0x4aa17c, 0xae000000, 'shutdown switch, from on: sw zero, (s0): the word 0'), (0x4aa184, 0x26458810, 'shutdown switch: a1 = "SYSSET"'), (0x4aa18c, 0x8e040000, 'shutdown switch: a0 = the word'),
    (0x4aa1bc, 0x8f99a86c, 'shutdown switch: lw t9, GOT reset_poweroptions_timer'), (0x4aa1c0, 0x0320f809, 'shutdown switch: jalr reset_poweroptions_timer'), (0x4aa1c4, 0x24040001, 'shutdown switch: a0 = 1 (a1 = 1, a2 = 0)'),
    (0x4aa258, 0x8f90afdc, 'standby switch 0x4aa224: lw s0, GOT standbyflag'), (0x4aa260, 0x92020000, 'standby switch: lbu v0, (s0)'), (0x4aa264, 0x1040001e, 'standby switch: beqz v0: from off'),
    (0x4aa26c, 0xa2000000, 'standby switch, from on: sb zero, (s0)'), (0x4aa27c, 0x92040000, 'standby switch: a0 = the byte, saved as STANDBYMODE'),
    (0x4aa2e0, 0x8e920000, 'standby switch, from off: lw s2, (s4): the Auto-Shutdown word'), (0x4aa2e8, 0x1a40ffe1, 'standby switch: blez s2: no shutdown to clear'), (0x4aa2ec, 0xa2020000, 'standby switch: sb v0 (1), (s0) in the delay slot'),
    (0x4aa370, 0xae800000, 'standby switch: sw zero, (s4): the word 0, then the save of SAVEPOWERMODE (0x4aa378)'), (0x4aa378, 0x24c6c6e4, 'standby switch: a2 = "SAVEPOWERMODE"'),
    (0x4aa2a8, 0x24050001, 'standby switch: a1 = 1'), (0x4aa2ac, 0x8f99a86c, 'standby switch: lw t9, GOT reset_poweroptions_timer'), (0x4aa2b4, 0x24040001, 'standby switch: a0 = 1 (a1 = 1, a2 = 0)'),
    (0x4aa008, 0xaed10000, 'duration refresh 0x4a9d04: sw s1, (s6): the word before the save'), (0x4a9f80, 0x8ed30000, 'duration refresh: lw s3, (s6): the old word'), (0x4a9f84, 0x12710024, 'duration refresh: beq s3, s1: the same word saves nothing'),
    (0x4aa004, 0x24c6c6e4, 'duration refresh: a2 = "SAVEPOWERMODE"'),
    (0x4aa608, 0x24020004, 'duration choice 0x4aa5e8: v0 = 4 (10min)'), (0x4aa60c, 0x1062000c, 'duration choice: the same word returns'), (0x4aa620, 0x24050004, 'duration choice: refresh(win, 4)'),
    (0x4aa62c, 0x24050001, 'duration choice 10min: a1 = 1'), (0x4aa634, 0x0320f809, 'duration choice: jalr reset_poweroptions_timer'), (0x4aa638, 0x00002025, 'duration choice: a0 = 0 (a1 = 1, a2 = 0)'),
    (0x4aa734, 0x24020001, 'duration choice 0x4aa714: v0 = 1 (1min)'), (0x4aa74c, 0x24050001, 'duration choice: refresh(win, 1)'), (0x4aa758, 0x24050001, 'duration choice 1min: a1 = 1'),
    (0x4aa6d0, 0x24020002, 'duration choice 0x4aa6b0: v0 = 2 (3min)'), (0x4aa66c, 0x24020003, 'duration choice 0x4aa64c: v0 = 3 (5min)'),
    (0x4e6460, 0x2c430002, 'config_init: STANDBYMODE sltiu v1, v0, 2'), (0x4e6478, 0x30420001, 'config_init: STANDBYMODE andi v0, v0, 1'),
    # Car Mode (patch/keyspower.c kp_car_toggle): row 6 of the sysset list. The click handler 0x4ae210 maps the row's name (atoi) through the table 0x980f50 and jumps through 0x74ce60; entry 6 is the case 0x4ae2ac: the byte car_mode
    # (0xa0a1c6) xor 1 stored in the delay slot of write_int_config(byte, "SYSSET", "CARMODE") (the byte first), then the row's switch image (img_carmode%d: sset_on or sset_off), then 0 into the word carmode_startflag
    # (0xa0a0fc) on both image paths (0x4ae378 joins 0x4ae348). config_init keeps 0 or 1 (a byte). What the byte does is read off its readers: to_poweroptions (the standby and shutdown countdowns run only for 0), check_usb_status
    # and check_otg_status (return at once for non-zero), home_page_init and save_memoryplay_info / memeory_startplayer (the last track is saved and resumed at start for non-zero, as Memory Playback does).
    (0x74ce78, 0xffaa5d5c, 'sysset click jump table 0x74ce60: entry 6 is 0x4ae2ac (Car Mode)'), (0x980f68, 0x00000006, 'sysset row table 0x980f50: row 6 maps to case 6'),
    (0x4ae2ac, 0x8f92b068, 'car mode case 0x4ae2ac: lw s2, GOT car_mode (0xa0a1c6)'), (0x4ae2c0, 0x92440000, 'car mode: lbu a0, (s2)'), (0x4ae2c4, 0x24c6cd00, 'car mode: a2 = "CARMODE"'), (0x4ae2c8, 0x24a58810, 'car mode: a1 = "SYSSET"'),
    (0x4ae2d0, 0x38840001, 'car mode: xori a0, a0, 1'), (0x4ae2d4, 0x0320f809, 'car mode: jalr write_int_config'), (0x4ae2d8, 0xa2440000, 'car mode: sb a0, (s2) in the delay slot: the byte first'),
    (0x4ae338, 0x1040000f, 'car mode: beqz: the image is sset_off for 0 (0x4ae378 joins 0x4ae348), else sset_on'), (0x4ae37c, 0x1000fff2, 'car mode: sset_off path branches back to 0x4ae348'),
    (0x4ae348, 0x0320f809, 'car mode: jalr image_base_set_image (both paths)'), (0x4ae354, 0x8f82b06c, 'car mode: lw v0, GOT carmode_startflag (0xa0a0fc)'), (0x4ae358, 0xac400000, 'car mode: sw zero, (v0): cleared after the image'),
    (0x4e63a0, 0x2c430002, 'config_init: CARMODE sltiu v1, v0, 2'), (0x4e63b8, 0x30420001, 'config_init: CARMODE andi v0, v0, 1'), (0x4e63c0, 0xa0620000, 'config_init: CARMODE stored as a byte'),
    (0x4ce92c, 0x8f82b068, 'to_poweroptions: lw v0, GOT car_mode (standby countdown)'), (0x4ce934, 0x1440002b, 'to_poweroptions: bnez car_mode skips the standby countdown'),
    (0x4ce9f4, 0x8f82b068, 'to_poweroptions: lw v0, GOT car_mode (shutdown countdown)'), (0x4ce9fc, 0x14400024, 'to_poweroptions: bnez car_mode skips the shutdown countdown'),
    (0x4ce4b8, 0x90420000, 'check_usb_status: lbu v0, (car_mode)'), (0x4ce4bc, 0x10400003, 'check_usb_status: beqz: only non-zero car mode returns 0 at once'),
    (0x4ce210, 0x90420000, 'check_otg_status: lbu v0, (car_mode)'), (0x4ce214, 0x1440002b, 'check_otg_status: bnez: non-zero car mode returns 0 at once'),
    (0x536a6c, 0x8f82b068, 'home_page_init: lw v0, GOT car_mode (after the Memory Playback word 0xa0a1e4)'), (0x536a74, 0x10400036, 'home_page_init: beqz car_mode: without Memory Playback and Car Mode nothing is resumed'),
    (0x4e37f4, 0x8f82b068, 'save_memoryplay_info: lw v0, GOT car_mode (after the Memory Playback word)'), (0x4e37fc, 0x1040fff4, 'save_memoryplay_info: beqz car_mode: the position is saved for Car Mode too'),
)
# Playback settings (patch/playset.c, docs/modules/playset.md): the rows of stock's playset/playset_page and its sub-pages as their click handlers do them. The list's click handler 0x4a0a4c reads the row number
# from the item's name (atoi), maps it through the table 0x980e60 and jumps by id; the cases pinned here are Gapless 0x4a0bbc, Gain 0x4a0c7c (nothing at all while the Line Out byte output_way is set), Digital Output
# 0x4a0e78, Folder Album Cover 0x4a0f08 and Folder Skip 0x4a0f64; the sub-pages' set functions are Memory Playback 0x4a0068, ReplayGain 0x4a19a8, Digital Filter 0x49f3bc, DSD Output Mode 0x4a6c58 and USB Audio
# Output 0x4b0404 (Play Mode is pod_set_mode, tools/pod.py SHUFFLE_PINS). Each does its stores, saves and mcl calls in the order pinned here; the delay-slot stores (the byte of a switch, the word of Memory
# Playback and USB Audio Output) happen before the save's callee runs. The mcl getters and setters are pinned by their first words.
PLAYSET_PINS = (   # (address, stock word, what it proves)
    (0x4a0a48, 0x3c1c0056, 'playset click handler prologue (1/4)'),
    (0x4a0a4c, 0x279c7b08, 'playset click handler prologue (2/4)'),
    (0x4a0a50, 0x0399e021, 'playset click handler prologue (3/4)'),
    (0x4a0a54, 0x27bdff90, 'playset click handler prologue (4/4)'),
    (0x4a0a64, 0x00808025, 'playset click handler: move s0, a0 (the row item)'),
    (0x4a0a74, 0x0320f809, 'playset click handler: jalr atoi (the item name is the row number)'),
    (0x4a0a78, 0x8c840010, 'playset click handler: a0 = the name'),
    (0x4a0a98, 0x1060000d, 'playset click handler: beqz (an id above 16 does nothing)'),
    (0x4a0bc4, 0x0320f809, 'Gapless click: jalr mclGetGaplessMode'),
    (0x4a0bd0, 0x38420001, 'Gapless click: new = state xor 1, as a byte (1/2)'),
    (0x4a0bd4, 0x305100ff, 'Gapless click: new = state xor 1, as a byte (2/2)'),
    (0x4a0bec, 0x0320f809, 'Gapless click: jalr write_int_config(new, "PLAYSET", "GAPLESS")'),
    (0x4a0bfc, 0x0320f809, 'Gapless click: jalr mclSetGaplessMode(new) (1/2)'),
    (0x4a0c00, 0x02202025, 'Gapless click: jalr mclSetGaplessMode(new) (2/2)'),
    (0x4a0c80, 0x90420000, 'Gain click: lbu output_way; bnez (Line Out: nothing) (1/2)'),
    (0x4a0c84, 0x1440ff92, 'Gain click: lbu output_way; bnez (Line Out: nothing) (2/2)'),
    (0x4a0c90, 0x0320f809, 'Gain click: jalr mclGetGainMode'),
    (0x4a0c9c, 0x2c440001, 'Gain click: new = (old == 0)'),
    (0x4a0cb8, 0x0320f809, 'Gain click: jalr write_int_config(new, "PLAYSET", "GAIN")'),
    (0x4a0cc0, 0x24050001, 'Gain click: a1 = 1 (store the word)'),
    (0x4a0ccc, 0x0320f809, 'Gain click: jalr mclSetGainMode(new, 1) (1/2)'),
    (0x4a0cd0, 0x8fa40058, 'Gain click: jalr mclSetGainMode(new, 1) (2/2)'),
    (0x4a0e9c, 0x38840001, 'Digital Output click: new = byte xor 1'),
    (0x4a0ea0, 0x0320f809, 'Digital Output click: jalr write_int_config(new, "PLAYSET", "DIGITALMODE"), the byte stored in its delay slot (1/2)'),
    (0x4a0ea4, 0xa2440000, 'Digital Output click: jalr write_int_config(new, "PLAYSET", "DIGITALMODE"), the byte stored in its delay slot (2/2)'),
    (0x4a0eb0, 0x0320f809, 'Digital Output click: jalr mclSetLineOut(the byte) (1/2)'),
    (0x4a0eb4, 0x92440000, 'Digital Output click: jalr mclSetLineOut(the byte) (2/2)'),
    (0x4a0f2c, 0x38840001, 'Folder Album Cover click: new = byte xor 1'),
    (0x4a0f30, 0x0320f809, 'Folder Album Cover click: jalr write_int_config(new, "PLAYSET", "FOLDERCOVER"), the byte stored in its delay slot (1/2)'),
    (0x4a0f34, 0xa2440000, 'Folder Album Cover click: jalr write_int_config(new, "PLAYSET", "FOLDERCOVER"), the byte stored in its delay slot (2/2)'),
    (0x4a0f6c, 0x0320f809, 'Folder Skip click: jalr mclGetJumpFolder'),
    (0x4a0f78, 0x38420001, 'Folder Skip click: new = state xor 1, as a byte (1/2)'),
    (0x4a0f7c, 0x305100ff, 'Folder Skip click: new = state xor 1, as a byte (2/2)'),
    (0x4a0f94, 0x0320f809, 'Folder Skip click: jalr write_int_config(new, "PLAYSET", "JUMPFOLDER")'),
    (0x4a0fa4, 0x0320f809, 'Folder Skip click: jalr mclSetJumpFolder(new) (1/2)'),
    (0x4a0fa8, 0x02202025, 'Folder Skip click: jalr mclSetJumpFolder(new) (2/2)'),
    (0x4a019c, 0xae700000, 'Memory Playback set: the word stored in the delay slot of the save call'),
    (0x4a01a0, 0x0320f809, 'Memory Playback set: jalr write_int_config(i, "PLAYSET", "MEMORYPLAY")'),
    (0x4a1acc, 0x0320f809, 'ReplayGain set: jalr mclSetReplayGain(i) (1/2)'),
    (0x4a1ad0, 0x02002025, 'ReplayGain set: jalr mclSetReplayGain(i) (2/2)'),
    (0x4a1aec, 0x0320f809, 'ReplayGain set: jalr write_int_config(i, "PLAYSET", "REPLAYGAIN")'),
    (0x49f4e0, 0x0320f809, 'Digital Filter set: jalr mclSetFilter(i) (1/2)'),
    (0x49f4e4, 0x02002025, 'Digital Filter set: jalr mclSetFilter(i) (2/2)'),
    (0x49f500, 0x0320f809, 'Digital Filter set: jalr write_int_config(i, "PLAYSET", "FILTER")'),
    (0x4a6d8c, 0x0320f809, 'DSD set: jalr write_int_config(i, "SYSSET", "DSDMODE")'),
    (0x4a6d9c, 0x0320f809, 'DSD set: jalr mclGetOutputWay'),
    (0x4a6da8, 0x14430005, 'DSD set: bne (only USB audio stops the player)'),
    (0x4a6db4, 0x0320f809, 'DSD set: jalr save_stop_player'),
    (0x4a6dc4, 0x0320f809, 'DSD set: jalr mclSetDsdMode(i) (1/2)'),
    (0x4a6dc8, 0x02002025, 'DSD set: jalr mclSetDsdMode(i) (2/2)'),
    (0x4a6dd4, 0x0320f809, 'DSD set: jalr mclGetOutputWay again'),
    (0x4a6de0, 0x14430004, 'DSD set: bne (only USB audio restarts the player)'),
    (0x4a6dec, 0x0320f809, 'DSD set: jalr save_start_player(0) (1/2)'),
    (0x4a6df0, 0x00002025, 'DSD set: jalr save_start_player(0) (2/2)'),
    (0x4b0528, 0xae330000, 'USB Audio Output set: the word stored'),
    (0x4b052c, 0x0320f809, 'USB Audio Output set: jalr set_devicevolume(volume) (1/2)'),
    (0x4b0530, 0x8c440000, 'USB Audio Output set: jalr set_devicevolume(volume) (2/2)'),
    (0x4b054c, 0x0320f809, 'USB Audio Output set: jalr write_int_config(the word, "SYSSET", "USBVOLMODE")'),
    (0x5d6288, 0x3c1c0043, 'mclGetGaplessMode prologue'),
    (0x5d628c, 0x279c22c8, 'mclGetGaplessMode prologue'),
    (0x5d6290, 0x0399e021, 'mclGetGaplessMode prologue'),
    (0x5d6224, 0x3c1c0043, 'mclGetJumpFolder prologue'),
    (0x5d6228, 0x279c232c, 'mclGetJumpFolder prologue'),
    (0x5d622c, 0x0399e021, 'mclGetJumpFolder prologue'),
    (0x5d623c, 0x3c1c0043, 'mclSetJumpFolder prologue'),
    (0x5d6240, 0x279c2314, 'mclSetJumpFolder prologue'),
    (0x5d6244, 0x0399e021, 'mclSetJumpFolder prologue'),
    (0x5d62a0, 0x3c1c0043, 'mclGetGainMode prologue'),
    (0x5d62a4, 0x279c22b0, 'mclGetGainMode prologue'),
    (0x5d62a8, 0x0399e021, 'mclGetGainMode prologue'),
    (0x5d8098, 0x3c1c0043, 'mclSetGainMode prologue'),
    (0x5d809c, 0x279c04b8, 'mclSetGainMode prologue'),
    (0x5d80a0, 0x0399e021, 'mclSetGainMode prologue'),
    (0x5d62b8, 0x3c1c0043, 'mclGetReplayGain prologue'),
    (0x5d62bc, 0x279c2298, 'mclGetReplayGain prologue'),
    (0x5d62c0, 0x0399e021, 'mclGetReplayGain prologue'),
    (0x5d52f0, 0x3c1c0043, 'mclSetReplayGain prologue'),
    (0x5d52f4, 0x279c3260, 'mclSetReplayGain prologue'),
    (0x5d52f8, 0x0399e021, 'mclSetReplayGain prologue'),
    (0x5d6300, 0x3c1c0043, 'mclGetfilter prologue'),
    (0x5d6304, 0x279c2250, 'mclGetfilter prologue'),
    (0x5d6308, 0x0399e021, 'mclGetfilter prologue'),
    (0x5d81b0, 0x3c1c0043, 'mclSetFilter prologue'),
    (0x5d81b4, 0x279c03a0, 'mclSetFilter prologue'),
    (0x5d81b8, 0x0399e021, 'mclSetFilter prologue'),
    (0x5d62d0, 0x3c1c0043, 'mclGetDsdMode prologue'),
    (0x5d62d4, 0x279c2280, 'mclGetDsdMode prologue'),
    (0x5d62d8, 0x0399e021, 'mclGetDsdMode prologue'),
    (0x5d539c, 0x3c1c0043, 'mclSetDsdMode prologue'),
    (0x5d53a0, 0x279c31b4, 'mclSetDsdMode prologue'),
    (0x5d53a4, 0x0399e021, 'mclSetDsdMode prologue'),
    (0x5d856c, 0x3c1c0043, 'mclSetLineOut prologue'),
    (0x5d8570, 0x279cffe4, 'mclSetLineOut prologue'),
    (0x5d8574, 0x0399e021, 'mclSetLineOut prologue'),
    # The three loudness pages (docs/modules/playset.md "Loudness pages"): stock's own refresh, click and value-changing handlers of maxvol_page, bootvol_page and balance_page, bound to our widgets by their names; each handler's reads,
    # stores, saves and calls in the order stock's code does them, the events and handlers stock's page init binds, and the Volume Memory click (ours repeats it).
    (0x49fa4c, 0x3c1c0057, 'Max Volume refresh 0x49fa4c: prologue'),
    (0x49faf8, 0x24c693e0, 'refresh: a2 = "VOL: %d" (the label)'),
    (0x49fb18, 0x0320f809, 'refresh: jalr slider_set_value (the slider at max_volume)'),
    (0x49fb2c, 0x0320f809, 'refresh: jalr widget_set_text_utf8 (label_vol)'),
    (0x49fb54, 0x3c1c0057, 'Max Volume add 0x49fb54: prologue'),
    (0x49fb7c, 0x28440064, 'add: slti, max < 100'),
    (0x49fb98, 0xac640000, 'add: sw max + 1 (delay slot of the save)'),
    (0x49fb9c, 0x0320f809, 'add: jalr write_int_config(max, "PLAYSET", "MAXVOLUME")'),
    (0x49fbcc, 0x3c1c0057, 'Max Volume dec 0x49fbcc: prologue'),
    (0x49fbfc, 0x18400023, 'dec: blez, max > 0'),
    (0x49fc0c, 0xae040000, 'dec: sw max - 1'),
    (0x49fc14, 0x0082102a, 'dec: slt, max < volume'),
    (0x49fc24, 0xae240000, 'dec: sw volume = max (delay slot of the output test)'),
    (0x49fc30, 0x10620004, 'dec: beq headset_output == 2 skips the device call'),
    (0x49fc38, 0x0320f809, 'dec: jalr set_devicevolume'),
    (0x49fc54, 0x0320f809, 'dec: jalr write_int_config(volume, "PLAYSET", "VOLUME")'),
    (0x49fc70, 0x0320f809, 'dec: jalr write_int_config(max, "PLAYSET", "MAXVOLUME")'),
    (0x49fcac, 0x3c1c0057, 'Max Volume slider 0x49fcac: prologue'),
    (0x49fcec, 0x0320f809, 'slider: jalr widget_get_prop_int(target, "value", 20)'),
    (0x49fcf8, 0x2c420065, 'slider: sltiu, value < 101'),
    (0x49fd1c, 0x10400011, 'slider: beqz, value < volume'),
    (0x49fd20, 0xac640000, 'slider: sw max = value (delay slot)'),
    (0x49fd28, 0xae040000, 'slider: sw volume = value'),
    (0x49fd34, 0x10620004, 'slider: beq headset_output == 2'),
    (0x49fd3c, 0x0320f809, 'slider: jalr set_devicevolume'),
    (0x49fd58, 0x0320f809, 'slider: jalr write_int_config(volume, "PLAYSET", "VOLUME")'),
    (0x49fd74, 0x0320f809, 'slider: jalr write_int_config(max, "PLAYSET", "MAXVOLUME")'),
    (0x49fda0, 0x0320f809, 'slider: jalr reset_poweroptions_timer(1, 1, 1)'),
    (0x49f8c8, 0x2405010c, 'Max Volume page: click events 0x10c (shared by the buttons)'),
    (0x49f9c8, 0x2405011d, 'page: widget_on(vol_slider, 0x11d, ..)'),
    (0x49f9cc, 0x24c6fcac, 'page: ... the slider handler 0x49fcac'),
    (0x49fa14, 0x24c6fbcc, 'page: btn_dec -> 0x49fbcc'),
    (0x49fa40, 0x24c6fb54, 'page: btn_add -> 0x49fb54'),
    (0x49dbc0, 0x3c1c0057, 'Default Volume refresh 0x49dbc0: prologue'),
    (0x49dbf4, 0x14a20037, 'refresh: bne mode != 1 (mode 1 writes the label and slider)'),
    (0x49dc7c, 0x8f93ae00, 'refresh: lw boot_volume'),
    (0x49dcb0, 0x0320f809, 'refresh: jalr slider_set_value'),
    (0x49dcc4, 0x0320f809, 'refresh: jalr widget_set_text_utf8'),
    (0x49ddfc, 0x3c1c0057, 'Default Volume dec 0x49ddfc: prologue'),
    (0x49de20, 0x18400011, 'dec: blez, word > 0'),
    (0x49de40, 0xac640000, 'dec: sw word - 1 (delay slot of the save)'),
    (0x49de44, 0x0320f809, 'dec: jalr write_int_config(word, "PLAYSET", "BOOTVOLUME")'),
    (0x49de78, 0x3c1c0057, 'Default Volume slider 0x49de78: prologue'),
    (0x49deb0, 0x8c440010, 'slider: widget_get_prop_int(target, "value", 20)'),
    (0x49deb8, 0x2c420065, 'slider: sltiu, value < 101'),
    (0x49ded8, 0xac440000, 'slider: sw word = value (delay slot of the save)'),
    (0x49dedc, 0x0320f809, 'slider: jalr write_int_config(word, "PLAYSET", "BOOTVOLUME")'),
    (0x49df0c, 0x0320f809, 'slider: jalr reset_poweroptions_timer(1, 1, 1)'),
    (0x49df28, 0x3c1c0057, 'Default Volume add 0x49df28: prologue'),
    (0x49df50, 0x28440064, 'add: slti, word < 100'),
    (0x49df6c, 0xac640000, 'add: sw word + 1'),
    (0x49df70, 0x0320f809, 'add: jalr write_int_config(word, "PLAYSET", "BOOTVOLUME")'),
    (0x49da34, 0x2405010c, 'Default Volume page: click events 0x10c'),
    (0x49db3c, 0x2405011d, 'page: widget_on(vol_slider, 0x11d, ..)'),
    (0x49db40, 0x24c6de78, 'page: ... the slider handler 0x49de78'),
    (0x49db10, 0x24c6df28, 'page: btn_add -> 0x49df28'),
    (0x49db88, 0x24c6ddfc, 'page: btn_dec -> 0x49ddfc'),
    (0x49dd88, 0x3c1c0057, 'Volume Memory click 0x49dd88: prologue'),
    (0x49ddc0, 0x90620000, 'Volume Memory: lbu boot_volflag'),
    (0x49ddc4, 0x38440001, 'Volume Memory: xori 1'),
    (0x49ddc8, 0x0320f809, 'Volume Memory: jalr write_int_config(byte, "PLAYSET", "BOOTVOLFLAG")'),
    (0x49ddcc, 0xa0640000, 'Volume Memory: sb the byte (delay slot of the save)'),
    (0x49ddac, 0x24c6b430, 'Volume Memory: a2 = "BOOTVOLFLAG"'),
    (0x49d5ec, 0x3c1c0057, 'Channel Balance refresh 0x49d5ec: prologue'),
    (0x49d68c, 0x1060001e, 'refresh: beqz, balance < 10'),
    (0x49d69c, 0x24c6b3c0, 'refresh: a2 = "L%d"'),
    (0x49d70c, 0x8f868020, 'refresh: a2 = "R%d"'),
    (0x49d728, 0x0320f809, 'refresh: strcpy of the centre text'),
    (0x49d6cc, 0x0320f809, 'refresh: jalr slider_set_value'),
    (0x49d6e0, 0x0320f809, 'refresh: jalr widget_set_text_utf8'),
    (0x49d738, 0x3c1c0057, 'Channel Balance add 0x49d738: prologue'),
    (0x49d760, 0x28440014, 'add: slti, balance < 20'),
    (0x49d77c, 0xac640000, 'add: sw balance + 1 (delay slot of the save)'),
    (0x49d780, 0x0320f809, 'add: jalr write_int_config(balance, "PLAYSET", "BALANCE")'),
    (0x49d7ac, 0x10620006, 'add: beq headset_output == 2'),
    (0x49d7bc, 0x0320f809, 'add: jalr set_devicevolume(volume)'),
    (0x49d8ac, 0x3c1c0057, 'Channel Balance dec 0x49d8ac: prologue'),
    (0x49d8d0, 0x1840001a, 'dec: blez, balance > 0'),
    (0x49d8f0, 0xac640000, 'dec: sw balance - 1 (delay slot of the save)'),
    (0x49d8f4, 0x0320f809, 'dec: jalr write_int_config(balance, "PLAYSET", "BALANCE")'),
    (0x49d920, 0x10620006, 'dec: beq headset_output == 2'),
    (0x49d930, 0x0320f809, 'dec: jalr set_devicevolume(volume)'),
    (0x49d7d8, 0x3c1c0057, 'Channel Balance slider 0x49d7d8: prologue'),
    (0x49d80c, 0x0320f809, 'slider: jalr widget_get_prop_int(target, "value", 20)'),
    (0x49d818, 0x2c420015, 'slider: sltiu, value < 21'),
    (0x49d838, 0xac440000, 'slider: sw balance = value (delay slot of the save)'),
    (0x49d83c, 0x0320f809, 'slider: jalr write_int_config(balance, "PLAYSET", "BALANCE")'),
    (0x49d868, 0x10620007, 'slider: beq headset_output == 2'),
    (0x49d878, 0x0320f809, 'slider: jalr set_devicevolume(volume)'),
    (0x49d890, 0x0320f809, 'slider: jalr reset_poweroptions_timer(1, 1, 1)'),
    (0x49d468, 0x2405010c, 'Channel Balance page: click events 0x10c'),
    (0x49d568, 0x2405011d, 'page: widget_on(slider_balance, 0x11d, ..)'),
    (0x49d56c, 0x24c6d7d8, 'page: ... the slider handler 0x49d7d8'),
    (0x49d5b4, 0x24c6d8ac, 'page: btn_dec -> 0x49d8ac'),
    (0x49d5e0, 0x24c6d738, 'page: btn_add -> 0x49d738'),
)

LIGHT_PINS = (   # (address, stock word, what it proves)
    (0x65e1d8, 0x27bdff80, 'style_get_color: addiu sp, sp, -0x80 (the trampoline resumes here)'),
    (0x65e248, 0x0411ffd4, 'style_get_color: bal style_get_gradient (0x65e19c), returning to STYLE_COLOR_GRADIENT_RET: unmapped there'),
    (0x65e250, 0x8fbc0010, 'style_get_color: lw gp, 0x10(sp) at the gradient call\'s return address'),
    (0x65e280, 0x8c590014, 'style_get_color: lw t9, 0x14(v0): the style\'s get_color slot, called when the style has no gradient'),
    (0x65e1b0, 0x8c590018, 'style_get_gradient: lw t9, 0x18(v0): the get_gradient slot (the leaf the hook reimplements)'),
    (0x65e1b4, 0x13200003, 'style_get_gradient: beqz t9, return 0'),
    (0x659844, 0x10800075, 'image_manager_add: beqz a0 (the trampoline resumes here)'),
    (0x659cdc, 0x0411fed6, 'image_manager_lookup: bal image_manager_add (the first of the only two callers: a decoded image is added once, before it is cached)'),
    (0x659d50, 0x0411feb9, 'image_manager_lookup: bal image_manager_add (the second)'),
    (0x659894, 0x0320f809, 'image_manager_add: jalr tk_calloc: the manager copies the bitmap_t it is given (memcpy 0x48 at 0x6598b4), sharing its pixel buffer'),
    (0x6598b4, 0x0320f809, 'image_manager_add: jalr memcpy(copy, bitmap_t, 0x48)'),
    (0x65a1f4, 0x03200008, 'image_manager_unload_all: jr darray_clear (times are not looked at)'),
)
SONGS_PINS = (   # (address, stock word, what it proves): prologues are `lui $gp, hi; addiu $gp, $gp, lo; addu $gp, $gp, $t9`
    (0x4dac1c, 0x3c1c0053, 'select_recordinit prologue'), (0x4dac20, 0x279cd934, 'select_recordinit prologue'), (0x4dac24, 0x0399e021, 'select_recordinit prologue'),
    (0x4dac28, 0x0480001b, 'select_recordinit: bltz a0 (a negative count does nothing)'),
    (0x4dac0c, 0x8f82ac54, 'clear_selectrecord: lw v0, GOT 0xa08d00 (SEL_VEC: the selection vector\'s pointer)'), (0x4dac18, 0x8c440000, 'clear_selectrecord: a0 = *SEL_VEC, vector_clear(a0)'),
    (0x4daca0, 0x3c1c0053, 'set_selectindex prologue'), (0x4daca4, 0x279cd8b0, 'set_selectindex prologue'), (0x4daca8, 0x0399e021, 'set_selectindex prologue'),
    (0x4e1c74, 0x3c1c0052, 'batch_delete_file prologue'), (0x4e1c78, 0x279c68dc, 'batch_delete_file prologue'), (0x4e1c7c, 0x0399e021, 'batch_delete_file prologue'),
    (0x4e1c84, 0x3402f00c, 'batch_delete_file: class < 0xf00c (the jump tables\' range)'),
    (0x4d20b4, 0x3c1c0053, 'navigator_to prologue'), (0x4d20c4, 0x1000ffed, 'navigator_to: b navigator_to_with_context (0x4d207c)'), (0x4d20c8, 0x00002825, 'navigator_to: with a1 = 0 (the delay slot)'),
    (0x528c4c, 0x3c1c004e, 'the Songs page\'s search click handler prologue'), (0x528c5c, 0x8f848020, 'search handler: lw a0, GOT page'),
    (0x528c70, 0x2484e2ec, 'search handler: a0 = "search_page" (navigator_to("search_page"), no context, nothing set first)'),
    (0x528bf4, 0x3c1c004e, 'the Songs page\'s sort click handler prologue'), (0x528c48, 0x2484e280, 'sort handler: a0 = "dialog/sortselect_dialog" (navigator_to, no context)'),
    (0x47d7b8, 0x24c6ec0c, 'sortselect row handler 0x47d724: a2 = "SORTSELECT"'), (0x47d7bc, 0x24a58810, 'sortselect row handler: a1 = "SYSSET"'),
    (0x47d7c0, 0x8c640000, 'sortselect row handler: a0 = sortMenu[i] (0x980e00: 0 1 2 3 4)'), (0x47d7c4, 0x0320f809, 'sortselect row handler: jalr write_int_config'),
    (0x47d7c8, 0xae640000, 'sortselect row handler: sw a0, (s3) in the delay slot: sort_flag (0xa0a0f4) = the choice'),
    (0x4da5d0, 0x3c1c0053, 'is_playing prologue'), (0x4da5d4, 0x279cdf80, 'is_playing prologue'), (0x4da5d8, 0x0399e021, 'is_playing prologue'),
    (0x5267f0, 0x8c460008, 'album row builder 0x526700: a2 = record + 8 (the file name), the 3rd argument of is_playing'), (0x5267f4, 0x8c47000c, 'album row builder: a3 = record + 0xc (the url)'),
    (0x5267f8, 0x8c450048, 'album row builder: a1 = record + 0x48 (the CUE start)'), (0x5267fc, 0x8f82ac04, 'album row builder: v0 = &g_class_type (GOT 0x981160)'),
    (0x526804, 0x0320f809, 'album row builder: jalr is_playing'), (0x526808, 0x8c440000, 'album row builder: a0 = g_class_type (the delay slot)'),
    # The Queue page (patch/queuepage.c): the queue drawer the Now Playing queue button opens (handler 0x53cd4c: navigator_to("dialog/playqueue_dialog")), its row marker and its row handler
    (0x53cd78, 0x0320f809, 'queue button handler 0x53cd4c: jalr navigator_to'), (0x53cd7c, 0x2484e47c, 'queue button handler: a0 = "dialog/playqueue_dialog" (the delay slot)'),
    (0x47a624, 0x2602fffe, 'row handler 0x47a570: a stream while offline: the play type s0 - 2 < 2 ...'), (0x47a628, 0x2c420002, '... (types 2, 3)'),
    (0x47a630, 0x2602ff10, '... or s0 - 0xf0 < 2'), (0x47a634, 0x2c420002, '... (types 0xf0, 0xf1: the message, no play)'),
    (0x47a6d4, 0x8f99aa94, 'row handler: t9 = start_playqueue'), (0x47a6d8, 0x0320f809, 'row handler: jalr start_playqueue'), (0x47a6dc, 0x02402025, 'row handler: a0 = the row (move a0, s2)'),
    (0x53b488, 0x3c1c004d, 'Now Playing mode button picture prologue'), (0x53b48c, 0x279cd0c8, 'mode button picture prologue'), (0x53b490, 0x0399e021, 'mode button picture prologue'),
    (0x53b4a8, 0x24a56578, 'mode button picture: a1 = "btn_playmode"'), (0x53b4cc, 0x0320f809, 'mode button picture: jalr mclGetPlayMode'),
    (0x53d27c, 0x0411f882, 'mode button click handler 0x53d1fc: bal 0x53b488 (after mclSetPlayMode and write_int_config)'), (0x53d280, 0x02202025, 'mode button click handler: a0 = the handler\'s own a0 (move a0, s1)'),
    (0x4e4c00, 0x3c1c0052, 'start_playqueue prologue'), (0x4e4c04, 0x279c3950, 'start_playqueue prologue'), (0x4e4c08, 0x0399e021, 'start_playqueue prologue'),
    (0x5d601c, 0x3c1c0043, 'mclGetPlayType prologue'), (0x5d6020, 0x279c2534, 'mclGetPlayType prologue'), (0x5d6024, 0x0399e021, 'mclGetPlayType prologue'),
    (0x5d6034, 0x3c1c0043, 'mclGetPlayPos prologue'), (0x5d6038, 0x279c251c, 'mclGetPlayPos prologue'), (0x5d603c, 0x0399e021, 'mclGetPlayPos prologue'),
    (0x526844, 0x8e220048, 'album row builder: a track whose CUE start (+0x48) ...'), (0x526848, 0x1c400004, '... is > 0 shows its file name (bgtz)'),
    (0x526850, 0x8e22004c, 'album row builder: or whose CUE end (+0x4c)'), (0x526854, 0x1840001f, '... is > 0 (blez to the title path 0x5268d4: record + 0x10, else the file name)'),
    # the stSongInfo layout (patch/offsets.inc REC_SIZE, REC_CLASS, REC_TRACK, REC_DISC): loadSongList is a wrapper of the list copier 0x4d6b90 (class in a3), whose local record is sp + 0x18
    (0x4d6bb8, 0x27be0018, 'list copier 0x4d6b90: fp = the local record (sp + 0x18)'), (0x4d6cfc, 0x24060058, 'list copier: memset(local, 0, 0x58) (REC_SIZE)'), (0x4d6ff4, 0xafb10050, 'list copier: sw the class argument (s1) at sp + 0x50 = record + 0x38 (REC_CLASS)'),
    (0x4d6ffc, 0x8e02003c, 'list copier: lw the source track (+0x3c) ...'), (0x4d7000, 0xafa20054, '... into sp + 0x54 = record + 0x3c (REC_TRACK)'),
    (0x4dfd7c, 0x8c530038, 'refresh_playqueue: the first queue record\'s class at +0x38 (REC_CLASS)'), (0x4e9c44, 0x24060058, 'the song row callback 0x4e9bf8: memset(local, 0, 0x58) (REC_SIZE)'),
)
IPOD_PINS = (   # (address, stock word, what it proves)
    (0x4ccf50, 0x3c1c0054, 'prev_quick_click prologue'), (0x4ccf54, 0x279cb600, 'prev_quick_click prologue'), (0x4ccf58, 0x0399e021, 'prev_quick_click prologue'),
    (0x4ccf7c, 0x8c850008, 'prev_quick_click: lw a1, 8(a0): the event time (as next_quick_click @0x4cd1cc)'),
    (0x4ccf98, 0x284203e8, 'prev_quick_click: slti v0, v0, 1000: the 1 s guard'),
    (0x4ef160, 0x3c1c0052, 'loadAlbumdetailList prologue'), (0x4ef164, 0x279c93f0, 'loadAlbumdetailList prologue'), (0x4ef168, 0x0399e021, 'loadAlbumdetailList prologue'),
    (0x4ef170, 0x3402f003, 'loadAlbumdetailList: class 0xf003 (the Albums list)'), (0x4ef180, 0x00a08825, 'loadAlbumdetailList: s1 = a1 (or s1, a1, zero), the album record'),
    (0x4ef194, 0x8e220000, 'loadAlbumdetailList: lw v0, (s1): the record id'),
    (0x667a40, 0x3c1c003a, 'timer_modify prologue'), (0x667a44, 0x279c0b10, 'timer_modify prologue'), (0x667a48, 0x0399e021, 'timer_modify prologue'),
    (0x667a9c, 0xae110040, 'timer_modify: sw s1, 0x40(s0): the timer\'s duration'),
    (0x5d50a0, 0x3c1c0043, 'mclSetSeek prologue'), (0x5d50a4, 0x279c34b0, 'mclSetSeek prologue'), (0x5d50a8, 0x0399e021, 'mclSetSeek prologue'),
    (0x5d50c8, 0x9042f2fd, 'mclSetSeek: lbu v0, -0x5476(v0): the hciplayer connected flag (0: returns -1)'),
    (0x5d50e8, 0x24a5ad94, 'mclSetSeek: addiu a1, a1, 0x64e8: the "{mcl-seek\\%d}" format @0x75ad94'),
    (0x5d512c, 0x0320f809, 'mclSetSeek: jalr send'),
)
WIFIHUB_SITE = 0x4b1ec0   # the Wi-Fi row of the All System Settings hub: its jalr navigator_to("systemset/wifi_page") becomes jal wifi_hub_open (patch/wifipage.c, docs/modules/payload.md hook 21)
BTHUB_SITE = 0x4b1e88   # the Bluetooth row of the All System Settings hub: its jalr navigator_to("systemset/bluetooth_page") becomes jal bt_hub_open (patch/btpage.c, docs/modules/payload.md hook 32)
# The stock Tidal > Search page's T9 (patch/tidalkb.c, docs/modules/tidalkb.md, payload hook 27): the bind callback 0x4c24cc of tidal_tidal_serach_page_init calls edit_set_focus(search_edit, 1) at 0x4c2618
# (lw t9 GOT @0x4c2610, a1 = 1 @0x4c2614, delay slot move a0, s0 @0x4c261c); that jalr becomes jal tidal_kb_focus. Stock's search routine 0x4c4a2c (called by the IM action handler 0x4c4c7c with the window's widget) is
# called by the payload with the edit. Stock facts the design stands on are pinned too: widget_dispatch running the emitter unless on_event answers RET_STOP (a view has no on_event), the list_item's click, and the history row click writing the keyword into search_edit.
TIDALKB_SITE = 0x4c2618
TIDALKB_PINS = (   # (address, stock word, what it proves)
    (0x4c24cc, 0x3c1c0054, 'Tidal search bind callback prologue'), (0x4c24d0, 0x279c6084, 'Tidal search bind callback prologue'), (0x4c24d4, 0x0399e021, 'Tidal search bind callback prologue'),
    (0x4c250c, 0x00a08025, 'bind callback: move s0, a1 (the widget)'), (0x4c2600, 0x24a5ae50, 'bind callback: a1 = "search_edit" (strcmp)'), (0x4c2608, 0x14400051, 'bind callback: bnez v0 (not search_edit: next widget)'),
    (0x4c2610, 0x8f99a8a0, 'bind callback: lw t9, GOT edit_set_focus'), (0x4c2614, 0x24050001, 'bind callback: a1 = 1'), (TIDALKB_SITE, 0x0320f809, 'bind callback: jalr edit_set_focus'),
    (0x4c261c, 0x02002025, 'its delay slot: move a0, s0 (the edit)'), (0x4c2620, 0x2405013c, 'bind callback: a1 = 0x13c (IM action) for the widget_on that follows'), (0x4c263c, 0x24c64c7c, 'bind callback: a2 = 0x4c4c7c (the action handler)'),
    (0x4c4a2c, 0x3c1c0054, 'Tidal search routine prologue'), (0x4c4a30, 0x279c3b24, 'Tidal search routine prologue'), (0x4c4a34, 0x0399e021, 'Tidal search routine prologue'),
    (0x4c4cec, 0x0411ff4f, 'action handler 0x4c4c7c: bal 0x4c4a2c(window widget, event)'), (0x4c4cf0, 0x02202025, 'its delay slot: move a0, s1 (the page, not the event)'),
    (0x62e3dc, 0x3c1c003e, 'edit_set_focus prologue'), (0x62e3e0, 0x279ca174, 'edit_set_focus prologue'), (0x62e3e4, 0x0399e021, 'edit_set_focus prologue'),
    # re-search: the tab buttons reset a result struct before 0x4c2910 (tab word 0xa08868, limit 0x32 at +4, deque_clear of *(+0xc), offset 0 at +8, scroll 0xa08860 = 0); 0x4c2910 picks the struct by the tab
    # (0 tracks 0xa149d4 / thread 0x520d18, 1 artists 0xa149c4 / 0x5221d0, 2 albums 0xa149b4 / 0x520eec, the offset passed as the thread argument); the parse pushes onto *(tracks + 0xc); the timer restores 0xa08860
    (0x4c2e18, 0xac408868, 'btn_track 0x4c2de4: tab = 0'), (0x4c2e28, 0x8f82b11c, 'btn_track: GOT tracks struct 0xa149d4'), (0x4c2e2c, 0x24030032, 'btn_track: limit 0x32'),
    (0x4c2e34, 0x8c44000c, 'btn_track: a0 = *(tracks + 0xc)'), (0x4c2e38, 0xac430004, 'btn_track: limit at +4'), (0x4c2e3c, 0x0320f809, 'btn_track: jalr deque_clear'), (0x4c2e40, 0xac400008, 'btn_track: offset 0 at +8'),
    (0x4c2e58, 0x0411fead, 'btn_track: bal 0x4c2910'), (0x4c2e5c, 0xac408860, 'btn_track: scroll offset 0xa08860 = 0 (delay slot)'),
    (0x4c2d04, 0x8f82b114, 'btn_album 0x4c2cbc: GOT albums struct 0xa149b4'), (0x4c2d08, 0x24030032, 'btn_album: limit 0x32'), (0x4c2d14, 0xac430004, 'btn_album: limit at +4'),
    (0x4c2d18, 0x0320f809, 'btn_album: jalr deque_clear'), (0x4c2d1c, 0xac400008, 'btn_album: offset 0'), (0x4c2d34, 0x0411fef6, 'btn_album: bal 0x4c2910'), (0x4c2d38, 0xac408860, 'btn_album: scroll 0'),
    (0x4c2d98, 0x8f82b124, 'btn_artist 0x4c2d50: GOT artists struct 0xa149c4'), (0x4c2da8, 0xac430004, 'btn_artist: limit at +4'), (0x4c2dac, 0x0320f809, 'btn_artist: jalr deque_clear'),
    (0x4c2db0, 0xac400008, 'btn_artist: offset 0'), (0x4c2dc8, 0x0411fed1, 'btn_artist: bal 0x4c2910'), (0x4c2dcc, 0xac408860, 'btn_artist: scroll 0'),
    (0x4c29c4, 0x8c428868, 'search 0x4c2910: lw tab 0xa08868'), (0x4c29c8, 0x14400015, 'search: tab != 0 -> other tabs'), (0x4c29d0, 0x8f82b11c, 'search: tab 0 = tracks struct 0xa149d4'),
    (0x4c29d4, 0x8f86b120, 'search: tab 0 thread 0x520d18'), (0x4c29d8, 0x8c470008, 'search: thread argument = the struct offset (+8)'),
    (0x4c2a28, 0x8f82b124, 'search: tab 1 = artists struct 0xa149c4'), (0x4c2a2c, 0x8f86b128, 'search: tab 1 thread 0x5221d0'), (0x4c2a40, 0x8f82b114, 'search: tab 2 = albums struct 0xa149b4'), (0x4c2a44, 0x8f86b118, 'search: tab 2 thread 0x520eec'),
    (0x521c98, 0x8f82b11c, 'parseTidalSearchTracksJson: GOT tracks struct'), (0x521ca4, 0x0320f809, 'parse: jalr _deque_push_back'), (0x521ca8, 0x8c44000c, 'parse: a0 = *(tracks + 0xc) (delay slot)'),
    (0x4c4430, 0x8c428868, 'result timer 0x4c43ac: lw tab'), (0x4c4468, 0x8c668860, 'result timer: scroll_view_set_offset with 0xa08860 (delay slot lw a2)'),
    # the tap: the field is the bar's child and a view has no on_event (vtable slot 0x94 is NULL: widget_dispatch goes on to the emitter), so the touch reaches the list_item holding the bar, which sends
    # EVT_CLICK (list_item_on_event 0x60fd80, pointer up case: no drag and pressed -> event_init 0x10c, widget_dispatch on itself); widget_on_pointer_down 0x67546c runs the parent's widget_dispatch after the child
    # unless the child answered RET_STOP
    (0x60ff58, 0x9222007c, 'list_item pointer up: lbu v0, 0x7c(s1): the dragged flag'), (0x60ff68, 0x1040001a, 'list_item pointer up: beqz pressed (0x7d): no click'),
    (0x60ff8c, 0x2405010c, 'list_item pointer up: event_init type 0x10c (EVT_CLICK)'), (0x60ffcc, 0x0320f809, 'list_item pointer up: widget_dispatch of the click on the list_item itself'),
    (0x67553c, 0x1051003b, 'widget_on_pointer_down: a child answering RET_STOP skips the parent'), (0x67554c, 0x0411eede, 'widget_on_pointer_down: bal widget_dispatch (the parent, after its children)'),
    (0x675b9c, 0x14530014, 'widget_on_pointer_up: a child answering RET_STOP skips the parent'), (0x675bfc, 0x0411f209, 'widget_on_pointer_up: bal 0x672424 (widget_dispatch, then the vtable pointer-up slot; the parent, after its children)'),
    (0x678a24, 0x8c90004c, 'widget_find_target_default: lw s0, 0x4c(a0): a grabbed child is the target'),
    (0x67112c, 0x8c590094, 'widget_dispatch: lw t9, 0x94(v0): the vtable on_event'), (0x671130, 0x1320001e, 'widget_dispatch: no on_event (a view) -> straight to the emitter'),
    (0x4c27e4, 0x3c1c0054, 'Tidal search page state routine (win, 1): hides the history, shows the results, writes the keyword into search_edit'), (0x4c346c, 0x0411fcdd, 'history row click: bal 0x4c27e4 after copying the row into the keyword buffer'),
    # the navbar's Search button: the page init creates it (button_create(navbar, x 0x111, y 0, w 0x2f, h 0x32), the last child of the navbar when the widget_foreach that runs the hook starts) and binds EVT_CLICK 0x10c -> 0x4c4a2c with the
    # window as context; the emitter runs the newest handler first and RET_STOP ends the dispatch (payload tk_on_search_btn)
    (0x4c4d60, 0x8f99ab68, 'page init: lw t9, GOT button_create'), (0x4c4d64, 0x24020032, 'page init: button h = 0x32 (stack arg)'), (0x4c4d68, 0x2407002f, 'page init: button w = 0x2f'), (0x4c4d6c, 0x00003025, 'page init: button y = 0'),
    (0x4c4d74, 0x0320f809, 'page init: jalr button_create'), (0x4c4d78, 0x24050111, 'page init: button x = 0x111 (delay slot)'), (0x4c4d98, 0x2405010c, 'page init: widget_on(button, EVT_CLICK 0x10c, ...)'),
    (0x4c4da0, 0x02003825, 'page init: a3 = the window (the context)'), (0x4c4db0, 0x0320f809, 'page init: jalr widget_on'), (0x4c4db4, 0x24c64a2c, 'page init: a2 = 0x4c4a2c (the stock search; delay slot)'),
    (0x4c4eb4, 0x0320f809, 'page init: jalr widget_foreach (the hook runs inside; nothing is added to the navbar between the button and here)'),
    (0x6f870c, 0x2402000b, 'emitter_dispatch: RET_STOP (11) ends the dispatch'),
    (0x6f886c, 0xac430020, 'emitter_on_with_tag: new->next = emitter->items'), (0x6f8870, 0xae020000, 'emitter_on_with_tag: emitter->items = new (a handler goes to the head: the newest runs first)'),
    (0x671138, 0x0320f809, 'widget_dispatch: jalr the vtable on_event'), (0x671148, 0x2402000b, 'widget_dispatch: v0 = 0xb (RET_STOP)'), (0x67114c, 0x1202000d, 'widget_dispatch: on_event == RET_STOP skips the emitter'),
)
SETTINGS_PINS = (   # (address, stock word, what it proves)
    # the stock pages: each is a plain navigator_to of the name (the string load is the word before the call's delay slot or the shared call), nothing else set first
    # the Wi-Fi hub row's thunk @0x4b1ea0 (payload hook 21): its jalr navigator_to @0x4b1ec0 becomes jal wifi_hub_open; the thunk's prologue, GOT loads, delay slot and return value are stock's
    (0x4b1ea0, 0x3c1c0055, 'the Wi-Fi hub row thunk prologue'), (0x4b1ea4, 0x279c66b0, 'the Wi-Fi hub row thunk prologue'), (0x4b1ea8, 0x0399e021, 'the Wi-Fi hub row thunk prologue'),
    (0x4b1eb0, 0x8f848020, 'the Wi-Fi hub row: lw a0, GOT page 0x750000'), (0x4b1eb4, 0x8f99a700, 'the Wi-Fi hub row: lw t9, GOT navigator_to'),
    (WIFIHUB_SITE, 0x0320f809, 'the Wi-Fi hub row (0x4b1ea0): jalr navigator_to'), (0x4b1ec4, 0x2484d29c, 'its delay slot: a0 = "systemset/wifi_page"'), (0x4b1ec8, 0x00001025, 'the Wi-Fi hub row: move v0, zero (the result is not used)'),
    # the Bluetooth hub row's thunk @0x4b1e68 (payload hook 32): its jalr navigator_to @0x4b1e88 becomes jal bt_hub_open; the thunk's prologue, GOT loads, delay slot and return value are stock's
    (0x4b1e68, 0x3c1c0055, 'the Bluetooth hub row thunk prologue'), (0x4b1e6c, 0x279c66e8, 'the Bluetooth hub row thunk prologue'), (0x4b1e70, 0x0399e021, 'the Bluetooth hub row thunk prologue'),
    (0x4b1e78, 0x8f848020, 'the Bluetooth hub row: lw a0, GOT page 0x750000'), (0x4b1e7c, 0x8f99a700, 'the Bluetooth hub row: lw t9, GOT navigator_to'),
    (BTHUB_SITE, 0x0320f809, 'the Bluetooth hub row (0x4b1e68): jalr navigator_to'), (0x4b1e8c, 0x2484d280, 'its delay slot: a0 = "systemset/bluetooth_page"'), (0x4b1e90, 0x00001025, 'the Bluetooth hub row: move v0, zero (the result is not used)'),
    (0x4ae290, 0x0320f809, 'the Settings rows\' shared call: jalr navigator_to'), (0x4ae4d4, 0x2484ce34, 'Settings row 3: a0 = "systemset/display_page" (our Display page takes its place)'),
    # About: the stock page's values (the widget walk's callback inside what the symbol table calls on_sn_qrcode_onclick, @0x4a1ca0..0x4a216c; the init 0x4a216c-): the model and firmware version literals, the card
    # numbers (access /tmp/mmc_add, then getDiskMemoryInfo("/mnt/mmc", &cap 0xa08584, &rem 0xa08580)), the serial number and the Wi-Fi MAC strings, the IP address
    (0x4a1ebc, 0x2442ba98, 'about row 0: v0 = "Shanling M1 Plus" (the model literal)'), (0x4a1f2c, 0x2442babc, 'about row 1: v0 = "V2.3" (the firmware version literal)'),
    (0x74ba98, 0x6e616853, 'the model literal reads "Shan.." (Shanling M1 Plus)'), (0x74babc, 0x332e3256, 'the version literal reads "V2.3"'),
    (0x4a1f74, 0xc4408584, 'about row 2: lwc1 f0, 0x3e74(v0): the card capacity'), (0x4a2094, 0xc4408580, 'about row 4: lwc1 f0, 0x3e70(v0): the card free space'),
    (0x4a21b4, 0x2484bb24, 'about init: a0 = "/tmp/mmc_add" (access: the card is in)'), (0x4a21dc, 0x24848ea0, 'about init: a0 = "/mnt/mmc" (getDiskMemoryInfo)'),
    (0x4a21d8, 0x0320f809, 'about init: jalr getDiskMemoryInfo'), (0x4a21d4, 0x26258584, 'about init: a1 = &capacity (s1 + 0x3e74)'), (0x4a21cc, 0x26468580, 'about init: a2 = &free space (s2 + 0x3e70)'),
    (0x4a213c, 0x0320f809, 'about row 6: jalr networkGetConnectStatus'), (0x4a2154, 0x0320f809, 'about row 6: jalr networkGetIPAddr(0, buf), only while it says connected'),
    # EQ: the on/off byte and the preset's name (the toggle handler 0x49e1b0 and the name lookup)
    (0x49e1d4, 0x24c6b458, 'eq switch: a2 = "EQFLAG"'), (0x49e1dc, 0x24a58534, 'eq switch: a1 = "PLAYSET"'), (0x49e1e8, 0x90620000, 'eq switch: lbu v0, (v1): equalizer_flag'),
    (0x49e1ec, 0x38440001, 'eq switch: xori a0, v0, 1: the flag flipped, saved by write_int_config, stored back'),
    (0x49e54c, 0x3c1c0057, 'get_equalizer_preset_name prologue'), (0x49e550, 0x279ca004, 'get_equalizer_preset_name prologue'), (0x49e554, 0x0399e021, 'get_equalizer_preset_name prologue'),
    (0x49e558, 0x2c83000c, 'get_equalizer_preset_name: sltiu v1, a0, 12: a preset 0..11, else it returns 0'),
)
FONT_PINS = (   # (address, stock word, what it proves): the stb font layout patch/offsets.inc FONT_* names
    (0x683114, 0x240500d4, 'font_stb_create_ex: tk_calloc(1, 0xd4): the font object'),
    (0x683148, 0xafc20020, 'font_stb_create_ex: sw match (0x6814d4) @+0x20'), (0x683160, 0xafc20024, 'font_stb_create_ex: sw get_glyph (0x684428) @+0x24'),
    (0x683230, 0xafd7003c, 'font_stb_create_ex: sw s7 @+0x3c: stbtt_fontinfo data'), (0x683238, 0xafd60040, 'font_stb_create_ex: sw s6 @+0x40: fontstart'),
    (0x68394c, 0x02a21021, 'stbtt_InitFont: addu v0, s5, v0: cmap + the record\'s subtable offset'),
    (0x683958, 0xafc20064, 'stbtt_InitFont: sw v0 @+0x64: index_map (the last record of platform 0 or 3/1, 3/10 wins)'),
    (0x6805c0, 0x8c870004, 'stbtt_FindGlyphIndex: lw a3, 4(a0): data, read on every lookup'),
    (0x6805c4, 0x8c88002c, 'stbtt_FindGlyphIndex: lw t0, 0x2c(a0): index_map (fontinfo +0x2c = font +0x64), read on every lookup'),
    (0x684500, 0x02c02025, 'font_stb_get_glyph: move a0, s6: the fontinfo it looks glyphs up in'),
    (0x65cb70, 0x26120003, 'locale_info_reload: addiu s2, s0, 3: the language at +3'), (0x65cb78, 0xafb00010, 'locale_info_reload: the country at +0, the second %s'),
    (0x65cc7c, 0x24050122, 'locale_info_change: EVT_LOCALE_CHANGED 0x122'), (0x65cdc8, 0x24050122, 'locale_info_on: emitter_on with 0x122'),
    (0x6716bc, 0x2405014a, 'widget_set_theme: EVT_THEME_CHANGED 0x14a, dispatched on the window manager after font_manager_unload_all'),
    (0x74ee8c, 0x61666564, 'the stock font name "default" (main: system_info_set_default_font)'), (0x74ee90, 0x00746c75, '"default" (cont.)'),
)
GLYPH_CACHE_LOOKUP = 0x6a8404   # static in demo (no .dynsym entry, so not in FUNCTIONS): called by font_stb_get_glyph before it rasterizes
TEXTGAMMA_PINS = (   # (address, stock word, what it proves): the glyph path patch/textgamma.c wraps (docs/modules/fonts.md "Coverage gamma")
    (GLYPH_CACHE_LOOKUP, 0x3c1c0036, 'glyph_cache_lookup: lui gp, 0x36 (its first word; 0 on a hit)'),
    (0x6a8414, 0x1080000e, 'glyph_cache_lookup: beqz a0 (the cache)'),
    (0x6a8424, 0x8c670000, 'glyph_cache_lookup: lw a3, 0(v1): the cache\'s entry count, first word of the scan'),
    (0x6a83e8, 0xae12000c, 'glyph_cache_add: sw s2, 0xc(s0): the entry keeps the glyph\'s character (a miss is cached here)'),
    (0x6844d8, 0x264200b4, 'font_stb_get_glyph: addiu v0, s2, 0xb4: the glyph cache at font +0xb4 (FONT_CACHE)'),
    (0x684658, 0x924200d0, 'font_stb_get_glyph: lbu v0, 0xd0(s2): the mono flag at font +0xd0 (FONT_MONO)'),
    (0x6845cc, 0xa200000a, 'font_stb_get_glyph: sb zero, 0xa(s0): the glyph format 0 = 8-bit alpha (GLYPH_FORMAT)'),
    (0x68460c, 0xa2030004, 'font_stb_get_glyph: sb v1, 4(s0): the glyph w (GLYPH_W), from 0x8c(sp)'),
    (0x684624, 0xa2030006, 'font_stb_get_glyph: sb v1, 6(s0): the glyph h (GLYPH_H), from 0x90(sp)'),
    (0x684a64, 0x70432002, 'font_stb_get_glyph: mul a0, v0, v1: the bitmap is w * h bytes, stride w (tk_alloc at 0x684a68)'),
    (0x6847e0, 0x10400253, 'font_stb_get_glyph: beqz v0 after glyph_cache_add: 0 is success; the out copy keeps the bitmap pointer (GLYPH_DATA)'),
)
ID3_SITE = 0x4e07b8   # get_id3info's jalr strcpy of the parsed path, replaced by jal pc_id3_path (docs/modules/podcasts.md); q2-pod's ID3_PATH is the same site in its demo
PODCAST_PINS = (   # (address, stock word, what it proves)
    (0x4e0db0, 0x3c1c0052, 'seek_time prologue'), (0x4e0db4, 0x279c77a0, 'seek_time prologue'), (0x4e0db8, 0x0399e021, 'seek_time prologue'),
    (0x4e0dcc, 0x00808025, 'seek_time: move s0, a0: the target in seconds'),
    (0x4e0e5c, 0x8c440048, 'seek_time: lw a0, 0x48(v0): the playing record\'s CUE start'),
    (0x4e0e68, 0x02048021, 'seek_time: addu s0, s0, a0 (delay slot): target + CUE start'),
    (0x4e0e74, 0x0320f809, 'seek_time: jalr mclSetSeek'),
    (0x5d51e0, 0x3c1c0043, 'mclSetPlaySpeed prologue'), (0x5d51e4, 0x279c3370, 'mclSetPlaySpeed prologue'), (0x5d51e8, 0x0399e021, 'mclSetPlaySpeed prologue'),
    (0x4e05c4, 0x3c1c0052, 'get_id3info prologue'), (0x4e05c8, 0x279c7f8c, 'get_id3info prologue'), (0x4e05cc, 0x0399e021, 'get_id3info prologue'),
    (0x4e0864, 0x26250404, 'get_id3info: addiu a1, s1, 0x404: toolsGetMusicInfo(0, id3 + 0x404, path) fills album / artist / title from the tags'),
    (0x4e086c, 0x0320f809, 'get_id3info: jalr toolsGetMusicInfo'),
    (0x4e07ac, 0x8f99f384, 'get_id3info: lw t9, GOT strcpy (the call site the tag hook replaces)'), (0x4e07b0, 0x8f84aa5c, 'get_id3info: lw a0, GOT playsong_id3info'),
    (0x4e07b4, 0xae220400, 'get_id3info: sw v0, 0x400(s1): the CUE start into the struct'), (ID3_SITE, 0x0320f809, 'get_id3info: jalr strcpy(info, path): every fresh parse passes it, after toolsGetMusicInfo and the fallbacks of the fields'),
    (0x4e07bc, 0x8e05000c, 'get_id3info: lw a1, 0xc(s0) (delay slot): the record\'s path; s0 = the record, s1 = the struct'), (0x4e07c4, 0x8f99f58c, 'get_id3info: lw t9, GOT memset: song_name / song_artist are built after the site'),
    (0x4e07e0, 0x82220684, 'get_id3info: lb v0, 0x684(s1): an empty title takes the file name'), (0x4e0818, 0x82220504, 'get_id3info: lb v0, 0x504(s1): an empty artist takes "Unknown"'),
    (0x5d51f4, 0x00803025, 'mclSetPlaySpeed: move a2, a0: the mode is the %d of "{mcl-playspeed\\%d}"'),
    # reset_poweroptions_timer(a0, a1, a2) 0x4d816c (Podcast downloads keep the device awake with (1, 1, 0)): a0 -> setstandby_time (standby), a1 -> setsavepower_time (auto power-off), a2 -> setlight_time (the screen's light)
    (0x4d816c, 0x3c1c0053, 'reset_poweroptions_timer prologue'), (0x4d8170, 0x279c03e4, 'reset_poweroptions_timer prologue'), (0x4d8174, 0x0399e021, 'reset_poweroptions_timer prologue'),
    (0x4d8184, 0x00c08025, 'reset_poweroptions_timer: move s0, a2 (the screen argument)'), (0x4d818c, 0x00a08825, 'reset_poweroptions_timer: move s1, a1 (the auto power-off argument)'),
    (0x4d8190, 0x10800008, 'reset_poweroptions_timer: beqz a0: the standby countdown is set again only for a non-zero first argument'),
    (0x4d81a0, 0x0411ffe0, 'reset_poweroptions_timer: bal setstandby_time 0x4d8124'),
    (0x4d81b4, 0x12200007, 'reset_poweroptions_timer: beqz s1: auto power-off only for a non-zero second argument'),
    (0x4d81c0, 0x0411ffdc, 'reset_poweroptions_timer: bal setsavepower_time 0x4d8134'),
    (0x4d81d4, 0x12000009, 'reset_poweroptions_timer: beqz s0: the screen light only for a non-zero third argument'),
    (0x4d81e4, 0x0411ffc1, 'reset_poweroptions_timer: bal setlight_time 0x4d80ec'),
)
PINYIN_PINS = (   # (address, stock word, what it proves)
    (0x5c8e00, 0x3c1c0044, 'im_open_decoder prologue'), (0x5c8e04, 0x279cf750, 'im_open_decoder prologue'), (0x5c8e08, 0x0399e021, 'im_open_decoder prologue'),
    (0x5c8fe4, 0x3c1c0044, 'im_close_decoder prologue'), (0x5c8fe8, 0x279cf56c, 'im_close_decoder prologue'), (0x5c8fec, 0x0399e021, 'im_close_decoder prologue'),
    (0x5c90bc, 0x3c1c0044, 'im_search prologue'), (0x5c90c0, 0x279cf494, 'im_search prologue'), (0x5c90c4, 0x0399e021, 'im_search prologue'),
    (0x5c9198, 0x3c1c0044, 'im_reset_search prologue'), (0x5c919c, 0x279cf3b8, 'im_reset_search prologue'), (0x5c91a0, 0x0399e021, 'im_reset_search prologue'),
    (0x5c9204, 0x3c1c0044, 'im_get_candidate prologue'), (0x5c9208, 0x279cf34c, 'im_get_candidate prologue'), (0x5c920c, 0x0399e021, 'im_get_candidate prologue'),
    (0x5c92d4, 0x3c1c0044, 'im_get_fixed_len prologue'), (0x5c92d8, 0x279cf27c, 'im_get_fixed_len prologue'), (0x5c92dc, 0x0399e021, 'im_get_fixed_len prologue'),
    (0x5c923c, 0x3c1c0044, 'im_get_spl_start_pos prologue'), (0x5c9240, 0x279cf314, 'im_get_spl_start_pos prologue'), (0x5c9244, 0x0399e021, 'im_get_spl_start_pos prologue'),
    (0x5c9270, 0x3c1c0044, 'im_choose prologue'), (0x5c9274, 0x279cf2e0, 'im_choose prologue'), (0x5c9278, 0x0399e021, 'im_choose prologue'),
    (0x5c82e4, 0x3c1c0044, 'MatrixSearch::get_predicts prologue'), (0x5c82e8, 0x279c026c, 'MatrixSearch::get_predicts prologue'), (0x5c82ec, 0x0399e021, 'MatrixSearch::get_predicts prologue'),
    (0x5c1a84, 0x3c1c0044, 'DictList::get_splids_for_hanzi prologue'), (0x5c1a88, 0x279c6acc, 'DictList::get_splids_for_hanzi prologue'), (0x5c1a8c, 0x0399e021, 'DictList::get_splids_for_hanzi prologue'),
    (0x5c1c54, 0x3c1c0044, 'DictList::get_lemma_id prologue'), (0x5c1c58, 0x279c68fc, 'DictList::get_lemma_id prologue'), (0x5c1c5c, 0x0399e021, 'DictList::get_lemma_id prologue'),
    (0x5cacdc, 0x3c1c0044, 'SpellingTrie::get_spelling_str prologue'), (0x5cace0, 0x279cd874, 'SpellingTrie::get_spelling_str prologue'), (0x5cace4, 0x0399e021, 'SpellingTrie::get_spelling_str prologue'),
    (0xa04ab8, 0x00a0eac0, 'GOT word of the engine pointer: the global MatrixSearch* at 0xa0eac0 every im_* function loads'),
    (0x5c8e34, 0x8c440000, 'im_open_decoder: lw a0, (v0): an existing object is destroyed before the new one'), (0x5c9044, 0xae000000, 'im_close_decoder: sw zero, (s0): the pointer is cleared'),
    (0x5c71f0, 0x90860000, 'MatrixSearch::search: lbu a2, (a0): the first byte of the object is tested (inited_)'), (0x5c6bd8, 0x90820000, 'MatrixSearch::get_candidate: lbu v0, (a0): inited_'),
    (0x5c4b44, 0x90830000, 'MatrixSearch::get_candidate_num: lbu v1, (a0): inited_'),
    (0x5c4980, 0xa2020000, 'MatrixSearch::init: sb v0, (s0): inited_ = 1 once the system dictionary and the user dictionary step are done'),
    (0x5c4aa8, 0xa2020000, 'MatrixSearch::init_fd: sb v0, (s0): inited_ = 1'),
    (0x5c48b0, 0x14a0000a, 'MatrixSearch::init: bnez a1: a NULL system dictionary path fails'), (0x5c48dc, 0x10c0fff6, 'MatrixSearch::init: beqz a2: a NULL user dictionary path fails'),
)
JPEG_PINS = (   # (address, stock word, what it proves): the libjpeg 7 layout patch/pccover.c writes by offset, as stock's own decoder (0x5dfcc4) and encoder (0x5e1008) do, and the error exit it borrows
    (0x5de7d0, 0x3c1c0043, 'libjpeg error_exit prologue'), (0x5de7d4, 0x279c9d80, 'libjpeg error_exit prologue'), (0x5de7d8, 0x0399e021, 'libjpeg error_exit prologue'),
    (0x5de7ec, 0x8c900000, 'error_exit: lw s0, 0(a0): cinfo->err'), (0x5de7f0, 0x8e190008, 'error_exit: lw t9, 8(s0): err->output_message'),
    (0x5de804, 0x8f99f8f0, 'error_exit: lw t9, GOT longjmp'), (0x5de80c, 0x26040088, 'error_exit: addiu a0, s0, 0x88 (delay slot): longjmp(the jmp_buf that follows the 0x88 byte error manager, 1)'),
    (0x5dfdcc, 0x240601d8, 'decoder: jpeg_CreateDecompress structsize 0x1d8'), (0x5dfdd0, 0x24050046, 'decoder: jpeg_CreateDecompress version 70'),
    (0x5dfe40, 0xafa20048, 'decoder: scale_num = 1 at cinfo + 0x30 (cinfo at sp + 0x18)'), (0x5dfe50, 0xafa2004c, 'decoder: scale_denom at cinfo + 0x34'),
    (0x5dfe90, 0x8fb30088, 'decoder: lw output_width from cinfo + 0x70'), (0x5dfe94, 0x8fb6008c, 'decoder: lw output_height from cinfo + 0x74'),
    (0x5dfe54, 0x8fa2003c, 'decoder: lw v0, 0x3c(sp): num_components at cinfo + 0x24'),
    (0x5e1144, 0x240601a8, 'encoder: jpeg_CreateCompress structsize 0x1a8'), (0x5e1148, 0x24050046, 'encoder: jpeg_CreateCompress version 70'),
    (0x5e11cc, 0xafa20034, 'encoder: image_width at cinfo + 0x1c'), (0x5e11d8, 0xafa20038, 'encoder: image_height at cinfo + 0x20'),
    (0x5e11e0, 0xafa2003c, 'encoder: input_components at cinfo + 0x24'), (0x5e11f4, 0xafa20040, 'encoder: in_color_space at cinfo + 0x28'),
)
COVER_PINS = (   # (address, stock word, what it proves): stock's cover extraction as patch/covercache.c art_embedded / art_folder and patch/pccover.c pv_cover reproduce it (docs/modules/covercache.md "Cover resampling")
    (0x5e1200, 0x2405005a, 'the JPEG writer 0x5e1008: jpeg_set_quality(cinfo, 90, 1): CV_QUALITY'),
    (0x5eed4c, 0x3c060010, 'toolsGetAlbumCover: taglib_album_picture(track, dst, 0x100000, 0x600000): a2'), (0x5eed58, 0x3c070060, 'toolsGetAlbumCover: a3 = 0x600000'),
    (0x5eed70, 0x24030002, 'toolsGetAlbumCover: the result 2 (a JPEG) goes to the JPEG resize 0x5e1928'), (0x5eedf4, 0x24030001, 'toolsGetAlbumCover: the result 1 (a PNG) goes to the PNG resize 0x5e2e40'),
    (0x75c4c4, 0x706d742f, 'the string "/tmp/.tmp_picture" (libtag_c save_picturefile writes it, toolsGetAlbumCover reads and removes it)'), (0x75c4c8, 0x6d742e2f, '"/tmp/.tmp_picture"'),
    (0x75c4cc, 0x69705f70, '"/tmp/.tmp_picture"'), (0x75c4d0, 0x72757463, '"/tmp/.tmp_picture"'), (0x75c4d4, 0x00000065, '"/tmp/.tmp_picture"'),
    (0x5e1488, 0x2ac20003, 'the JPEG loader 0x5e12a8: under three output components (slti s6, 3) goes to the scaled decode'), (0x5e1490, 0x2a620401, 'the JPEG loader: a width over 1024 goes to the scaled decode'),
    (0x5e149c, 0x2a820401, 'the JPEG loader: a height over 1024 goes to the scaled decode'),
    (0x5e0df8, 0x2a020401, 'the PNG loader 0x5e0c5c: a width over 1024 is refused'), (0x5e0e04, 0x2a420401, 'the PNG loader: a height over 1024 is refused'),
    (0x5e1698, 0x24080008, 'the resize 0x5e15d8 after a refused full decode: t0 = 8'), (0x5e16b4, 0x28421001, 'the scale: the longer side up to 4096 keeps t0 = 1'), (0x5e16bc, 0x2464fc00, 'the scale: a0 = side - 1024'),
    (0x5e16c0, 0x2463f800, 'the scale: v1 = side - 2048'), (0x5e16c4, 0x24070004, 'the scale: 4'), (0x5e16c8, 0x2c630801, 'the scale: 2048..4096 takes 4'), (0x5e16d4, 0x24070002, 'the scale: 2'),
    (0x5e16d8, 0x2c840401, 'the scale: 1024..2048 takes 2'), (0x5e16dc, 0x0044380a, 'the scale: movz a3, v0, a0'),
    (0x5e171c, 0x0047182a, 'the fit: slt v1, width, height (a portrait goes to 0x5e1824)'), (0x5e1728, 0x0202182a, 'the landscape fit: slt v1, requested width, width'),
    (0x5e172c, 0x1060004a, 'the landscape fit: a width not over the request goes to 0x5e1858'), (0x5e1744, 0x46010043, 'the landscape fit: div.s f1 = width / requested width'),
    (0x5e1750, 0x46010003, 'the landscape fit: div.s f0 = height / f1'), (0x5e1754, 0x4600000d, 'the landscape fit: trunc.w.s'),
    (0x5e1824, 0x1060000c, 'the portrait fit: a height not over the request goes to 0x5e1858'), (0x5e1828, 0x0050182a, 'the portrait fit: slt v1, width, requested width (delay slot)'),
    (0x5e183c, 0x46010043, 'the portrait fit: div.s f1 = height / requested height'), (0x5e1848, 0x46010003, 'the portrait fit: div.s f0 = width / f1'), (0x5e184c, 0x4600000d, 'the portrait fit: trunc.w.s'),
    (0x5e1858, 0x1060ffc0, 'a side exactly the request goes to the resize with the plain request (t x t)'), (0x5e185c, 0x00f1182a, 'the other side under the request is kept as it is'), (0x5e1860, 0x1060ffbe, 'a side equal: the resize'),
    (0x5efabc, 0x3c030010, 'toolsGetExternCover: a PNG file of up to 0x100000 bytes (the size, not the pixels)'), (0x5efb68, 0x3c030060, 'toolsGetExternCover: a JPEG file of up to 0x600000 bytes'),
    (0x5ef480, 0x9044000a, 'toolsGetExternCover: lbu a0, 0xa(v0): d_type'), (0x5ef484, 0x24030008, 'toolsGetExternCover: DT_REG only'),
    (0x5ef950, 0x8f99f2d8, 'toolsGetExternCover: a name that matches moves to the front: GOT _deque_push_front'), (0x5ef974, 0x26310200, 'toolsGetExternCover: the next of the nine names, 0x200 bytes on'), (0x5ef790, 0x27a21220, 'toolsGetExternCover: the end of the nine names, sp + 0x1220 ...'), (0x5ef794, 0xafa22098, '... kept at sp + 0x2098'), (0x5ef978, 0x1622ffa3, 'toolsGetExternCover: nine names (the loop ends at the kept end)'),
    (0x75d2f0, 0x646c6f66, '"folder.png"'), (0x75d2f4, 0x702e7265, '"folder.png"'), (0x75d2f8, 0x0000676e, '"folder.png"'),
    (0x75d8f0, 0x65766f63, '"cover.png"'), (0x75d8f4, 0x6e702e72, '"cover.png"'), (0x75d8f8, 0x00000067, '"cover.png"'),
)
TAPE_PINS = (   # (address, stock word, what it proves): the Tape page invalidates a rectangle of its view (patch/tape.c tp_flush)
    (0x66d3f0, 0x1000feea, 'widget_invalidate_force: b widget_invalidate (0x66cf9c) with the rectangle it was given (a1 untouched)'),
    (0x66cfe4, 0x14a00011, 'widget_invalidate: bnez a1: a rectangle that is given is used as it is, in the widget\'s own coordinates (NULL: 0, 0, w, h)'),
    (0x66d014, 0x24060010, 'widget_invalidate: the rectangle is 16 bytes (rect_init, copied with memcpy 0x10): four 32 bit words x, y, w, h'),
)
LYRICS_PINS = (   # (address, stock word, what it proves): the stock lyric rows patch/lyrics.c reads (docs/modules/lyrics.md)
    (0x4e0b50, 0x3c1c0052, 'get_playtime prologue'), (0x4e0b54, 0x279c7a00, 'get_playtime prologue'), (0x4e0b58, 0x0399e021, 'get_playtime prologue'),
    (0x7564ec, 0x6f726373, 'the string "scroll_lrc" (the list the stock timers fill)'), (0x7564f0, 0x6c5f6c6c, '"scroll_lrc"'), (0x7564f4, 0x00006372, '"scroll_lrc"'),
    (0x756530, 0x5f63726c, 'the string "lrc_time" (the int property of every lyric row)'), (0x756534, 0x656d6974, '"lrc_time"'),
    (0x53a0bc, 0x24456530, 'the online row builder 0x539bec: widget_set_prop(row, "lrc_time", time)'),
    (0x53a254, 0x26946530, 'the online lyric timer 0x539bec: s4 = "lrc_time", the property it reads from each row'),
    (0x53a1cc, 0x0320f809, 'the online lyric timer: jalr mclGetPlayStatus'), (0x53a1e0, 0x0320f809, 'the online lyric timer: jalr get_playtime when the status is not 1 (stopped is time 0)'),
    (0x53a2a8, 0x0320f809, 'the online lyric timer: jalr widget_get_prop(row, "lrc_time")'),
    (0x538a3c, 0x9062b4a0, 'the stock lyric row click handler 0x538a1c: lbu v0, 0x6d30(v1): it flips the lyric display flag (and refreshes the page), it does not seek'), (0x538a50, 0xa062b4a0, 'the row click handler: sb v0, 0x6d30(v1) (in the delay slot of the refresh call)'),
    (0x4e0db0, 0x3c1c0052, 'seek_time prologue (the tap-to-seek call; also pinned by PODCAST_PINS)'),
    (0x632bf8, 0x24a5fb08, 'label paint (the line_wrap branch): a1 = "spacer" (0x75fb08), the style int that sets the row pitch'), (0x632c04, 0x9615000c, 'label paint: lhu s5, 0xc(canvas) = the font size'),
    (0x632c24, 0x02a29821, 'label paint: row pitch s3 = font size + style "spacer" (default 2): LY_LINE_H = LY_FONT + the style\'s spacer'),
    (0x6550bc, 0x1440ffcf, 'font_manager_get_font: a font name that cannot be loaded is retried with the default font name (the fallback of np_lyric_style when lyrics.ttf is missing); no per-glyph fallback'),
    (0x66ecc0, 0x1040000d, 'widget_use_style: beqz widget_is_window_opened: the style is resolved (widget_update_style) only in an opened window, else only marked: the probe resolves its own (ly_probe_face)'),
    (0x66a9a8, 0x10c00008, 'widget_update_style: beqz on the need_update_style bit: nothing to do once the style is resolved'),
    (0x67adb8, 0x24020002, 'window_base_on_event, EVT_WINDOW_WILL_OPEN: v0 = 2 (WINDOW_STAGE_CREATED) ...'), (0x67adc8, 0xae220094, '... stored as the window\'s stage'),
    (0x67add4, 0x0411beff, 'window_base_on_event, EVT_WINDOW_WILL_OPEN: bal widget_update_style_recursive (every widget\'s style resolved, after the window theme is loaded): from stage 2 a measure is in the asked style'),
    # the idle lyrics page (patch/idlelyrics.c, docs/modules/idlelyrics.md) reads Now Playing's scroll_lrc rows while another window covers it: stock keeps rebuilding them
    (0x53eb68, 0x8c900024, 'Now Playing\'s 500 ms timer callback 0x53eb48 (player_timer_start 0x53de10): lw s0, 0x24(a0): the window it was registered with'), (0x53eb6c, 0x1200006e, 'the callback: beqz s0, end: only a callback without its window does nothing; no test of the top window before the next call'),
    (0x53ebfc, 0x0411faad, 'the callback: bal show_player_face (0x53d6b4) with a1 = 0 on every tick, before the Cover mode / playing_page test (0x53ec08..) that only guards the idle countdown'),
    (0x53d768, 0x92a20000, 'show_player_face: lbu autochange_refresh (0xa0a182; set by the main loop\'s song change 0x4cec00)'), (0x53d76c, 0x14400006, 'show_player_face: a set autochange_refresh takes the full refresh'),
    (0x53d774, 0x92820000, 'show_player_face: lbu force_refreshflag (0xa0a183)'), (0x53d778, 0x104000e0, 'show_player_face: neither flag set: the light path, no row rebuild'),
    (0x53dad0, 0x0411f8db, 'show_player_face: bal 0x53be40, the lyric row builder, in the full refresh'), (0x53dae0, 0xa2800000, 'show_player_face: sb zero force_refreshflag after the refresh'), (0x53dae4, 0xa2a00000, 'show_player_face: sb zero autochange_refresh after the refresh'),
    (0x53be60, 0x24a564ec, 'the row builder 0x53be40: a1 = "scroll_lrc", looked up recursively in the window it is given (the second lookup is "label_lyricmsg")'),
    # the Find Cover & Lyrics page reloads the playing track's lyrics after a save (patch/onlineart.c oa_on_save, docs/modules/onlineart.md), as stock does after its own lyric download (a click handler on the UI thread, registered by widget_on(0x10c) @0x53898c)
    (0x5d4b54, 0x3c1c0043, 'mclLoadExLyric prologue (1/3): no arguments; it clears the lyric deque under its mutex, then reads the play position\'s .lrc'), (0x5d4b58, 0x279c39fc, 'mclLoadExLyric prologue (2/3)'), (0x5d4b5c, 0x0399e021, 'mclLoadExLyric prologue (3/3)'),
    (0x5d4bb0, 0x04410006, 'mclLoadExLyric: bgez the play position: nothing is read for no position (then it tail-calls the loader 0x5d3598)'), (0x5d4c1c, 0x2463ff0f, 'mclLoadExLyric: v1 = the word 0xa0f348 - 0xf1 ...'), (0x5d4c20, 0x2c630003, '... sltiu 3'), (0x5d4c24, 0x1460ffe5, '... bnez: a value 0xf1..0xf3 there reads nothing (returns 0 after the deque was cleared), as a missing .lrc does'),
    (0x5d3598, 0x3c1c0043, 'the .lrc loader 0x5d3598 prologue (1/3): fopen / fread of the file and the deque pushed under the lyric mutex'), (0x5d359c, 0x279c4fb8, 'the loader prologue (2/3)'), (0x5d35a0, 0x0399e021, 'the loader prologue (3/3)'),
    (0x53898c, 0x0320f809, 'the click handler\'s registration: jalr widget_on(widget, 0x10c, 0x5393ec): the handler that ...'),
    (0x5398bc, 0x8f99c250, '... calls mclLoadExLyric after it copies a downloaded lyric file: lw t9, GOT mclLoadExLyric'), (0x5398c0, 0x0320f809, '... jalr mclLoadExLyric()'),
    (0x5398d0, 0x8f82aa48, '... then lw v0, GOT force_refreshflag (0xa0a183)'), (0x5398d8, 0xa0430000, '... sb 1, force_refreshflag (in the delay slot): the rebuild show_player_face does'),
)
# The stock local .lrc reader 0x5d3598 (only caller mclLoadExLyric 0x5d4b54, a tail call; UI thread) opens the file with fopen(path, "r"); the hook (patch/lyrics.c ly_lrc_open, docs/modules/lyrics.md) hands it a FILE* of
# a cleaned copy of a plain-text lyric file and falls back to stock's fopen, so the parser pinned here must keep reading that copy as it reads a .lrc.
LRCOPEN_SITE = 0x5d3adc
LRCOPEN_PINS = (   # (address, stock word, what it proves)
    (0x5d3ad4, 0x8f99f2b8, 'the .lrc reader: lw t9, GOT fopen'), (0x5d3ad8, 0x2645c0ec, 'the .lrc reader: a1 = "r" (0x77c0ec)'),
    (LRCOPEN_SITE, 0x0320f809, 'the .lrc reader: jalr fopen(path, "r") (the hook replaces it with jal ly_lrc_open)'), (LRCOPEN_SITE + 4, 0x02002025, 'its delay slot: a0 = the path (s0)'),
    (0x5d3ae4, 0x8fbc0038, 'the reader: lw gp after the call'), (0x5d3ae8, 0x104000a2, 'the reader: a null FILE* is "open lyric file failed!" (stock\'s answer when the hook falls back and the open fails)'), (0x5d3aec, 0x00409025, 'the reader: s2 = the FILE*'),
    (0x5d3da4, 0x24050600, 'the reader: fgets size 0x600: the hook\'s lines are cut to what fits'), (0x5d3db4, 0x0320f809, 'the reader: jalr fgets(line, 0x600, file): one line at a time'),
    (0x5d3dc4, 0x041146b5, 'the reader: bal toolsTrimRight(line): trailing blanks and the newline go'), (0x5d3dd0, 0x1040ff4c, 'the reader: an empty line is skipped'),
    (0x5d3ddc, 0x2405005b, 'the reader: a1 = \'[\''), (0x5d3de0, 0x0320f809, 'the reader: jalr strchr(line, \'[\')'), (0x5d3dec, 0x1040ff45, 'the reader: a line without \'[\' is skipped (so the hook gives every line a tag)'),
    (0x5d3df8, 0x2405005d, 'the reader: a1 = \']\''), (0x5d3dfc, 0x0320f809, 'the reader: jalr strrchr(from the first \'[\', \']\'): the text is what follows the LAST \']\''),
    (0x5d3ebc, 0x2442ffd0, 'the reader: the tag\'s first char minus \'0\''), (0x5d3ec4, 0x2c42000a, 'the reader: ... below 10'), (0x5d3ec8, 0x1040ff0e, 'the reader: a tag that does not start with a digit is skipped (so the hook writes numeric tags)'),
    (0x5d3ed8, 0x04114ad2, 'the reader: bal toolsTimeConvert(tag): the time of the line'),
    (0x5d4058, 0x83a20e40, 'the reader: lb the text'), (0x5d405c, 0x1040000d, 'the reader: an empty text takes the path at 0x5d4094'), (0x5d4060, 0x8f99f314, 'the reader: lw t9, GOT malloc (delay slot)'),
    (0x5d4094, 0x0320f809, 'the reader: jalr malloc(2) ...'), (0x5d4098, 0x24040002, '... a0 = 2'), (0x5d409c, 0x02802825, '... a1 = s4, the string at 0x75c38c (" "; s4 set at 0x5d3af0 / 0x5d3afc): an empty text becomes " "'),
    (0x5d3af0, 0x8f948054, 'the reader: lw s4, GOT page 0x750000'), (0x5d3afc, 0x2694c38c, 'the reader: s4 += 0x7700 (" ")'),
    (0x5d4c38, 0x27393598, 'mclLoadExLyric: addiu t9 = 0x5d3598 (the reader) ...'), (0x5d4c3c, 0x1000fa56, '... b 0x5d3598: the tail call; the reader is entered only here'),
)
QUERY_PINS = (   # (address, stock word, what it proves): the first word after the prologue the trampolines resume at (the frame), and the sqlite3_exec calls that run the SQL
    (0x5f29b0, 0x27bdff28, 'toolsQueryDbTable: addiu sp, sp, -0xd8 (the trampoline resumes here)'), (0x5f2a24, 0x0320f809, 'toolsQueryDbTable: jalr sqlite3_exec(db, sql=a1, cb=a2)'),
    (0x5f2be0, 0x27bdfe80, 'toolsQueryDbTableAndSort: addiu sp, sp, -0x180 (the trampoline resumes here)'), (0x5f2c54, 0x0320f809, 'toolsQueryDbTableAndSort: jalr sqlite3_exec(db, sql=a1, cb=a2)'),
    # The Daily Mix's own song query (patch/dailymix.c dm_rows, docs/modules/dailymix.md): stock's getAllMusic query (sort_first_alphabet 0x4ea6ec) with another SQL: the database path
    # string (0x749db4) and the song row callback (0x4e9698: a row of 18 columns, pushed into *tools_pdeq_directory) as it loads them, the call, and the callback's own prologue
    (0x4ea75c, 0x24c69698, 'sort_first_alphabet: a2 = the song row callback 0x4e9698'), (0x4ea760, 0x0320f809, 'sort_first_alphabet: jalr toolsQueryDbTable(db, sql, cb, 1)'),
    (0x4ea764, 0x24849db4, 'sort_first_alphabet: a0 = the database path string 0x749db4'),
    (0x4e9698, 0x3c1c0052, 'song row callback prologue'), (0x4e969c, 0x279ceeb8, 'song row callback prologue'), (0x4e96a0, 0x0399e021, 'song row callback prologue'),
    (0x4e96a8, 0x14a200d5, 'song row callback: bne a1, 0x12 (the column count): a row of any other width is skipped'),
    # The Queue page's cover map (patch/covercache.c cc_cmap_build, docs/modules/queue.md): getAllAlbum's own statement and row callback, run by the payload. getAllAlbum (0x4eaa04) sprintf's the string
    # 0x7500c8 with "songtable" (0x75003c) and calls toolsQueryDbTable(db, sql, 0x4e9a08, 1); the callback (4 columns: id, album, songer, fileurl; an empty album is skipped) pushes one record into *tools_pdeq_directory
    (0x4eaa68, 0x8f858020, 'getAllAlbum: a1 = GOT page 0x750000 (the SQL string)'), (0x4eaa70, 0x24c6003c, 'getAllAlbum: a2 = "songtable" 0x75003c'),
    (0x4eaa78, 0x24a500c8, 'getAllAlbum: a1 = the SQL string 0x7500c8'), (0x4eaa98, 0x24c69a08, 'getAllAlbum: a2 = the album row callback 0x4e9a08'),
    (0x4eaa9c, 0x0320f809, 'getAllAlbum: jalr toolsQueryDbTable(db, sql, cb, 1)'),
    (0x4e9a08, 0x3c1c0052, 'album row callback prologue'), (0x4e9a0c, 0x279ceb48, 'album row callback prologue'), (0x4e9a10, 0x0399e021, 'album row callback prologue'),
    (0x4e9a14, 0x24020004, 'album row callback: v0 = 4'), (0x4e9a18, 0x14a20075, 'album row callback: bne a1, 4 (the column count): a row of any other width is skipped'),
    # The Favourites list and Saved (patch/pcmodel.c pq_filter, docs/modules/podcasts.md "Saved"): getAllFav runs sprintf(buf, "select * from %s", "myfav") and toolsQueryDbTable on it; the three myfav
    # wrappers the star button (manage_myfav 0x4eff4c) uses are thin calls on the same table, keyed by filename / fileurl / the cue times of the record.
    (0x4eca9c, 0x3c1c0052, 'getAllFav prologue'), (0x4ecaa0, 0x279cbab4, 'getAllFav prologue'), (0x4ecaa4, 0x0399e021, 'getAllFav prologue'), (0x4ecb10, 0x0320f809, 'getAllFav: jalr toolsQueryDbTable'),
    (0x4ee8d8, 0x3c1c0052, 'checkFavExist prologue'), (0x4ee8dc, 0x279c9c78, 'checkFavExist prologue'), (0x4ee8e0, 0x0399e021, 'checkFavExist prologue'),
    (0x4ee8fc, 0x3c1c0052, 'addMyFav prologue'), (0x4ee900, 0x279c9c54, 'addMyFav prologue'), (0x4ee904, 0x0399e021, 'addMyFav prologue'),
    (0x4ee550, 0x3c1c0052, 'deleteMusicFromFav prologue'), (0x4ee554, 0x279ca000, 'deleteMusicFromFav prologue'), (0x4ee558, 0x0399e021, 'deleteMusicFromFav prologue'),
)
SCAN_SITE = 0x5ee4f4
SCAN_PINS = (   # (address, stock word, what it proves)
    (0x5ee1b0, 0x3c1c0042, 'library folder lister prologue'), (0x5ee1b4, 0x279ca3a0, 'library folder lister prologue'), (0x5ee1b8, 0x0399e021, 'library folder lister prologue'),
    (0x5ee4e8, 0x8f858020, 'folder lister: lw a1, GOT page 0x740000'), (0x5ee4ec, 0x02002025, 'folder lister: move a0, s0: the entry name'),
    (0x5ee4f0, 0x8f99f5d4, 'folder lister: lw t9, GOT strcmp'), (SCAN_SITE, 0x0320f809, 'folder lister: jalr strcmp(name, ".")'),
    (0x5ee4f8, 0x24a581a4, 'folder lister: addiu a1, a1, 0x3ed4 (delay slot): a1 = "."'), (0x5ee4fc, 0x1040ffd3, 'folder lister: beqz v0, 0x5ee44c: a match goes back to readdir'),
)
# Battery Percentage (patch/battery.c bp_capacity, docs/modules/payload.md hook 8, docs/modules/battery.md "The percentage"): show_sysbar_face (0x546748, the status bar's 1 s timer) calls
# get_battery_capacity (0x4e7264) at 0x546cf8 and drops the result; the capacity the fill uses is the global power_capacity (0xa0a10c) the function leaves (the bucketed voltage, or the charging
# animation's +10), read at 0x546d20 / 0x546d54 / 0x546f6c and by the pull-down's face (dropdown_showface 0x47624c, on its own timer). The `jalr` becomes `jal bp_capacity` (the delay slot is a nop):
# stock's function first, then the gauge's percentage into power_capacity when Battery Percentage is on. Not reachable at boot (tools/reach.py).
BATTERY_SITE = 0x546cf8
BATTERY_PINS = (   # (address, stock word, what it proves)
    (0x546748, 0x3c1c004c, 'show_sysbar_face prologue'), (0x54674c, 0x279c1e08, 'show_sysbar_face prologue'), (0x546750, 0x0399e021, 'show_sysbar_face prologue'),
    (0x546cf0, 0x8fbc0010, 'show_sysbar_face: lw gp, 0x10(sp)'), (0x546cf4, 0x8f99be88, 'show_sysbar_face: lw t9, GOT get_battery_capacity'),
    (BATTERY_SITE, 0x0320f809, 'show_sysbar_face: jalr get_battery_capacity'), (0x546cfc, 0x00000000, 'show_sysbar_face: nop (the delay slot)'),
    (0x546d00, 0x12600089, 'show_sysbar_face: beqz s3 (img_battery): the result is not read'), (0x546d04, 0x8fbc0010, 'show_sysbar_face: lw gp, 0x10(sp) (the $gp is reloaded after the call)'),
    (0x546d20, 0x8f90a9d4, 'show_sysbar_face: lw s0, GOT power_capacity'), (0x546d54, 0x8e020000, 'show_sysbar_face: lw v0, (s0): the fill is power_capacity'),
    (0x546d0c, 0x8f82a908, 'show_sysbar_face: lw v0, GOT 0xa0a118 (POWER_EXT)'), (0x546d10, 0x24030001, 'show_sysbar_face: li v1, 1'), (0x546d1c, 0x1443000d, 'show_sysbar_face: bne v0, v1: POWER_EXT != 1 goes to the low / normal test'),
    (0x546d24, 0x8f83a95c, 'show_sysbar_face: lw v1, GOT 0xa0a114 (POWER_USBSTATE)'), (0x546d28, 0x8c640000, 'show_sysbar_face: lw a0, (v1)'),
    (0x546d2c, 0x24030002, 'show_sysbar_face: li v1, 2'), (0x546d30, 0x1483006c, 'show_sysbar_face: bne a0, v1: POWER_USBSTATE != 2 goes to the charging pictures'),
    (0x546d34, 0x8f83a950, 'show_sysbar_face: lw v1, GOT 0xa0a1c8 (POWER_FLAG)'), (0x546d38, 0x80630000, 'show_sysbar_face: lb v1, (v1)'),
    (0x546d3c, 0x1462006a, 'show_sysbar_face: bne v1, v0 (1): POWER_FLAG != 1 goes to the charging pictures'),
    (0x546d44, 0x8f82a920, 'show_sysbar_face: lw v0, GOT 0x981174 (USBDAC_CHARGEFLAG)'), (0x546d48, 0x8c420000, 'show_sysbar_face: lw v0, (v0)'),
    (0x546d4c, 0x14400066,'show_sysbar_face: bnez v0: USBDAC_CHARGEFLAG != 0 goes to the charging pictures'),
    (0x546d58, 0x1c40008b,'show_sysbar_face: bgtz v0: power_capacity > 0 is bar_power, else bar_lowpower'),
    (0x4e7264, 0x3c1c0052, 'get_battery_capacity prologue'), (0x4e7268, 0x279c12ec, 'get_battery_capacity prologue'), (0x4e726c, 0x0399e021, 'get_battery_capacity prologue'),
    (0x4e7314, 0x8f90a9d4, 'get_battery_capacity: lw s0, GOT power_capacity (the global it leaves)'),
    # External power (patch/power.c, docs/modules/charging.md "External power"): usb_detect (0x4d7828) reads PD17 through toolsGpioGetValue and returns 1 for level 0; the payload repeats that read
    (0x4d7828, 0x3c1c0053, 'usb_detect prologue'), (0x4d782c, 0x279c0d28, 'usb_detect prologue'), (0x4d7830, 0x0399e021, 'usb_detect prologue'),
    (0x4d7838, 0x8f848020, 'usb_detect: lw a0, GOT page 0x750000'), (0x4d783c, 0x8f99b38c, 'usb_detect: lw t9, GOT toolsGpioGetValue'),
    (0x4d784c, 0x2484edf0, 'usb_detect: addiu a0, a0, -0x5714 (delay slot): a0 = "PD17" at 0x74edf0'), (0x4d7854, 0x2c420001, 'usb_detect: sltiu v0, v0, 1: level 0 is external power'),
    (0x671394, 0x8e020008, 'widget_resize: lw v0, 8(s0): widget_t.w'), (0x6713a0, 0x8e03000c, 'widget_resize: lw v1, 0xc(s0): widget_t.h'),
    (0x670628, 0x8e040044, 'widget_set_visible: lw a0, 0x44(s0): widget_t.parent, handed to widget_set_need_relayout_children'),
)
# Wake repaint (patch/battery.c bp_light_on / bp_light_off, docs/modules/battery.md "The wake repaint"): screen_action (0x4e7630, every backlight on / off: awake_screen, the power key's handlers) calls toolSetBackLight (0x5e8a1c)
# at 0x4e7658 (on, a0 = brightness + 1 in the delay slot) and 0x4e7688 (off, a0 = 0, nop delay slot). Both `jalr t9` become `jal`; t9 is loaded in the beqz delay slot at 0x4e764c.
LIGHT_ON_SITE = 0x4e7658
LIGHT_OFF_SITE = 0x4e7688
BACKLIGHT_PINS = (
    (0x4e7630, 0x3c1c0052, 'screen_action prologue'), (0x4e7634, 0x279c0f20, 'screen_action prologue'), (0x4e7638, 0x0399e021, 'screen_action prologue'),
    (0x4e7648, 0x1080000f, 'screen_action: beqz a0 (off)'), (0x4e764c, 0x8f99a888, 'screen_action: lw t9, GOT toolSetBackLight (delay slot)'),
    (0x4e7654, 0x8c440000, 'screen_action: lw a0, (brightness)'), (LIGHT_ON_SITE, 0x0320f809, 'screen_action: jalr toolSetBackLight (on)'), (0x4e765c, 0x24840001, 'screen_action: addiu a0, a0, 1 (delay slot)'),
    (0x4e7664, 0x8fbc0010, 'screen_action: lw gp (reloaded after the on call)'),
    (LIGHT_OFF_SITE, 0x0320f809, 'screen_action: jalr toolSetBackLight (off)'), (0x4e768c, 0x00000000, 'screen_action: nop (the delay slot)'), (0x4e7690, 0x8fbc0010, 'screen_action: lw gp (reloaded after the off call)'),
    (0x4e7694, 0x8f99a88c, 'screen_action: lw t9, GOT disable_fb'),
)
# Line Out pill (patch/lineout.c lo_set_text, docs/modules/payload.md hook 20, docs/modules/lineout.md): while Line Out is on (byte 0xa0a1c7) show_sysbar_face (status bar timer) and dropdown_showface
# (the pull-down's own bar copy and timer) strcpy "LO" instead of the volume number into a buffer (s6) and join the number path at one call, widget_set_text_utf8(label_volume = s7, buffer): `lw t9, GOT` /
# `move a1, s6` / `jalr t9` / delay slot `move a0, s7`. Each jalr becomes `jal lo_set_text` (the delay slot stays stock's). Both functions set label_volume visible (`jalr widget_set_visible`, a1 = 1, a0 = s7)
# earlier in the same call, so the hook's hide wins. Not on the boot path (tools/reach.py: the same page-init dispatcher as the battery hook).
# Play history (patch/sbsrc.c sbs_play_record, docs/modules/payload.md hook 28, docs/modules/subsonic.md "Stock's play history"): on_wm_idle_status (0x4ceae0) calls add_playrecord (0x4f01d0) once per
# track start (mclGetPlayRecord set), its only caller. For a list play type (& 0xf000) that writes the queue record into recentplay and oftenplay of /mnt/data/database.db; a Subsonic stream's record
# holds the stream address with the login token. The `jalr` becomes `jal sbs_play_record` (the delay slot is a nop, the result is not read): a stream address is not written, everything else is stock's call.
PLAYREC_SITE = 0x4cec38
PLAYREC_PINS = (   # (address, stock word, what it proves)
    (0x4f01d0, 0x3c1c0052, 'add_playrecord prologue'), (0x4f01d4, 0x279c8380, 'add_playrecord prologue'), (0x4f01d8, 0x0399e021, 'add_playrecord prologue'),
    (0x4cec30, 0x8fbc0010, 'on_wm_idle_status: lw gp, 0x10(sp)'), (0x4cec34, 0x8f99b40c, 'on_wm_idle_status: lw t9, GOT add_playrecord'),
    (PLAYREC_SITE, 0x0320f809, 'on_wm_idle_status: jalr add_playrecord'), (0x4cec3c, 0x00000000, 'on_wm_idle_status: nop (the delay slot)'),
    (0x4cec40, 0x8fbc0010, 'on_wm_idle_status: lw gp, 0x10(sp) (the $gp is reloaded after the call; the result is not read)'),
)
LINEOUT_PINS = (   # (address, stock word, what it proves)
    (0x546b60, 0x8f82a948, 'show_sysbar_face: lw v0, GOT 0xa0a1c7 (the Line Out byte)'), (0x546b64, 0x90420000, 'show_sysbar_face: lbu v0, (v0)'),
    (0x546b78, 0x8f99f384, 'show_sysbar_face: lw t9, GOT strcpy'), (0x546b7c, 0x0320f809, 'show_sysbar_face: jalr strcpy(buffer, "LO")'), (0x546b80, 0x24a5899c, 'show_sysbar_face: a1 = "LO" (0x74899c)'),
    (0x546b88, 0x8f99a864, 'show_sysbar_face: lw t9, GOT widget_set_text_utf8'), (0x546b8c, 0x02c02825, 'show_sysbar_face: move a1, s6 (the text)'),
    (0x546b90, 0x0320f809, 'show_sysbar_face: jalr widget_set_text_utf8'), (0x546b94, 0x02e02025, 'show_sysbar_face: move a0, s7 (label_volume; the delay slot)'),
    (0x546990, 0x0320f809, 'show_sysbar_face: jalr widget_set_visible (a1 = 1)'), (0x546994, 0x02e02025, 'show_sysbar_face: move a0, s7 (label_volume)'), (0x546984, 0x24050001, 'show_sysbar_face: a1 = 1'),
    (0x4760b8, 0x8f82a948, 'dropdown_showface: lw v0, GOT 0xa0a1c7 (the Line Out byte)'), (0x4760bc, 0x90420000, 'dropdown_showface: lbu v0, (v0)'),
    (0x4760d0, 0x8f99f384, 'dropdown_showface: lw t9, GOT strcpy'), (0x4760d4, 0x0320f809, 'dropdown_showface: jalr strcpy(buffer, "LO")'), (0x4760d8, 0x24a5899c, 'dropdown_showface: a1 = "LO" (0x74899c)'),
    (0x4760e0, 0x8f99a864, 'dropdown_showface: lw t9, GOT widget_set_text_utf8'), (0x4760e4, 0x02c02825, 'dropdown_showface: move a1, s6 (the text)'),
    (0x4760e8, 0x0320f809, 'dropdown_showface: jalr widget_set_text_utf8'), (0x4760ec, 0x02e02025, 'dropdown_showface: move a0, s7 (label_volume; the delay slot)'),
    (0x475ee8, 0x0320f809, 'dropdown_showface: jalr widget_set_visible (a1 = 1)'), (0x475eec, 0x02e02025, 'dropdown_showface: move a0, s7 (label_volume)'), (0x475edc, 0x24050001, 'dropdown_showface: a1 = 1'),
    (0x673920, 0x3c1c0039, 'widget_set_text_utf8 prologue'),
)
# SyncLink's room (patch/lineout.c lo_link_show, docs/modules/payload.md hook 40, docs/modules/lineout.md "Room"): both face ticks show img_synclink with `jalr widget_set_visible(img_synclink, 1)` after
# they set the Bluetooth image and after hook 20; the jalr becomes `jal lo_link_show` (a1 = 1 and the delay slot `move a0, s5` stay stock's), which hides SyncLink when stock's marks would run into the clock.
SYNCLINK_SITES = (0x546c68, 0x4761c0)   # show_sysbar_face, dropdown_showface
SYNCLINK_PINS = tuple(p for s, f in zip(SYNCLINK_SITES, ('show_sysbar_face', 'dropdown_showface')) for p in (
    (s - 8, 0x8f99a8b0, f'{f}: lw t9, GOT widget_set_visible'), (s - 4, 0x24050001, f'{f}: a1 = 1 (SyncLink connected)'),
    (s, 0x0320f809, f'{f}: jalr widget_set_visible (the hook replaces it)'), (s + 4, 0x02a02025, f'{f}: move a0, s5 (img_synclink; the delay slot)'))) + (
    (0x670594, 0x3c1c0039, 'widget_set_visible prologue'), (0x670598, 0x279c7fbc, 'widget_set_visible prologue'),
)
# Apple-style Shuffle (patch/shuffle.c, docs/modules/shuffle.md, docs/modules/payload.md hooks 13-14). Stock never plays in mode 2: mclSetPlayMode (0x5d5150, the one function that stores the mode word
# 0xa0f350 after boot, where initMclModule @0x5d1a6c stores 3) is hooked at its PIC prologue and maps a request for 2 to the payload's own shuffle flag with the stock mode 0; mclLoadPlayList
# (0x5d4798, called by start_player @0x4e4b10, refresh_playqueue @0x4dfe08 and the boot resume in networkinit_thread @0x506a44 / @0x506b44) is hooked at its prologue and shuffles a queue just loaded
# while the flag is on. The mode is read raw (not through mclGetPlayMode) by mclNextSong @0x5d7f3c, mclPrevSong @0x5d7d88 and the next-index function @0x5d2ad4, so those only ever see 0, 1, 3.
# Where the mode is displayed (or handed to a remote), stock's `jalr mclGetPlayMode` becomes `jal sh_display_mode`, which answers 2 while the flag is on: the same 19 call sites, each pinned with the
# `lw t9, GOT mclGetPlayMode` that loads it (0x8f99aaa8). change_music @0x4e41ac and autochange_updateplayqueue @0x4e0274 keep the raw getter: they run the stock Shuffle branches for mode 2.
SETMODE, SETMODE_PROLOGUE = 0x5d5150, (0x3c1c0043, 0x279c3400, 0x0399e021)
LOADPL, LOADPL_PROLOGUE = 0x5d4798, (0x3c1c0043, 0x279c3db8, 0x0399e021)
# Song dates (patch/filetime.c, docs/modules/songs.md "Recently Added dates", payload hook 19): toolsGetFileCreateTime (0x5e85d4) returns st_ctime from stat(), but st_atime
# (stat buffer at sp+0x18: atime +0x40, ctime +0x50) when the format byte 0xa0f3ec is 1 or 2 (exFAT, NTFS). The hook asks statx for the creation stamp first.
FILETIME, FILETIME_PROLOGUE = 0x5e85d4, (0x3c1c0042, 0x279cff7c, 0x0399e021)
FILETIME_PINS = (   # (address, stock word, what it proves)
    (FILETIME + 12, 0x27bdff38, 'toolsGetFileCreateTime: addiu sp, sp, -0xc8 (the trampoline resumes here)'), (0x5e85f0, 0x14800008, 'toolsGetFileCreateTime: bnez a0 (a null path gives 0)'),
    (0x5e8648, 0x8f8280b4, 'toolsGetFileCreateTime: lw v0, GOT format byte (0xa10000 page)'), (0x5e864c, 0x8fa30058, 'toolsGetFileCreateTime: lw v1, st_atime (sp+0x58)'),
    (0x5e8650, 0x9050f3ec, 'toolsGetFileCreateTime: lbu s0, 0xa0f3ec (the format byte)'), (0x5e8654, 0x8fa20068, 'toolsGetFileCreateTime: lw v0, st_ctime (sp+0x68)'),
    (0x5e8664, 0x0070100b, 'toolsGetFileCreateTime: movn v0, v1, s0 (exFAT / NTFS take the access time)'),
)
# Library list hand-over (patch/libload.c, docs/modules/payload.md hook 29, docs/modules/libload.md): loadLocalClassList (0x4eebcc) runs the class's query into *tools_pdeq_directory ($s0) and ends,
# for every class, in one tail at 0x4eed00: deque_clear(*dst); deque_assign(*dst, *tmp); deque_clear(*tmp); return deque_size(*dst), with dst ($s1) = &pdeq_showlist (0x4eec80, 0x4eee68),
# &pdeq_playlist (0x4eecfc, class 0xf00b) or 0xa0a6d4 (0x4eee90, the online classes 0xff23 and get_hifi_download_end). deque_assign copies every record and its strings while the query's rows
# are still held. The prologue becomes `j ll_load` (the old list of a local class is freed before the query); the `jalr deque_assign` becomes `jal ll_assign` (the two deque structs are exchanged,
# as libcstl's deque_swap does: CSTL_SWAP below). The jump tables (rodata, $gp-relative words) prove which classes end at the show list: LCL_TABLES.
LCL, LCL_PROLOGUE = 0x4eebcc, (0x3c1c0052, 0x279c9984, 0x0399e021)
LCL_ASSIGN_SITE = 0x4eed18
LCL_PINS = (   # (address, stock word, what it proves)
    (LCL + 12, 0x27bdffd8, 'loadLocalClassList: addiu sp, sp, -0x28 (the trampoline resumes here)'), (0x4eebf8, 0x8f90b800, 'loadLocalClassList: lw s0, GOT tools_pdeq_directory'),
    (0x4eec80, 0x8f91ac0c, 'loadLocalClassList: lw s1, GOT pdeq_showlist (an unknown class)'), (0x4eee68, 0x8f91ac0c, 'loadLocalClassList: lw s1, GOT pdeq_showlist (the local classes)'),
    (0x4eee90, 0x8f91ac00, 'loadLocalClassList: lw s1, GOT 0xa0a6d4 (the online classes)'), (0x4eecfc, 0x8f91bac4, 'loadLocalClassList: lw s1, GOT pdeq_playlist (class 0xf00b)'),
    (0x4eed00, 0x8f99f4fc, 'loadLocalClassList tail: lw t9, GOT deque_clear'), (0x4eed04, 0x0320f809, 'loadLocalClassList tail: jalr deque_clear'), (0x4eed08, 0x8e240000, 'loadLocalClassList tail: lw a0, (s1) (the destination)'),
    (0x4eed0c, 0x8fbc0010, 'loadLocalClassList tail: lw gp'), (0x4eed10, 0x8e050000, 'loadLocalClassList tail: lw a1, (s0) (the query\'s rows)'), (0x4eed14, 0x8f99f794, 'loadLocalClassList tail: lw t9, GOT deque_assign'),
    (LCL_ASSIGN_SITE, 0x0320f809, 'loadLocalClassList tail: jalr deque_assign (the site)'), (0x4eed1c, 0x8e240000, 'loadLocalClassList tail: lw a0, (s1) (the delay slot)'), (0x4eed20, 0x8fbc0010, 'loadLocalClassList tail: lw gp (after the call)'),
    (0x4eed24, 0x8f99f4fc, 'loadLocalClassList tail: lw t9, GOT deque_clear'), (0x4eed28, 0x0320f809, 'loadLocalClassList tail: jalr deque_clear'), (0x4eed2c, 0x8e040000, 'loadLocalClassList tail: lw a0, (s0) (the rows are cleared)'),
)
# The two jump tables of loadLocalClassList as case addresses (word + $gp): classes 0xf002.. at 0x750be8 and 0xff01.. at 0x750c10. 0xf001 is the fall-through at 0x4eec84 (getAllMusic).
# Every case but 0xf00b (0x4eecdc: the playlists), 0xff23 (0x4eee7c) and the unknown ones (0x4eec70) reaches 0x4eee64 / 0x4eee68, whose destination is the show list.
LCL_TABLES = (
    (0x750be8, (0x4eecac, 0x4eed98, 0x4eedb0, 0x4eeddc, 0x4eedf4, 0x4eed68, 0x4eed50, 0x4eed80, 0x4eecc4, 0x4eecdc)),
    (0x750c10, (0x4eee94, 0x4eeed8) + (0x4eec70,) * 6 + (0x4eee28,) + (0x4eec70,) * 6 + (0x4eef04, 0x4eef20, 0x4eef80, 0x4eee0c, 0x4eef58) + (0x4eec70,) * 11 + (0x4eee54, 0x4eee6c, 0x4eee74, 0x4eee7c, 0x4eee74)),
)
# The classes whose old list ll_load frees before the query: the local ones that end at the show list (LCL_TABLES). patch/libload.c ll_local names the same set.
LCL_LOCAL = tuple(range(0xf001, 0xf00b)) + (0xff01, 0xff02, 0xff09, 0xff10, 0xff11, 0xff12, 0xff13, 0xff14)
# Stock's slider page (docs/modules/peq.md "10-Band EQ"): its one caller is the All Playback Settings Equalizer row, a case of on_playsetback_onclick (`lw a0 "playset/equalizer_page"; b 0x4a0ac4` into the shared navigator_to
# call). The case's first two words become `j pod_eq_site; nop`: the stub opens our Equalizer page and resumes at the function's epilogue (0x4a0ad0). Not reachable at boot (a list click).
EQ_ROW = 0x4a0c70
EQ_PINS = (   # (address, stock word, what it proves)
    (0x4a0a54, 0x27bdff90, 'on_playsetback_onclick: addiu sp, sp, -0x70'), (0x4a0ae0, 0x8fbf006c, 'its epilogue reloads ra'), (0x4a0ad0, 0x8fb00060, 'its epilogue: lw s0, 0x60(sp)'), (0x4a0ae8, 0x27bd0070, 'its epilogue frees the frame'),
    (EQ_ROW, 0x8f848020, 'Play Settings Equalizer row: lw a0, GOT 0x740000'), (EQ_ROW + 4, 0x1000ff93, 'its `b 0x4a0ac4` (the shared navigator_to call)'), (EQ_ROW + 8, 0x2484b854, 'its delay slot: a0 = "playset/equalizer_page"'),
)
NEXTALBUM_PINS = (   # (address, stock word, what it proves)
    (0x5d7e40, 0x3c1c0043, 'mclNextSong prologue'), (0x5d7e44, 0x279c0710, 'mclNextSong prologue'), (0x5d7e48, 0x0399e021, 'mclNextSong prologue'),
    (0x5d7e4c, 0x27bdffd8, 'mclNextSong: addiu sp, sp, -0x28'),
    (0x5d7e60, 0x00808825, 'mclNextSong: move s1, a0 (the automatic flag, read again at 0x5d8020)'),
    (0x5d7f50, 0x1040000f, 'mclNextSong: raw mode 0 (List play) takes the end test'),
    (0x5d7f60, 0x8f99b7c8, 'mclNextSong: the next song start (lw t9 mclStartPlayer; bal) the end test jumps to'), (0x5d7f64, 0x0411fe6d, 'mclNextSong: the next song start (lw t9 mclStartPlayer; bal) the end test jumps to'), (0x5d7f68, 0x24100001, 'mclNextSong: the next song start (lw t9 mclStartPlayer; bal) the end test jumps to'),
    (0x5d7f90, 0x8f92aa54, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7f94, 0x8f99f37c, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7f98, 0x0320f809, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7f9c, 0x8e440000, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fa0, 0x8fbc0010, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fa4, 0x2442ffff, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fa8, 0x8f8380b4, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fac, 0x8c65f34c, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fb0, 0x00a2102b, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fb4, 0x10400004, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fb8, 0x00000000, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fbc, 0x24a50001, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fc0, 0x1000ffe7, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'), (0x5d7fc4, 0xac65f34c, 'mclNextSong: the end test pos < size - 1 (a live read of the queue and the position), then pos + 1'),
    (0x5d7fc8, 0x8f8280b4, 'mclNextSong: the end branch (the hook site and the words after it)'), (0x5d7fcc, 0x8c43f348, 'mclNextSong: the end branch (the hook site and the words after it)'), (0x5d7fd0, 0x24020001, 'mclNextSong: the end branch (the hook site and the words after it)'), (0x5d7fd4, 0x1462000f, 'mclNextSong: the end branch (the hook site and the words after it)'),
    (0x5d8014, 0x8f99b42c, 'mclNextSong: mclStop, then the automatic call stops, a manual one restarts the last song'), (0x5d8018, 0x0411f364, 'mclNextSong: mclStop, then the automatic call stops, a manual one restarts the last song'), (0x5d801c, 0x00000000, 'mclNextSong: mclStop, then the automatic call stops, a manual one restarts the last song'), (0x5d8020, 0x1220ffcf, 'mclNextSong: mclStop, then the automatic call stops, a manual one restarts the last song'), (0x5d8024, 0x8fbc0010, 'mclNextSong: mclStop, then the automatic call stops, a manual one restarts the last song'),
    (0x5d7fe8, 0x8c50f250, 'mclNextSong: the Folder Skip branch calls deque_at(queue, $a1) with the position the end test read (kept by the stub in $s0, which is loaded here before any read)'), (0x5d7fec, 0x12000009, 'mclNextSong: the Folder Skip branch calls deque_at(queue, $a1) with the position the end test read (kept by the stub in $s0, which is loaded here before any read)'), (0x5d7ff0, 0x8f99f5dc, 'mclNextSong: the Folder Skip branch calls deque_at(queue, $a1) with the position the end test read (kept by the stub in $s0, which is loaded here before any read)'), (0x5d7ff4, 0x0320f809, 'mclNextSong: the Folder Skip branch calls deque_at(queue, $a1) with the position the end test read (kept by the stub in $s0, which is loaded here before any read)'), (0x5d7ff8, 0x8e440000, 'mclNextSong: the Folder Skip branch calls deque_at(queue, $a1) with the position the end test read (kept by the stub in $s0, which is loaded here before any read)'),
    (0x5d8038, 0x8c50f35c, 'mclNextSong: the automatic stop loads $s0 (the socket) before it reads it'),
    (0x4eee90, 0x8f91ac00, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eee94, 0x8f83b98c, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eee98, 0x8f84aa60, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eee9c, 0x8c650000, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeea0, 0x24030001, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeea4, 0x14a3000a, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeea8, 0x9082000a, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeeac, 0x8f99baec, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeeb0, 0x10400002, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeeb4, 0x2484010d, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeeb8, 0x00002025, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeebc, 0x0320f809, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeec0, 0x00000000, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeec4, 0x3404ff01, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeec8, 0x1000ff73, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'), (0x4eeecc, 0x8fbc0010, 'loadLocalClassList 0xff01: the artist albums getter by ARTIST_TYPE'),
    (0x4eeed4, 0x8f99baf0, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeed8, 0x8f84aa60, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeedc, 0x8f99baf4, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeee0, 0x9082000b, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeee4, 0x10400002, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeee8, 0x2484020d, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeeec, 0x00002025, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeef0, 0x0411f318, 'loadLocalClassList 0xff02: getAlbumByComposer'), (0x4eeef4, 0x00000000, 'loadLocalClassList 0xff02: getAlbumByComposer'),
    (0x4eef04, 0x8f84aa60, 'loadLocalClassList 0xff10: getMusicByAlbum(Unknown Album ? 0 : album)'), (0x4eef08, 0x8f99b814, 'loadLocalClassList 0xff10: getMusicByAlbum(Unknown Album ? 0 : album)'), (0x4eef0c, 0x90820009, 'loadLocalClassList 0xff10: getMusicByAlbum(Unknown Album ? 0 : album)'), (0x4eef10, 0x1040ffc1, 'loadLocalClassList 0xff10: getMusicByAlbum(Unknown Album ? 0 : album)'), (0x4eef14, 0x2484000d, 'loadLocalClassList 0xff10: getMusicByAlbum(Unknown Album ? 0 : album)'), (0x4eef18, 0x1000ffbf, 'loadLocalClassList 0xff10: getMusicByAlbum(Unknown Album ? 0 : album)'), (0x4eef1c, 0x00002025, 'loadLocalClassList 0xff10: getMusicByAlbum(Unknown Album ? 0 : album)'),
    (0x4eef20, 0x8f83b98c, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef24, 0x8f84aa60, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef28, 0x8c650000, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef2c, 0x24030001, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef30, 0x9082000a, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef34, 0x14a30006, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef38, 0x90860008, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef3c, 0x8f99b990, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef40, 0x1040000b, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef44, 0x2485010d, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef48, 0x10000009, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef4c, 0x00002825, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'), (0x4eef50, 0x1000fffb, 'loadLocalClassList 0xff11: getMusicByAlbumAnd[Album]Songer by ARTIST_TYPE'),
    (0x4eef54, 0x8f99b804, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef58, 0x8f84aa60, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef5c, 0x8f99b818, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef60, 0x2485020d, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef64, 0x9082000b, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef68, 0x1440fff7, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef6c, 0x90860008, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef70, 0x0320f809, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'), (0x4eef74, 0x2484000d, 'loadLocalClassList 0xff14: getMusicByAlbumAndComposer'),
    (0x4ef030, 0x8e470024, 'loadAlbumList: the album-artist field +0x24 (ARTIST_TYPE 1)'),
    (0x4ef07c, 0x8e470018, 'loadAlbumList: the artist field +0x18 (else)'),
    (0x4ef0bc, 0x8e470020, 'loadAlbumList: the composer field +0x20'),
    (0x4eb724, 0x3c1c0052, 'getAlbumByAlbumArtist prologue'), (0x4eb728, 0x279cce2c, 'getAlbumByAlbumArtist prologue'), (0x4eb72c, 0x0399e021, 'getAlbumByAlbumArtist prologue'),
    (0x4eb30c, 0x3c1c0052, 'getAlbumByArtist prologue'), (0x4eb310, 0x279cd244, 'getAlbumByArtist prologue'), (0x4eb314, 0x0399e021, 'getAlbumByArtist prologue'),
    (0x4ebb54, 0x3c1c0052, 'getAlbumByComposer prologue'), (0x4ebb58, 0x279cc9fc, 'getAlbumByComposer prologue'), (0x4ebb5c, 0x0399e021, 'getAlbumByComposer prologue'),
    (0x4ed914, 0x3c1c0052, 'getMusicByAlbumAndComposer prologue'), (0x4ed918, 0x279cac3c, 'getMusicByAlbumAndComposer prologue'), (0x4ed91c, 0x0399e021, 'getMusicByAlbumAndComposer prologue'),
    (0x4ed648, 0x3c1c0052, 'getMusicByAlbumAndAlbumSonger prologue'), (0x4ed64c, 0x279caf08, 'getMusicByAlbumAndAlbumSonger prologue'), (0x4ed650, 0x0399e021, 'getMusicByAlbumAndAlbumSonger prologue'),
    (0x4ed37c, 0x3c1c0052, 'getMusicByAlbumAndSonger prologue'), (0x4ed380, 0x279cb1d4, 'getMusicByAlbumAndSonger prologue'), (0x4ed384, 0x0399e021, 'getMusicByAlbumAndSonger prologue'),
    (0x4ed19c, 0x3c1c0052, 'getMusicByAlbum prologue'), (0x4ed1a0, 0x279cb3b4, 'getMusicByAlbum prologue'), (0x4ed1a4, 0x0399e021, 'getMusicByAlbum prologue'),
)
CLEAR_SITE = 0x5090b4   # dmr_serverstart: `jalr deque_clear` of the playing queue (delay slot lw a0, ($v0)); jal sh_clear_queue takes the payload lock around it
MODE_SITES = (   # (the jalr mclGetPlayMode, the lw t9 that loads it)
    (0x47aa0c, 0x47aa08), (0x47ab40, 0x47ab2c), (0x4a05f0, 0x4a05c8), (0x4a0764, 0x4a0758), (0x4a07b8, 0x4a07ac), (0x4a080c, 0x4a0800), (0x4a0864, 0x4a0854), (0x4a08dc, 0x4a08d8),
    (0x4d8f8c, 0x4d8f88), (0x4f081c, 0x4f080c), (0x4f0834, 0x4f0830), (0x4f084c, 0x4f0848), (0x4f10a8, 0x4f10a4), (0x4f1100, 0x4f10fc), (0x4f1120, 0x4f111c), (0x50f3c8, 0x50f3b8),
    (0x50f504, 0x50f500), (0x53b4cc, 0x53b4c8), (0x53d22c, 0x53d214))
SHUFFLE_PINS = (   # (address, stock word, what it proves)
    (SETMODE + 12, 0x27bdffe0, 'mclSetPlayMode: addiu sp, sp, -0x20 (the trampoline resumes here)'), (0x5d5174, 0xac44f350, 'mclSetPlayMode: sw a0, mode word 0xa0f350'),
    (0x5d517c, 0x8c45f340, 'mclSetPlayMode: lw a1, gapless state 0xa0f340'), (0x5d5180, 0x14a30013, 'mclSetPlayMode: a state other than 1 skips the preload close'),
    (0x5d5188, 0x10800011, 'mclSetPlayMode: mode 0 skips it'), (0x5d5198, 0x1082000c, 'mclSetPlayMode: mode 3 skips it'), (0x5d51a0, 0x8c44f35c, 'mclSetPlayMode: lw a0, the player socket 0xa0f35c'),
    # mclSetGaplessMode(g) (pod_clear_upnext closes an open preload with it): stores the byte, and for 0 with a preload open (state 1) sends {mcl-closegapless} and stores -1
    (0x5d5290, 0x14800012, 'mclSetGaplessMode: bnez a0 (the close is for 0 only)'), (0x5d5294, 0xa044f2fc, 'mclSetGaplessMode: sb a0, 0xa0f2fc (the setting)'),
    (0x5d52a0, 0x8c44f340, 'mclSetGaplessMode: lw a0, 0xa0f340 (the preload state)'), (0x5d52a4, 0x1483000d, 'mclSetGaplessMode: bne a0, 1 (only an open preload is closed)'),
    (0x5d52d0, 0x24a5ada4, 'mclSetGaplessMode: a1 = "{mcl-closegapless\\null}"'), (0x5d52d8, 0xae02f340, 'mclSetGaplessMode: sw -1, 0xa0f340 (the preload state)'),
    (0x5d5270, 0x3c1c0043, 'mclSetGaplessMode prologue'),
    (0x5d51bc, 0x0320f809, 'mclSetPlayMode: jalr send("{mcl-closegapless}")'), (0x5d51c8, 0xae02f340, 'mclSetPlayMode: sw -1, gapless state'),
    (LOADPL + 12, 0x27bdffd0, 'mclLoadPlayList: addiu sp, sp, -0x30 (the trampoline resumes here)'), (0x5d47d0, 0x8f90aa54, 'mclLoadPlayList: lw s0, GOT play queue 0xa08058'),
    (0x5d47fc, 0xac52f34c, 'mclLoadPlayList: sw a1, play position 0xa0f34c'), (0x5d480c, 0xac51f348, 'mclLoadPlayList: sw a2, class'),
    (0x4e4b0c, 0x8f99b8dc, 'start_player: lw t9, GOT mclLoadPlayList'), (0x4e4b10, 0x0320f809, 'start_player: jalr mclLoadPlayList(queue, index, class)'),
    (0x5d7f3c, 0x8c42f350, 'mclNextSong: lw v0, mode word (raw)'), (0x5d7f40, 0x1043004a, 'mclNextSong: mode 2 branches to the unplayed pool 0x5d806c'),
    (0x5d7d88, 0x8c42f350, 'mclPrevSong: lw v0, mode word (raw)'), (0x5d2ad4, 0x8c42f350, 'next-index function 0x5d2a9c: lw v0, mode word (raw)'),
    (0x5d5ffc, 0x03e00008, 'mclGetPlayMode: jr ra (the raw getter is not hooked)'), (0x5d6000, 0x8c42f350, 'mclGetPlayMode: lw v0, mode word'),
    (0x5d60ac, 0x3c1c0043, 'mclSetPlayPos prologue'), (0x5d60c0, 0xac44f34c, 'mclSetPlayPos: sw a0, play position 0xa0f34c'),
    (0x5090ac, 0x8f82aa54, 'dmr_serverstart: lw v0, GOT play queue 0xa08058'), (0x5090b0, 0x8f99f4fc, 'dmr_serverstart: lw t9, GOT deque_clear'),
    # the DLNA renderer service flag (Queue page Clear and the queue insert of Play Next / Play After are off while it is 1): dlna_service_running reads it, dmr_serverstart sets it to 1 right after dmrStartService returns (UI-thread timer), dlna_servicestop clears it after dmrStopService
    (0x5082c8, 0x8f82bd58, 'dlna_service_running: lw v0, GOT dmr_serverflag 0xa0a740'), (0x5082cc, 0x8c420000, 'dlna_service_running: lw v0, (dmr_serverflag)'), (0x5082d0, 0x38420001, 'dlna_service_running: xori v0, dmr_serverflag, 1 (== 1)'),
    (0x508b70, 0xae220000, 'dmr_serverstart: sw v0 (=1), (s1): the flag is set after dmrStartService'), (0x508148, 0xae000000, 'dlna_servicestop: sw zero, (s0): the flag is cleared after dmrStopService'),
    # the readers of the Gapless byte / preload state the one cancel helper (patch/shuffle.c cancel_preload) relies on, and the setter's send
    (0x5d52cc, 0x0320f809, 'mclSetGaplessMode: jalr send("{mcl-closegapless}")'),
    (0x5d7e7c, 0x9042f2fc, 'mclNextSong: lbu v0, Gapless byte (0 takes the queue path)'), (0x5d8a98, 0x8c63f340, 'mclAutoChange: lw v1, preload state (a preload is started only at 0)'),
    (CLEAR_SITE, 0x0320f809, 'dmr_serverstart: jalr deque_clear(*queue)'), (CLEAR_SITE + 4, 0x8c440000, 'dmr_serverstart: delay slot lw a0, (v0)'),
) + tuple(p for a, l in MODE_SITES for p in ((a, 0x0320f809, f'jalr mclGetPlayMode {a:#x}'), (l, 0x8f99aaa8, f'lw t9, GOT mclGetPlayMode (for {a:#x})')))
# Official firmware over the mod (docs/modules/version.md): update_firmware (0x4e177c) refuses a package whose line-2 version strcmp-equals the "V2.3" literal (0x74babc), which an official
# V2.3 package is. Its compare (the addiu at 0x4e1990, a1 = literal) is pointed at the string "about_version" (0x74baac) instead: no package tag is that. The literal stays "V2.3" for the
# online check (check_otginfo), the download page and the About row. Not on the boot path (tools/reach.py).
UPDATE_SITE, UPDATE_STOCK, UPDATE_NEW = 0x4e1990, 0x24a5babc, 0x24a5baac
UPDATE_PINS = (   # (address, stock word, what it proves)
    (0x4e1980, 0x8f858020, 'update_firmware: lw a1, GOT page 0x750000'), (0x4e1984, 0x02802025, 'update_firmware: move a0, s4 (the package version, line 2)'),
    (0x4e198c, 0x0320f809, 'update_firmware: jalr strcmp'), (UPDATE_SITE, UPDATE_STOCK, 'update_firmware: addiu a1, a1, -0x4544: a1 = "V2.3"'),
    (0x4e1994, 0x14400007, 'update_firmware: bnez v0: different version goes on to the install'),
    (0x74babc, 0x332e3256, 'the literal "V2.3"'), (0x74bab8, 0x0000006e, 'the end of "about_version": "n", NUL, padding'),
    (0x74baac, 0x756f6261, 'the string "about_version" ("abou"): the compare\'s new operand, a text no package tag equals'),
)
# Software Update (patch/update.c, docs/modules/update.md): the TF card update's own click handler on systemset/fwupdate_page (the "listitem_sd" row, bound by the page init's widget walk, @0x4a7770..): called, not hooked. It is
# self-contained and ignores its arguments: the confirm dialog (msg_confirmupdate), check_updatefw_exist("/mnt/mmc", "/mnt/mmc/update.bin"), then navigator_to("dialog/cardupdate_dialog") (whose init stops the player and
# starts the flash thread; the codes of check_updatefw_exist answer with the stock low-battery and not-found messages). The payload calls it on the UI thread from a click handler, as stock's event loop does.
TF_UPDATE = 0x4a7bc0
TFUPDATE_PINS = (   # (address, stock word, what it proves)
    (TF_UPDATE, 0x3c1c0056, 'TF card update handler prologue'), (TF_UPDATE + 4, 0x279c0990, 'TF card update handler prologue'), (TF_UPDATE + 8, 0x0399e021, 'TF card update handler prologue'),
    (0x4a7c18, 0x2484c2c4, 'TF card update: a0 = "msg_confirmupdate" (getFormatString)'), (0x4a7c2c, 0x0320f809, 'TF card update: jalr navigator_to_with_context (the modal confirm)'),
    (0x4a7c30, 0x24848840, 'TF card update: a0 = "dialog/confirminfo_dialog"'), (0x4a7c38, 0x14430029, 'TF card update: bne v0, 0xa: only Yes goes on'),
    (0x4a7c4c, 0x24a581a8, 'TF card update: a1 = "/mnt/mmc/update.bin"'), (0x4a7c50, 0x0320f809, 'TF card update: jalr check_updatefw_exist'), (0x4a7c54, 0x24848ea0, 'TF card update: a0 = "/mnt/mmc"'),
    (0x4a7c68, 0x0320f809, 'TF card update: jalr navigator_to'), (0x4a7c6c, 0x2484c180, 'TF card update: a0 = "dialog/cardupdate_dialog"'),
    (0x4a7754, 0x24a5c200, 'widget walk: a1 = "listitem_sd"'), (0x4a7770, 0x8f86adc8, 'widget walk: lw a2, GOT page 0x4a0000'), (0x4a7774, 0x1000ffde, 'widget walk: b 0x4a76f0 (widget_on EVT_CLICK)'),
    (0x4a7778, 0x24c67bc0, 'widget walk: a2 = 0x4a7bc0 (the delay slot): the row\'s click handler is the one called here'),
)
# Settings > General's direct rows (docs/modules/settings.md "General"): the stock pages ACT_STOCK opens (a plain navigator_to of the name, no context; the payload's own table holds the names, these pins
# prove each name is the one stock's own list or hub uses). The usbset page has no opener in V2.3 other than the page registry (0x4d0f44: the init dispatcher by name).
STOCKROWS_PINS = (   # (address, stock word, what it proves)
    (0x4b1e50, 0x0320f809, 'the SyncLink hub row (0x4b1e30): jalr navigator_to'), (0x4b1e54, 0x2484d268, 'its delay slot: a0 = "systemset/synclink_page"'),
    (0x4d0f44, 0x24a5e400, 'page registry: a1 = "systemset/usbset_page" (strcmp, then systemset_usbset_page_init)'),
)
PLAYLIST_EXPORT = 0x53f934
PLAYLIST_PINS = (   # (address, stock word, what it proves)
    (PLAYLIST_EXPORT, 0x3c1c004d, 'export click handler prologue'), (PLAYLIST_EXPORT + 4, 0x279c8c1c, 'export click handler prologue'),
    (PLAYLIST_EXPORT + 8, 0x0399e021, 'export click handler prologue'),
    (0x4efa5c, 0x3c1c0052, 'importPlayList prologue'), (0x4efa60, 0x279c8af4, 'importPlayList prologue'), (0x4efa64, 0x0399e021, 'importPlayList prologue'),
    (0x53f9c4, 0x8f99c2cc, 'export: lw exportPlayList from the GOT'), (0x53f9e8, 0x0320f809, 'export: jalr exportPlayList'),
    (0x4ef370, 0x3c1c0052, 'createPlayListItem prologue'), (0x4ef374, 0x279c91e0, 'createPlayListItem prologue'), (0x4ef378, 0x0399e021, 'createPlayListItem prologue'),
    (0x4ee84c, 0x3c1c0052, 'getPlayListMaxId prologue'), (0x4ee850, 0x279c9d04, 'getPlayListMaxId prologue'), (0x4ee854, 0x0399e021, 'getPlayListMaxId prologue'),
    (0x4ee870, 0x3c1c0052, 'checkPlayListExist prologue'), (0x4ee874, 0x279c9ce0, 'checkPlayListExist prologue'), (0x4ee878, 0x0399e021, 'checkPlayListExist prologue'),
    (0x4ee894, 0x3c1c0052, 'addPlayList prologue'), (0x4ee898, 0x279c9cbc, 'addPlayList prologue'), (0x4ee89c, 0x0399e021, 'addPlayList prologue'),
    (0x4dbbb8, 0x04114b2d, 'batch_add_file (class 0xf00b): bal checkPlayListExist(rec, playlist id)'), (0x4dbbcc, 0x04114b1f, 'batch_add_file: bal getPlayListMaxId'),
    (0x4dbbec, 0x24030064, 'batch_add_file: v1 = 100'), (0x4dbbf0, 0x2a640064, 'batch_add_file: slti a0, max, 100'), (0x4dbbf8, 0x0264180a, 'batch_add_file: movz v1, max, a0 (max(100, max))'),
    (0x4dbc10, 0xac430000, 'batch_add_file: rec.id (REC_ID) = max(100, max) + 1'), (0x4dbc2c, 0xac430040, 'batch_add_file: rec.cd_num (REC_DISC) = the playlist id'),
    (0x4dbc3c, 0x8f99b838, 'batch_add_file: lw addPlayList from the GOT (the delay slot of the jump to 0x4db864)'), (0x4db864, 0x0320f809, 'batch_add_file: jalr addPlayList(rec)'),
    # Delete (docs/modules/playlists.md "Delete"): the stock handler 0x53f7cc (mirrored by patch/playlists.c pl_on_delete) asks with the confirm dialog (Yes = 0xa), then calls
    # batch_delete_file(*0x981160 = 0xf00b, *pdeq_playlist, *0xa08d00, 0, 0); the class's case in batch_delete_file's jump table 0x74fda0 (0xf00b is the ninth word) is the loop
    # that runs deletePlaylist and deleteAllMusicByPlaylist on the id (the record's first word) of every selected row
    (0x53f8c0, 0x2403000a, 'delete handler: v1 = 0xa, the confirm dialog\'s Yes'), (0x53f8c4, 0x1443ffe6, 'delete handler: bne v0, v1: anything but Yes ends it'),
    (0x53f8d0, 0x00003825, 'delete handler: a3 = 0'), (0x53f8d4, 0xafa00010, 'delete handler: delete_file (the 5th argument) = 0'),
    (0x53f8f0, 0x0320f809, 'delete handler: jalr batch_delete_file (a0 = the browsing class *0x981160)'),
    (0x74fdc0, 0xffada600, 'batch_delete_file jump table: the class 0xf00b word (+ gp 0xa08550 = 0x4e2b50, the playlist loop\'s test)'),
    # Clean Up Playlist (patch/songops.c so_relink / so_clean, from a playlist's "..." card, patch/songs.c sg_clean; docs/modules/playlists.md). A playlist's songs are read with
    # `select * from %s where id > 100 and cd_num=%d` (getMusicByPlayList), so a record's id (column 0, the row callback's atoi into +0) is its row's own id in the `playlist` table.
    # toolsUpdateDbTable(db, sql) opens the shared handle and runs sqlite3_exec(sql, no callback); toolsDeleteItemById(table, db, id) runs `delete from %s where id=%d`
    (0x4ee4d4, 0x24a50b40, 'getMusicByPlayList: a1 = "select * from %s where id > 100 and cd_num=%d" 0x750b40'),
    (0x5f31d8, 0x3c1c0041, 'toolsUpdateDbTable prologue'), (0x5f31dc, 0x279c5378, 'toolsUpdateDbTable prologue'), (0x5f31e0, 0x0399e021, 'toolsUpdateDbTable prologue'),
    (0x5f3230, 0x0320f809, 'toolsUpdateDbTable: jalr sqlite3_exec(db handle, sql = the second argument, 0, 0, &err)'),
    # Reorder (patch/songops.c so_reorder_rows): a failed statement closes the shared handle (rolling back what is open on it) and clears it; stock's scan insert sends BEGIN only while
    # the transaction word DB_TX is 0, so a word above 0 is a transaction of stock's open on the handle
    (0x5f3250, 0x0320f809, 'toolsUpdateDbTable error path: jalr sqlite3_close(the shared handle)'), (0x5f325c, 0xae00f3e4, 'toolsUpdateDbTable error path: sw zero, the handle 0xa0f3e4'),
    (0x5f212c, 0x8e22f7f0, 'scan insert: lw v0, the transaction word 0xa0f7f0'), (0x5f2130, 0x1440000b, 'scan insert: bnez v0: BEGIN only while the word is 0'),
    (0x5f3598, 0x3c1c0041, 'toolsDeleteItemById prologue'), (0x5f359c, 0x279c4fb8, 'toolsDeleteItemById prologue'), (0x5f35a0, 0x0399e021, 'toolsDeleteItemById prologue'),
    (0x5f3620, 0x24c6cbc8, 'toolsDeleteItemById: a2 = "delete from %s where id=%d" 0x75cbc8'), (0x5f3640, 0x0320f809, 'toolsDeleteItemById: jalr sqlite3_exec'),
    (0x4ee68c, 0x0320f809, 'deletePlaylist: jalr toolsDeleteItemById("playlist", the database path, id): stock\'s own use on this table'),
    (0x4e2b1c, 0x04112ed0, 'batch_delete_file, class 0xf00b loop: bal deletePlaylist 0x4ee660'), (0x4e2b40, 0x04112ed8, 'batch_delete_file, class 0xf00b loop: bal deleteAllMusicByPlaylist 0x4ee6a4'),
    # Remove from Playlist (patch/songs.c sg_remove_one): a playlist song record's REC_DISC is its cd_num, the playlist's id, because getMusicByPlayList reads its rows with the library's song row callback
    (0x4ee4f0, 0x24c69698, 'getMusicByPlayList: a2 = the song row callback 0x4e9698 (REC_DISC = cd_num)'),
    # Rename Playlist (patch/songops.c so_rename_pl): createPlayListItem copies the name into the record's +8 and +0x10, and toolsInsertDbTable writes +8 as the second value (column filename) and +0x10
    # as the seventh (column name) of `create table %s(id, filename, fileurl, album, songer, style, name, ...)`: a playlist's name is in both columns
    (0x4ef4cc, 0xafa20020, 'createPlayListItem: rec+8 = a copy of the name'), (0x4ef504, 0xafa20028, 'createPlayListItem: rec+0x10 = a copy of the name'),
    (0x5f25b0, 0x8e070008, 'toolsInsertDbTable: a3 = rec+8 (the filename value)'), (0x5f2734, 0x8e070010, 'toolsInsertDbTable: a3 = rec+0x10 (the name value)'),
    (0x5f286c, 0xafbe0014, 'toolsInsertDbTable: the second value (filename) is the rec+8 copy'), (0x5f287c, 0xafb50028, 'toolsInsertDbTable: the seventh value (name) is the rec+0x10 copy'),
    (0x5f28a4, 0x24c6ca28, 'toolsInsertDbTable: a2 = "insert into %s values(%d,\'%s\',..." 0x75ca28'),
)
PICKER_PINS = (
    (0x4db048, 0x3c1c0053, 'batch_add_file prologue'), (0x4db04c, 0x279cd508, 'batch_add_file prologue'), (0x4db050, 0x0399e021, 'batch_add_file prologue'),
    (0x53f0b8, 0x3405f00b, 'picker row handler: a1 = 0xf00b (the playlist class), a0 = the context\'s class'), (0x53f0d4, 0x0320f809, 'picker row handler: jalr batch_add_file'),
    (0x53f0d8, 0xafa20010, 'picker row handler: the playlist id (REC_DISC of the row) is the 5th argument'),
    (0x529dd0, 0x3405f00a, 'stock Add button, Favourites: a1 = 0xf00a'), (0x529dd4, 0xafa00010, 'stock Add button, Favourites: the 5th argument is 0'),
    (0x529ddc, 0x8f99c11c, 'stock Add button, Favourites: t9 = batch_add_file (GOT)'), (0x529df0, 0x0320f809, 'stock Add button, Favourites: jalr batch_add_file'),
    (0x529df4, 0x8c440000, 'stock Add button, Favourites: a0 = g_class_type'),
    (0x529e34, 0x248456f8, 'stock Add button, Favourites: msg_addfavsuccess'),
)
# ---- List gestures (patch/scroll.c, docs/modules/gestures.md) --------------------------------------------
# Not a code hook: widget_on_event_before_children (0x66ae34) calls vtable[0x98] of a widget with every pointer event
# before its children see it, and g_scroll_view_vtable's slot is zero in stock (a no-op). The build writes
# m1plus_scroll_event into that one data word. The stock functions and fields the payload relies on are pinned below.
SCROLL_VTABLE = 0x97e928            # g_scroll_view_vtable (.dynsym)
SCROLL_SLOT = SCROLL_VTABLE + 0x98  # on_event_before_children: 0 in stock
# (address, stock word, what it proves). Vtable words are data, the rest instructions.
SCROLL_PINS = (
    (SCROLL_VTABLE, 0x118, 'scroll_view_t size'), (SCROLL_VTABLE + 0x14, 0x980768, 'parent vtable (widget)'),
    (SCROLL_VTABLE + 0x1c, 0x6155c4, 'create = scroll_view_create'), (SCROLL_VTABLE + 0x94, 0x614924, 'on_event = scroll_view_on_event'),
    (SCROLL_SLOT, 0, 'on_event_before_children is empty'), (SCROLL_SLOT + 4, 0, 'the next slot is empty'),
    (0x66ae44, 0x8c820070, 'widget_on_event_before_children: lw v0, 0x70(a0) (vt)'),
    (0x66ae50, 0x8c590098, 'widget_on_event_before_children: lw t9, 0x98(vt)'), (0x66ae5c, 0x03200008, 'widget_on_event_before_children: jr t9'),
    (0x67551c, 0x0411d645, 'widget_on_pointer_down: bal widget_on_event_before_children'),
    (0x675524, 0x10510041, 'widget_on_pointer_down: RET_STOP ends the DOWN'),
    (0x67589c, 0x0411d565, 'widget_on_pointer_move: bal widget_on_event_before_children'),
    (0x675b24, 0x0411d4c3, 'widget_on_pointer_up: bal widget_on_event_before_children (before the children @0x675b90)'),
    (0x67112c, 0x8c590094, 'widget_dispatch: lw t9, 0x94(vt) (on_event)'),
    (0x6722bc, 0x8c90004c, 'widget_dispatch_event_to_target_recursive starts at the grab widget'),
    (0x6722c8, 0x8c900048, 'and then at the target'),
    (0x614924, 0x3c1c003f, 'scroll_view_on_event prologue'), (0x614928, 0x279c3c2c, 'scroll_view_on_event prologue'),
    (0x61492c, 0x0399e021, 'scroll_view_on_event prologue'),
    (0x614a3c, 0xa61200a0, 'on_event DOWN: sh 1, 0xa0 (pressed = 1, dragged = 0)'),
    (0x614a6c, 0xae020098, 'on_event DOWN: down x'), (0x614a7c, 0xae02009c, 'on_event DOWN: down y'),
    (0x614ac4, 0x920200a0, 'on_event UP: lbu pressed'), (0x614e34, 0xa20200a1, 'on_event MOVE: sb dragged = 1'),
    (0x614880, 0x90830090, 'is_dragged: xslidable'), (0x614888, 0x90820091, 'is_dragged: yslidable'),
    (0x614894, 0x8c820098, 'is_dragged: down x'), (0x61489c, 0x8c85009c, 'is_dragged: down y'),
    (0x6148cc, 0x90820092, 'is_dragged: snap_to_page'), (0x6148e0, 0x2863000a, 'is_dragged: threshold 10'),
    (0x614748, 0xae0400e8, 'scroll_view_scroll_to: wa = the new animator'),
    (0x6143b8, 0x3c1c003f, 'scroll end handler prologue'), (0x6143bc, 0x279c4198, 'scroll end handler prologue'),
    (0x6143c0, 0x0399e021, 'scroll end handler prologue'), (0x614408, 0xae2000e8, 'scroll end handler: wa = 0'),
    (0x677314, 0x8e020028, 'widget_animator_start: lw state'), (0x677318, 0x24030001, 'widget_animator_start: 1 = running'),
    (0x677458, 0x8e040004, 'widget_animator_stop: lw widget (@4)'),
    (0x6777d0, 0x8c830048, 'widget_animator_destroy: lw destroy flag (@0x48)'),
)
FOLDER_PINS = (   # (address, stock word, what it proves)
    (0x4dc1e4, 0x3c1c0053, 'folder_enter prologue'), (0x4dc1e8, 0x279cc36c, 'folder_enter prologue'), (0x4dc1ec, 0x0399e021, 'folder_enter prologue'),
    (0x4dc220, 0x04810002, 'folder_enter: bgez a0 (an index below 0 ...)'), (0x4dc228, 0xae400000, '... clears the layer: the root list is loaded again'),
    (0x4dc454, 0x24020004, 'folder_enter: a record of type 4 (a folder) ...'), (0x4dc458, 0x8e300034, '... type = record + 0x34'), (0x4dc45c, 0x16020068, '... is entered (bne to the type 1 / 8 tests otherwise)'),
    (0x4dc600, 0x16150049, 'folder_enter: type 1 (a playlist file) is parsed, any other type goes on'), (0x4dc604, 0x3a020008, 'folder_enter: xori 8'),
    (0x4dc72c, 0x02a2800b, 'folder_enter: movn: the return value is 1 unless the type is 8, which returns 8 (an audio file: the caller plays it)'),
    (0x4dc738, 0x3c1c0053, 'folder_back prologue'), (0x4dc73c, 0x279cbe18, 'folder_back prologue'), (0x4dc740, 0x0399e021, 'folder_back prologue'),
    (0x4dc748, 0x8f83b844, 'folder_back: v1 = &layer (GOT 0xa09c6c, FOLDER_LAYER)'),
    (0x4dc768, 0x2442ffff, 'folder_back: layer - 1'), (0x4dc76c, 0x1c40000c, 'folder_back: still above 0: one level up'), (0x4dc780, 0x00001025, 'folder_back: otherwise clear_foldervariate, and 0 is returned (the page closes)'),
    (0x4dc7d4, 0x8f84b84c, 'folder_back: a0 = the title buffer (GOT 0xa09a5c, FOLDER_TITLE)'), (0x4dc834, 0x24020001, 'folder_back: 1 is returned for the root list'),
    (0x4dc628, 0x8f84b768, 'folder_enter: a0 = the m3u path buffer (GOT 0xa08f5c, FOLDER_M3U)'),
    (0x4dc058, 0x3c1c0053, 'folder_reload prologue'), (0x4dc05c, 0x279cc4f8, 'folder_reload prologue'), (0x4dc060, 0x0399e021, 'folder_reload prologue'),
    (0x4dc07c, 0x28420002, 'folder_reload: layer < 2 loads the root list'),
    (0x534760, 0x8f93ae6c, 'the stock folder row: lw s3, GOT foldercover_flag (FOLDER_COVER, 0xa0a187), the flag that shows /mnt/mmc/.downpic/fd_<md5>.jpg in place of the icon'),
    (0x5345d8, 0x3c1c004d, 'is_folderplaying prologue'), (0x5345dc, 0x279c3f78, 'is_folderplaying prologue'), (0x5345e0, 0x0399e021, 'is_folderplaying prologue'),
    (0x534794, 0x8e020034, 'the stock folder row: type = record + 0x34'), (0x534798, 0x2442fffe, '... - 2'), (0x53479c, 0x2c420003, '... < 3 (types 2, 3, 4: a folder)'),
    (0x5347a8, 0x0411ff8b, 'the stock folder row: bal is_folderplaying'), (0x5347ac, 0x8e04000c, '... with a0 = the record url (+0xc)'),
    (0x53480c, 0x8e030034, 'the stock folder row: a type 8 record asks is_playing(1, ...)'), (0x534810, 0x14620008, '(bne type, 8)'),
    # a marked folder in the stock Delete and Add (class 1, docs/modules/folders.md): both read the record's type and load the folder with toolsLoadDirectory
    (0x4e1dcc, 0x8c430034, 'batch_delete_file class 1 loop: type = record + 0x34'), (0x4e1dd0, 0x24020004, '... compared with 4 (a folder)'), (0x4e1dd4, 0x14620033, '(bne: any other type is a file row)'),
    (0x4e1de8, 0x8f99b82c, 'a folder is read with toolsLoadDirectory(url) (GOT), its type 8 files leave the library'),
    (0x4e1b34, 0x1443001f, 'remove_file: a regular file (S_IFREG) is removed'), (0x4e1bb4, 0x1443ffe5, 'remove_file: a directory (S_IFDIR) ...'), (0x4e1bd4, 0x24c6f788, '... runs system of the string at 0x74f788, rm -rf of the path'),
    (0x4db878, 0x1262002a, 'batch_add_file class 1: a type 4 record (a folder) is expanded ...'), (0x4db938, 0x8f99b82c, '... with toolsLoadDirectory(url)'),
    (0x5ec414, 0x3c1c0042, 'toolsLoadDirectory prologue'), (0x5ec418, 0x279cc13c, 'toolsLoadDirectory prologue'), (0x5ec41c, 0x0399e021, 'toolsLoadDirectory prologue'),
    (0x4db93c, 0x0320f809, '... a0 = the record url (+0xc, the folder path), result in the tools deque'), (0x4db940, 0x8c44000c, '... (lw a0, 0xc(v0) in the call delay slot)'),
    (0x4db980, 0x8c430034, '... and each type 8 record of it'), (0x4db988, 0x14620080, '(bne type, 8: skipped) is added'),
)
RADIO_PINS = (   # (address, stock word, what it proves)
    (0x4e1130, 0x3c1c0052, 'stop_player prologue'), (0x4e1134, 0x279c7420, 'stop_player prologue'), (0x4e1138, 0x0399e021, 'stop_player prologue'),
    (0x4e114c, 0x0320f809, 'stop_player: jalr mclGetPlayStatus (1 = stopped: nothing to stop)'), (0x4e1164, 0x0320f809, 'stop_player: jalr mclSetMute(1)'),
    (0x4e1188, 0x0320f809, 'stop_player: jalr mclStop'),
    (0x4d7860, 0x3c1c0053, 'set_outputchannel prologue'), (0x4d7864, 0x279c0cf0, 'set_outputchannel prologue'), (0x4d7868, 0x0399e021, 'set_outputchannel prologue'),
    (0x4e4ab8, 0x00003025, 'start_player: move a2, zero (set_outputchannel(output, mode, 0))'), (0x4e4ac0, 0x02002825, 'start_player: move a1, s0 (the mode)'),
    (0x4e4ac4, 0x8f82a97c, 'start_player: lw v0, GOT g_headset_output (0xa0a130)'), (0x4e4acc, 0x0411cb64, 'start_player: bal set_outputchannel'),
    (0x4e4ad0, 0x8c440000, 'start_player: lw a0, (v0): the output is its first argument'),
    (0x4d75f0, 0x3c1c0053, 'set_devicevolume prologue'), (0x4d75f4, 0x279c0f60, 'set_devicevolume prologue'), (0x4d75f8, 0x0399e021, 'set_devicevolume prologue'),
    (0x5d87a8, 0x3c1c0043, 'mclSetPcmMode prologue'), (0x5d87ac, 0x279cfda8, 'mclSetPcmMode prologue'), (0x5d87b0, 0x0399e021, 'mclSetPcmMode prologue'),
    (0x5d6cb4, 0x3c1c0043, 'mclSetMute prologue'), (0x5d6cb8, 0x279c189c, 'mclSetMute prologue'), (0x5d6cbc, 0x0399e021, 'mclSetMute prologue'),
    (0x5d6378, 0x3c1c0043, 'mclGetOutputWay prologue'), (0x5d637c, 0x279c21d8, 'mclGetOutputWay prologue'), (0x5d6380, 0x0399e021, 'mclGetOutputWay prologue'),
    (0x5d8268, 0x3c1c0043, 'mclSetDacPwr prologue'), (0x5d826c, 0x279c02e8, 'mclSetDacPwr prologue'), (0x5d8270, 0x0399e021, 'mclSetDacPwr prologue'),
    (0x5d714c, 0x3c1c0043, 'mcl_tidalStartPlayer prologue'), (0x5d7150, 0x279c1404, 'mcl_tidalStartPlayer prologue'), (0x5d7154, 0x0399e021, 'mcl_tidalStartPlayer prologue'),
    (0x5d4dac, 0x3c1c0043, 'mclStop prologue'), (0x5d4db0, 0x279c37a4, 'mclStop prologue'), (0x5d4db4, 0x0399e021, 'mclStop prologue'),
    (0x5d6140, 0x3c1c0043, 'mclGetHciplayerStatus prologue'), (0x5d6144, 0x279c2410, 'mclGetHciplayerStatus prologue'), (0x5d6148, 0x0399e021, 'mclGetHciplayerStatus prologue'),
    (0x5d6154, 0x9042f2fe, 'mclGetHciplayerStatus: lbu v0, 0xa0f2fe (hciplayer says "playing")'), (0x5d6018, 0x8c42f354, 'mclGetPlayStatus: lw v0, 0xa0f354 (1 stopped, 2 playing, 3 paused)'),
    (0x5d4fc8, 0x3c1c0043, 'mclSetPause prologue'), (0x5d4fcc, 0x279c3588, 'mclSetPause prologue'), (0x5d4fd0, 0x0399e021, 'mclSetPause prologue'),
    (0x5d502c, 0x3c1c0043, 'mclSetResume prologue'), (0x5d5030, 0x279c3524, 'mclSetResume prologue'), (0x5d5034, 0x0399e021, 'mclSetResume prologue'),
    (0x4e2b7c, 0x27bdffd8, 'save_stop_player: addiu sp, sp, -0x28 (the trampoline resumes here)'), (0x4e2c0c, 0x0320f809, 'save_stop_player: jalr mclStop (after mclSetMute(1), usleep)'),
    (0x4e2c60, 0x27bdffd8, 'save_start_player: addiu sp, sp, -0x28 (the trampoline resumes here)'), (0x4e2cc4, 0x0320f809, 'save_start_player: jalr mclStartPlayer (the saved status is not 1)'),
    (0x5d7928, 0x27bdf9d0, 'mclStartPlayer: addiu sp, sp, -0x630 (the trampoline resumes here)'),
    (0x4cd838, 0x27bdffd0, 'on_backtoplayer_onclick: addiu sp, sp, -0x30 (the trampoline resumes here)'),
    (0x4cf354, 0x8e020000, 'on_wm_idle_status: lw v0, (dacoff_time) while nothing plays'), (0x4cf35c, 0x24420001, 'on_wm_idle_status: addiu v0, v0, 1'),
    (0x4cf360, 0xae020000, 'on_wm_idle_status: sw v0, (dacoff_time)'), (0x4cf364, 0x2842001f, 'on_wm_idle_status: slti v0, v0, 31'),
    (0x4cf370, 0x0320f809, 'on_wm_idle_status: jalr mclSetDacPwr(0) past 30 (a playing track zeroes the counter @0x4cf144)'), (0x4cf144, 0xae000000, 'on_wm_idle_status: sw zero, (dacoff_time) while playing'),
)
PLAYMORE_PINS = (   # (address, stock word, what it proves)
    (0x47a2e0, 0x10800059, 'init: beqz a0 (the trampoline resumes here)'),
    # stock's Delete handler 0x479804, which patch/playmore.c pm_on_delete does over (and stops): the confirm's kind, its two answers and what each deletes
    (0x479870, 0x24020003, 'Delete: the confirm is kind 3'), (0x4798ac, 0x2403000a, 'Delete: the answer 0xa'), (0x4798b8, 0x24030014, 'Delete: the answer 0x14'),
    (0x4798c0, 0x24040001, 'Delete: delete_playqueue_file(1) for 0x14 (the delay slot of its branch)'), (0x4798e8, 0x0320f809, 'Delete: jalr delete_playqueue_file'),
    (0x4e4d08, 0x3c1c0052, 'delete_playqueue_file prologue'), (0x4e4de0, 0x0320f809, 'delete_playqueue_file: jalr toolsClearDeqItem (the playing row leaves the queue)'),
    # stock's Add to playlist handler 0x479f00, which patch/playmore.c pm_on_addpl does over (and stops) with our picker: the call, its refusal and the stock picker's context
    (0x4f0494, 0x3c1c0052, 'player_addplayList prologue'), (0x4f0498, 0x279c80bc, 'player_addplayList prologue'), (0x4f049c, 0x0399e021, 'player_addplayList prologue'),
    (0x4f06e8, 0x0411a94c, 'player_addplayList: bal select_recordinit(the queue\'s size)'), (0x4f06f8, 0x0411a969, 'player_addplayList: bal set_selectindex(the play position)'),
    (0x479f20, 0x0320f809, 'Add to playlist: jalr player_addplayList'), (0x479f28, 0x2403fffb, 'Add to playlist: -5 is the message, the sheet stays'),
    (0x479f64, 0x3c050002, 'Add to playlist: the context is 0x2f001 (lui 2)'), (0x479f6c, 0x34a5f001, 'Add to playlist: the context is 0x2f001 (ori 0xf001)'),
    (0x479f78, 0x0320f809, 'Add to playlist: jalr navigator_to_with_context("playlist_page", 0x2f001)'),
    (0x47a320, 0x24060082, 'init: widget_move(dialog, 0, 130): the sheet is pinned at y 130'),
    (0x4d156c, 0x24a5e464, 'dispatcher: "dialog/playmore_dialog" string'),
    (0x4d1578, 0x8f99b5f8, 'dispatcher: loads dialog_playmore_dialog_init from the GOT'),
    (0x4d1580, 0x0320f809, 'dispatcher: jalr t9'),
    (0x4790d8, 0x8c830004, 'tap handler: dialog->y'), (0x4790dc, 0x8ca2001c, 'tap handler: pointer_event y (a tap above the sheet closes it)'),
    (0x47a2f0, 0x2405012c, 'init: widget_on(dialog, EVT_WINDOW_TO_BG 0x12c, 0x479000): the stock to-background handler, on the dialog'),
    (0x47902c, 0x24060082, 'to-background handler 0x479000: widget_move(dialog, 0, 130), which our handler undoes'),
    # why ours is bound on the list_view and not on the dialog: a handler bound later on the dialog would run before the stock one
    (0x6f886c, 0xac430020, 'emitter_on_with_tag: new->next = emitter->items'),
    (0x6f8870, 0xae020000, 'emitter_on_with_tag: emitter->items = new (a handler goes to the head: the newest runs first)'),
    (0x6f87a0, 0x00009825, 'emitter_dispatch: RET_OK after the last handler (the dialog\'s window event goes on to its children)'),
    (0x67ca70, 0x0411c0c3, 'window_manager_dispatch_window_event: bal widget_dispatch_recursive (the window event reaches the children)'),
    (0x66cce4, 0x0320f809, 'widget_foreach: visit(widget) first'),
    (0x66ccf0, 0x1440000b, 'widget_foreach: then its children, if the visit returned RET_OK (the dialog before its list_view)'),
    (0x61073c, 0x1443fff6, 'list_view_on_event: RET_OK for an event it does not handle (0x12c reaches the list_view\'s emitter)'),
    # why a restacked Sleep Timer page of ours needs no refresh from pm_on_sleep: stock's restack delivers EVT_WINDOW_TO_FG to it, and our page's own handler (patch/m1plus.c page_refresh) re-reads the state
    (0x67cbe8, 0x2405012d, 'window_manager_switch_to (animation 0): a1 = EVT_WINDOW_TO_FG 0x12d ...'), (0x67cbf4, 0x0411ff88, '... window_manager_dispatch_window_event(new window, 0x12d)'),
)
PULLDOWN_OPEN_SITES = (0x4cdb34, 0x4cdb5c)
PULLDOWN_DIALOG_SITE = 0x4cdb04   # on_wm_tsmove_fun: the `bal navigator_to` that opens the pull-down dialog (modal: it returns once the dialog is quit)
PULLDOWN_SITE_WORDS = ((PULLDOWN_OPEN_SITES[0], 0x0411115f), (PULLDOWN_OPEN_SITES[1], 0x04111155), (PULLDOWN_DIALOG_SITE, 0x0411116b))   # the two `bal navigator_to` (0x4d20b4) words the hook replaces
PULLDOWN_PINS = (   # (address, stock word, what it proves)
    (0x476520, 0x1080003c, 'init: beqz a0 (the trampoline resumes here)'),
    (0x4d1fa4, 0x24a5dec0, 'dispatcher: "dialog/dropdown_dialog" string'),
    (0x4d1fb0, 0x8f99b6c0, 'dispatcher: loads dialog_dropdown_dialog_init from the GOT'),
    (0x4d1fb8, 0x0320f809, 'dispatcher: jalr t9'),
    (0x476544, 0x24050103, 'init: widget_on(dialog, 0x103 pointer up, 0x475900)'),
    (0x476564, 0x240500ff, 'init: widget_on(dialog, 0xff pointer down, 0x47575c)'),
    (0x476584, 0x24050101, 'init: widget_on(dialog, 0x101 pointer move, 0x475bf8)'),
    (0x4765a4, 0x2405012e, 'init: widget_on(dialog, 0x12e, 0x4756fc)'),
    (0x4745d8, 0x2405010c, 'tile visitor 0x474540: widget_on(tile image, EVT_CLICK 0x10c): the tiles take pointer clicks only, no key event'),
    (0x4765e8, 0x0411fdb5, 'init: bal dropdown_showface (0x475cc0), the last call before the init returns 0'),
)
PULLDOWN_FLAG_PINS = (   # (address, stock word, what it proves)
    (0x4cdb14, 0x8fbc0010, 'on_wm_tsmove_fun: lw gp, 0x10(sp) after navigator_to("dialog/dropdown_dialog") returned 0xd'),
    (0x4cdb18, 0x8f82a954, 'on_wm_tsmove_fun: lw v0, GOT playsetinto_flag (0xa0a16c): the flag of 2 opens Playback Settings'),
    (0x4cdb28, 0x8f82a964, 'on_wm_tsmove_fun: lw v0, GOT syssetinto_flag (0xa0a168)'),
    (0x4cdb2c, 0x8f848020, 'on_wm_tsmove_fun: lw a0, GOT page 0x750000'), (0x4cdb30, 0x8f99a700, 'on_wm_tsmove_fun: lw t9, GOT navigator_to'),
    (PULLDOWN_OPEN_SITES[0] + 4, 0x2484ded8, 'its delay slot: a0 = "playset/playset_page"'),
    (0x4cdb40, 0x8f82a964, 'on_wm_tsmove_fun: lw v0, GOT syssetinto_flag (the second test)'),
    (PULLDOWN_OPEN_SITES[1] + 4, 0x2484def0, 'its delay slot: a0 = "systemset/sysset_page"'),
    (PULLDOWN_DIALOG_SITE + 4, 0x2484dec0, 'its delay slot: a0 = "dialog/dropdown_dialog"'),
    # the power key's long press (on_wm_keylong_fun 0x4ce03c), which the Power Off tile repeats: the two guard words, standby_mode = 1, awake_screen, the msg_poweroff text in a kind 1 context, the modal confirm, Yes (0xa) -> poweroff_page, else standby_mode = 0
    (0x4ce064, 0x8f91b360, 'key long press: lw s1, GOT standby_mode (0xa0a100)'), (0x4ce06c, 0x1043002d, 'key long press: standby_mode == 2 returns'), (0x4ce074, 0x8f84b06c, 'key long press: lw a0, GOT 0xa0a0fc (POWERKEY_BLOCK)'),
    (0x4ce07c, 0x10830029, 'key long press: that word == 2 returns'), (0x4ce0ac, 0xae320000, 'key long press: sw s2 (1), (s1): standby_mode = 1'), (0x4ce0b0, 0x0411657d, 'key long press: bal awake_screen (0x4e76a8)'),
    (0x4ce0dc, 0xafb20018, 'key long press: sw s2 (1), 0x18(sp): the confirm context\'s kind = 1'), (0x4ce0d0, 0x24060200, 'key long press: a2 = 0x200, the text size'),
    (0x4ce0e8, 0x0411fb73, 'key long press: bal getFormatString (0x4cceb8)'), (0x4ce0ec, 0x2484df54, 'key long press: a0 = "msg_poweroff"'), (0x4ce100, 0x04110fde, 'key long press: bal navigator_to_with_context'), (0x4ce104, 0x24848840, 'key long press: a0 = "dialog/confirminfo_dialog"'),
    (0x4ce10c, 0x1443000c, 'key long press: bne v0, 0xa: only Yes goes on'), (0x4ce11c, 0x04110fe5, 'key long press: bal navigator_to'), (0x4ce120, 0x248483fc, 'key long press: a0 = "poweroff_page"'), (0x4ce144, 0xae200000, 'key long press: sw zero, (s1): standby_mode = 0 after anything but Yes'),
    (0x4cdb0c, 0x2403000d, 'on_wm_tsmove_fun: v1 = 0xd, what a tile quits the dialog with'), (0x4cdb10, 0x14430014, 'on_wm_tsmove_fun: any other result skips the page opening (bne v0, v1, 0x4cdb64)'),
    (0x4cdac8, 0x8f82a9ac, 'on_wm_tsmove_fun: lw v0, GOT pressdown_y (0xa0a150)'), (0x4cdacc, 0x8c440000, 'on_wm_tsmove_fun: lw a0, (v0): pressdown_y'),
    (0x4cdad0, 0x28820051, 'on_wm_tsmove_fun: slti v0, a0, 0x51 (81: row 1 tiles start at y 51, so a hold quit resets pressdown_y >= 81)'), (0x4cdad4, 0x10400023, 'on_wm_tsmove_fun: beqz v0, return'),
    (0x475b0c, 0x8f82a958, 'System tile handler 0x475ad8: lw v0, GOT 0xa0a120 (DROPDOWN_BUSY; the Playback handler 0x475b68 reads the same word at 0x475b9c)'), (0x475b9c, 0x8f82a958, 'Playback tile handler: the same word'),
    (0x475b28, 0x8f99a960, 'System tile handler: lw t9, GOT airplayGetFlag (0x5d1834)'), (0x475b3c, 0x8f99a830, 'System tile handler: lw t9, GOT dialog_quit (0x653578)'),
    (0x475b40, 0x2405000d, 'System tile handler: a1 = 0xd'), (0x475b44, 0x0320f809, 'System tile handler: jalr dialog_quit(a0 = the handler\'s ctx, the dialog)'),
    (0x475af8, 0x8f91a964, 'System tile handler 0x475ad8: lw s1, GOT syssetinto_flag'), (0x475b04, 0x14400013, 'System tile handler: bnez v0, return (a nonzero flag does nothing)'),
    (0x475b88, 0x8f91a954, 'Playback tile handler 0x475b68: lw s1, GOT playsetinto_flag'), (0x475b94, 0x14400013, 'Playback tile handler: bnez v0, return'),    # the AirPlay and DLNA tiles call stock's own switches: each flips one setting byte and persists it ([SYSSET] AIRPLAY / DLNA); the network-status timer (0x4d009c) then starts or stops the service to match
    (0x507d84, 0x8f82afc4, 'airplay_switch 0x507d78: lw v0, GOT 0xa0a1dd (the AirPlay setting byte, AIRPLAY_FLAG)'), (0x507da0, 0x38840001, 'airplay_switch: xori a0, a0, 1 (flip)'), (0x507da8, 0xa0440000, 'airplay_switch: sb a0, (v0) (store the byte; the delay slot of the tail call that writes the ini)'),
    (0x507d50, 0x8f82afc0, 'dlna_switch 0x507d44: lw v0, GOT 0xa0a1de (the DLNA setting byte, DLNA_FLAG)'), (0x507d6c, 0x38840001, 'dlna_switch: xori a0, a0, 1 (flip)'), (0x507d74, 0xa0440000, 'dlna_switch: sb a0, (v0) (store the byte; the delay slot of the tail call that writes the ini)'),
    (0x4d00ec, 0x8f99b494, 'on_wm_timer_networkstatus 0x4d009c: lw t9, GOT airplay_start (0x507dac), which starts or stops shairport to match the byte'), (0x4d00f0, 0x0320f809, 'on_wm_timer_networkstatus: jalr airplay_start'),
    (0x4d0120, 0x8f99b498, 'on_wm_timer_networkstatus: lw t9, GOT dmr_serverstart (0x508a24), which starts or stops the DLNA renderer to match the byte'), (0x4d0124, 0x0320f809, 'on_wm_timer_networkstatus: jalr dmr_serverstart'),
)
# Hook 38: on_wm_idle_status's check_usb_status call (`lw t9, GOT; bal`, nop, `lw gp` after; the result is not read) becomes `jal pd_usb_poll` (patch/pulldown.c, docs/modules/pulldown.md "The USB gate").
# With state 2, no cable and no usbmode_page in the stack it drops the USB page's pending byte and stores 1, so the same call's unplug branch resets it. Every idle pass, from boot: one load, then stock.
USBPOLL_SITE = 0x4cf210
USBPOLL_PINS = (
    (0x4cf20c, 0x8f99b454, 'on_wm_idle_status: lw t9, GOT check_usb_status'), (USBPOLL_SITE, 0x0411fc9d, 'on_wm_idle_status: bal check_usb_status (the hook replaces it)'),
    (0x4cf214, 0x00000000, 'its delay slot: nop'), (0x4cf218, 0x8fbc0010, 'on_wm_idle_status: lw gp after the call (the result is not read)'),
    (0x4ce5dc, 0x1653000f, 'check_usb_status, cable in: bne s2 (the state), 1: only state 1 asks the host'), (0x4ce5e8, 0x0320f809, 'jalr toolsGetpclinkStatus'),
    (0x4ce5f0, 0x14520012, 'bne v0, s2: no host answer keeps 1 (then 0x4ce604 stores 2 and 0x4ce614 asks for the page)'),
    (0x4ce488, 0x3c1c0054, 'check_usb_status prologue (pd_usb_poll calls it)'), (0x4ce48c, 0x279ca0c8, 'check_usb_status prologue'), (0x4ce490, 0x0399e021, 'check_usb_status prologue'),
    # the stop of USB DAC mode: usbmode_exit alone calls config_usbdac_lookback(0), when 0xa0a1c8 (POWER_FLAG) is 1; check_usb_status's unplug runs only the uac_device_config.sh / storage_config.sh stop script, which does not end uac2_loopback
    (0x4e8a38, 0x3c1c0052, 'config_usbdac_lookback prologue (pd_usb_poll calls it with 0)'), (0x4e8a3c, 0x279cfb18, 'config_usbdac_lookback prologue'), (0x4e8a40, 0x0399e021, 'config_usbdac_lookback prologue'),
    (0x4e8a64, 0x14820055, 'config_usbdac_lookback: bne a0, 1: any other argument is the stop, which reads no global'), (0x4e8bcc, 0x1040fff0, 'config_usbdac_lookback stop: beqz v0: no uac2_loopback process, nothing is killed'),
    (0x4e8bd8, 0x8f99f328, 'config_usbdac_lookback stop: lw t9, GOT system (killall -9 uac2_loopback)'),
    (0x547384, 0x14620022, 'usbmode_exit: bne v1 (POWER_FLAG), 1: DAC mode only reaches the stop at 0x5473b0'), (0x5473b0, 0x8f99c314, 'usbmode_exit: lw t9, GOT config_usbdac_lookback'), (0x5473b8, 0x00002025, 'usbmode_exit: a0 = 0 (the stop)'),
)
# Hook 39: on_wm_timer_dialogresponse's read of the USB page's pending byte (`lbu v1, -0x772f(v0)`; `beqz v1, 0x4cf5d4`, delay slot `lw s0, GOT 0xa10000`) becomes `j pod_usb_site; nop`. The stub asks
# pd_usb_take, which drops the request when the cable is gone (and unplugs a state 2 at once through pd_usb_poll), then runs the branch as stock (both paths get s0, and v0 the 0xa10000 page the open path's `sb zero, -0x772f(v0)` uses). Every timer pass: one load.
USBTAKE_SITE, USBTAKE_OPEN, USBTAKE_SKIP = 0x4cf55c, 0x4cf568, 0x4cf5d4
USBTAKE_PINS = (
    (0x4cf4d8, 0x14620020, 'on_wm_timer_dialogresponse: bne v1, v0, 0x4cf55c (the other way to the site)'), (0x4cf4dc, 0x8f8280b4, 'its delay slot: lw v0, GOT 0xa10000'),
    (0x4cf558, 0x8f8280b4, 'lw v0, GOT 0xa10000'), (USBTAKE_SITE, 0x904388d1, 'lbu v1, -0x772f(v0): the pending byte (the hook replaces it)'),
    (0x4cf560, 0x1060001c, 'beqz v1, 0x4cf5d4: nothing pending (the hook replaces it)'), (0x4cf564, 0x8f9080b4, 'its delay slot: lw s0, GOT 0xa10000 (the stub runs it on both paths)'),
    (USBTAKE_OPEN, 0x8f99804c, 'the open path: lw t9, GOT window_manager'), (0x4cf56c, 0x0320f809, 'jalr window_manager'), (0x4cf570, 0xa04088d1, 'its delay slot: sb zero, -0x772f(v0): the byte cleared'),
    (0x4cf5c4, 0x04110abb, 'bal navigator_to'), (0x4cf5c8, 0x2484e0c8, 'a0 = "usbmode_page"'), (0x4cf5cc, 0x8fbc0018, 'lw gp, 0x18(sp)'), (0x4cf5d0, 0x8f9080b4, 'lw s0, GOT 0xa10000'),
    (USBTAKE_SKIP, 0x920288d0, 'the next check: lbu v0, -0x7730(s0) (s0 the page, from either path)'),
)
# The swipe's two gates (docs/modules/pulldown.md "Swipe gates and the window stack"): on_wm_tsmove_fun refuses to open the pull-down while lockscreen_pageflag (0xa0a11c) is 1 or dropdown_menu_state (0xa0a14c) is not 0;
# the first is stored only by the lock page's init (1) and its EVT_WINDOW_CLOSE handler (0), the second only by the pull-down's own handlers and tsmove (its 0 by the dialog's EVT_WINDOW_CLOSE handler 0x4756fc).
TSDOWN_PINS = (   # (address, stock word, what it proves)
    (0x4cd9c8, 0x8f82a9a0, 'on_wm_tsdown_fun 0x4cd988: lw v0, GOT dropdown_menu_state (0xa0a14c)'), (0x4cd9cc, 0x8c420000, 'on_wm_tsdown_fun: lw v0, (v0): the state'),
    (0x4cd9d0, 0x10400003, 'on_wm_tsdown_fun: beqz v0, store (state 0 stores pressdown_y)'), (0x4cd9d8, 0x14430005, 'on_wm_tsdown_fun: bne v0, 3: any state but 0 and 3 skips the store'),
    (0x4cd9e0, 0x8f82a9ac, 'on_wm_tsdown_fun: lw v0, GOT pressdown_y (0xa0a150)'), (0x4cd9e4, 0x8ca3001c, 'on_wm_tsdown_fun: lw v1, 0x1c(a1): the event\'s y'),
    (0x4cd9e8, 0xac430000, 'on_wm_tsdown_fun: sw v1, (v0): pressdown_y = y'),
    (0x4cda9c, 0x8f82b368, 'on_wm_tsmove_fun: lw v0, GOT lockscreen_pageflag (0xa0a11c)'), (0x4cdaa0, 0x8c430000, 'on_wm_tsmove_fun: lw v1, (v0)'),
    (0x4cdaa4, 0x24020001, 'on_wm_tsmove_fun: v0 = 1'), (0x4cdaa8, 0x1062002e, 'on_wm_tsmove_fun: beq v1, 1: the lock flag set returns without opening'),
    (0x4cdab8, 0x8f82a9a0, 'on_wm_tsmove_fun: lw v0, GOT dropdown_menu_state'), (0x4cdabc, 0x8c440000, 'on_wm_tsmove_fun: lw a0, (v0)'),
    (0x4cdac0, 0x14800028, 'on_wm_tsmove_fun: bnez a0: a nonzero state returns without opening'),
    (0x5419ac, 0x24030001, 'screensaver_page_init: v1 = 1'), (0x5419bc, 0x8f82b368, 'screensaver_page_init: lw v0, GOT lockscreen_pageflag'),
    (0x5419c8, 0xac430000, 'screensaver_page_init: sw v1, (v0): the lock flag is set to 1 (its only store of 1)'),
    (0x540dac, 0x8f82b368, 'lock page EVT_WINDOW_CLOSE handler 0x540da0: lw v0, GOT lockscreen_pageflag'), (0x540db0, 0xac400000, 'lock page EVT_WINDOW_CLOSE handler: sw zero, (v0): the only store of 0'),
    (0x47570c, 0x8f82a9a0, 'dropdown dialog EVT_WINDOW_CLOSE handler 0x4756fc: lw v0, GOT dropdown_menu_state'), (0x475728, 0xac400000, 'dropdown dialog EVT_WINDOW_CLOSE handler: sw zero, (v0): the only store of 0'),
    # the close handler removes only the refresh timer in the global 0x980de0, never the slide timer; the slide callback's last frame stores state 3 with no check that the dialog is closing (m1plus's pd_on_close cancels the slide timer)
    (0x4765c0, 0x24c656fc, 'init: the close handler\'s address, a2 = 0x470000 + 0x50ec (0x4756fc), bound to 0x12e at 0x4765a4'),
    (0x475724, 0x8f90a9a4, 'close handler 0x4756fc: lw s0, GOT 0x980de0 (the refresh timer\'s id)'), (0x47572c, 0x8e050000, 'close handler: lw a1, (s0): the id'),
    (0x475734, 0x8f99a854, 'close handler: lw t9, GOT widget_remove_timer (0x66ceb0)'), (0x475738, 0x0320f809, 'close handler: jalr widget_remove_timer: its only timer call'),
    (0x475acc, 0x24030003, 'slide callback 0x47596c, last opening frame: v1 = 3'), (0x475ad4, 0xac430000, 'slide callback: sw v1, (dropdown_menu_state): state 3, no check that the dialog is closing'),
    (0x47576c, 0x8f99a83c, 'pointer-down handler 0x47575c: lw t9, GOT widget_get_prop (0x66b8bc)'), (0x475798, 0x26458168, 'pointer-down handler: a1 = "timer_idex" (0x748168), the slide timer\'s id property'),
    (0x475794, 0x0320f809, 'pointer-down handler: jalr widget_get_prop(dlg, "timer_idex", &v)'), (0x4757a4, 0x8f99a84c, 'pointer-down handler: lw t9, GOT value_uint32 (0x716580)'),
    (0x4757b4, 0x10430019, 'pointer-down handler: beq v0, -1: no slide timer, nothing to cancel'), (0x4757bc, 0x8f99a850, 'pointer-down handler: lw t9, GOT timer_count (0x667acc)'),
    (0x4757c8, 0x10400014, 'pointer-down handler: beqz timer_count: no timer, nothing to cancel'),
    (0x4757e4, 0x8f99a854, 'pointer-down handler: lw t9, GOT widget_remove_timer (0x66ceb0)'), (0x4757e8, 0x0320f809, 'pointer-down handler: jalr widget_remove_timer(dlg, id)'),
    (0x4757fc, 0x0320f809, 'pointer-down handler: jalr value_set_uint32(&v, -1)'), (0x475814, 0x0320f809, 'pointer-down handler: jalr widget_set_prop(dlg, "timer_idex", &v)'),
    # the third gate, usblink_status (0xa0a114) 2: written only by check_usb_status (0, 1, 2) and usbmode_exit (3); pd_usb_poll stores 1 for a stale 2 so the idle poll's own unplug branch runs
    (0x4cda44, 0x24100002, 'on_wm_tsmove_fun: s0 = 2'), (0x4cda70, 0x8f82a95c, 'on_wm_tsmove_fun: lw v0, GOT usblink_status'), (0x4cda74, 0x8c420000, 'on_wm_tsmove_fun: lw v0, (v0)'),
    (0x4cda78, 0x1050003a, 'on_wm_tsmove_fun: beq v0, s0: only state 2 returns without opening'),
    (0x4ce4cc, 0x8f82a908, 'check_usb_status 0x4ce488: lw v0, GOT usbdet_value (0xa0a118, POWER_EXT)'), (0x4ce4d4, 0x16630059, 'check_usb_status: bne s3 (usbdet_value), v1 (1): no cable goes to the unplug branch 0x4ce63c'),
    (0x4ce5f8, 0x24030002, 'check_usb_status: v1 = 2 (the host answered)'), (0x4ce604, 0xae230000, 'check_usb_status: sw v1, usblink_status'), (0x4ce614, 0xa06288d1, 'check_usb_status: sb v0 (1), 0xa088d1: the USB page pending'),
    (0x4ce63c, 0x8e020000, 'check_usb_status unplug: lw v0, usbdet_value'), (0x4ce640, 0x1440ffa0, 'check_usb_status unplug: bnez: a cable returns'),
    (0x4ce650, 0x7c110844, 'check_usb_status unplug: ins s1, zero, 1, 1 (state & ~2)'), (0x4ce654, 0x1622fff1, 'check_usb_status unplug: bne s1, 1: only states 1 and 3 are reset (2 is skipped)'),
    (0x4ce66c, 0x1451000a, 'check_usb_status unplug: bne v0, s1: only state 1 runs a stop script (uac_device_config.sh stop when the byte 0xa0a1c8 is 1, else storage_config.sh stop)'), (0x4ce6b8, 0x2484e028, 'check_usb_status unplug: a0 = "storage_config.sh stop"'),
    (0x4ce6a0, 0x0320f809, 'check_usb_status unplug: jalr toolsSetpclinkStatus(0)'), (0x4ce6a4, 0xae000000, 'check_usb_status unplug: sw zero, usblink_status'),
    (0x5473f0, 0x8f82a95c, 'usbmode_exit: lw v0, GOT usblink_status'), (0x5473f4, 0x24030003, 'usbmode_exit: v1 = 3'), (0x5473f8, 0xac430000, 'usbmode_exit: sw v1: its only store, 3'),
)
TSDOWN_PROLOGUE = (0x3c1c0054, 0x279cabc8, 0x0399e021)   # on_wm_tsdown_fun's PIC prologue (lui gp, 0x54; addiu gp, gp, -0x5438; addu gp, gp, t9)

# Settings > General > Language (patch/language.c, docs/modules/language.md): stock's row handler of systemset/language_page (0x4a8710, bound to each of its 13 rows by the init 0x4a8b10): the word is stored,
# [SYSSET] LANGUAGE saved, switch_language(word) loads the locale (the window manager re-translates every open window and our font forms follow EVT_LOCALE_CHANGED), then change_lanflag = 1,
# homemenu_changeflag = 2 and navigator_back_to_home(): the Home foreground callback 0x536458 resets the menu index and rebuilds the menu in the new language. The same word is nothing.
LANGUAGE_PINS = (   # (address, stock word, what it proves)
    (0x4a8750, 0x8f92afac, 'row handler 0x4a8710: lw s2, GOT language (0xa0a1d8)'),
    (0x4a8760, 0x8e540000, 'row handler: lw s4, (s2): the current word'),
    (0x4a8764, 0x1282004d, "row handler: beq s4, v0 (the row's number): the same language does nothing"),
    (0x4a8858, 0x24c68be8, 'row handler: a2 = "LANGUAGE"'),
    (0x4a885c, 0xae500000, 'row handler: sw s0, (s2): the word is stored first'),
    (0x4a8860, 0x0320f809, 'row handler: jalr write_int_config(word, "SYSSET", "LANGUAGE")'),
    (0x4a8864, 0x24a58810, 'row handler: a1 = "SYSSET" (the delay slot)'),
    (0x4a886c, 0x8f99afb0, 'row handler: lw t9, GOT switch_language'),
    (0x4a8870, 0x0320f809, 'row handler: jalr switch_language(word)'),
    (0x4a8874, 0x8e440000, 'row handler: a0 = the stored word (the delay slot)'),
    (0x4a8878, 0x24030001, 'row handler: v1 = 1'),
    (0x4a8880, 0x8f82afb4, 'row handler: lw v0, GOT change_lanflag (0xa0a159)'),
    (0x4a8888, 0xa0430000, 'row handler: sb 1, change_lanflag'),
    (0x4a888c, 0x24030002, 'row handler: v1 = 2'),
    (0x4a8890, 0x8f82aa10, 'row handler: lw v0, GOT homemenu_changeflag (0xa0a170)'),
    (0x4a8894, 0x0320f809, 'row handler: jalr navigator_back_to_home (the last call)'),
    (0x4a8898, 0xac430000, 'row handler: sw 2, homemenu_changeflag (the delay slot: stored before the call)'),
    (0x4cccf4, 0x2484ffff, 'switch_language: a0 - 1'),
    (0x4cccfc, 0x2c82000c, 'switch_language: sltiu a0, 12: the words 1 .. 12 index the locale table'),
    (0x4ccd04, 0x10400009, 'switch_language: anything else loads zh_CN (the default)'),
    (0x4ccd30, 0x2484de0c, 'switch_language default: a0 = "zh_CN"'),
    (0x4d23f0, 0x0320f809, 'navigator_back_to_home: jalr window_manager'),
    (0x4d2404, 0x8f99b6d8, 'navigator_back_to_home: lw t9, GOT window_manager_back_to_home'),
    (0x4d2408, 0x03200008, 'navigator_back_to_home: jr t9 (a tail call)'),
    (0x536488, 0x8f93afb4, 'Home foreground callback 0x536458: lw s3, GOT change_lanflag'),
    (0x53648c, 0x92620000, 'Home callback: lbu v0, (s3)'),
    (0x536490, 0x10400008, 'Home callback: beqz v0: no language change'),
    (0x536498, 0x8f99aa24, 'Home callback: lw t9, GOT reset_homemenu_index'),
    (0x5364a0, 0x24040001, 'Home callback: reset_homemenu_index(1)'),
    (0x5364a4, 0x24020002, 'Home callback: v0 = 2'),
    (0x5364ac, 0xae420000, 'Home callback: sw 2, homemenu_changeflag'),
    (0x5364b0, 0xa2600000, 'Home callback: sb zero, change_lanflag'),
    (0x4e69b4, 0x8f83afac, 'config_init: lw v1, GOT language'),
    (0x4e69c0, 0xac620000, 'config_init: sw v0, (v1): the word is atoi of [SYSSET] LANGUAGE, not clamped'),
    (0x748be8, 0x474e414c, 'the string "LANG(UAGE)"'),
    (0x748bec, 0x45474155, 'the string "(LANG)UAGE"'),
    (0x980f10, 0x0074c334, "language page's key table 0x980f10: row 0"),
    (0x980f14, 0x0074c344, "language page's key table 0x980f10: row 1"),
    (0x980f18, 0x0074c354, "language page's key table 0x980f10: row 2"),
    (0x980f1c, 0x0074c360, "language page's key table 0x980f10: row 3"),
    (0x980f20, 0x0074c370, "language page's key table 0x980f10: row 4"),
    (0x980f24, 0x0074c37c, "language page's key table 0x980f10: row 5"),
    (0x980f28, 0x0074c388, "language page's key table 0x980f10: row 6"),
    (0x980f2c, 0x0074c394, "language page's key table 0x980f10: row 7"),
    (0x980f30, 0x0074c3a0, "language page's key table 0x980f10: row 8"),
    (0x980f34, 0x0074c3ac, "language page's key table 0x980f10: row 9"),
    (0x980f38, 0x0074c3b8, "language page's key table 0x980f10: row 10"),
    (0x980f3c, 0x0074c3c4, "language page's key table 0x980f10: row 11"),
    (0x980f40, 0x0074c3d0, "language page's key table 0x980f10: row 12"),
)
# Settings > General > Date & Time (patch/datetime.c, docs/modules/datetime.md): the three stock pages behind System list row 5 (system_time). typedatetime_page (init 0x4af7b8) holds the Auto row
# (-> autosynctime_page), the Manual row (-> datetime_page; disabled while auto time is on, 0x4af6d4) and the 24-hour switch 0x4af5b0. autosynctime_page's click handler 0x4a3018 is the switch (row 0) and
# the zone rows (row n is the zone n - 2); its page builder 0x4a2e84 makes the zone rows only while auto time is ON (movz at 0x4a2ed4: the byte 0 leaves the one switch row). datetime_page's confirm 0x4a61cc
# reads the five selectors and calls set_systime, then navigator_back.
DATETIME_PINS = (   # (address, stock word, what it proves)
    (0x4a2ec8, 0x90530000, 'zone page builder 0x4a2e84: lbu s3, (auto_sync_nettime)'), (0x4a2ed4, 0x0073100a, 'zone page builder: movz v0, v1 (1), s3: auto time off leaves the one switch row; on shows the zone rows'),
    (0x4a3070, 0x14400020, 'zone page click 0x4a3018: bnez row, 0x4a30f4: row 0 is the switch'), (0x4a3078, 0x8f83aea8, 'auto switch: lw v1, GOT auto_sync_nettime'), (0x4a307c, 0x90640000, 'auto switch: lbu a0, (v1)'),
    (0x4a3080, 0x10800018, 'auto switch: beqz a0: from off'), (0x4a3084, 0x8f82aebc, 'auto switch: lw v0, GOT sync_nettime_flag'), (0x4a3088, 0xa0400000, 'auto switch, from on: sb zero, (v0): no sync wanted'),
    (0x4a308c, 0xa0600000, 'auto switch, from on: sb zero, (v1): the byte off'), (0x4a30a0, 0x24c6bdac, 'auto switch: a2 = "AUTOSYNCTIME"'), (0x4a30a4, 0x0320f809, 'auto switch: jalr write_int_config(byte, "SYSSET", ...)'),
    (0x4a30a8, 0x24a58810, 'auto switch: a1 = "SYSSET"'), (0x4a30e4, 0x24040001, 'auto switch, from off: a0 = 1'), (0x4a30e8, 0xa0440000, 'auto switch, from off: sb a0, (v0): a sync is wanted (networktime_adjust_thd runs it)'),
    (0x4a30f0, 0xa0640000, 'auto switch, from off: sb a0, (v1): the byte on, in the delay slot of the branch back to the save'),
    (0x4a30fc, 0x2450fffe, 'zone click: s0 = row - 2'), (0x4a3104, 0x1290ffee, 'zone click: beq s4, s0: the zone that is chosen already does nothing'), (0x4a31f0, 0x24c6bdbc, 'zone click: a2 = "TIMEZONE"'),
    (0x4a31f4, 0xae700000, 'zone click: sw s0, (time_zone) in the delay slot of the save: the word first'), (0x4a31f8, 0x0320f809, 'zone click: jalr write_int_config(index, "SYSSET", "TIMEZONE")'),
    (0x4a31fc, 0x24a58810, 'zone click: a1 = "SYSSET"'),
    (0x4af5d4, 0x8f91b098, '24-hour switch 0x4af5b0: lw s1, GOT time24hflag'), (0x4af5e0, 0x38440001, '24-hour switch: xori a0, v0, 1'), (0x4af5e4, 0x0320f809, '24-hour switch: jalr change_time24h_12h(new)'),
    (0x4af5e8, 0xa2240000, '24-hour switch: sb a0, (s1) in the delay slot: the byte first'), (0x4af600, 0x24c6cfd4, '24-hour switch: a2 = "TIME24H"'), (0x4af604, 0x0320f809, '24-hour switch: jalr write_int_config(byte, "SYSSET", "TIME24H")'),
    (0x4af608, 0x24a58810, '24-hour switch: a1 = "SYSSET"'),
    (0x4e6ad4, 0x2c430002, 'config_init: TIME24H sltiu v1, v0, 2'), (0x4e6ad8, 0x0043200b, 'config_init: movn a0, v0, v1: 0 and 1 kept, else 1'),
    (0x4af6d4, 0x8f82aea8, 'Manual row refresh 0x4af638: lw v0, GOT auto_sync_nettime'), (0x4af6dc, 0x10400017, 'Manual row refresh: beqz: the row is enabled only while auto time is off'),
    (0x4a63d0, 0x0320f809, 'manual time page init 0x4a635c: jalr get_systime(&minute, &hour, &day, &month, &year)'), (0x4a6508, 0x240507e6, 'manual time page: a1 = 2022 (the year selector clamp)'),
    (0x4a650c, 0x2c42001d, 'manual time page: sltiu v0, v0, 29: 2022 .. 2050 kept, else 2022'), (0x4a652c, 0x2ca5000c, 'manual time page: sltiu a1, a1, 12 (month - 1)'), (0x4a654c, 0x2ca5001f, 'manual time page: sltiu a1, a1, 31 (day - 1)'),
    (0x4a6320, 0x8fa60024, 'confirm 0x4a61cc: a2 = the day selector'), (0x4a632c, 0x0320f809, 'confirm: jalr set_systime(year, month, day, hour, minute): the call that sets the clock'), (0x4a6338, 0x8f99aad0, 'confirm: t9 = navigator_back (0x4d2410)'),
    (0x4a6354, 0x03200008, 'confirm: jr t9: navigator_back'), (0x4d8020, 0x8fa2001c, 'get_systime: the minute from the tm'), (0x4d8068, 0x3c1c0053, 'set_systime 0x4d8068: PIC prologue'),
    (0x4d80b4, 0x8f99b79c, 'set_systime: lw t9, GOT toolsSetRtcTime'), (0x4d80c4, 0x0320f809, 'set_systime: jalr toolsSetRtcTime(0, minute, hour, day, month, year): date -s, then hwclock -w(u)'),
)
# Sleep Timer (patch/sleeptimer.c, docs/modules/sleeptimer.md): systemset/powermanager_page's view_sleep as its handlers write it. The switch 0x4aa540 xors the byte sleepflag and stores 0 in the word sleep_time (in the delay
# slot of the refresh 0x4aa384), saving nothing and calling no timer reset; Back (0x4a9c30) and the top-right Now Playing button (0x4a97f8) store (hour * 60 + minute) * 60 from the two selectors (hours 0 .. 3, minutes
# 0 .. 59: the options set at 0x4a99e4 / 0x4a9a5c) and save nothing either. The countdown (to_poweroptions's tail, 0x4cea8c): while the byte is set and the word is above 0, one is taken per tick; at 0 the byte is
# cleared and poweroff_page opens. So the word is the count left, not the time that was chosen. The refresh shows the selectors from the word (hours = word / 3600, minutes = word % 3600 / 60).
SLEEPTIMER_PINS = (   # (address, stock word, what it proves)
    (0x4aa550, 0x8f83afe4, 'sleep switch 0x4aa540: lw v1, GOT sleepflag (0xa0a1b4)'), (0x4aa560, 0x90620000, 'sleep switch: lbu v0, (v1)'), (0x4aa568, 0x38420001, 'sleep switch: xori v0, v0, 1'),
    (0x4aa56c, 0xa0620000, 'sleep switch: sb v0, (v1): the byte first'), (0x4aa570, 0x8f82afd4, 'sleep switch: lw v0, GOT sleep_time (0xa0a1b0)'), (0x4aa574, 0x0411ff83, 'sleep switch: bal refresh 0x4aa384'),
    (0x4aa578, 0xac400000, 'sleep switch: sw zero, (v0): the word 0 in the refresh call\'s slot (no save, no reset_poweroptions_timer call anywhere in the handler)'),
    (0x4a9cb8, 0x2403003c, 'Back 0x4a9c30: v1 = 60'), (0x4a9cc0, 0x72032002, 'Back: mul a0, s0, v1 (the hour selector * 60)'), (0x4a9cc8, 0x00821021, 'Back: addu v0, a0, v0 (+ the minute selector)'),
    (0x4a9ccc, 0x70431002, 'Back: mul v0, v0, v1 (* 60: seconds)'), (0x4a9cd0, 0x8f83afd4, 'Back: lw v1, GOT sleep_time'), (0x4a9cd4, 0xac620000, 'Back: sw v0, (v1): the one store, whatever the byte is'),
    (0x4a9cc4, 0x8f99aad0, 'Back: lw t9, GOT navigator_back (the tail call: no save)'), (0x4a9ce4, 0x03200008, 'Back: jr t9 (navigator_back)'),
    (0x4a99e4, 0x24050003, 'page init walk: the hour selector\'s options end at 3 (hours 0 .. 3)'), (0x4a9a5c, 0x2405003b, 'page init walk: the minute selector\'s options end at 59'),
    (0x4aa44c, 0x8f82afe4, 'refresh 0x4aa384: lw v0, GOT sleepflag'), (0x4aa450, 0x90420000, 'refresh: lbu v0, (v0)'), (0x4aa454, 0x1040002a, 'refresh: beqz: a zero byte is off (anything else is on)'),
    (0x4aa494, 0x24050e10, 'refresh: a1 = 3600 (hours = the word / 3600)'), (0x4aa4a0, 0x8f82afd4, 'refresh: lw v0, GOT sleep_time'),
    (0x4cea8c, 0x8f83afe4, 'countdown (to_poweroptions tail): lw v1, GOT sleepflag'), (0x4cea90, 0x90620000, 'countdown: lbu v0, (v1)'), (0x4cea94, 0x1040000d, 'countdown: beqz: nothing while the byte is 0'),
    (0x4cea9c, 0x8f84afd4, 'countdown: lw a0, GOT sleep_time'), (0x4ceaa0, 0x8c820000, 'countdown: lw v0, (a0)'), (0x4ceaa4, 0x18400009, 'countdown: blez: nothing while the word is 0'),
    (0x4ceaa8, 0x2442ffff, 'countdown: addiu v0, v0, -1 (one per tick)'), (0x4ceaac, 0x14400006, 'countdown: bnez: not yet 0'), (0x4ceab0, 0xac820000, 'countdown: sw v0, (a0)'),
    (0x4ceabc, 0xa0600000, 'countdown: sb zero, (v1): at 0 the byte is cleared'), (0x4ceac0, 0x04110d7c, 'countdown: bal navigator_to("poweroff_page")'),
)
# Network Services and Wi-Fi Transfer (patch/netservice.c, docs/modules/wifi-transfer.md): systemset/netservice_page and systemset/wifitransport_page as stock's code does them. The three rows' handlers
# (listitem0 DLNA 0x4a9574, listitem1 AirPlay 0x4a94e4, listitem2 Wi-Fi transfer 0x4a968c, bound at 0x4a9380 / 0x4a93b4 / 0x4a93e0): the two switches look up their image, call dlna_switch / airplay_switch with no
# test in between (only the lookup's null check) and show the byte; the third asks networkGetConnectStatus (nonzero: navigator_to the transfer page). The transfer page's init (0x4b20c4) asks networkGetIPAddr,
# stop_player and switch_wifitransport(1) (0x507cb4: toolsSystemd "thttpd -C /etc/thttpd.conf", the byte wifitransport_flag 0xa0a1dc = 1; with 0: "killall -9 thttpd", remove the log and the pid file, the byte 0),
# prints "http://%s:8888", and binds the window's EVT_KEY_UP (0x113: 0x4b1f30 answers RET_STOP for the keys 0xd5 .. 0xd7 and RET_OK for any other) and EVT_WINDOW_CLOSE (0x12e: 0x4b1f4c calls switch_wifitransport(0)). The byte
# is read by the pull-down gate (on_wm_tsmove_fun) and by the standby / shutdown countdown (to_poweroptions), which do nothing while it is set. Nothing else calls switch_wifitransport.
NETSERVICE_PINS = (   # (address, stock word, what it proves)
    (0x4a9380, 0x24c69574, 'netservice_page: listitem0 (DLNA) click = 0x4a9574'), (0x4a93b4, 0x24c694e4, 'netservice_page: listitem1 (AirPlay) click = 0x4a94e4'), (0x4a93e0, 0x24c6968c, 'netservice_page: listitem2 (Wi-Fi transfer) click = 0x4a968c'),
    (0x4a951c, 0x1080000f, 'AirPlay click 0x4a94e4: beqz a0: the only test, the image lookup'), (0x4a9524, 0x8f99afc8, 'AirPlay click: lw t9, GOT airplay_switch'), (0x4a9528, 0x0320f809, 'AirPlay click: jalr airplay_switch'),
    (0x4a9538, 0x8f82afc4, 'AirPlay click: lw v0, GOT airplayflag: the image follows the byte'),
    (0x4a95ac, 0x1080000f, 'DLNA click 0x4a9574: beqz a0: the only test, the image lookup'), (0x4a95b4, 0x8f99afcc, 'DLNA click: lw t9, GOT dlna_switch'), (0x4a95b8, 0x0320f809, 'DLNA click: jalr dlna_switch'),
    (0x4a96a8, 0x0320f809, 'Wi-Fi transfer click 0x4a968c: jalr networkGetConnectStatus'), (0x4a96b0, 0x14400009, 'Wi-Fi transfer click: bnez: a nonzero status goes on to navigator_to'), (0x4a96e0, 0x0320f809, 'Wi-Fi transfer click: jalr navigator_to("systemset/wifitransport_page")'),
    (0x4b2170, 0x0320f809, 'transfer init 0x4b20c4: jalr networkGetIPAddr(0, buf)'), (0x4b2180, 0x0320f809, 'transfer init: jalr stop_player'), (0x4b218c, 0x8f99b0f8, 'transfer init: lw t9, GOT switch_wifitransport'),
    (0x4b2190, 0x0320f809, 'transfer init: jalr switch_wifitransport'), (0x4b2194, 0x24040001, 'transfer init: a0 = 1 in the delay slot'), (0x4b21f4, 0x24c6d2ec, 'transfer init: a2 = "http://%s:8888"'), (0x74d2ec, 0x70747468, 'the format string starts "http"'),
    (0x4b210c, 0x24050113, 'transfer init: widget_on(window, 0x113 EVT_KEY_UP, ...)'), (0x4b2128, 0x24c61f30, 'transfer init: ... the key filter 0x4b1f30'), (0x4b212c, 0x2405012e, 'transfer init: widget_on(window, 0x12e EVT_WINDOW_CLOSE, ...)'),
    (0x4b2148, 0x24c61f4c, 'transfer init: ... the close handler 0x4b1f4c'),
    (0x4b1f34, 0x2403000b, 'key filter: v1 = RET_STOP'), (0x4b1f38, 0x2442ff2b, 'key filter: v0 = key code - 0xd5'), (0x4b1f3c, 0x2c420003, 'key filter: sltiu v0, v0, 3'), (0x4b1f40, 0x0002180a, 'key filter: movz v1, zero, v0: RET_OK unless the key is 0xd5 .. 0xd7'),
    (0x4b1f5c, 0x8f99b0f8, 'close handler 0x4b1f4c: lw t9, GOT switch_wifitransport'), (0x4b1f68, 0x0320f809, 'close handler: jalr switch_wifitransport'), (0x4b1f6c, 0x00002025, 'close handler: a0 = 0 in the delay slot'),
    (0x507cd0, 0x1080000c, 'switch_wifitransport 0x507cb4: beqz a0: 0 stops'), (0x507cd4, 0x8f90b364, 'switch_wifitransport: lw s0, GOT wifitransport_flag (0xa0a1dc)'), (0x507ce0, 0x0320f809, 'switch_wifitransport: jalr toolsSystemd'),
    (0x507ce4, 0x24842fe4, 'switch_wifitransport: a0 = "thttpd -C /etc/thttpd.conf"'), (0x507cec, 0xa2020000, 'switch_wifitransport: sb v0, (s0): the byte 1'), (0x507d10, 0x24843000, 'switch_wifitransport: a0 = "killall -9 thttpd"'),
    (0x507d20, 0x0320f809, 'switch_wifitransport: jalr remove (the log)'), (0x507d40, 0xa2000000, 'switch_wifitransport: sb zero, (s0): the byte 0'),
    (0x4cda90, 0x8f82b364, 'on_wm_tsmove_fun: lw v0, GOT wifitransport_flag'), (0x4cda98, 0x14400032, 'on_wm_tsmove_fun: bnez: no pull-down while the byte is set'),
    (0x4ce970, 0x8f82b364, 'to_poweroptions: lw v0, GOT wifitransport_flag'), (0x4ce978, 0x1440001a, 'to_poweroptions: bnez: no countdown while the byte is set'),
)

# Settings > Library > Update Library (patch/libupdate.c, docs/modules/libupdate.md): systemset/updatemusic_page as stock's code does it, and the scan dialog's finish. Update Now (0x4afad0) is
# navigator_to_with_context("dialog/scanmusic_dialog", a context of four zero words); Auto Update (0x4afb1c) stores byte ^ 1 in autoscan_flag (0xa0a1c9, in the delay slot of write_int_config) and swaps the
# switch image; Choose Folders (0x4afc54) asks toolsCheckMount("/mnt/mmc"): nonzero navigator_to("systemset/specfolder_page"), else getFormatString("msg_nottf") in a msginfo context (kind 1, 2000 ms, the text).
# The dialog's timer callback (0x47c0c0) calls the refresh 0x47bc14 with done = 1 at the first tick that sees the state word 0xa08150 above 0 (state 1; the call is `bal` at LIBUPDATE_SITE, a0 = the
# dialog in its delay slot), then adds 1 (2: one more finished tick; 3: the dialog quits, 0x47c114). The workers (0x47ba20 full, 0x47ba80 folders) store 1 when the scan returns, cancelled or not; Cancel (0x47bbbc)
# calls toolsStopUpdateMusic (the byte 0xa0f7f8 = 1) while the state is below 3; toolsGetUserStop reads that byte; the dialog's init (0x47c1b8) clears the byte (toolsClearDbCount, 0x5f3f24) and the state (0x47c2b0).
LIBUPDATE_SITE = 0x47c0fc   # the dialog timer's `bal 0x47bc14` (done = 1) becomes jal lu_scan_finish (patch/libupdate.c, docs/modules/payload.md hook 34)
LIBUPDATE_COMMIT_SITES = (0x4ea4b0, 0x4ea5dc)   # scanAllMusicFile's and scanSpecFolder's `jalr t9` (toolsDatabaseCommit) become jal lu_commit (docs/modules/payload.md hook 34)
LIBUPDATE_BATCH_SITE = 0x5f2280   # toolsInsertDbTable's batch COMMIT (every 100 rows inside a scan): its `jalr t9` (sqlite3_exec) becomes jal lu_batch_exec (docs/modules/payload.md hook 34)
LIBUPDATE_PINS = (   # (address, stock word, what it proves)
    (0x4afad0, 0x3c1c0056, 'Update Now 0x4afad0: prologue'), (0x4afaf0, 0x2484cc24, 'Update Now: a0 = "dialog/scanmusic_dialog"'), (0x4afaf8, 0xafa00018, 'Update Now: context word 0 = 0'),
    (0x4afafc, 0xafa0001c, 'Update Now: context word 1 = 0'), (0x4afb00, 0xafa00020, 'Update Now: context word 2 = 0'), (0x4afb04, 0x0320f809, 'Update Now: jalr navigator_to_with_context'),
    (0x4afb08, 0xafa00024, 'Update Now: context word 3 = 0 (delay slot)'), (0x4afae4, 0x27a50018, 'Update Now: a1 = the context'),
    (0x4afb50, 0x8f90b0a0, 'Auto Update 0x4afb1c: lw s0, GOT autoscan_flag (0xa0a1c9)'), (0x4afb58, 0x92020000, 'Auto Update: lbu v0, (s0)'), (0x4afb5c, 0x38440001, 'Auto Update: xori a0, v0, 1'),
    (0x4afb60, 0x0320f809, 'Auto Update: jalr write_int_config("SYSSET", "AUTOSCAN")'), (0x4afb64, 0xa2040000, 'Auto Update: sb a0, (s0) (the byte, in the delay slot)'), (0x4afb3c, 0x24c6d074, 'Auto Update: a2 = "AUTOSCAN"'),
    (0x4afc54, 0x3c1c0056, 'Choose Folders 0x4afc54: prologue'), (0x4afc74, 0x0320f809, 'Choose Folders: jalr toolsCheckMount'), (0x4afc78, 0x24848ea0, 'Choose Folders: a0 = "/mnt/mmc"'),
    (0x4afc7c, 0x14400009, 'Choose Folders: bnez: a mounted card goes on to navigator_to'), (0x4afc24, 0x041174a4, 'Choose Folders: bal getFormatString'), (0x4afc28, 0x24848eac, 'Choose Folders: a0 = "msg_nottf"'),
    (0x4afc3c, 0x0320f809, 'Choose Folders: jalr navigator_to_with_context(msginfo)'), (0x4afc40, 0x24848894, 'Choose Folders: a0 = "dialog/msginfo_dialog"'),
    (0x4afcac, 0x0320f809, 'Choose Folders: jalr navigator_to'), (0x4afcb0, 0x2484d080, 'Choose Folders: a0 = "systemset/specfolder_page"'),
    (0x47c0e0, 0x2739bc14, 'scan timer 0x47c0c0: t9 = 0x47bc14 (the refresh)'), (0x47c0ec, 0x8e228150, 'scan timer: lw v0, state'), (0x47c0f0, 0x18400026, 'scan timer: blez: still scanning'),
    (0x47c0f8, 0x24050001, 'scan timer: a1 = 1 (done)'), (LIBUPDATE_SITE, 0x0411fec5, 'scan timer: bal 0x47bc14 (the finish refresh)'), (0x47c100, 0x02002025, 'scan timer: a0 = the dialog (delay slot)'),
    (0x47c104, 0x8e228150, 'scan timer: lw v0, state'), (0x47c10c, 0x24420001, 'scan timer: state + 1'), (0x47c110, 0xae228150, 'scan timer: sw state'), (0x47c114, 0x28420003, 'scan timer: slti v0, 3'),
    (0x47c190, 0x0411fea0, 'scan timer: bal 0x47bc14 with a1 = 0 (still scanning; not hooked)'), (0x47bc14, 0x3c1c0059, 'refresh 0x47bc14: prologue'), (0x47bc18, 0x279cc93c, 'refresh: prologue'),
    (0x47bc1c, 0x0399e021, 'refresh: prologue'), (0x47bce4, 0x0320f809, 'refresh: jalr widget_set_tr_text("scaning_finish") when done'),
    (0x47ba70, 0xac438150, 'full-scan worker 0x47ba20: state = 1 when scanAllMusicFile returns'), (0x47bad0, 0xac438150, 'folder-scan worker 0x47ba80: state = 1 when scanSpecFolder returns'),
    (0x47ba3c, 0x0320f809, 'full-scan worker: jalr toolsGetUserStop'), (0x47ba58, 0x0320f809, 'full-scan worker: jalr scanAllMusicFile("/mnt/mmc", 1)'), (0x47bab8, 0x0320f809, 'folder-scan worker: jalr scanSpecFolder(list, 0)'),
    (0x47bbd8, 0x8c428150, 'Cancel 0x47bbbc: lw v0, state'), (0x47bbdc, 0x28420003, 'Cancel: slti v0, 3'), (0x47bbe0, 0x14400008, 'Cancel: below 3 stops the scan, else quits'),
    (0x5f1b38, 0x8f8280b4, 'toolsStopUpdateMusic 0x5f1b2c: lw v0, GOT'), (0x5f1b44, 0xa043f7f8, 'toolsStopUpdateMusic: sb 1, the stop byte 0xa0f7f8'), (0x5f1b5c, 0x8042f7f8, 'toolsGetUserStop 0x5f1b48: lb the stop byte'),
    (0x5f3f24, 0xa040f7f8, 'toolsClearDbCount: the stop byte = 0'), (0x47c2b0, 0xac408150, 'scan dialog init: state = 0'),
    (0x4ea47c, 0x1443000e, 'scanAllMusicFile 0x4ea434: bne v0, 1: a failed toolsInitDatabase skips the scan and the commit'), (0x4ea524, 0x1443002f, 'scanSpecFolder 0x4ea4d0: bne v0, 1: the same'),
    (0x4ea4ac, 0x8f99ba78, 'scanAllMusicFile: t9 = toolsDatabaseCommit (GOT)'), (0x4ea4b0, 0x0320f809, 'scanAllMusicFile: jalr toolsDatabaseCommit (the site)'), (0x4ea4b4, 0, 'scanAllMusicFile: nop (delay slot)'),
    (0x4ea5d8, 0x8f99ba78, 'scanSpecFolder: t9 = toolsDatabaseCommit (GOT)'), (0x4ea5dc, 0x0320f809, 'scanSpecFolder: jalr toolsDatabaseCommit (the site)'), (0x4ea5e0, 0, 'scanSpecFolder: nop (delay slot)'),
    (0x5f1b84, 0x8e22f7f0, 'toolsDatabaseCommit 0x5f1b60: lw v0, the transaction word 0xa0f7f0'), (0x5f1b88, 0x1840000c, 'toolsDatabaseCommit: blez v0: no COMMIT while the word is 0'),
    (0x5f1ba0, 0x8e04f3e4, 'toolsDatabaseCommit: a0 = the handle 0xa0f3e4'), (0x5f1ba8, 0x24a5c968, 'toolsDatabaseCommit: a1 = "COMMIT;"'), (0x75c968, 0x4d4d4f43, 'the string starts "COMM"'),
    (0x5f1bac, 0x0320f809, 'toolsDatabaseCommit: jalr sqlite3_exec (result dropped)'), (0x5f1bb8, 0xae20f7f0, 'toolsDatabaseCommit: the transaction word = 0'),
    (0x5f1bd0, 0xae00f3e4, 'toolsDatabaseCommit: the handle = 0 after sqlite3_close'), (0x5f2230, 0x8e22f7f0, 'the insert path: lw the transaction word'), (0x5f223c, 0xae22f7f0, 'the insert path: sw word + 1 (rows since the last COMMIT)'),
    (0x5f226c, 0x8f99f9d0, 'toolsInsertDbTable 0x5f2524: t9 = sqlite3_exec (GOT)'), (0x5f2274, 0xafa20010, 'insert path batch COMMIT: the fifth argument (errmsg) on the stack, 0x10($sp)'), (0x5f227c, 0x24a5c968, 'insert path batch COMMIT: a1 = "COMMIT;"'),
    (LIBUPDATE_BATCH_SITE, 0x0320f809, 'insert path batch COMMIT: jalr sqlite3_exec (result dropped; the site)'), (0x5f2284, 0, 'insert path batch COMMIT: nop (delay slot)'), (0x5f228c, 0xae20f7f0, 'insert path batch COMMIT: the transaction word = 0'),
    (0x5e5fb4, 0x3c1c0042, 'toolsCheckMount 0x5e5fb4: prologue'), (0x5f3d90, 0x3c1c0041, 'toolsGetDbTableNumber 0x5f3d90: prologue'), (0x5f3d94, 0x279c47c0, 'toolsGetDbTableNumber: prologue'),
    (0x75cd18, 0x656c6573, 'toolsGetDbTableNumber: the format starts "sele" ("select count(1) from %s")'), (0x4ee788, 0x0320f809, 'stock calls toolsGetDbTableNumber(table, "/mnt/data/database.db")'),
)

# Settings > Bluetooth (patch/btset.c, docs/modules/bluetooth.md "Control layer"): every stock sequence the control layer repeats, as runs of consecutive words (the stock handler's own code, so a different demo fails
# the build). 0x4a45c4 is stock's `beqz` here (tools/coex.py turns it into a branch later in the build: Wi-Fi stays on; test/pod/btset.py checks the built demo); the codec table 0x981098 holds the eight tr keys get_bluetoothcoding_text copies.
BLUETOOTH_RUNS = (   # (first address, what the words prove, the stock words from there on; one word each, 4 bytes apart)
    (0x4a451c, 'row handler 0x4a44dc: the init guard (bt_initstatus != 0) and the row number (atoi)',
     (0x8f82a870, 0x8c420000, 0x14400126, 0x8f99f374, 0x0320f809, 0x8e040010, 0x8fbc0010, 0x14400035, 0x00408025,)),
    (0x4a4540, 'row handler, switch row: Wi-Fi flag, confirm kind 5 msg_bt_open, switchBluetooth(flag, 1), rebuild',
     (0x8f82a940, 0x90440000, 0x1480002f, 0x00409825, 0x8f91a93c, 0x92220000, 0x10400021, 0x24050001, 0x8f99f58c, 0x27b00018, 0x24060408, 0x00002825, 
      0x0320f809, 0x02002025, 0x24020005, 0x8fbc0010, 0x24060200, 0x27a50020, 0xafa20018, 0x8f848020, 0x8f99a904, 0x0320f809, 0x24848878, 0x02002825, 
      0x8fbc0010, 0x8f848020, 0x8f99a978, 0x0320f809, 0x24848840, 0x2403000a, 0x1443000d, 0x8fbc0010, 0x92220000, 0x10400004, 0x8f99a98c, 0x0320f809, 
      0x24040001, 0x8fbc0010, 0x92640000, 0x24050001, 0x8f99a990, 0x0320f809, 0x00000000, 0x8fbc0010, 0x8f99adc8, 0x27394194, 0x0411fee6,)),
    (0x4a4664, 'row handler, Search row (btStartSearch) and the device rows: bt_connectstatus guard, btStopSearch',
     (0x16020006, 0x8f82aef0, 0x8f99af1c, 0x0320f809, 0x00000000, 0x1000ffed, 0x00000000, 0x8c420000, 0x1440ffea, 0x8f99aec4, 0x0320f809, 0x00000000,)),
    (0x4a4708, 'row handler, forget: confirm kind 1 msg_unpairing, handleBluetoothPair, the output restore, toast 4000 msg_unpaired, getSearchResult, save_start_player(1)',
     (0x8f99f58c, 0x27b00420, 0x24060408, 0x00002825, 0x0320f809, 0x02002025, 0x24130001, 0x8fbc0010, 0x24060200, 0x27a50428, 0xafb30420, 0x8f848020, 
      0x8f99a904, 0x0320f809, 0x2484bebc, 0x02002825, 0x8fbc0010, 0x8f848020, 0x8f99a978, 0x0320f809, 0x24848840, 0x2403000a, 0x1443ffb3, 0x8fbc0010, 
      0x8f99af24, 0x0320f809, 0x02202025, 0x2443ffff, 0x2c630002, 0x1060ffac, 0x8fbc0010, 0x24030002, 0x14430015, 0x8f99f58c, 0x8f90a97c, 0x24050002, 
      0x8f99af28, 0x0320f809, 0x8e040000, 0x8e030000, 0x1062000c, 0x8fbc0010, 0x8f99aa7c, 0x0320f809, 0xae020000, 0x10530007, 0x8fbc0010, 0x8f99ae60, 
      0x00003025, 0x8e040000, 0x0320f809, 0x24050003, 0x8fbc0010, 0x8f99f58c, 0x27b00018, 0x24060408, 0x00002825, 0x0320f809, 0x02002025, 0x24020001, 
      0x8fbc0010, 0x24060200, 0xafa20018, 0x24020fa0, 0x27a50020, 0xafa2001c, 0x8f848020, 0x8f99a904, 0x0320f809, 0x2484becc, 0x02002825, 0x8fbc0010, 
      0x8f848020, 0x8f99a978, 0x0320f809, 0x24848894, 0x8fbc0010, 0x8f99a874, 0x0320f809, 0x00000000, 0x8fbc0010, 0x8f99aa80, 0x0320f809, 0x24040001, 
      0x1000ff65, 0x8fbc0010,)),
    (0x4a4880, 'row handler, device tap: handleBluetoothLink and its results (-1 toast, 1 restore + toast + getSearchResult + save_start_player(1))',
     (0x8f99af2c, 0x0320f809, 0x02202025, 0x00408025, 0x2402ffff, 0x1602001b, 0x8fbc0010, 0x8f99f58c, 0x27b00018, 0x24060408, 0x00002825, 0x0320f809, 
      0x02002025, 0x24020001, 0x8fbc0010, 0x24060200, 0xafa20018, 0x240207d0, 0x27a50020, 0xafa2001c, 0x8f848020, 0x2484bedc, 0x8f99a904, 0x0320f809, 
      0x00000000, 0x02002825, 0x8fbc0010, 0x8f848020, 0x8f99a978, 0x0320f809, 0x24848894, 0x1000ff4c, 0x00000000, 0x24020001, 0x1602ff3a, 0x8f99adc8, 
      0x8f91a97c, 0x24050002, 0x8f99af28, 0x0320f809, 0x8e240000, 0x8e230000, 0x1062000c, 0x8fbc0010, 0x8f99aa7c, 0x0320f809, 0xae220000, 0x10500007, 
      0x8fbc0010, 0x8f99ae60, 0x00003025, 0x8e240000, 0x0320f809, 0x24050003, 0x8fbc0010, 0x8f99f58c, 0x27b00018, 0x24060408, 0x00002825, 0x0320f809, 
      0x02002025, 0x24020001, 0x8fbc0010, 0x24060200, 0xafa20018, 0x240207d0, 0x27a50020, 0xafa2001c, 0x8f848020, 0x8f99a904, 0x0320f809, 0x2484bef0, 
      0x02002825, 0x8fbc0010, 0x8f848020, 0x8f99a978, 0x0320f809, 0x24848894, 0x1000ffa4, 0x8fbc0010,)),
    (0x4a49c0, 'row handler, the init toast (kind 1, 2000 ms, msg_btinit_run)',
     (0x8f99f58c, 0x27b00018, 0x24060408, 0x00002825, 0x0320f809, 0x02002025, 0x24020001, 0x8fbc0010, 0x24060200, 0xafa20018, 0x240207d0, 0x27a50020, 
      0xafa2001c, 0x8f848020, 0x1000ffb7, 0x24848884,)),
    (0x4a4a00, 'timer 0x4a4a00: refresh flag, init spinner, scan count-down, btStopSearch, getSearchResult, bt_start_scan',
     (0x3c1c0056, 0x279c3b50, 0x0399e021, 0x27bdffd8, 0x8f82a994, 0xafbc0010, 0xafb00020, 0xafbf0024, 0x90430000, 0x10600008, 0x8c840024, 0x8f99adc8, 
      0xafa40018, 0x27394194, 0x0411fdd6, 0xa0400000, 0x8fbc0010, 0x8fa40018, 0x8f82a940, 0x90420000, 0x10400030, 0x8fb00020, 0x8f82a870, 0x8c430000, 
      0x1860000f, 0x8f83af30, 0x90620000, 0x7c021420, 0x18400029, 0x24020008, 0x90620000, 0x2442ffff, 0x7c021420, 0xa0620000, 0x90650000, 0x8f99af34, 
      0x0411fb68, 0x7c052c20, 0x1000001d, 0x00000000, 0x8c420000, 0x1440001b, 0x8fb00020, 0x8f82aee0, 0x90430000, 0x7c031c20, 0x18600027, 0x8f90af38, 
      0x90430000, 0x24050001, 0x2463ffff, 0x7c031c20, 0xa0430000, 0x90430000, 0x7c031c20, 0x14650011, 0x8f99aec4, 0x0320f809, 0xafa40018, 0x8fbc0010, 
      0x8f99a874, 0x0320f809, 0x00000000, 0x8fbc0010, 0x8f99adc8, 0x27394194, 0x0411fda2, 0x8fa40018, 0x8fb00020, 0x24020008, 0x8fbf0024, 0x03e00008, 
      0x27bd0028, 0x90430000, 0x24050019, 0x7c031c20, 0x00a001f4, 0x0065001a, 0x00001810, 0x14600003, 0x00000000, 0x1000ffea, 0xafa40018, 0x90450000, 
      0x1000ffcf, 0x8f99af34, 0x92020000, 0x304200ff, 0x1040ffeb, 0x8f99af1c, 0x0320f809, 0x00000000, 0xa2000000, 0x1000ffe7, 0x8fb00020,)),
    (0x4a4b7c, 'page init 0x4a4b7c: handlers, the three clears, local name, btStartSearch',
     (0x3c1c0056, 0x279c39d4, 0x0399e021, 0x10800056, 0x00000000, 0x27bdffe0, 0x8f86adc8, 0x2405012e, 0x8f99a828, 0x00803825, 0xafbf001c, 0x24c6331c, 
      0xafbc0010, 0xafb00018, 0x0320f809, 0x00808025, 0x2405012c, 0x8fbc0010, 0x02003825, 0x02002025, 0x8f86adc8, 0x8f99a828, 0x0320f809, 0x24c63480, 
      0x2405012d, 0x8fbc0010, 0x02003825, 0x02002025, 0x8f86adc8, 0x8f99a828, 0x0320f809, 0x24c64488, 0x02003025, 0x8fbc0010, 0x02002025, 0x8f85adc8, 
      0x8f99a838, 0x0320f809, 0x24a534c8, 0x8fbc0010, 0x8f82aee0, 0xa0400000, 0x8f82a994, 0xa0400000, 0x8f82af38, 0xa0400000, 0x8f82a940, 0x90420000, 
      0x1040001c, 0x8f99adc8, 0x8f82a870, 0x8c420000, 0x14400019, 0x27394194, 0x8f99f58c, 0x24060100, 0x8f84aecc, 0x0320f809, 0x00002825, 0x24060020, 
      0x8fbc0010, 0x8f99f58c, 0x8f84af3c, 0x0320f809, 0x00002825, 0x8fbc0010, 0x8f99af40, 0x8f85af3c, 0x8f84aecc, 0x0320f809, 0x00000000, 0x8fbc0010, 
      0x8f99af1c, 0x0320f809, 0x00000000, 0x8fbc0010, 0x8f99adc8, 0x27394194, 0x0411fd37, 0x02002025, 0x8fbc0010, 0x8f99adc8, 0x273935c8, 0x0411fa3f, 
      0x02002025, 0x00001025,)),
    (0x4a331c, 'window close handler 0x4a331c: btStopSearch',
     (0x3c1c0056, 0x279c5234, 0x0399e021, 0x27bdffe0, 0x8f99aec4, 0xafbf001c, 0xafbc0010, 0x0320f809, 0x00000000, 0x00001025, 0x8fbf001c, 0x03e00008,)),
    (0x4a342c, 'return handler 0x4a342c: btStopSearch, timer removal, window_close',
     (0x3c1c0056, 0x279c5124, 0x0399e021, 0x27bdffd8, 0x8f99aec4, 0xafbf0024, 0xafbc0010, 0xafa40018, 0x0320f809, 0x00000000, 0x8fbc0010, 0x8f99adc8, 
      0x27393350, 0x0411ffbb, 0x8fa40018, 0x8fbc0010, 0x8fa40018, 0x8fbf0024, 0x8f99a91c, 0x03200008, 0x27bd0028,)),
    (0x4a3480, 'to-background handler 0x4a3480: timer removal, btStopSearch',
     (0x3c1c0056, 0x279c50d0, 0x0399e021, 0x27bdffe0, 0x8f99adc8, 0xafbf001c, 0xafbc0010, 0x27393350, 0x0411ffab, 0x00000000, 0x8fbc0010, 0x8f99aec4, 
      0x0320f809, 0x00000000, 0x00001025, 0x8fbf001c,)),
    (0x4a52f8, 'Quality handler 0x4a52b0: guards, reconnect confirm, the five stores, output restore, btcoding, switchBtPriority, config, bluetoothLink(2), refresh flag',
     (0x8f82aef0, 0x8c420000, 0x14400093, 0x8f91aed0, 0x8f99f374, 0x0320f809, 0x8e040010, 0x8e340000, 0x00408025, 0x1282008c, 0x8fbc0010, 0x8f95a9cc, 
      0x8f99f58c, 0x92a20000, 0x304200ff, 0x10400091, 0x8f96a9dc, 0x8ec20000, 0x1840008f, 0x27b30420, 0x27b30018, 0x24060408, 0x00002825, 0x0320f809, 
      0x02602025, 0x24140001, 0x8fbc0010, 0x24060200, 0x27a50020, 0xafb40018, 0x8f848020, 0x8f99a904, 0x0320f809, 0x2484bf48, 0x02602825, 0x8fbc0010, 
      0x8f848020, 0x8f99a978, 0x0320f809, 0x24848840, 0x2403000a, 0x1443006c, 0x8fbc0010, 0x8f99aa78, 0x0320f809, 0x00000000, 0x2403ffff, 0x8fbc0010, 
      0x24050002, 0xa2a00000, 0xaec00000, 0x8f82af44, 0x8f93a97c, 0x8f99af28, 0xac400000, 0x8f82af48, 0x8e640000, 0xac430000, 0x8f82af4c, 0xac400000, 
      0x0320f809, 0x00000000, 0x8e630000, 0x1062000c, 0x8fbc0010, 0x8f99aa7c, 0x0320f809, 0xae620000, 0x10540007, 0x8fbc0010, 0x8f99ae60, 0x00003025, 
      0x8e640000, 0x0320f809, 0x24050003, 0x8fbc0010, 0x8f99f58c, 0x27b30420, 0x24060040, 0x00002825, 0x0320f809, 0x02602025, 0x24050040, 0x8fbc0010, 
      0x02602025, 0x8e270000, 0x8f948020, 0x8f99a860, 0x0320f809, 0x2686b728, 0x24060001, 0x8fbc0010, 0x02402025, 0x8f99a858, 0x0320f809, 0x02602825, 
      0x8fbc0010, 0x10400006, 0x00402025, 0x8f858020, 0x8f99a924, 0x0320f809, 0x24a5ca90, 0x8fbc0010, 0x8f99f58c, 0x24060040, 0x00002825, 0x0320f809, 
      0x02602025, 0x2686b728, 0x8fbc0010, 0x24050040, 0x02003825, 0x8f99a860, 0x0320f809, 0x02602025, 0x24060001, 0x8fbc0010, 0x02402025, 0x8f99a858, 
      0x0320f809, 0x02602825, 0x8fbc0010, 0x10400006, 0x00402025, 0x8f858020, 0x8f99a924, 0x0320f809, 0x24a5cac0, 0x8fbc0010, 0x8f99af50, 0x02002025, 
      0x0320f809, 0xae300000, 0x8fbc0010, 0x8e240000, 0x8f868020, 0x8f858020, 0x8f99a92c, 0x24c6bf58, 0x0320f809, 0x24a58810, 0x8fbc0010, 0x8f99af54, 
      0x0320f809, 0x24040002, 0x8fbc0010, 0x8f82a994, 0x24030001, 0xa0430000,)),
    (0x4a5650, 'Quality handler, not connected: btcoding, switchBtPriority, config, the refresh flag',
     (0x8f99af50, 0x02002025, 0x0320f809, 0xae300000, 0x8fbc0010, 0x8e240000, 0x8f868020, 0x8f858020, 0x8f99a92c, 0x24c6bf58, 0x0320f809, 0x24a58810, 
      0x1000ffb0, 0x8fbc0010,)),
    (0x4d54a8, 'switchBluetooth 0x4d549c: the stores, the off path, the on path (bluetoothInit(scan))',
     (0x27bdffd8, 0x8f82a99c, 0xafbc0010, 0xafb10020, 0xafb0001c, 0xafbf0024, 0xa0400000, 0x8f82af38, 0x8f91a940, 0xa0400000, 0x10800051, 0x24020001, 
      0x8f82a9c4, 0x80430000, 0x24020001, 0x14620006, 0x8f99af8c, 0x8f99b050, 0x0320f809, 0x00000000, 0x8fbc0010, 0x8f99af8c, 0x0320f809, 0x00000000, 
      0x24030001, 0x14430013, 0x8fbc0010, 0x8f90a97c, 0x24050002, 0x8f99af28, 0x04110920, 0x8e040000, 0x8e030000, 0x1062000b, 0x8fbc0010, 0x8f99aa78, 
      0x0411358d, 0xae020000, 0x00003025, 0x8fbc0010, 0x24050003, 0x8f99ae60, 0x041108c3, 0x8e040000, 0x8fbc0010, 0x8f99aec4, 0x0411f983, 0x00000000, 
      0x8fbc0010, 0x8f99b730, 0x0411ff98, 0x00000000, 0x8fbc0010, 0x8f99b734, 0x0411fba5, 0x00000000, 0x8fbc0010, 0x8f99b738, 0x0411f6b6, 0x00000000, 
      0x8fbc0010, 0x8f82a984, 0x8f99a980, 0x04110812, 0x8c440000, 0x8fbc0010, 0x8f82aeec, 0x8f99f4fc, 0x0320f809, 0x8c440000, 0x8fbc0010, 0x8f82b704, 
      0x8f99f4fc, 0x0320f809, 0x8c440000, 0x24040001, 0x8fbc0010, 0x8f99aa80, 0x0411359c, 0xa2200000, 0x8fbc0010, 0x8f868020, 0x8f858020, 0x92240000, 
      0x8f99a92c, 0x24c6e790, 0x8fb0001c, 0x24a58810, 0x8fb10020, 0x8fbf0024, 0x10000721, 0x27bd0028, 0x8f99a878, 0x10a00002, 0xa2220000, 0x24040001, 
      0x0411f4e8, 0x00000000, 0x1000ffee, 0x8fbc0010,)),
    (0x4d5638, 'handleBluetoothLink 0x4d5638: entry, the index check',
     (0x3c1c0053, 0x279c2f18, 0x0399e021, 0x0481000a, 0x00001025, 0x03e00008, 0x00000000, 0x00001025, 0x8fb00038, 0x8fb1003c, 0x8fb20040, 0x8fbf0044, 
      0x03e00008, 0x27bd0048, 0x27bdffb8,)),
    (0x4d6a14, 'handleBluetoothPair 0x4d6a14: entry',
     (0x3c1c0053, 0x279c1b3c, 0x0399e021, 0x27bdffb8, 0xafbc0010, 0xafb00038, 0xafb1003c, 0xafb20040, 0x04810009, 0xafbf0044, 0x00008825, 0x02201025, 
      0x8fb00038, 0x8fb1003c, 0x8fb20040, 0x8fbf0044,)),
    (0x4a3e94, 'device row 0x4a3e28: the last link item',
     (0x8f99aee4, 0x0320f809, 0x00000000, 0x27a50180, 0x8fbc0018, 0x2444ffff, 0x8f99aee8, 0x0320f809, 0x02c03025,)),
    (0x4a3f88, 'device row: the MAC compare, bt_connectstatus == 1',
     (0x8f99f5d4, 0x02c02825, 0x0320f809, 0x02a02025, 0x8fbc0018, 0x8f90adc8, 0x14400065, 0x2610378c, 0x8f82aef0, 0x8c430000, 0x24020001, 0x14620045, 
      0x8fa30180,)),
    (0x4a40cc, 'device row: link status 3, bt_showcoding 1..4 or 13, checkPairDev',
     (0x24020003, 0x14620019, 0x8f82a9dc, 0x8c430000, 0x2462ffff, 0x2c420004, 0x14400003, 0x2402000d, 0x14620013, 0x8f99aef4, 0x2406000a, 0xafa00010, 
      0x240700c8, 0x02602825, 0x0200c825, 0x0411fda0, 0x02402025, 0x240600c8, 0x8fbc0018, 0x8f858020, 0x24a5be30, 0x8f99adc8, 0x27393690, 0x0411fd59, 
      0x02402025, 0x1000ffb7, 0x8fbc0018, 0x8f99aef4, 0x0320f809, 0x02a02025, 0x240700c8, 0x1040000b,)),
    (0x4d2bec, 'adjustA2dpVolume 0x4d2bdc: bluetoothflag, bt_linkstatus, bt_showcoding, btrecv_pageflag, the reading',
     (0x8f82a940, 0xafbc0010, 0xafb00018, 0xafbf001c, 0x90420000, 0x10400019, 0x8f82a9cc, 0x90420000, 0x304200ff, 0x10400015, 0x8f82a9dc, 0x8c420000, 
      0x18400012, 0x8f82a958, 0x8c420000, 0x1440000f, 0x8f99f4a4, 0x0320f809, 0x00808025, 0x00402025, 0x2c420080, 0x10400009, 0x8fbc0010, 0x1600000c,)),
    (0x4da9d4, 'get_bluetoothcoding_text 0x4da9c8: i < 8, the table copy, the key copy, 1 / -1',
     (0x28830008, 0x1060001b, 0x00000000, 0x27bdffb8, 0x8f99f8d0, 0x24060020, 0xafb10040, 0x00a08825, 0xafb0003c, 0x00808025, 0xafbf0044, 0x27a40018, 
      0xafbc0010, 0x00108080, 0x8f85a880, 0x0320f809, 0x24a51098, 0x8fbc0010, 0x00502021, 0x8c850000, 0x8f99f384, 0x0320f809, 0x02202025, 0x24020001, 
      0x8fb0003c, 0x8fb10040, 0x8fbf0044, 0x03e00008, 0x27bd0048, 0x03e00008, 0x2402ffff,)),
    (0x4d4cb0, 'getBtLinkItem 0x4d4c68: an index out of range leaves the outputs alone',
     (0x06000019, 0x8fbc0010, 0x8f91b70c, 0x8f99f37c, 0x0320f809, 0x8e240000, 0x0202102b, 0x10400012,)),
    (0x4e6084, 'config_init: BTCODING atoi, >= 8 -> 0',
     (0x8f99f374, 0x0320f809, 0x02002025, 0x24060100, 0x8fbc0018, 0x2c430008, 0x0003100a, 0x00002825, 0x02002025, 0x8f83aed0, 0x8f99f58c, 0x0320f809, 
      0xac620000,)),
)
BLUETOOTH_PINS = tuple((a + 4 * i, w, what) for a, what, ws in BLUETOOTH_RUNS for i, w in enumerate(ws)) + tuple((0x981098 + 4 * i, p, f'codec table: the key of codec {i}') for i, p in enumerate((0x74ea80, 0x74ea90, 0x74eaa0, 0x74eab0, 0x74eac0, 0x74eacc, 0x74ead8, 0x74eae8)))

# libhardware2's GPIO wrapper that stock's toolsGpioGetValue (0x5e98bc) calls and patch/power.c repeats: gpio_open (open("/dev/gpio", O_RDWR)) and gpio_get_value (ioctl(fd, 0x2000477a, name)); the text is mapped at its file offsets
GPIO_LIB = 'usr/lib/libhardware2.so'
GPIO_OPEN, GPIO_GET = 0x556c, 0x57bc
GPIO_LIB_WORDS = ((0x5580, 0x24050002, 'gpio_open: addiu a1, zero, 2 (O_RDWR)'), (0x57d4, 0x3c052000, 'gpio_get_value: lui a1, 0x2000'), (0x57e8, 0x24a5477a, 'gpio_get_value: addiu a1, a1, 0x477a (delay slot)'))
GPIO_NAME_ADDR = 0x74edf0   # demo: the "PD17" string usb_detect passes (BATTERY_PINS)

# The saved play type of spoken audio (patch/pcmodel.c pc_mem_type, payload hook 42): save_memoryplay_info's `jalr mclGetPlayType` (after mclGetPlayStatus and mclGetPlayPos) becomes `jal pc_mem_type`. The
# result is moved to s2 at once (0x4e37bc) and stored to the Memory Playback record's first word at 0x4e3870 (sw s2, (a0)); the delay slot (move s0, v0) keeps the position.
MEMTYPE_SITE = 0x4e37b4
MEMTYPE_PINS = (   # (address, stock word, what it proves)
    (0x4e3770, 0x3c1c0052, 'save_memoryplay_info prologue (1/3)'), (0x4e3774, 0x279c4de0, 'save_memoryplay_info prologue (2/3)'), (0x4e3778, 0x0399e021, 'save_memoryplay_info prologue (3/3)'),
    (0x4e37b0, 0x8f99aa90, 'save_memoryplay_info: lw t9, GOT mclGetPlayType'), (MEMTYPE_SITE, 0x0320f809, 'save_memoryplay_info: jalr mclGetPlayType (the hook replaces it)'),
    (MEMTYPE_SITE + 4, 0x00408025, 'its delay slot: move s0, v0 (the position)'), (MEMTYPE_SITE + 8, 0x00409025, 'save_memoryplay_info: move s2, v0 (the type)'),
    (0x4e3860, 0x8f84b764, 'save_memoryplay_info: lw a0, GOT g_memory_info'), (0x4e3870, 0xac920000, 'save_memoryplay_info: sw s2, (a0): the type into the record'),
)

# The Volume page (patch/volume.c, docs/modules/volume.md, payload hook 33): the status bar tap's `bal navigator_to_with_context("dialog/volume_dialog", 2)` in on_wm_tsup_fun (0x4cdb7c; a0 comes in the delay slot,
# a1 = 2 before it, `lw gp` after) becomes `jal vol_tap_open`. The page runs stock's own dialog code on its window: the refresh 0x47e0c4 (volume_showpage 0x980e20: 1 is the strip, otherwise the page: vol_label "VOL: n"
# and the slider from volume, or btsource_volume while headset_output is 2), the - / + / slider / key handlers, and the stop 0x47e458 of the 3 s auto-close timer the handlers' reset 0x47e88c adds (the id in the
# window property "timer_idex"); each entry, the dialog init's and the visitor's bindings and the timer words are pinned.
VOLUME_SITE = 0x4cdc04
VOLUME_PINS = (   # (address, stock word, what it proves)
    (0x4cdb7c, 0x3c1c0054, 'on_wm_tsup_fun prologue (1/3)'), (0x4cdb80, 0x279ca9d4, 'on_wm_tsup_fun prologue (2/3)'), (0x4cdb84, 0x0399e021, 'on_wm_tsup_fun prologue (3/3)'),
    (0x4cdbc0, 0x8ca20018, 'on_wm_tsup_fun: the event x'), (0x4cdbc4, 0x2442ffb0, 'on_wm_tsup_fun: x - 80'), (0x4cdbc8, 0x2c4200bf, 'on_wm_tsup_fun: x in 80 .. 269'),
    (0x4cdbd4, 0x8ca2001c, 'on_wm_tsup_fun: the event y'), (0x4cdbd8, 0x2842002a, 'on_wm_tsup_fun: y < 42'), (0x4cdbec, 0x2842002a, 'on_wm_tsup_fun: pressdown_y < 42'),
    (0x4cdbf8, 0x8f848020, 'on_wm_tsup_fun: lw a0, GOT page 0x750000'), (0x4cdbfc, 0x24050002, 'on_wm_tsup_fun: a1 = 2 (the full page)'), (0x4cdc00, 0x8f99a978, 'on_wm_tsup_fun: lw t9, GOT navigator_to_with_context'),
    (VOLUME_SITE, 0x0411111d, 'on_wm_tsup_fun: bal navigator_to_with_context (the hook replaces it)'), (VOLUME_SITE + 4, 0x2484df08, 'its delay slot: a0 = "dialog/volume_dialog"'),
    (VOLUME_SITE + 8, 0x8fbc0010, 'on_wm_tsup_fun: lw gp after the call'),
    (0x536ba0, 0x24050103, 'home_page_init: widget_on(wm, 0x103 POINTER_UP, ...) (1/2)'), (0x536ba8, 0x8f86c204, 'home_page_init: ... handler on_wm_tsup_fun (2/2)'),
    (0x4d207c, 0x3c1c0053, 'navigator_to_with_context prologue (1/3)'), (0x4d2080, 0x279c64d4, 'navigator_to_with_context prologue (2/3)'), (0x4d2084, 0x0399e021, 'navigator_to_with_context prologue (3/3)'),
    (0x47e0c4, 0x3c1c0059, 'volume refresh prologue (1/3)'), (0x47e0c8, 0x279ca48c, 'volume refresh prologue (2/3)'), (0x47e0cc, 0x0399e021, 'volume refresh prologue (3/3)'),
    (0x47e458, 0x3c1c0059, 'volume timer stop prologue (1/3)'), (0x47e45c, 0x279ca0f8, 'volume timer stop prologue (2/3)'), (0x47e460, 0x0399e021, 'volume timer stop prologue (3/3)'),
    (0x47e88c, 0x3c1c0059, 'volume timer reset prologue (1/3)'), (0x47e890, 0x279c9cc4, 'volume timer reset prologue (2/3)'), (0x47e894, 0x0399e021, 'volume timer reset prologue (3/3)'),
    (0x47e908, 0x24050bb8, 'volume timer reset: timer_modify(id, 3000)'),
    (0x47e6e8, 0x3c1c0059, 'volume timer add prologue (1/3)'), (0x47e6ec, 0x279c9e68, 'volume timer add prologue (2/3)'), (0x47e6f0, 0x0399e021, 'volume timer add prologue (3/3)'),
    (0x47e748, 0x24060bb8, 'volume timer add: widget_add_timer(win, 0x47e090, 3000)'), (0x47e73c, 0x24060064, 'volume timer add: the 100 ms variant'),
    (0x47e090, 0x3c1c0059, 'volume timer callback prologue'), (0x47e0b0, 0x8c840024, 'volume timer callback: window_close(*(timer + 0x24))'),
    (0x47ea94, 0x3c1c0059, 'volume + handler prologue (1/3)'), (0x47ea98, 0x279c9abc, 'volume + handler prologue (2/3)'), (0x47ea9c, 0x0399e021, 'volume + handler prologue (3/3)'),
    (0x47ebe0, 0x3c1c0059, 'volume - handler prologue (1/3)'), (0x47ebe4, 0x279c9970, 'volume - handler prologue (2/3)'), (0x47ebe8, 0x0399e021, 'volume - handler prologue (3/3)'),
    (0x47ec18, 0x3c1c0059, 'volume slider handler prologue (1/3)'), (0x47ec1c, 0x279c9938, 'volume slider handler prologue (2/3)'), (0x47ec20, 0x0399e021, 'volume slider handler prologue (3/3)'),
    (0x47ed90, 0x3c1c0059, 'volume key handler prologue (1/3)'), (0x47ed94, 0x279c97c0, 'volume key handler prologue (2/3)'), (0x47ed98, 0x0399e021, 'volume key handler prologue (3/3)'),
    (0x47e628, 0x2405010c, 'the dialog visitor: EVT_CLICK for the buttons'), (0x47e67c, 0x24c6ea94, 'the dialog visitor: btn_add -> 0x47ea94'), (0x47e6a8, 0x24c6ebe0, 'the dialog visitor: btn_dec -> 0x47ebe0'),
    (0x47e6d4, 0x2405011d, 'the dialog visitor: vol_slider EVT_VALUE_CHANGING'), (0x47e6dc, 0x24c6ec18, 'the dialog visitor: vol_slider -> 0x47ec18'),
)
# The Key HUD (patch/volume.c vol_key_open, docs/modules/volume.md "Key HUD", payload hook 46): on_wm_keyup_fun (0x4cdc4c, bound to the window manager's EVT_KEY_UP by home_page_init; a key press, never the boot path) opens
# stock's strip for the volume keys 0xdc / 0xdd with `navigator_to_with_context("dialog/volume_dialog", 1)`: a0 = the string (loaded at 0x4cdebc, the delay slot of the backlight / keylock branch, or at 0x4cded4), a1 = 1,
# `bal` 0x4cdee0 with `addiu a0, a0, -0x656c` in its delay slot. a0 is the key event from the entry (`move a0, a1` at 0x4cdca8) to there on every path that reaches the call (the only branches into 0x4cded4 / 0x4cded8 are
# 0x4cdeac and 0x4cdeb8; the swap under ROTATEMODE has already stored the key in the event at 0x18). The three loads of a0 become `nop` and the `bal` becomes `jal vol_key_open`, so the hook gets (event, 1); its fallback
# is the stock call with the string below. The gates (backlight, key lock) are passed before the site. After the call stock goes to 0x4cde10. The step is the Volume page's (VOLUME_PINS: 0x47ea94 / 0x47ebe0 call the step
# functions 0x47e968 / 0x47eacc with their a0 as the window, then the refresh, the timer reset and the stop run on it).
VOLKEY_SITE = 0x4cdee0
VOLKEY_NOPS = (0x4cdebc, 0x4cded4, 0x4cdee4)
VOLKEY_PINS = (   # (address, stock word, what it proves)
    (0x4cdc4c, 0x3c1c0054, 'on_wm_keyup_fun prologue (1/3)'), (0x4cdc50, 0x279ca904, 'on_wm_keyup_fun prologue (2/3)'), (0x4cdc54, 0x0399e021, 'on_wm_keyup_fun prologue (3/3)'),
    (0x4cdca8, 0x00a02025, 'on_wm_keyup_fun: move a0, a1 (a0 = the event)'), (0x4cdcac, 0x8ca20018, 'on_wm_keyup_fun: the key at event + 0x18'),
    (0x4cde8c, 0x14600019, 'on_wm_keyup_fun: the line-out flag branch'), (0x4cde94, 0x2443ff24, 'on_wm_keyup_fun: key - 0xdc'), (0x4cde9c, 0x10600014, 'on_wm_keyup_fun: not 0xdc / 0xdd'),
    (0x4cdeac, 0x14400009, 'on_wm_keyup_fun: backlight on: the strip (-> 0x4cded4)'), (0x4cdeb8, 0x10400007, 'on_wm_keyup_fun: key lock off (-> 0x4cded8)'),
    (0x4cdebc, 0x8f848020, 'its delay slot: lw a0, GOT page 0x750000 (a nop)'), (0x4cded4, 0x8f848020, 'on_wm_keyup_fun: lw a0, GOT page 0x750000 (a nop)'),
    (0x4cded8, 0x24050001, 'on_wm_keyup_fun: a1 = 1'), (0x4cdedc, 0x8f99a978, 'on_wm_keyup_fun: lw t9, GOT navigator_to_with_context'),
    (VOLKEY_SITE, 0x04111066, 'on_wm_keyup_fun: bal navigator_to_with_context (the hook replaces it)'), (0x4cdee4, 0x2484df08, 'its delay slot: a0 = "dialog/volume_dialog" (a nop)'),
    (0x4cdee8, 0x1000ffc9, 'on_wm_keyup_fun: b 0x4cde10 after the call'), (0x4cdeec, 0x8fbc0010, 'on_wm_keyup_fun: lw gp after the call'),
    (0x74df08, 0x6c616964, 'the string "dialog/volume_dialog" (1/5)'), (0x74df0c, 0x762f676f, 'the string (2/5)'), (0x74df10, 0x6d756c6f, 'the string (3/5)'), (0x74df14, 0x69645f65, 'the string (4/5)'),
    (0x74df18, 0x676f6c61, 'the string (5/5)'), (0x74df1c, 0x00000000, 'the string ends'),
    (0x47e968, 0x3c1c0059, 'volume step + prologue (1/3)'), (0x47e96c, 0x279c9be8, 'volume step + prologue (2/3)'), (0x47e970, 0x0399e021, 'volume step + prologue (3/3)'),
    (0x47eacc, 0x3c1c0059, 'volume step - prologue (1/3)'), (0x47ead0, 0x279c9a84, 'volume step - prologue (2/3)'), (0x47ead4, 0x0399e021, 'volume step - prologue (3/3)'),
    (0x47eab4, 0x0411ffac, 'volume + handler: bal the step 0x47e968'), (0x47eab8, 0x00000000, 'its delay slot: nop (a0 comes through)'),
    (0x47ec00, 0x0411ffb2, 'volume - handler: bal the step 0x47eacc'), (0x47ec04, 0x00000000, 'its delay slot: nop (a0 comes through)'),
)
# Swap Prev / Next (patch/keyspower.c kp_key_map, docs/modules/keyspower.md "Swap Prev / Next", payload hook 35): the /dev/input/event1 thread (0x63ba70, started by input_thread_run; the previous, play and next
# buttons) maps a key event's Linux code through the table 0x760054 (`v0 = table[code & 0xff]`) and stores the result in the event at 0x58(sp). The load and the store become `j pod_keys_site; nop`: the stub
# loads the word, calls kp_key_map, stores its answer at 0x58(sp) and resumes at 0x63bdd0 (also the target of the branch at 0x63bca8, so a jump there is a normal path). Nothing reads $v0, $v1 or $a0 .. $a3
# set before the site after it ($a0 is stored at 0x63bdbc and reloaded at 0x63bdd0; $a1, $a2, $t9 are set again before the dispatch call), $ra is saved by the prologue and reloaded by the epilogue, and
# $gp is set again. The table's two entries and the event2 table's (0x760528, the volume keys' thread, gives them 0xeb / 0xea) are pinned: only event1 sends the previous and next codes. Reached on every key event at boot.
KEYS_SITE, KEYS_RESUME = 0x63bdc8, 0x63bdd0
KEYS_PINS = (   # (address, stock word, what it proves)
    (0x63ba70, 0x3c1c003d, 'event1 thread prologue (1/3)'), (0x63ba74, 0x279ccae0, 'event1 thread prologue (2/3)'), (0x63ba78, 0x0399e021, 'event1 thread prologue (3/3)'),
    (0x63ba7c, 0x27bdff68, 'event1 thread: addiu sp, sp, -0x98'), (0x63baa4, 0xafbf0094, 'event1 thread: sw ra, 0x94(sp)'),
    (0x63bd84, 0x8fa3007c, 'event1 thread: lw v1, 0x7c(sp), the event value (the stub reads it again)'), (0x63bd90, 0x2405010f, 'event1 thread: 0x10f KEY_DOWN for a non-zero value'),
    (0x63bda8, 0x24040113, 'event1 thread: 0x113 KEY_UP for value 0'), (0x63bdb0, 0x00a3200b, 'event1 thread: movn a0, a1, v1 (down unless the value is 0)'),
    (0x63bdac, 0x304200ff, 'event1 thread: code & 0xff'), (0x63bdb4, 0x00021080, 'event1 thread: index * 4'), (0x63bdb8, 0x8f838054, 'event1 thread: lw v1, GOT page 0x760000'),
    (0x63bdbc, 0xafa40040, 'event1 thread: the event type stored before the site'), (0x63bdc0, 0x24630054, 'event1 thread: v1 = the key table 0x760054'), (0x63bdc4, 0x00431021, 'event1 thread: v0 = &table[code]'),
    (KEYS_SITE, 0x8c420000, 'event1 thread: lw v0, (v0) (the hook replaces it)'), (KEYS_SITE + 4, 0xafa20058, 'event1 thread: sw v0, 0x58(sp), the key in the event (the stub does it)'),
    (KEYS_RESUME, 0x8fa4002c, 'event1 thread: lw a0, 0x2c(sp) (the resume point)'), (0x63bca8, 0x10000049, 'event1 thread: b 0x63bdd0 (the resume point is a branch target)'),
    (0x63be20, 0x8fbf0094, 'event1 thread: lw ra, 0x94(sp) in the epilogue'),
    (0x63bff8, 0x0320f809, 'input_thread_run: tk_thread_create (1/2)'), (0x63bffc, 0x2484ba70, 'input_thread_run: ... with the thread 0x63ba70 (2/2)'),
    (0x760054 + 0xa3 * 4, 0xd7, 'event1 table: KEY_NEXTSONG -> next'), (0x760054 + 0xa5 * 4, 0xd6, 'event1 table: KEY_PREVIOUSSONG -> previous'),
    (0x760528 + 0xa3 * 4, 0xeb, 'event2 table: KEY_NEXTSONG is not next there'), (0x760528 + 0xa5 * 4, 0xea, 'event2 table: KEY_PREVIOUSSONG is not previous there'),
)
# Crossfade (patch/xfadeset.c, docs/modules/crossfade.md): early gapless preload via Hook 36 (rd_auto_change -> xfade_auto_change).
# Calls stock mclGetPlayTime and mcl_gapless_preload (both pinned prologues); no new binary hook in demo.
XFADE_PINS = (   # (address, stock word, what it proves)
    (0x5d5f6c, 0x3c1c0043, 'mclGetPlayTime prologue (1/3)'),
    (0x5d5f70, 0x279c25e4, 'mclGetPlayTime prologue (2/3)'),
    (0x5d5f74, 0x0399e021, 'mclGetPlayTime prologue (3/3)'),
    (0x5d5fa4, 0x2644f290, 'mclGetPlayTime: mutex at 0xa0f290 (MCL_TIME_MUTEX)'),
    (0x5d5fb8, 0x2442f2c0, 'mclGetPlayTime: playinfo struct at 0xa0f2c0 (MCL_PLAYINFO)'),
    (0x5d5fbc, 0x8c43000c, 'mclGetPlayTime: cur_s at MCL_PLAYINFO + 0xc'),
    (0x5d5fc4, 0x8c420008, 'mclGetPlayTime: total_s at MCL_PLAYINFO + 8'),
    (0x5d8b94, 0x8fa20018, 'mclAutoChange post-handoff preload: lw total_s from stack'),
    (0x5d8b98, 0x28430003, 'mclAutoChange post-handoff preload: slti total_s < 3 skips preload'),
    (0x5d8bc4, 0x0411e7b5, 'mclAutoChange post-handoff preload: bal mcl_gapless_preload'),
    (0x5d2a9c, 0x3c1c0043, 'mcl_gapless_preload prologue (1/3)'),
    (0x5d2aa0, 0x279c5ab4, 'mcl_gapless_preload prologue (2/3)'),
    (0x5d2aa4, 0x0399e021, 'mcl_gapless_preload prologue (3/3)'),
    (0x5d2aa8, 0x27bdffd8, 'mcl_gapless_preload frame setup'),
    (0x5d2aac, 0xafb10020, 'mcl_gapless_preload save s1'),
)
# Double-Tap to Wake while screen is off (patch/keyspower.c kp_tp_power, kp_ts_dispatch; docs/modules/keyspower.md; payload hooks 44 and 45):
# disable_fb (0x4e7620) and enable_fb (0x4e7254) call tp_power(0/1) only when stock's doublewake_flag is 0; both bal instructions become `jal kp_tp_power` with their delay slots intact (a0 = 0 / 1).
# tslib_run (/dev/input/event3 thread, 0x63b5c0) dispatches pointer events via `jalr t9` (input_dispatch_to_main_loop 0x63b270) at 0x63b84c; that jalr becomes `jal kp_ts_dispatch` with its delay slot (a2 = s3).
TP_OFF_SITE, TP_ON_SITE, TS_DISPATCH_SITE = 0x4e7620, 0x4e7254, 0x63b84c
TAPWAKE_PINS = (   # (address, stock word, what it proves)
    (0x4e7514, 0x3c1c0052, 'disable_fb prologue (1/3)'), (0x4e7518, 0x279c103c, 'disable_fb prologue (2/3)'), (0x4e751c, 0x0399e021, 'disable_fb prologue (3/3)'),
    (0x4e7524, 0x8f82b070, 'disable_fb: lw v0, GOT doublewake_flag'), (0x4e7534, 0x90420000, 'disable_fb: lbu v0, (v0)'),
    (0x4e7538, 0x10400039, 'disable_fb: beqz doublewake_flag -> tp_power(0)'), (0x4e753c, 0x8f99b9e0, 'disable_fb: lw t9, GOT tp_power'),
    (TP_OFF_SITE, 0x0411beaa, 'disable_fb: bal tp_power (hook 44 replaces it)'), (TP_OFF_SITE + 4, 0x00002025, 'disable_fb delay slot: move a0, zero'),
    (TP_OFF_SITE + 8, 0x1000ffc9, 'disable_fb: b 0x4e7550'), (TP_OFF_SITE + 12, 0x8fbc0010, 'disable_fb: lw gp, 0x10(sp)'),
    (0x4e7138, 0x3c1c0052, 'enable_fb prologue (1/3)'), (0x4e713c, 0x279c1418, 'enable_fb prologue (2/3)'), (0x4e7140, 0x0399e021, 'enable_fb prologue (3/3)'),
    (0x4e71f4, 0x8f82b070, 'enable_fb: lw v0, GOT doublewake_flag'), (0x4e71f8, 0x90420000, 'enable_fb: lbu v0, (v0)'),
    (0x4e71fc, 0x10400015, 'enable_fb: beqz doublewake_flag -> tp_power(1)'), (0x4e7200, 0x8f99b9e0, 'enable_fb: lw t9, GOT tp_power'),
    (TP_ON_SITE, 0x0411bf9d, 'enable_fb: bal tp_power (hook 44 replaces it)'), (TP_ON_SITE + 4, 0x24040001, 'enable_fb delay slot: a0 = 1'),
    (TP_ON_SITE + 8, 0x1000ffed, 'enable_fb: b 0x4e7214'), (TP_ON_SITE + 12, 0x8fbc0010, 'enable_fb: lw gp, 0x10(sp)'),
    (0x4d70cc, 0x3c1c0053, 'tp_power prologue (1/3)'), (0x4d70d0, 0x279c1484, 'tp_power prologue (2/3)'), (0x4d70d4, 0x0399e021, 'tp_power prologue (3/3)'),
    (0x63b5c0, 0x3c1c003d, 'tslib_run prologue (1/3)'), (0x63b5c4, 0x279ccf90, 'tslib_run prologue (2/3)'), (0x63b5c8, 0x0399e021, 'tslib_run prologue (3/3)'),
    (0x63b4d0, 0x8f85d6f4, 'main_loop_init: a1 = GOT input_dispatch_to_main_loop'), (0x63b4d4, 0x2484fe10, 'main_loop_init: a0 = "/dev/input/event3"'),
    (0x63b4e4, 0x04110108, 'main_loop_init: bal tslib_thread_run'),
    (0x63b83c, 0xafa20040, 'tslib_run: sw v0, 0x40(sp) (event type)'), (0x63b840, 0x8fa40034, 'tslib_run: a0 = main_loop ctx'),
    (0x63b844, 0x27a50040, 'tslib_run: a1 = &event_req'), (0x63b848, 0x8fb9003c, 'tslib_run: t9 = dispatch fn'),
    (TS_DISPATCH_SITE, 0x0320f809, 'tslib_run: jalr t9 (hook 45 replaces it)'), (TS_DISPATCH_SITE + 4, 0x02603025, 'tslib_run delay slot: move a2, s3'),
    (TS_DISPATCH_SITE + 8, 0x8fbc0020, 'tslib_run: lw gp, 0x20(sp)'), (TS_DISPATCH_SITE + 12, 0x1040ff8a, 'tslib_run: beqz v0, loop'),
    (0x63b270, 0x3c1c003d, 'input_dispatch_to_main_loop prologue (1/3)'), (0x63b274, 0x279cd2e0, 'input_dispatch_to_main_loop prologue (2/3)'), (0x63b278, 0x0399e021, 'input_dispatch_to_main_loop prologue (3/3)'),
    (0x658588, 0x3c1c003b, 'idle_queue prologue (1/3)'), (0x65858c, 0x279cffc8, 'idle_queue prologue (2/3)'), (0x658590, 0x0399e021, 'idle_queue prologue (3/3)'), (0x65859c, 0x1000ffe4, 'idle_queue: b idle_queue_ex'),
)

# Hold to Seek (patch/keyspower.c kp_seek_boot, docs/modules/keyspower.md "Hold to Seek"): AWTK key event ids in widget_on_keydown / widget_on_keyup and playing_page's long-press flag byte (0xa0b6b0).
HOLDSEEK_PINS = (   # (address, stock word, what it proves)
    (0x674b74, 0x2403010f, 'widget_on_keydown: EVT_KEY_DOWN = 0x10f'),
    (0x674bb0, 0x24020111, 'widget_on_keydown: EVT_KEY_DOWN_BEFORE = 0x111'),
    (0x674ea0, 0x24030110, 'widget_on_keydown: EVT_KEY_LONG_PRESS = 0x110'),
    (0x674fa8, 0x24020114, 'widget_on_keyup: EVT_KEY_UP_BEFORE = 0x114'),
    (0x53b280, 0x8f8280b4, 'playing_page long-press: lw v0, GOT 0xa10000'),
    (0x53b284, 0xa043b6b0, 'playing_page long-press: sb v1, -0x4950(v0) (PLAY_LONG_FLAG)'),
    (0x53ee14, 0xa040b6b0, 'playing_page_init: sb zero, -0x4950(v0) (PLAY_LONG_FLAG)'),
)

# Bluetooth Sync Volume (patch/btsync.c, docs/modules/btsync.md, payload hook 47): set_devicevolume (0x4d75f0, the one function that applies a volume) is hooked at its PIC prologue. The callers whose return
# addresses the hook tells apart (patch/btsync.h BSY_RA_*) are pinned with the `jalr` / `bal`, the delay slot that stores the new value and the read-back after the call, so a different binary fails the build.
DEVVOL, DEVVOL_PROLOGUE = 0x4d75f0, (0x3c1c0053, 0x279c0f60, 0x0399e021)
BTSYNC_PINS = (   # (address, stock word, what it proves)
    (DEVVOL + 12, 0x27bdffd8, 'set_devicevolume: addiu sp, sp, -0x28 (the trampoline resumes here)'),
    (0x4d76e4, 0x8f99a960, 'set_devicevolume: lw t9, GOT airplayGetFlag'), (0x4d76e8, 0x0320f809, 'set_devicevolume: jalr airplayGetFlag'), (0x4d76f4, 0x1451003b, 'set_devicevolume: AirPlay flag 2 sends the volume to the speaker'),
    (0x4d7738, 0x10620012, 'set_devicevolume: headset_output 2 skips the balance and sends the volume as it is'), (0x4d7788, 0x0320f809, 'set_devicevolume: jalr mclSetVol(vol, vol), 100 is unity'),
    (0x4d77e4, 0x8f82a958, 'set_devicevolume: lw v0, GOT btrecv_pageflag (0xa0a120)'), (0x4d77ec, 0x1451ffcf, 'set_devicevolume: the receiver page (2) scales by the phone volume'),
    (0x5d1840, 0x8f8280b4, 'airplayGetFlag: lw v0, GOT page 0xa10000'), (0x5d1844, 0x03e00008, 'airplayGetFlag: jr ra'), (0x5d1848, 0x8c42f228, 'airplayGetFlag: lw v0, flag (the delay slot)'),
    (0x47e978, 0x8f82a97c, 'key up: lw v0, GOT headset_output'), (0x47e99c, 0x8f91a9b4, 'key up: lw s1, GOT btsource_volume'), (0x47e9a8, 0x10400019, 'key up: nothing at a shown 100'),
    (0x47e9b8, 0x0320f809, 'key up: jalr set_devicevolume'), (0x47e9bc, 0xae240000, 'key up: sw a0, (s1) in the delay slot (the new value is stored before the call)'), (0x47e9d4, 0x8e240000, 'key up: lw a0, (s1) after the call (BTVOLUME is saved from it)'),
    (0x47eb00, 0x8f91a9b4, 'key down: lw s1, GOT btsource_volume'), (0x47eb08, 0x18800019, 'key down: nothing at a shown 0'),
    (0x47eb18, 0x0320f809, 'key down: jalr set_devicevolume'), (0x47eb1c, 0xae240000, 'key down: sw a0, (s1) in the delay slot'), (0x47eb34, 0x8e240000, 'key down: lw a0, (s1) after the call'),
    (0x47ec5c, 0x8f83a97c, 'slider: lw v1, GOT headset_output'), (0x47ec78, 0x8f91a9b4, 'slider: lw s1, GOT btsource_volume'),
    (0x47ec84, 0x0320f809, 'slider: jalr set_devicevolume'), (0x47ec88, 0xae220000, 'slider: sw v0, (s1) in the delay slot'), (0x47eca0, 0x8e240000, 'slider: lw a0, (s1) after the call'),
    (0x4d660c, 0x24030002, 'checkBluetoothStatus: li v1, 2 (headset_output = 2 before the call)'), (0x4d6610, 0x8f82a97c, 'checkBluetoothStatus: lw v0, GOT headset_output'),
    (0x4d6620, 0x8f82a9b4, 'checkBluetoothStatus: lw v0, GOT btsource_volume'), (0x4d6628, 0x041103f1, 'checkBluetoothStatus: bal set_devicevolume'), (0x4d662c, 0x8c440000, 'checkBluetoothStatus: lw a0, (v0) in the delay slot (the saved Bluetooth volume)'),
    (0x50f5d4, 0xae230000, 'responseSetVolume (DLNA): sw v1, (s1): the requested volume into `volume`'), (0x50f5dc, 0x0320f809, 'responseSetVolume: jalr set_devicevolume'), (0x50f5e0, 0x8e240000, 'responseSetVolume: lw a0, (s1) in the delay slot (the requested volume)'),
    (0x4e6f4c, 0x0411c1a8, 'config_init: bal set_devicevolume (boot: left to stock)'), (0x4e6f50, 0x8c440000, 'config_init: lw a0, (v0) in the delay slot'),
)
# Sample Rate (patch/tracklamp.c, payload hook 31): the hook replaces only the player status query in the existing idle callback. It returns stock's status unchanged and, with the
# setting on, keeps the lamp's timer alive; nothing else runs on that path.
FORMAT_LAMP_SITE = 0x4cec70
FORMAT_LAMP_PINS = (
    (0x4cda70, 0x8f82a95c, 'USB link state GOT slot'),
    (0x547614, 0x8f82a950, 'USB mode GOT slot'),
    (0x4cec6c, 0x8f99a9b0, 'idle status mclGetPlayStatus GOT slot'),
    (FORMAT_LAMP_SITE, 0x0320f809, 'idle status mclGetPlayStatus call'),
    (0x4cec74, 0x00000000, 'idle status call delay slot'),
    (0x4e0450, 0x8c620030, 'format bit-depth field'),
    (0x4e0460, 0x8c640004, 'format sample-rate field'),
    (0x4e04cc, 0x26040010, 'format codec field'),
    (0x4d028c, 0x8f90b49c, 'lamp RGB state'),
    (0x4d0290, 0x92030003, 'lamp pending state'),
    (0x4d029c, 0x92060001, 'lamp blue state'),
    (0x4d02a0, 0x92050002, 'lamp green state'),
    (0x4d02a4, 0x04115c74, 'lamp apply branch'),
    # reset_atmosphereled_rgb's first rule, which tl_release copies: external power (the word at 0xa0a118 is 1) and pmucharge_status not 2 light the red at level 0x11
    (0x4e7038, 0x8f82a908, 'lamp reset: external power GOT slot'), (0x4e7050, 0x24020001, 'lamp reset: li 1'), (0x4e7054, 0x14620010, 'lamp reset: bne external power'),
    (0x4e705c, 0x8f82a9d8, 'lamp reset: pmucharge_status GOT slot'), (0x4e7064, 0x24020002, 'lamp reset: li 2'), (0x4e7068, 0x1062000b, 'lamp reset: beq full'),
    (0x4e706c, 0x24020011, 'lamp reset: the red level 0x11'), (0x4e7078, 0xa2020000, 'lamp reset: the red byte'),
)
LINEOUT_SITES = ((0x546b90, 0x546b88), (0x4760e8, 0x4760e0))   # (the jalr widget_set_text_utf8, the lw t9 that loads it)
# Hook 36: on_wm_idle_status's one mclAutoChange call (`lw t9, GOT; jalr t9`, nop, `lw gp` after; the result is not read) becomes `jal rd_auto_change`. mcl_tidalStartPlayer never writes the
# play type 0xa0f348 or position 0xa0f34c, so a station's hciplayer exit (running byte 0xa0f2fd 0) reads as the local track's end and mclAutoChange calls mclNextSong(1) (0x5d8b40). While the
# radio owns the player the call is skipped. Every idle pass, from boot: one comparison, then stock.
AUTOCHANGE_SITE = 0x4ceb3c
AUTOCHANGE_PINS = (
    (0x4ceb38, 0x8f99b3d4, 'on_wm_idle_status: lw t9, GOT mclAutoChange'), (AUTOCHANGE_SITE, 0x0320f809, 'on_wm_idle_status: jalr mclAutoChange (the hook replaces it)'),
    (0x4ceb40, 0x00000000, 'its delay slot: nop'), (0x4ceb44, 0x8fbc0010, 'on_wm_idle_status: lw gp after the call (the result is not read)'),
    (0x5d8944, 0x3c1c0043, 'mclAutoChange prologue (rd_auto_change calls it)'), (0x5d8948, 0x279cfc0c, 'mclAutoChange prologue'), (0x5d894c, 0x0399e021, 'mclAutoChange prologue'),
)
# Hook 37: on_wm_timer_dialogresponse (home's timer, from boot) reads hciplayer's failure markers with access("/tmp/notfile", R_OK) and access("/tmp/notsupport", R_OK) (`lw t9, GOT access; jalr t9`,
# the path in the delay slot, the result tested after); a marker opens the modal msginfo "File Not Found" / "Not supported" dialog. Both calls become `jal rd_notice`: while the radio owns the
# player the marker is removed and reads as absent (the radio shows its own error), else access(). Every timer pass: one access, as stock's.
NOTICE_SITES = (0x4cf8b8, 0x4cfbd8)
NOTICE_PINS = (
    (0x4cf8b4, 0x8f99f84c, 'on_wm_timer_dialogresponse: lw t9, GOT access'), (0x4cf8b8, 0x0320f809, 'jalr access (the hook replaces it)'), (0x4cf8bc, 0x2604e160, 'delay slot: a0 = "/tmp/notfile"'),
    (0x4cfbd4, 0x8f99f84c, 'on_wm_timer_dialogresponse: lw t9, GOT access'), (0x4cfbd8, 0x0320f809, 'jalr access (the hook replaces it)'), (0x4cfbdc, 0x2604e1a8, 'delay slot: a0 = "/tmp/notsupport"'),
)
