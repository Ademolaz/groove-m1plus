/* M1+ Music Settings > Buttons & Power (docs/modules/keyspower.md): the state behind our page's four controls and their two pickers.
 *
 * Every state is stock's own, loaded by config_init (anything out of range becomes its default) and shown by stock's pages, which stay reachable through All System Settings and read the same words:
 * systemset/keylock_page (the byte keylock_flag, the word keylock_mode), the row 7 of systemset/sysset_page (the byte doublewake_flag) and systemset/powermanager_page (the byte standbyflag, the word
 * savepowermode). Nothing of ours is saved. The setters repeat what stock's click handlers do, in their order (tools/pod.py KEYSPOWER_PINS), and nothing else: stock's handlers need their own widgets for
 * the refresh, so they are not called. */
#include "offsets.inc"
#include "stock.h"
#include "home.h"
#include "covercache.h"
#include "radio.h"
#include "entries.h"

#define KP_SHUTDOWN_MAX \
    7 /* the last duration (60 minutes): stock's own end at 4 (10 minutes), 5 .. 7 are tools/savepower.py's */

#define lock_flag (*(volatile unsigned char *)KEY_LOCK_FLAG)
#define lock_mode (*(volatile int *)KEY_LOCK_MODE)
#define tap_wake (*(volatile unsigned char *)TAP_WAKE)
#define standby_flag (*(volatile unsigned char *)STANDBY_FLAG)
#define shutdown_mode (*(volatile int *)SHUTDOWN_MODE)

/* Button Lock: 0 off, else the mode, 1 the volume keys, 2 the other keys, 3 both (the gates read the byte and the word on every key, so a change is live at once). */
int kp_lock(void) {
    int m = lock_mode;
    if (!(lock_flag & 1)) return 0;
    return m >= 1 && m <= 3 ? m : 1;
}

/* Choose it as stock's page does, a click at a time: Off is the switch (the byte xor 1 stored, then the save of LOCKFLAG); a mode is the switch when the lock is off (the byte on, the save), then the choice
 * (nothing when it is the mode already; else the word stored, then the save of LOCKMODE). Off keeps the mode, as stock's page does. 0, or -1 for a choice stock does not have. */
int kp_lock_set(int v) {
    if (v < 0 || v > 3) return -1;
    if (v == 0) {
        if (!(lock_flag & 1)) return 0;
        lock_flag = 0;
        write_int_config(0, "SYSSET", "LOCKFLAG");
        return 0;
    }
    if (!(lock_flag & 1)) {
        lock_flag = 1;
        write_int_config(1, "SYSSET", "LOCKFLAG");
    }
    if (lock_mode != v) {
        lock_mode = v;
        write_int_config(v, "SYSSET", "LOCKMODE");
    }
    return 0;
}

/* Tap to Wake: 0 Off, 1 Single Tap (stock DOUBLEWAKE byte), 2 Double Tap (our TAPWAKE_FILE, screen-off only).
 * Stock's byte wins if it is set (e.g. flipped on stock's All System Settings page), because disable_fb branches on it before calling tp_power.
 * kp_dtap_state caches TAPWAKE_FILE atomically (0 unread, 1 off, 2 on), the same CAS pattern as kp_swap_state. */
static int kp_dtap_state __attribute__((section(".scratch")));
static int kp_tp_kept __attribute__((section(".scratch")));
static int kp_lit_down __attribute__((section(".scratch")));
static int kp_cancel_pending __attribute__((section(".scratch")));

/* Cancel an active UI press started while lit before dark touches are swallowed: queue a one-shot idle on the UI thread that sends EVT_POINTER_ABORT down the window manager's target/grab chain,
 * stopping hold/repeat timers (e.g. keyboard Delete) and ungrabbing widgets without firing EVT_CLICK or changing slider values. A fresh lit DOWN clears kp_cancel_pending so a stale idle cannot abort it. */
