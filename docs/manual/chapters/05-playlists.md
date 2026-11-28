# Playlists

Create, customize, reorder and repair local playlists right on the player, with custom generated artwork and smart duplicate detection.

## Browse and sort playlists

Open **Playlists** from Home to view your saved playlists as a grid of cover mosaics (or custom generated covers) or as a compact list.

<!-- shots: playlists-grid, playlist-edit:Edit Playlist & Reorder, playlist-cover:Playlist Cover Editor | From left: Playlists grid, editing and reordering songs, and choosing a generated playlist cover. -->

Tap **…** on the Playlists page to customize how playlists appear:

- **Grid / List:** Switch between cover tiles and rows.
- **Sort:** Order by **Title**, **Date Added**, **Last Played** or **Updated**. Tap the active sort order a second time to reverse it.

> **Note:** Playlists created before timestamps were recorded count as older than newer ones and are ordered approximately by when their songs were added (empty playlists sort oldest). **Last Played** places never-played playlists at the bottom.

## Create, import, export and delete

Tap the **list-plus** button in the top bar of **Playlists** to create a new playlist, import or export playlist files, or delete playlists.

- A brand-new playlist opens with an **Add Songs** row right away so you can populate it immediately.
- When you choose **Add to Playlist** on any song, album, folder or selection, the sheet lists **New playlist**, **Favorites** and your playlists. A grey checkmark marks playlists that already contain every song you are adding; tapping a partially matching playlist adds only the missing songs and reports how many were added.
- Your **Favorites** list sits under **Extras → Favorites**. Tap **…** on a song and choose **Favorite** to add it (the same row reads **Undo Favorite** for a song that is already a favourite).

### Import and export playlist files

The player imports `.m3u8` and `.m3u` files from one folder, `_explaylist_data` at the root of the microSD card, and exports into the same folder.

1. On a computer, create the folder `_explaylist_data` at the card root (if it is not there yet) and copy your `.m3u8` or `.m3u` files into it. The paths in each file must point to songs on the card.
2. Insert the card, open **Playlists**, tap the **list-plus** button, choose **Import** and confirm.
3. Each file becomes a playlist named after the file (without `.m3u8` / `.m3u`). A file named like an existing playlist replaces that playlist.

**Export** writes your playlists into `_explaylist_data`, to back them up or edit them on a computer. Exporting one first is also the easiest way to see the format the player expects: open the file in a text editor and use it as a template. The player holds up to 100 playlists; an import stops at the first file it cannot add.

## Edit a playlist

Open any playlist, tap **…** and choose **Edit**.

| To | Do this |
|---|---|
| Rename the playlist | Tap the playlist's name (the pencil icon beside it) and type a new name. A pinned playlist keeps its pin and cover when renamed. |
| Change the playlist cover | Tap the cover to open **Playlist Cover**. Choose **Albums** (the album-art mosaic) or one of five generated looks—**Solid**, **Mesh**, **Sunburst**, **Stripes** or **Band**—coloured automatically from the playlist's albums. |
| Show title on the cover | Turn on **Name on Cover** in Playlist Cover to stamp the playlist's title at the top left of the cover on the playlist page, the Playlists grid and list, and Home pins. |
| Reorder songs | Press and hold the **three-bar handle** on the right of a song to lift and drag it to a new position (the list auto-scrolls near the top and bottom edges). |
| Add songs | Tap **+**; a grey check marks songs already in the playlist, and one tap appends a song to the end. |
| Remove songs | Mark songs and tap the **trash can** (or outside Edit mode, open a song's **…** menu / long-press it and choose **Remove from Playlist**). |
| Finish editing | Tap the **checkmark** at the top left. |

> **Note:** Removing a song from a playlist never deletes the audio file from your library or microSD card.

## Repair a playlist and missing files

If you move or reorganize music folders on your microSD card, existing playlist entries can point to old file paths.

1. Run **Extras → Update Library → Update Now** so the player indexes the new file locations.
2. Open the playlist and choose **… → Clean Up Playlist**.
3. M1+ Music automatically repairs moved paths and offers to remove entries whose files are no longer on the card. Only that playlist changes; no audio files are deleted.
