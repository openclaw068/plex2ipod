"""Reading and writing selection.json: ticks not yet synced.

What is on the iPod is the truth about what is ticked: every start ticks
exactly what the device holds. This file only remembers the changes the
user has made on top of that and not yet synced, so a crash, a closed
window or an iPod that drops off mid-sync never costs them. A sync that
finishes leaves nothing to remember, apart from anything it failed to copy.

Shape, by Plex rating key so it survives renames and resorting:

    {
      "version": 2,
      "ipod": "<volume id>" or null,         # the iPod these changes are for
      "playlists": {
        "add": ["123", ...],                 # ticked, not on the iPod
        "remove": ["456", ...]               # on the iPod, un-ticked
      },
      "library": {
        "add": {                             # ticked, not (all) on the iPod
          "<artist>": true,                  # the whole artist
          "<artist>": {
            "<album>": true,                 # the whole album
            "<album>": ["<track>", ...]      # just these tracks
          }
        },
        "remove": ["<track>", ...]           # on the iPod, un-ticked
      }
    }

A missing "playlists" or "library" key means that part was never saved.
Files from before version 2 held the whole selection rather than changes;
applied on top of the iPod they could queue music for removal, so they are
not read at all.
"""

import json
import os

from .paths import app_dir

VERSION = 2


def _keys(value):
    return [str(v) for v in value] if isinstance(value, list) else []


class SelectionStore:
    def __init__(self, path=None):
        self.path = path or os.path.join(app_dir(), "selection.json")

    def load(self):
        """The saved changes, or {} when there are none or the file is
        unreadable, damaged or from an older version. A damaged file is
        never trusted: guessing at the user's ticks could queue the wrong
        music for deletion."""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict) or data.get("version") != VERSION:
            return {}
        ipod = data.get("ipod")
        clean = {"version": VERSION,
                 "ipod": ipod if isinstance(ipod, str) else None}
        playlists = data.get("playlists")
        if isinstance(playlists, dict):
            clean["playlists"] = {"add": _keys(playlists.get("add")),
                                  "remove": _keys(playlists.get("remove"))}
        library = data.get("library")
        if isinstance(library, dict):
            add = library.get("add")
            clean["library"] = {"add": add if isinstance(add, dict) else {},
                                "remove": _keys(library.get("remove"))}
        return clean

    def save(self, data):
        """Replace the file in one step: a crash part-way through leaves
        the previous changes in place, never half of the new ones."""
        tmp = self.path + ".tmp"
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.path)
            return True
        except OSError:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return False
