/* M1+ Music Settings > Display (docs/modules/display.md): the state behind our Display page's Screen Timeout row and its picker.
 *
 * The state is stock's own: the word backlighttime_mode (LIGHT_MODE), an index 0 .. 4 (never, 15 s, 30 s, 1 min, 5 min), loaded from [SYSSET] LIGHTTIME by config_init (anything else becomes 0)
 * and shown by stock's systemset/lighttime_page, which stays reachable through All System Settings and reads the same word. Nothing of ours is saved.
 *
 * The page's other controls are stock's state too: the brightness card (stock's own slider handlers), LED Light and Follow Screen (below). */
#include "offsets.inc"
#include "stock.h"
#include "entries.h"
#include "home.h"

#define DISP_LIGHT_MAX 4 /* stock's last index (five minutes) */
#define brightness_refresh \
    ((int (*)(void *))BRIGHT_REFRESH) /* stock's brightness page code (no symbols: tools/pod.py DATA) */

int disp_light(void) {
    int v = *(volatile int *)LIGHT_MODE;
    return v >= 0 && v <= DISP_LIGHT_MAX ? v : 0;
}

/* Choose an index the way a row of stock's page does (its handlers 0x4a9168 .. 0x4a8fd8 and the shared 0x4a8e70, tools/pod.py LOCKSCREEN_PINS): nothing when it is the index already; else the
 * word first, then the save (stock ignores write_int_config's result too), then reset_poweroptions_timer(0, 0, 1), which sets the screen's countdown from the new word. 0, or -1 for an index
 * stock does not have. */
int disp_light_set(int index) {
    if (index < 0 || index > DISP_LIGHT_MAX) return -1;
    if (*(volatile int *)LIGHT_MODE == index) return 0;
    *(volatile int *)LIGHT_MODE = index;
    write_int_config(index, "SYSSET", "LIGHTTIME");
    reset_poweroptions_timer(0, 0, 1);
    return 0;
}

/* LED Light: stock's lamp mode, the byte atmosphereled_mode (LED_MODE): 0 off, 1 green (stock names it orange, img_orange, but reset_atmosphereled_rgb lights only the green channel), 2 blue, loaded from [SYSSET] ATMOSPHERELEDMODE by config_init (anything else becomes its default). */
int disp_led(void) {
    int v = *(volatile signed char *)LED_MODE;
    return v == 1 || v == 2 ? v : 0;
}

/* Choose a mode the way stock's page does: its switch (0x4a2690: off, or on as green) and its two colour images (0x4a2874, 0x4a27ec) each store the byte, save it and call reset_atmosphereled_rgb, which makes the
 * lamp follow; a colour that is the mode already does nothing. Blue from off is one step here (stock's page shows the colours only while the lamp is on: its switch, then the colour). 0, or -1 for a mode stock
 * does not have. */
int disp_led_set(int mode) {
    if (mode < 0 || mode > 2) return -1;
    if (*(volatile signed char *)LED_MODE == mode) return 0;
    *(volatile signed char *)LED_MODE = (signed char)mode;
    write_int_config(mode, "SYSSET", "ATMOSPHERELEDMODE");
    reset_atmosphereled_rgb();
    return 0;
}

/* Follow Screen: stock's byte ledfollowscreen_flag (LED_FOLLOW) and [SYSSET] LEDFOLLOWSCREEN. Stock's handler 0x4a23a0 stores the byte xor 1 (as 0 or 1) in the delay slot of the save, the byte first, and calls
 * nothing else. The new state. */
int disp_follow(void) { return *(volatile signed char *)LED_FOLLOW == 1; }

int disp_follow_toggle(void) {
    int next = (*(volatile signed char *)LED_FOLLOW ^ 1) != 0;
    *(volatile signed char *)LED_FOLLOW = (signed char)next;
    write_int_config(next, "SYSSET", "LEDFOLLOWSCREEN");
    return next;
}

/* Screen Rotation: stock's word rotate_mode (ROTATEMODE, [SYSSET] ROTATEMODE; config_init keeps 0 or 1): 0 = 0 degrees, 1 = 180 degrees, two rows of systemset/screenrotate_page. Each row's handler (0x4aba9c for 0,
 * 0x4aba30 for 180) returns when the word is the choice already, else calls the shared 0x4ab8c8 (the row images; the word stored in the delay slot of write_int_config(choice, "SYSSET", "ROTATEMODE")), then
 * tk_set_lcd_orientation(0 or 180) and stores 1 in the byte scr_rotateflag (the open dialogs' timers use it to move themselves). The switch is on for 180. The new state (tools/pod_pins.py LOCKSCREEN_PINS). */
int disp_rotate(void) { return *(volatile int *)ROTATEMODE == 1; }

int disp_rotate_toggle(void) {
    int to = *(volatile int *)ROTATEMODE == 1 ? 0 : 1;
    *(volatile int *)ROTATEMODE = to;
    write_int_config(to, "SYSSET", "ROTATEMODE");
    tk_set_lcd_orientation(to ? 180 : 0);
    *(volatile unsigned char *)ROTATE_FLAG = 1;
    return to;
}

