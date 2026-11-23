"""selection.json: unsynced changes to the ticks, written as they are
made."""

import json
import os
import shutil
import tempfile
import unittest

from helpers import app_module


class SelectionStoreTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="plex2ipod-selection-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.path = os.path.join(self.dir, "selection.json")
        self.store = app_module().selection.SelectionStore(self.path)

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write(text)

    def test_what_is_saved_comes_back(self):
        data = {"version": 2, "ipod": "188C-53E3",
                "playlists": {"add": ["7"], "remove": ["8"]},
                "library": {"add": {"1": True, "2": {"3": True,
                                                     "4": ["5", "6"]}},
                            "remove": ["9"]}}
        self.assertTrue(self.store.save(data))
        self.assertEqual(self.store.load(), data)

    def test_no_file_is_no_selection(self):
        self.assertEqual(self.store.load(), {})

    def test_a_damaged_file_is_not_trusted(self):
        self.write('{"version": 2, "library": {"add": tr')
        self.assertEqual(self.store.load(), {})

    def test_a_file_from_an_older_version_is_not_read(self):
        # It held the whole selection, not changes: applied on top of the
        # iPod, its "library": {} would un-tick everything on it.
        self.write(json.dumps({"playlists": ["7"], "library": {}}))
        self.assertEqual(self.store.load(), {})

    def test_parts_of_the_wrong_shape_are_dropped(self):
        self.write(json.dumps({"version": 2, "ipod": 5,
                               "playlists": ["7"],
                               "library": {"add": [], "remove": "9"}}))
        self.assertEqual(self.store.load(), {
            "version": 2, "ipod": None,
            "library": {"add": {}, "remove": []}})

    def test_saving_leaves_no_temp_file(self):
        self.store.save({"version": 2})
        self.assertEqual(os.listdir(self.dir), ["selection.json"])

    def test_a_failed_save_keeps_the_previous_selection(self):
        first = {"version": 2, "ipod": None,
                 "playlists": {"add": ["1"], "remove": []}}
        self.store.save(first)
        os.chmod(self.dir, 0o500)
        self.addCleanup(os.chmod, self.dir, 0o700)
        if os.access(self.dir, os.W_OK):
            self.skipTest("running with permission to write anyway")
        self.assertFalse(self.store.save({"version": 2}))
        self.assertEqual(self.store.load(), first)


if __name__ == "__main__":
    unittest.main()
