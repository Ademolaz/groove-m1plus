/* What patch/pcnet.c lends the other network sources (the LibriVox catalog, patch/bknet.c, and the book download, patch/bkdl.c; docs/modules/audiobooks.md "LibriVox"). Internal: the pages never include this.
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 *
 * Two things. The job slot (docs/modules/network.md "Whose job it is"): a source asks pnw_spawn on the UI thread (the thread starts with pn.busy and its kind set, PN_KIND_BOOKS / PN_KIND_BOOKPREV), its thread
 * reads pnw_cancelled() between requests and ends with pnw_end(); the page cancels with pn_cancel(PN_K_BOOKS). And the episode download's way of fetching one file (pnw_download), for a thread of the caller's
 * own: it takes no slot and no place in the episode queue. The requests are pcnet.c's (pn_req over patch/net.h).
 */
#pragma once

int pnw_busy(void); /* a job of any kind is running */
/* UI thread: curl initialised, pn.busy and pn.kind set, then a detached thread running fn. PN_OK, or PN_MEM when there is no thread (nothing is busy then). */
int pnw_spawn(void *(*fn)(void *), int kind);
int pnw_cancelled(void); /* the page asked the running worker to stop (pn_cancel) */
void pnw_end(void); /* the worker's last call: not busy, the generation moved */
/* The same for a lookup service (Download Lyrics' LRCLIB requests): one request, a 404 or 410 is PN_GONE (no such record), a busy answer (HTTP 503 or 429) PN_OVERLOAD. */
int pnw_json_api(const char *url, char *buf, unsigned *got);

/* A download of the caller's (pnw_download). The caller zeroes it before the job; the worker writes got / total / step / gen / wait, the UI thread reads them and writes stop. */
typedef struct {
    volatile unsigned got, total, step,
        gen; /* bytes of the file on the card and in the buffer, its size (0 unknown), the progress step, the generation that moves with a step and with a wait to retry */
    volatile int wait,
        stop; /* wait: the thread sleeps before a retry; stop: non-zero ends the transfer at once (0 runs) */
} pnw_dl_t;
