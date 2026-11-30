/* Silence fill for stock bluealsa's A2DP encoder threads (docs/modules/bluetooth.md "Keep-alive and silence fill").
 *
 * Appended to /usr/bin/bluealsa by tools/mod_bluealsa.py, which also patches three call sites inside stock's
 * io_poll_and_read_pcm to call bs_poll, bs_read and bs_flush. With --keep-alive the transport stays acquired through a
 * skip, but an encoder with no PCM sends no packets and the sink starves; after a DROP or a Drain this keeps the
 * encoder fed with up to BUDGET zero samples while the PCM stays empty. Not part of demo's or hciplayer's payload.
 *
 * State is shared by every encoder thread (one stream plays at a time) and lives in .data: no .bss, no libc. Stock
 * functions are called through their fixed addresses (mod_bluealsa.py pins them). Zeros are written with a plain loop. */
typedef unsigned char u8;
typedef unsigned short u16;
struct pollfd {
    int fd;
    short events;
    short revents;
};

#define BUDGET 192000u /* interleaved samples of silence still allowed after real PCM (2 s of 48 kHz stereo) */
#define SECT __attribute__((section(".data.bs")))

static int (*const stock_poll)(struct pollfd *, unsigned, int) = (int (*)(struct pollfd *, unsigned, int))BS_POLL;
static int (*const stock_read)(void *, void *, unsigned) = (int (*)(void *, void *, unsigned))BS_READ;
static int (*const stock_flush)(void *) = (int (*)(void *))BS_FLUSH;

static unsigned quiet SECT; /* zero samples still allowed; refilled by real PCM */
static unsigned filling SECT; /* a DROP or a Drain's expiry armed the fill */
static unsigned zero_next SECT; /* the next read is the fill's */

int bs_poll(struct pollfd *fds, unsigned n, int timeout) {
    int r;
    if (timeout != -1) { /* a Drain's wait stays stock; its expiry arms the fill */
        r = stock_poll(fds, n, timeout);
        if (r == 0 && quiet) filling = 1;
        return r;
    }
    if (!filling || !quiet) {
        filling = 0;
        return stock_poll(fds, n, -1);
    }
    r = stock_poll(fds, n, 0);
    if (r != 0) return r; /* a signal, real PCM or an error: stock's paths */
    zero_next = 1;
    fds[0].revents = 0;
    return 1; /* stock goes on to its read */
}

int bs_read(void *pcm, void *buffer, unsigned samples) {
    int r;
    if (zero_next) {
        unsigned k = samples < quiet ? samples : quiet;
        unsigned bytes = k * (((*(const u16 *)((const u8 *)pcm + 0x2a)) >> 8) & 0x3f);
        u8 *p = (u8 *)buffer;
        zero_next = 0;
        while (bytes--) *p++ = 0;
        quiet -= k;
        if (!k || !quiet) filling = 0;
        return (int)k;
    }
    r = stock_read(pcm, buffer, samples);
    if (r > 0) {
        quiet = BUDGET;
        filling = 0;
    }
    return r;
}

int bs_flush(void *pcm) {
    int r = stock_flush(pcm);
    if (quiet) filling = 1;
    return r;
}
