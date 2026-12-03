# Plex2iPod

Sync playlists and albums from a Plex Media Server to a Rockbox-flashed iPod.

Tracks are pulled from Plex over HTTP — you don't need access to the server's
filesystem — and written to the iPod as a plain `Music/Artist/Album/track.flac`
tree plus `.m3u` playlists that Rockbox can read.

![Music folder structure](Music%20Folder%20Structure.png)

## Features

- Browse and select Plex **playlists** (smart playlists included) or drill into
  the **library** by artist → album → track
- **What's already on the iPod starts out ticked.** Fully-synced albums show
  ☑, partly-synced ones ☒, so you adjust from your current state instead of
  re-selecting everything. Un-ticking something that is on the device queues it
  for removal; Sync confirms additions and deletions together before touching
  anything. Un-ticking a playlist removes its songs too, except ones another
  ticked playlist uses; re-tick any in the Library tab to keep them
- **Sizes in the Library tab** for every artist, album and track. Click the
  **Size** heading to sort by size, biggest first; click again to flip it, or
  **Name** to go back. They are the sizes in Plex, before any shrinking
- **Songs in Plex's trash are skipped.** A track whose file is gone from the
  server shows "No file", and is never queued or counted toward the space a
  sync needs. A copy already on the iPod stays
- **A log on disk**, `plex2ipod.log` beside `config.json`, records every sync,
  including each file it removed
- **Playlists win.** A ticked playlist's songs are always synced and kept, even
  if their artist, album or track is un-ticked in the Library tab
- **What is on the iPod is always ticked** when you plug it in. Changes you
  have not synced yet are saved as you make them, to `selection.json` beside
  `config.json`, so a crash, a closed window or a disconnected iPod never
  costs you them; next time they are applied on top of what the iPod holds.
  They belong to that iPod, and a finished sync clears them. Nothing on the
  iPod changes until you click Sync. **Reset to iPod** (Playlists and Library
  tabs) drops them all and ticks exactly what is on the iPod
- **A sync pauses if the iPod drops off** (or goes read-only) and carries on
  from the same track once it is back, mounting it again on Linux when it
  returns unmounted. Cancel still stops it
- **Built for a slow USB link.** Downloads only what's missing, and a song in
  two playlists is fetched once. A track already on the iPod under another
  folder (copied by hand, or moved by a Plex rename) is renamed into place
  instead of downloaded again. Downloads and 24-bit conversion happen on the
  computer, so each track crosses USB exactly once, at its final size.
  Removals run first, so their space is free for the new tracks
- Every download is checked against the size the server sent; a connection
  that drops mid-song is retried, never left on the iPod as a cut-off file
- **Capacity bar** showing how full the iPod is and what the current selection
  would add. Tracks already on the device cost nothing. If the selection won't
  fit, the bar turns red and Sync offers to fill the device and stop, or to
  cancel so you can trim the selection
- Optional **hi-res shrinking**: FLACs above 16-bit become 16-bit with
  triangular high-pass dither, and above 48 kHz are resampled to 48 or
  44.1 kHz, the most the iPod's hardware plays. A 24-bit/96 kHz album ends
  up a quarter to a half the size, so it also transfers that much faster.
  **Shrink Hi-Res** on the Manage tab does the same for music already on
  the iPod, fetching fresh from Plex where it can
- Downloads and conversions are staged in the user cache folder (on disk,
  not RAM-backed `/tmp`), and each song's local copy is deleted as soon as
  it is on the iPod
- **Manage iPod** tab: browse what's on the device, delete tracks, albums,
  artists or playlists, and strip the deleted entries out of your `.m3u` files
- **Verify & Repair**: checks every FLAC on the iPod, including decoding the
  last seconds to catch files cut short, and re-downloads broken ones from Plex
- **Organize**: finds music copied onto the iPod by hand that matches your
  Plex library and moves it into the Artist/Album layout (renames only), so
  it shows up ticked and is never downloaded again
- **Clean Up**: deletes folders under `Music/` that hold no music at any
  depth (leftover `.nfo`, `.sfv`, logs, artwork, download-tool folders),
  after listing them and asking
- **Rebuild Rockbox DB**: clears `.rockbox/database_*.tcd` so Rockbox rescans
- Auto-detects the iPod on Windows (drive letters) and Linux (`/media`, `/mnt`)
- If the Plex server's address changes, Connect finds it again through plex.tv
- Safe eject from inside the app
- Dark and light themes

## Running from source

Needs Python 3.8+ and Tkinter. No pip packages required.

```bash
python3 Plex2iPod.pyw
```

On Linux there's a launcher that checks for the system packages first:

```bash
bash run_on_linux.sh
```

It will tell you if you're missing `python3-tk`, `ffmpeg`, or `udisks2`.

To open it like any other app, from the app menu or a dock icon:

```bash
bash install_linux_launcher.sh
```

Then launch Plex2iPod from the menu, right-click its taskbar icon and pin
it. The launcher points at this folder, so re-run the script if you move
it; `--remove` takes it out again.

### ffmpeg

ffmpeg and ffprobe power the downsampling features. They're optional — without
them the app runs fine and just disables those buttons.

