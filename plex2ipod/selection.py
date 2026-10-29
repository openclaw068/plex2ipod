"""Reading and writing selection.json: what the user has ticked.

Ticks are saved the moment they change, so a crash, a closed window or an
iPod that drops off mid-sync never costs the user their selection. Nothing
on the iPod changes until they click Sync; this file only remembers what
that sync should aim for.

Shape, by Plex rating key so it survives renames and resorting:

    {
      "playlists": ["123", ...],             # ticked playlists
      "library": {
        "<artist>": true,                    # the whole artist
        "<artist>": {
          "<album>": true,                   # the whole album
          "<album>": ["<track>", ...]        # just these tracks
        }
      }
    }

A missing "playlists" or "library" key means that part was never saved,
which is different from an empty one: an empty library means "nothing
ticked", and a sync would remove what the app had found on the iPod.
"""

import json
import os

from .paths import app_dir


class SelectionStore:
    def __init__(self, path=None):
        self.path = path or os.path.join(app_dir(), "selection.json")

    def load(self):
        """The saved selection, or {} when there is none or it is
        unreadable. A damaged file is never trusted: guessing at the
        user's ticks could queue the wrong music for deletion."""
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        clean = {}
        playlists = data.get("playlists")
        if isinstance(playlists, list):
            clean["playlists"] = [str(p) for p in playlists]
        library = data.get("library")
        if isinstance(library, dict):
            clean["library"] = library
        return clean

    def save(self, data):
        """Replace the file in one step: a crash part-way through leaves
        the previous selection in place, never half of a new one."""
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