static int kp_cancel_idle(const void *info) {
    (void)info;
    if (!__atomic_exchange_n(&kp_cancel_pending, 0, __ATOMIC_ACQ_REL)) return RET_OK;
    void *wm = window_manager();
    if (!wm) return RET_OK;
    unsigned ev[12];
    memset(ev, 0, sizeof ev);
    ev[0] = EVT_POINTER_ABORT;
    ev[1] = 0x30;
    ev[2] = time_now_ms();
    widget_dispatch_event_to_target_recursive(wm, ev);
    return RET_OK;
}

static int kp_cancel_queue(void) {
    if (__atomic_exchange_n(&kp_cancel_pending, 1, __ATOMIC_ACQ_REL)) return 1;
    if (idle_queue(kp_cancel_idle, (void *)0) == RET_OK) return 1;
    __atomic_store_n(&kp_cancel_pending, 0, __ATOMIC_RELEASE);
    return 0;
}

static void kp_cancel_if_lit(void) {
    if (__atomic_exchange_n(&kp_lit_down, 0, __ATOMIC_ACQ_REL) && !kp_cancel_queue())
        __atomic_store_n(&kp_lit_down, 1, __ATOMIC_RELEASE);
}

static int kp_double_tap(void) {
    int s = __atomic_load_n(&kp_dtap_state, __ATOMIC_ACQUIRE);
    if (!s) {
        int v = set_read(TAPWAKE_FILE, '0') == '1' ? 2 : 1;
        s = 0;
        if (!__atomic_compare_exchange_n(&kp_dtap_state, &s, v, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) v = s;
        s = v;
    }
    return s == 2;
}

int kp_tap(void) {
    if (tap_wake & 1) return 1;
    return kp_double_tap() ? 2 : 0;
}

int kp_tap_set(int v) {
    if (v < 0 || v > 2) return -1;
    if (v == 0) {
        if (tap_wake & 1) {
            tap_wake = 0;
            write_int_config(0, "SYSSET", "DOUBLEWAKE");
        }
        if (kp_double_tap()) {
            if (home_set_digit(TAPWAKE_FILE, 0, 1) < 0) return -1;
            __atomic_store_n(&kp_dtap_state, 1, __ATOMIC_RELEASE);
        }
        return 0;
    }
    if (v == 1) {
        if (kp_double_tap()) {
            if (home_set_digit(TAPWAKE_FILE, 0, 1) < 0) return -1;
            __atomic_store_n(&kp_dtap_state, 1, __ATOMIC_RELEASE);
        }
        if (!(tap_wake & 1)) {
            tap_wake = 1;
            write_int_config(1, "SYSSET", "DOUBLEWAKE");
        }
        return 0;
    }
    if (!kp_double_tap()) {
        if (home_set_digit(TAPWAKE_FILE, 1, 1) < 0) return -1;
        __atomic_store_n(&kp_dtap_state, 2, __ATOMIC_RELEASE);
    }
    if (tap_wake & 1) {
        tap_wake = 0;
        write_int_config(0, "SYSSET", "DOUBLEWAKE");
    }
    return 0;
}

/* Hook 44: disable_fb (0x4e7194, on=0) and enable_fb (0x4e6dc8, on=1) tp_power calls.
 * When Double Tap is active (stock DOUBLEWAKE off, TAPWAKE_FILE on, no kill switch), disable_fb keeps the touch panel powered in normal mode, sets kp_tp_kept, and cancels any press still held from while
 * the screen was lit; enable_fb skips the matching tp_power(1) (and after deep standby, goodix_ts_resume already powered and reset the panel). Any other state runs stock tp_power(on). */
int kp_tp_power(int on) {
    if (!on) {
        if (!(tap_wake & 1) && kp_double_tap() && !home_off()) {
            __atomic_store_n(&kp_tp_kept, 1, __ATOMIC_RELEASE);
            kp_cancel_if_lit();
            return 1;
        }
        __atomic_store_n(&kp_tp_kept, 0, __ATOMIC_RELEASE);
        return tp_power(0);
    }
    if (__atomic_exchange_n(&kp_tp_kept, 0, __ATOMIC_ACQ_REL)) return 1;
    return tp_power(on);
}

/* Hook 45: tslib_run (0x63764c) input_dispatch_to_main_loop call (runs on the tslib input thread).
 * While the screen is lit, events pass straight through with zero I/O or timer calls; kp_lit_down tracks an active lit press so screen-off (or the first dark event) queues EVT_POINTER_ABORT before dark touches
 * are swallowed. While dark with kp_tp_kept (or waiting for a just-posted wake to light the screen), all pointer events are swallowed; two short stationary taps within DTAP_GAP_MS and DTAP_DIST_PX post a
 * synthetic KEY_POWER press. */
static struct {
    unsigned char down, moved, tap1, woke;
    unsigned down_t, tap1_t, woke_t;
    int down_x, down_y, tap1_x, tap1_y;
} kp_dt __attribute__((section(".scratch")));

static int kp_abs(int v) { return v < 0 ? -v : v; }

static void kp_track_lit(unsigned type) {
    if (type == EVT_POINTER_DOWN || type == EVT_POINTER_MOVE)
        __atomic_store_n(&kp_lit_down, 1, __ATOMIC_RELEASE);
    else if (type == EVT_POINTER_UP || type == EVT_POINTER_ABORT)
        __atomic_store_n(&kp_lit_down, 0, __ATOMIC_RELEASE);
}

int kp_ts_dispatch(void *ctx, void *req, const char *tag) {
    if (!req) return input_dispatch_to_main_loop(ctx, req, tag);
    const unsigned *ev = (const unsigned *)req;
    unsigned type = ev[0];
    if (*(volatile unsigned char *)BACKLIGHT_STATUS) {
        kp_dt.down = 0;
        kp_dt.tap1 = 0;
        kp_dt.woke = 0;
        if (type == EVT_POINTER_DOWN) __atomic_store_n(&kp_cancel_pending, 0, __ATOMIC_RELEASE);
        int r = input_dispatch_to_main_loop(ctx, req, tag);
        kp_track_lit(type);
        return r;
    }
    int kept = __atomic_load_n(&kp_tp_kept, __ATOMIC_ACQUIRE);
    if (!kept && !kp_dt.woke) {
        if (type == EVT_POINTER_DOWN) __atomic_store_n(&kp_cancel_pending, 0, __ATOMIC_RELEASE);
        int r = input_dispatch_to_main_loop(ctx, req, tag);
        kp_track_lit(type);
        return r;
    }
    kp_cancel_if_lit();
    unsigned now = time_now_ms();
    if (kp_dt.woke) {
        if ((unsigned)(now - kp_dt.woke_t) < DTAP_WOKE_MS) return 0;
        kp_dt.woke = 0;
        if (!kept) return input_dispatch_to_main_loop(ctx, req, tag);
    }
    int x = (int)ev[6], y = (int)ev[7];
    if (type == EVT_POINTER_DOWN) {
        kp_dt.down = 1;
        kp_dt.moved = 0;
        kp_dt.down_t = now;
        kp_dt.down_x = x;
        kp_dt.down_y = y;
        if (kp_dt.tap1 && (unsigned)(now - kp_dt.tap1_t) > DTAP_GAP_MS) kp_dt.tap1 = 0;
    } else if (type == EVT_POINTER_MOVE) {
        if (kp_dt.down && !kp_dt.moved &&
            (kp_abs(x - kp_dt.down_x) > DTAP_DRAG_PX || kp_abs(y - kp_dt.down_y) > DTAP_DRAG_PX))
            kp_dt.moved = 1;
    } else if (type == EVT_POINTER_UP) {
        if (!kp_dt.down) return 0;
        kp_dt.down = 0;
        if (kp_dt.moved || (unsigned)(now - kp_dt.down_t) > DTAP_HOLD_MS || kp_abs(x - kp_dt.down_x) > DTAP_DRAG_PX ||
            kp_abs(y - kp_dt.down_y) > DTAP_DRAG_PX) {
            kp_dt.tap1 = 0;
            return 0;
        }
        if (kp_dt.tap1 && (unsigned)(kp_dt.down_t - kp_dt.tap1_t) <= DTAP_GAP_MS &&
            kp_abs(kp_dt.down_x - kp_dt.tap1_x) <= DTAP_DIST_PX &&
            kp_abs(kp_dt.down_y - kp_dt.tap1_y) <= DTAP_DIST_PX) {
            unsigned kreq[12];
            kp_dt.tap1 = 0;
            kp_dt.woke = 1;
            kp_dt.woke_t = now;
            memset(kreq, 0, sizeof kreq);
            kreq[0] = EVT_KEY_DOWN;
            kreq[6] = KEY_POWER;
            input_dispatch_to_main_loop(ctx, kreq, tag);
            kreq[0] = EVT_KEY_UP;
            kreq[6] = KEY_POWER;
            input_dispatch_to_main_loop(ctx, kreq, tag);
            return 0;
        }
        kp_dt.tap1 = 1;
        kp_dt.tap1_t = now;
        kp_dt.tap1_x = kp_dt.down_x;
        kp_dt.tap1_y = kp_dt.down_y;
    } else {
        kp_dt.down = 0;
    }
    return 0;
}

/* Car Mode: stock's byte car_mode (the sysset list's row 6, case 0x4ad84c; config_init keeps 0 or 1) and the word carmode_startflag. The handler stores the byte xor 1 in the delay slot of the save (the byte first),
 * then sets the row's switch image, then clears carmode_startflag (the idle code's car-power state, on both paths). The byte is read by the standby and shutdown countdown (to_poweroptions), check_usb_status,
 * check_otg_status, home_page_init and the memory-play code, each time they run, so a change is live at once (docs/modules/keyspower.md). The new state. */
#define car_mode (*(volatile unsigned char *)CAR_MODE)
#define car_startflag (*(volatile int *)CAR_STARTFLAG)
int kp_car(void) { return car_mode != 0; }

int kp_car_toggle(void) {
    int next = car_mode ^ 1;
    car_mode = (unsigned char)next;
    write_int_config(next, "SYSSET", "CARMODE");
    car_startflag = 0;
    return next != 0;
}

/* Auto-Standby: stock's byte; Auto-Shutdown and Auto-Standby are never both on. */
int kp_standby(void) { return (standby_flag & 1) != 0; }

/* Stock's switch (0x4a97c4): on from off stores the byte, and when Auto-Shutdown is on clears that word and saves SAVEPOWERMODE; then the save of STANDBYMODE; off stores 0 and saves; both end with
 * reset_poweroptions_timer(1, 1, 0). The new state. */
int kp_standby_toggle(void) {
    if (standby_flag & 1) {
        standby_flag = 0;
        write_int_config(0, "SYSSET", "STANDBYMODE");
    } else {
        standby_flag = 1;
        if (shutdown_mode > 0) {
            shutdown_mode = 0;
            write_int_config(0, "SYSSET", "SAVEPOWERMODE");
        }
        write_int_config(1, "SYSSET", "STANDBYMODE");
    }
    reset_poweroptions_timer(1, 1, 0);
    return standby_flag & 1;
}

/* Auto-Shutdown: stock's word, 0 off, 1 .. 4 = 1, 3, 5, 10 minutes; 5 .. 7 = 20, 30, 60 minutes, which demo's patched setsavepower_time and config_init clamp take (tools/savepower.py). */
int kp_shutdown(void) {
    int v = shutdown_mode;
    return v >= 0 && v <= KP_SHUTDOWN_MAX ? v : 0;
}

/* Choose it as stock's page does, a click at a time. Off is the switch while it is on (the word 0, the save, reset_poweroptions_timer(1, 1, 0)). A duration from Off is the switch (the word 1 stored, Auto-Standby
 * cleared and saved when it is on, the save of SAVEPOWERMODE, reset_poweroptions_timer(1, 1, 0)), then the choice when it is not 1min; from another duration it is the choice alone (nothing when it is the word already;
 * else the word stored, then the save, then reset_poweroptions_timer(0, 1, 0)). The longer durations are chosen the same way, as a fifth to seventh choice would be. 0, or -1 for a choice that
 * does not exist. */
int kp_shutdown_set(int v) {
    if (v < 0 || v > KP_SHUTDOWN_MAX) return -1;
    if (v == 0) {
        if (shutdown_mode <= 0) return 0;
        shutdown_mode = 0;
        write_int_config(0, "SYSSET", "SAVEPOWERMODE");
        reset_poweroptions_timer(1, 1, 0);
        return 0;
    }
    if (shutdown_mode <= 0) {
        shutdown_mode = 1;
        if (standby_flag & 1) {
            standby_flag = 0;
            write_int_config(0, "SYSSET", "STANDBYMODE");
        }
        write_int_config(1, "SYSSET", "SAVEPOWERMODE");
        reset_poweroptions_timer(1, 1, 0);
    }
    if (shutdown_mode != v) {
        shutdown_mode = v;
        write_int_config(v, "SYSSET", "SAVEPOWERMODE");
        reset_poweroptions_timer(0, 1, 0);
    }
    return 0;
}

/* Swap Prev / Next (SWAPKEYS_FILE, ours): the physical previous and next buttons trade places. The input thread of /dev/input/event1 maps each Linux key code through stock's table 0x75b324; the
 * pod_keys_site stub (tools/pod.py KEYS_SITE) hands the mapped code and the event's value (1 down, 2 repeat, 0 up) to kp_key_map before the code is stored in the event, so every later reader
 * (on_wm_keyup_fun with its own Screen Rotation swap, long press, the Button Lock gates, Cover Flow) sees the swapped key. Bluetooth controls are posted by on_wm_idle_status and stay as they are.
 *
 * kp_swap_state is the saved setting, 0 not read yet, 1 off, 2 on, shared by both threads through atomic loads and stores. The UI thread's toggle stores it after the save; the input thread publishes
 * its first read only while it is still 0 (a compare-and-swap), so a stale read never overwrites a toggle. kp_map is the mapping in use (0 none, 1 stock, 2 swapped) and kp_held the buttons down (bit 0
 * previous, bit 1 next, by physical button), both touched only by the input thread. The mapping is chosen at a key down while no other of the two buttons is down and kept until both are up: a toggle or
 * the kill switch mid-press can neither split one press into a previous down and a next up nor send both buttons as the same key (stock keeps one slot and one long-press timer per key). A lost key up
 * keeps the old mapping until that button's next key up arrives, so stock releases the code it holds. kp_key_map calls no stock function: one file read on the first press, the kill switch's two stats on each choice while the setting is on. */
static int kp_swap_state __attribute__((section(".scratch")));
static unsigned char kp_map __attribute__((section(".scratch")));
static unsigned char kp_held __attribute__((section(".scratch")));

int kp_swap(void) {
    int s = __atomic_load_n(&kp_swap_state, __ATOMIC_ACQUIRE);
    if (!s) {
        int v = set_read(SWAPKEYS_FILE, '0') == '1' ? 2 : 1;
        s = 0;
        if (!__atomic_compare_exchange_n(&kp_swap_state, &s, v, 0, __ATOMIC_ACQ_REL, __ATOMIC_ACQUIRE)) v = s;
        s = v;
    }
    return s == 2;
}

int kp_swap_toggle(void) {
    int v = home_set_digit(SWAPKEYS_FILE, !kp_swap(), 1);
    if (v >= 0) __atomic_store_n(&kp_swap_state, v ? 2 : 1, __ATOMIC_RELEASE);
    return v;
}

int kp_key_map(int key, int value) {
    if (key != KEY_PREV && key != KEY_NEXT) return key;
    int bit = key == KEY_NEXT ? 2 : 1;
    if (!kp_map || (value == 1 && !kp_held)) kp_map = kp_swap() && !home_off() ? 2 : 1;
    kp_held = (unsigned char)(value ? kp_held | bit : kp_held & ~bit);
    return kp_map == 2 ? key ^ (KEY_PREV ^ KEY_NEXT) : key;
}

/* Hold to Seek (SEEKKEYS_FILE, default on): long-pressing prev/next (0xd6 / 0xd7) seeks audibly via mclSetSeek
 * anywhere — including while the screen is off, on bigcover_page, Lock Screen, Idle Displays and library pages.
 * Bound on window_manager() once in kp_seek_boot() (called from home_boot). While lit on playing_page, stock's own
 * slider scrub stays in charge; everywhere else (and whenever dark) we run a KP_SEEK_MS timer stepping ±5 s then ±10 s
 * and swallow repeat EVT_KEY_DOWN and release EVT_KEY_UP so on_wm_keyup_fun never skips a track on release. */
static int kp_seek_state __attribute__((section(".scratch")));
static int kp_seek_bound __attribute__((section(".scratch")));
static struct {
    unsigned char active, swallow_mask;
    unsigned key, tid;
    int dir, pos, sent, len, ticks;
    void *track;
} kp_hs __attribute__((section(".scratch")));

static unsigned kp_seek_bit(unsigned key) { return key == KEY_PREV ? 1u : key == KEY_NEXT ? 2u : 0u; }

int kp_seek_on(void) {
    if (!kp_seek_state) kp_seek_state = set_read(SEEKKEYS_FILE, '1') == '0' ? 1 : 2;
    return kp_seek_state == 2;
}

int kp_seek_toggle(void) {
    int v = home_set_digit(SEEKKEYS_FILE, !kp_seek_on(), 1);
    if (v >= 0) kp_seek_state = v ? 2 : 1;
    return v;
}

static int kp_seek_dir(unsigned key) {
    if (key != KEY_PREV && key != KEY_NEXT) return 0;
    if (*(volatile int *)ROTATEMODE == 1) key ^= (KEY_PREV ^ KEY_NEXT);
    return key == KEY_NEXT ? 1 : -1;
}

static int kp_seek_locked(void) {
    if (*(volatile unsigned char *)BACKLIGHT_STATUS) return 0;
    return (lock_flag & 1) && lock_mode != 1;
}

static const char *kp_top_name(void) {
    void *wm = window_manager();
    void *top = wm ? window_manager_get_top_window(wm) : (void *)0;
    return top ? *(const char **)((char *)top + W_NAME) : (const char *)0;
}

static int kp_seek_can(int *pos, int *len, void **track) {
    int lit = *(volatile unsigned char *)BACKLIGHT_STATUS != 0;
    if (*(volatile int *)STANDBY_MODE == 2) return 0;
    if (*(volatile int *)BT_RECV_PAGE == 2) return 0;
    if (*(volatile int *)DMR_SERVERFLAG == 1) return 0;
    if (rd_running()) return 0;
    const char *name = kp_top_name();
    if (name && (strcmp(name, "wifitransport_page") == 0 || strcmp(name, "m1plus_wifitransfer_page") == 0)) return 0;
    int st = mclGetPlayStatus();
    if (lit ? (st != 2 && st != 3) : (st != 2)) return 0;
    void *t = cc_playing();
    if (!t || get_playtimeandlength(pos, len) != 1 || *len <= 0) return 0;
    *track = t;
    return 1;
}

static int kp_seek_step(void) {
    int step = kp_hs.ticks < KP_SEEK_SLOW_TICKS ? KP_SEEK_SLOW_S : KP_SEEK_FAST_S;
    kp_hs.ticks++;
    int next = kp_hs.pos + kp_hs.dir * step;
    if (next > kp_hs.len - 1) next = kp_hs.len - 1;
    if (next < 0) next = 0;
    kp_hs.pos = next;
    if (kp_hs.pos == kp_hs.sent) return 0;
    if (mclSetSeek(kp_hs.pos + *(int *)((char *)kp_hs.track + REC_CUE_START)) < 0) return -1;
    kp_hs.sent = kp_hs.pos;
    return 1;
}

static int kp_seek_tick(const void *info) {
    int cur = 0, len = 0;
    void *t = (void *)0;
    (void)info;
    if (!kp_hs.active) {
        kp_hs.tid = 0;
        return RET_OK;
    }
    if (kp_seek_locked() || home_off() || !kp_seek_can(&cur, &len, &t) || t != kp_hs.track) {
        kp_hs.active = 0;
        kp_hs.tid = 0;
        return RET_OK;
    }
    kp_hs.len = len;
    if (kp_seek_step() < 0) {
        kp_hs.active = 0;
        kp_hs.tid = 0;
        return RET_OK;
    }
    return RET_REPEAT;
}

static int kp_seek_key_down(void *ctx, void *e) {
    (void)ctx;
    if (!e) return RET_OK;
    unsigned key = *(unsigned *)((char *)e + EV_KEY);
    unsigned bit = kp_seek_bit(key);
    if ((kp_hs.active && key == kp_hs.key) || (bit && (kp_hs.swallow_mask & bit))) return RET_STOP;
    return RET_OK;
}

static int kp_seek_key_long(void *ctx, void *e) {
    int pos = 0, len = 0;
    void *t = (void *)0;
    (void)ctx;
    if (!e) return RET_OK;
    unsigned key = *(unsigned *)((char *)e + EV_KEY);
    unsigned bit = kp_seek_bit(key);
    int dir = kp_seek_dir(key);
    if (!dir || !kp_seek_on() || home_off()) return RET_OK;
    if (kp_seek_locked()) {
        *(volatile unsigned char *)PLAY_LONG_FLAG = 0;
        return RET_STOP;
    }
    if (kp_hs.active) {
        kp_hs.swallow_mask |= (unsigned char)bit;
        *(volatile unsigned char *)PLAY_LONG_FLAG = 0;
        return RET_STOP;
    }
    if (*(volatile unsigned char *)BACKLIGHT_STATUS) {
        const char *name = kp_top_name();
        if (name && strcmp(name, "playing_page") == 0) return RET_OK;
    }
    if (!kp_seek_can(&pos, &len, &t)) return RET_OK;
    if (kp_hs.tid) {
        timer_remove(kp_hs.tid);
        kp_hs.tid = 0;
    }
    *(volatile unsigned char *)PLAY_LONG_FLAG = 0;
    kp_hs.active = 1;
    kp_hs.swallow_mask |= (unsigned char)bit;
    kp_hs.key = key;
    kp_hs.dir = dir;
    kp_hs.pos = kp_hs.sent = pos;
    kp_hs.len = len;
    kp_hs.ticks = 0;
    kp_hs.track = t;
    if (kp_seek_step() < 0) {
        kp_hs.active = 0;
        return RET_STOP;
    }
    kp_hs.tid = timer_add(kp_seek_tick, (void *)0, KP_SEEK_MS);
    return RET_STOP;
}

static int kp_seek_key_up(void *ctx, void *e) {
    (void)ctx;
    if (!e) return RET_OK;
    unsigned key = *(unsigned *)((char *)e + EV_KEY);
    unsigned bit = kp_seek_bit(key);
    if (!bit || !(kp_hs.swallow_mask & bit)) return RET_OK;
    kp_hs.swallow_mask &= (unsigned char)~bit;
    if (kp_hs.active && key == kp_hs.key) {
        if (kp_hs.tid) {
            timer_remove(kp_hs.tid);
            kp_hs.tid = 0;
        }
        kp_hs.active = 0;
        kp_hs.key = 0;
        kp_hs.track = (void *)0;
    }
    reset_poweroptions_timer(1, 1, 0);
    return RET_STOP;
}

void kp_seek_boot(void) {
    void *wm = window_manager();
    if (kp_seek_bound || !wm) return;
    kp_seek_bound = 1;
    widget_on(wm, EVT_KEY_DOWN_BEFORE, kp_seek_key_down, (void *)0);
    widget_on(wm, EVT_KEY_LONG_PRESS, kp_seek_key_long, (void *)0);
    widget_on(wm, EVT_KEY_UP_BEFORE, kp_seek_key_up, (void *)0);
}