/* The brightness card. Its slider has the name of stock's (slider_brightness), so stock's own two handlers are bound to it with the window as their context, as stock's page binds them (tools/pod.py
 * LOCKSCREEN_PINS): the drag (the word lightness, the pending flag) and the release (the backlight, [SYSSET] LIGHTNESS) are stock's code. disp_refresh is stock's refresh: the slider at the word lightness
 * (called when the page opens and each time it is back in front: the pull-down's slider changes the same word). A page without the slider or the hidden label_brightness leaves both alone. */
void disp_refresh(void *win) {
    if (win && widget_lookup(win, "slider_brightness", 1) && widget_lookup(win, "label_brightness", 1))
        brightness_refresh(win);
}

void disp_opened(void *win) {
    void *s = win ? widget_lookup(win, "slider_brightness", 1) : (void *)0;
    if (!s || !widget_lookup(win, "label_brightness", 1)) return;
    brightness_refresh(win); /* before the handlers are bound: setting the slider is not a change to save */
    widget_on(s, EVT_VALUE_CHANGING, (void *)BRIGHT_CHANGING, win);
    widget_on(s, EVT_VALUE_CHANGED, (void *)BRIGHT_CHANGED, win);
}

/* Instant Wake (Settings > Display, IWAKE_FILE; docs/modules/display.md "Instant Wake"). Off, stock powers the panel down
 * when the screen goes dark (disable_fb: FBIOBLANK FB_BLANK_POWERDOWN) and up again on the wake (enable_fb: FBIOBLANK
 * FB_BLANK_UNBLANK, about 0.4 s of the driver's power-on wait before the light comes on). On, the panel stays powered while
 * dark (it keeps showing the last frame, unlit): the wake skips the power-on and the light comes on at once. It costs some
 * battery while the screen is off. The backlight, the touch panel and the rest of the screen-off path are stock's.
 * Two call sites (tools/pod_pins.py IWAKE_PINS), each `jal` to a stub below in place of the word that sets a2 for the
 * FBIOBLANK ioctl; the delay slot (a1 = FBIOBLANK) runs first, so each stub sets a1 again after asking C (which may
 * use it). Each stub keeps t9 (ioctl, loaded before). When
 * the blank is skipped the ioctl becomes FBIOGET_VSCREENINFO into the function's own screen-info buffer, which changes
 * nothing. The unblank is skipped only after a dark that kept the panel on, so the switch flipped in between cannot leave
 * the panel powered down. */
static int iw_kept __attribute__((section(".scratch"))); /* the last dark kept the panel powered */

int iw_setting(void) { return set_read(IWAKE_FILE, 0) == '1'; }

int iw_toggle(void) { return home_set_digit(IWAKE_FILE, !iw_setting(), 1); }

/* disable_fb: 1 to keep the panel powered (Instant Wake on and no kill switch), else 0 (stock). */
int iw_dark(void) {
    iw_kept = !home_off() && iw_setting();
    return iw_kept;
}

/* enable_fb: 1 when the last dark kept the panel powered (no power-on to do), else 0 (stock). */
int iw_light(void) {
    int k = iw_kept;
    iw_kept = 0;
    return k;
}

/* disable_fb @0x4e75a8 (stock: addiu a2, zero, FB_BLANK_POWERDOWN). The caller's screen-info buffer is at its sp + 0x18. */
__asm__(".text\n.globl iw_dark_site\n.type iw_dark_site, @function\n.set push\n.set noreorder\niw_dark_site:\n"
        " addiu $sp, $sp, -24\n sw $ra, 20($sp)\n sw $t9, 16($sp)\n"
        " jal iw_dark\n nop\n"
        " lw $ra, 20($sp)\n lw $t9, 16($sp)\n addiu $sp, $sp, 24\n"
        " bnez $v0, 1f\n addiu $a1, $zero, 0x4611\n jr $ra\n addiu $a2, $zero, 4\n"
        "1: addiu $a1, $zero, 0x4600\n jr $ra\n addiu $a2, $sp, 0x18\n"
        ".size iw_dark_site, . - iw_dark_site\n.set pop\n");

/* enable_fb @0x4e71b4 (stock: move a2, zero = FB_BLANK_UNBLANK). The caller's screen-info buffer is in s1. */
__asm__(".text\n.globl iw_light_site\n.type iw_light_site, @function\n.set push\n.set noreorder\niw_light_site:\n"
        " addiu $sp, $sp, -24\n sw $ra, 20($sp)\n sw $t9, 16($sp)\n"
        " jal iw_light\n nop\n"
        " lw $ra, 20($sp)\n lw $t9, 16($sp)\n addiu $sp, $sp, 24\n"
        " bnez $v0, 1f\n addiu $a1, $zero, 0x4611\n jr $ra\n move $a2, $zero\n"
        "1: addiu $a1, $zero, 0x4600\n jr $ra\n move $a2, $s1\n"
        ".size iw_light_site, . - iw_light_site\n.set pop\n");
