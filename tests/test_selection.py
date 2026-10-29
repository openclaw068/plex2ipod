"""selection.json: what the user ticked, written as they tick."""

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
        data = {"playlists": ["7"],
                "library": {"1": True, "2": {"3": True, "4": ["5", "6"]}}}
        self.assertTrue(self.store.save(data))
        self.assertEqual(self.store.load(), data)

    def test_no_file_is_no_selection(self):
        self.assertEqual(self.store.load(), {})

    def test_a_damaged_file_is_not_trusted(self):
        self.write('{"library": {"1": tr')
        self.assertEqual(self.store.load(), {})

    def test_parts_of_the_wrong_shape_are_dropped(self):
        self.write(json.dumps({"playlists": "7", "library": {"1": True}}))
        self.assertEqual(self.store.load(), {"library": {"1": True}})

    def test_an_empty_library_is_kept_apart_from_a_missing_one(self):
        self.store.save({"library": {}})
        self.assertEqual(self.store.load(), {"library": {}})

    def test_saving_leaves_no_temp_file(self):
        self.store.save({"playlists": []})
        self.assertEqual(os.listdir(self.dir), ["selection.json"])

    def test_a_failed_save_keeps_the_previous_selection(self):
        self.store.save({"playlists": ["1"]})
        os.chmod(self.dir, 0o500)
        self.addCleanup(os.chmod, self.dir, 0o700)
        if os.access(self.dir, os.W_OK):
            self.skipTest("running with permission to write anyway")
        self.assertFalse(self.store.save({"playlists": ["2"]}))
        self.assertEqual(self.store.load(), {"playlists": ["1"]})


if __name__ == "__main__":
    unittest.main()
