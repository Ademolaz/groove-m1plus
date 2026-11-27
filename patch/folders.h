/* The Folders page's calls for the Home pins of folders (patch/pins.c kind f, patch/folders.c, docs/modules/pins.md "Folder pins").
 *
 * Copyright (c) 2026 Xin. MIT licence (see LICENSE).
 * A pinned folder is its full path (under PIN_PATH bytes, no trailing slash). The calls take the path alone: the Folders page need not be open.
 */
#pragma once

/* Opens the Folders page at `path` (the folder's own listing): the stock state walked from the root by the stock enter. Back at that level leaves to Home. 0 once the page opened (a level the walk could not enter says why
 * and the page stays on the deepest one reached); -1 with no window when the folder is not there (gone, or the card is out): the caller says "Not found" and the pin stays. */
int folders_open_pin(const char *path);
/* The direct audio files of the folder at `path` (no sub folders, no dot names) in the listing order, as a NEW deque of stSongInfo the caller destroys (deque_destroy); *n is their count. NULL when there is none (or the folder is not there, or no memory). With the Folders page open its level is read again afterwards; closed, nothing of the stock folder state is touched. */
void *folders_pin_files(const char *path, unsigned *n);
/* Plays the folder's direct audio files in order (shuffle 0) or shuffled (1) as the Folders page's Play / Shuffle pills do, on the page opened at the folder (folders_open_pin; it stays under Now Playing). 0 when it was handled
 * (started, or said why: "No music in this folder", or the walk's toast); -1 when the folder is not there (the caller says "Can't play"). */
int folders_play_pin(const char *path, int shuffle);