- **Linux / macOS**: install from your package manager
  (`sudo apt install ffmpeg`). The app finds them on `PATH`.
- **Windows**: run `python download_ffmpeg.py` to fetch them into `ffmpeg/`.

## Connecting to Plex

Click **Sign in to Plex**. The app requests a short code from plex.tv, opens
your browser to [plex.tv/link](https://plex.tv/link), and waits for you to enter
it. Once you authorize, it retrieves your token, asks plex.tv which servers your
account owns, and fills in the server URL automatically — preferring a LAN
address over a remote one.

If auto-discovery can't reach your server, type the address yourself
(e.g. `http://192.168.1.50:32400`) and click **Connect**.

Your token is saved to `config.json` next to the app. **That file is gitignored
— don't commit it.**

## Building the Windows .exe

```
python download_ffmpeg.py    # fetch ffmpeg.exe + ffprobe.exe first
build_exe.bat
```

The result is a self-contained `dist/Plex2iPod.exe` with ffmpeg bundled inside —
no Python or ffmpeg install needed on the target machine. `config.json` is
created next to the .exe on first run.

To rebuild the icon and logo from scratch: `python make_icon.py`.

## Layout

`Plex2iPod.pyw` is just a launcher; the implementation is a package beside it.

```
Plex2iPod.pyw        launcher — creates the App and runs it
plex2ipod/
├── version.py       APP_VERSION
├── paths.py         where config.json and bundled resources live
├── platform_io.py   mounting, detecting and ejecting an iPod per OS
├── naming.py        Plex metadata → FAT32-safe names and paths
├── config.py        reading and writing config.json
├── selection.py     reading and writing selection.json (unsynced ticks)
├── plexapi.py       plex.tv sign-in, server discovery, PlexClient
├── audio.py         ffmpeg/ffprobe wrapper for FLAC downsampling
├── sync.py          SyncEngine — destination planning and .m3u writing
├── theme.py         dark and light palettes
├── widgets.py       hand-drawn Tk cards, buttons and checkboxes
└── app.py           the window and all of its behaviour
```

Dependencies run one way, from `app.py` down; nothing imports the package
root, so there are no cycles.

## Tests

```bash
python3 run_tests.py             # everything
python3 run_tests.py -v          # per-test names
python3 run_tests.py test_sync   # one module
python3 run_tests.py --no-gui    # skip anything needing a display
```

Standard library `unittest`, no pytest — same zero-dependency rule as the
app. Tests that need Tk are skipped automatically when there's no display,
and the ffmpeg-dependent ones skip when ffmpeg isn't installed.

| Module | Covers |
| --- | --- |
| `test_paths` | filename sanitizing, reserved names, length caps, path collisions |
| `test_sync_engine` | destination layout, `.m3u` path form, sync planning, folder-name caching |
| `test_sync` | downloading, dedup, collision warnings, `.m3u` lists only real files |
| `test_manage` | deletion, Cancel, playlist cleanup and removal, empty-folder tidying |
| `test_poll` | the iPod detection heartbeat and its idle cost |
| `test_capacity` | free space, selection size, and the over-capacity warning |
| `test_precheck` | reflecting the device in the checkboxes, and the deletion queue |
| `test_wheel` | mouse wheel normalization across X11, Windows and macOS |
| `test_audio` | ffmpeg/ffprobe discovery and platform-correct binary choice |
| `test_selection` | `selection.json`: saving, loading, damaged and older files |
| `test_pause` | a sync pausing when the iPod drops off, and resuming |
| `test_gui` | wheel bindings, styled widgets, connect flow, Manage-tab guards, saved ticks |

To check the suite still catches regressions, point it at an older
checkout of the project:

```bash
PLEX2IPOD_ROOT=/path/to/older/checkout python3 run_tests.py
```

## On the iPod

Expected layout, which is what the app writes:

```
E:\
├── Music\Artist\Album\track.flac
├── Playlists\MyPlaylist.m3u
└── .rockbox\
```

After a large sync, use **Rebuild Rockbox DB**, eject, then on the iPod go to
*Settings → General Settings → Database → Initialize now*.

### If the iPod keeps dropping off USB (Linux)

Some iPods, particularly ones with flash adapters, reset their USB link when
Linux reads or writes in large chunks. `journalctl -k` shows `Unaligned
partial completion`, `I/O error, dev sdX` and the iPod reconnecting. Limit
the chunk size with the udev rule in `linux/`:

```bash
sudo cp linux/99-plex2ipod-ipod.rules /etc/udev/rules.d/
sudo udevadm control --reload
```

Then unplug the iPod and plug it back in.

After a few drop-offs the iPod's file system may be damaged. Linux then
switches it to read-only, and a sync pauses with a message saying so.
Repair it with the iPod unmounted (`/dev/sdX2` is the iPod's partition,
which `lsblk` shows):

```bash
udisksctl unmount -b /dev/sdX2
sudo fsck.vfat -a -w /dev/sdX2
```

Then click the refresh button next to the iPod path; the paused sync carries
on.

## License

MIT — see [LICENSE](LICENSE).
