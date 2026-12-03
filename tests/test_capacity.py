"""iPod capacity: free-space reporting, the size of a selection, and the
warning when it would not fit.

Sizes come from Plex metadata, so nothing here needs a real device.
"""

import os
import unittest
from unittest import mock

from helpers import FakeIPod, IPodTestCase, app_module, make_track


class DiskUsageTests(unittest.TestCase):
    def setUp(self):
        self.disk_usage = app_module().disk_usage

    def test_reports_a_plausible_triple_for_a_real_path(self):
        usage = self.disk_usage(os.path.dirname(os.path.abspath(__file__)))
        self.assertIsNotNone(usage)
        total, used, free = usage
        self.assertGreater(total, 0)
        self.assertGreaterEqual(used, 0)
        self.assertGreaterEqual(free, 0)
        self.assertLessEqual(free, total)

    def test_a_missing_path_reports_nothing(self):
        self.assertIsNone(self.disk_usage("/nonexistent/path/xyzzy"))

    def test_an_empty_path_reports_nothing(self):
        self.assertIsNone(self.disk_usage(""))
        self.assertIsNone(self.disk_usage(None))


class SelectionSizeTests(IPodTestCase):
    """_selection_bytes decides what a sync would actually cost."""

    def make_app(self, tracks=(), checked=True, cached=True):
        app = self.bare_app()
        app._tree_checked = {}
        app._tree_data = {}
        app._gather_library_tracks = lambda: []
        if tracks:
            var = type("V", (), {"get": staticmethod(lambda: checked)})()
            app._playlist_vars = {"1": (var, {"id": "1", "title": "P"})}
            if cached:
                app._playlist_track_cache = {"1": list(tracks)}
        return app

    def test_an_empty_selection_costs_nothing(self):
        app = self.make_app()
        self.assertEqual(app._selection_bytes(), (0, False))

    def test_sums_the_sizes_of_selected_playlist_tracks(self):
        tracks = [make_track(n, **{"size": 1000}) for n in range(4)]
        for t in tracks:
            t["size"] = 1000
        app = self.make_app(tracks)
        total, pending = app._selection_bytes()
        self.assertEqual(total, 4000)
        self.assertFalse(pending)

    def test_tracks_gone_from_the_server_cost_nothing(self):
        app = self.bare_app()
        seen = set()
        self.assertEqual(app._track_bytes(make_track(1, missing=True), seen),
                         0)
        # Nor do they hide a live track at the same path.
        self.assertEqual(app._track_bytes(make_track(1), seen), 4096)

    def test_an_unchecked_playlist_costs_nothing(self):
        tracks = [make_track(n) for n in range(4)]
        app = self.make_app(tracks, checked=False)
        self.assertEqual(app._selection_bytes()[0], 0)

    def test_a_playlist_whose_size_is_unknown_is_reported_as_pending(self):
        app = self.make_app([make_track(0)], cached=False)
        total, pending = app._selection_bytes()
        self.assertEqual(total, 0)
        self.assertTrue(pending)

    def test_the_same_track_in_two_playlists_is_counted_once(self):
        track = make_track(1)
        track["size"] = 500
        app = self.bare_app()
        app._gather_library_tracks = lambda: []
        yes = type("V", (), {"get": staticmethod(lambda: True)})()
        app._playlist_vars = {"1": (yes, {}), "2": (yes, {})}
        app._playlist_track_cache = {"1": [track], "2": [dict(track)]}
        self.assertEqual(app._selection_bytes()[0], 500)

    def test_library_selections_are_counted(self):
        track = make_track(0)
        track["size"] = 7000
        app = self.bare_app()
        app._playlist_vars = {}
        app._gather_library_tracks = lambda: [track]
        self.assertEqual(app._selection_bytes()[0], 7000)

    def test_tracks_already_on_the_ipod_cost_nothing(self):
        # The whole point of the index: re-syncing an existing library
        # must not look like it needs the space all over again.
        present = make_track(0)
        present["size"] = 9999
        missing = make_track(1)
        missing["size"] = 100
        app = self.bare_app()
        app._playlist_vars = {}
        app._gather_library_tracks = lambda: [present, missing]
        app._ipod_index = {self.p2i.ipod_rel_path(present).lower()}
        self.assertEqual(app._selection_bytes()[0], 100)

    def test_without_an_index_everything_is_counted(self):
        track = make_track(0)
        track["size"] = 2500
        app = self.bare_app()
        app._playlist_vars = {}
        app._gather_library_tracks = lambda: [track]
        app._ipod_index = None
        self.assertEqual(app._selection_bytes()[0], 2500)

    def test_a_missing_or_bogus_size_counts_as_zero(self):
        for value in (None, "", "abc", -5):
            with self.subTest(size=value):
                track = make_track(0)
                track["size"] = value
                app = self.bare_app()
                app._playlist_vars = {}
                app._gather_library_tracks = lambda: [track]
                self.assertEqual(app._selection_bytes()[0], 0)


class IpodIndexTests(IPodTestCase):
    def test_indexes_the_files_on_the_device(self):
        self.ipod.add_track("Radiohead", "Kid A", "01.flac")
        self.ipod.add_track("Radiohead", "Kid A", "02.flac")
        app = self.bare_app()
        captured = {}
        app._set_ipod_index = lambda index: captured.setdefault("i", index)
        app._ipod_index_worker(self.ipod.music_dir)
        self.assertEqual(sorted(captured["i"]),
                         ["radiohead/kid a/01.flac", "radiohead/kid a/02.flac"])
        # the mapping must point at the real path, not the lowercased one
        for rel, actual in captured["i"].items():
            self.assertTrue(os.path.isfile(actual), actual)

    def test_zero_byte_files_are_not_indexed(self):
        # They are what a failed write leaves behind, and syncing has to
        # be able to replace them.
        self.ipod.add_track("A", "B", "good.flac", size=10)
        self.ipod.add_track("A", "B", "empty.flac", size=0)
        app = self.bare_app()
        captured = {}
        app._set_ipod_index = lambda index: captured.setdefault("i", index)
        app._ipod_index_worker(self.ipod.music_dir)
        self.assertEqual(sorted(captured["i"]), ["a/b/good.flac"])

    def test_a_missing_music_folder_yields_an_empty_index(self):
        # A readable iPod nothing has been synced to yet.
        app = self.bare_app()
        captured = {}
        app._set_ipod_index = lambda index: captured.setdefault("i", index)
        app._ipod_index_worker(os.path.join(self.ipod.path, "NoMusicHere"))
        self.assertEqual(captured["i"], {})

    def test_an_unreadable_ipod_is_not_an_empty_one(self):
        # Taken as empty, nothing on it would be ticked.
        app = self.bare_app()
        captured, failed = {}, []
        app._set_ipod_index = lambda index: captured.setdefault("i", index)
        app._ipod_read_failed = lambda root, err: failed.append(root)
        app._ipod_index_worker("/nonexistent/xyzzy")
        self.assertNotIn("i", captured)
        self.assertEqual(failed, ["/nonexistent"])

    def test_a_folder_that_cannot_be_listed_fails_the_read(self):
        self.ipod.add_track("Radiohead", "Kid A", "01.flac")
        locked = os.path.join(self.ipod.music_dir, "Radiohead")
        os.chmod(locked, 0)
        self.addCleanup(os.chmod, locked, 0o755)
        if os.access(locked, os.R_OK):
            self.skipTest("running with permission to read anyway")
        app = self.bare_app()
        captured, failed = {}, []
        app._set_ipod_index = lambda index: captured.setdefault("i", index)
        app._ipod_read_failed = lambda root, err: failed.append(root)
        app._ipod_index_worker(self.ipod.music_dir)
        self.assertNotIn("i", captured)
        self.assertEqual(len(failed), 1)


class CapacityConfirmTests(IPodTestCase):
    """Sync asks before starting something that cannot finish."""

    def make_app(self, capacity):
        app = self.bare_app()
        app._capacity = capacity
        app._human_size = lambda n: "%dB" % n
        return app

    def ask(self, answer, recorder=None):
        """Patch the confirm dialog. mock.patch.object restores the real
        function afterwards; assigning and deleting would remove it from
        tkinter.messagebox for the rest of the run."""
        def fake(title, message, **kw):
            if recorder is not None:
                recorder.update(title=title, message=message)
            return answer
        return mock.patch.object(self.p2i.app.messagebox, "askyesno", fake)

    def test_no_prompt_when_the_selection_fits(self):
        app = self.make_app({"over": 0, "selected": 10, "free": 100,
                             "total": 200, "used": 100})
        with mock.patch.object(self.p2i.app.messagebox, "askyesno") as asked:
            self.assertTrue(app._confirm_capacity())
        asked.assert_not_called()

    def test_no_prompt_when_capacity_is_unknown(self):
        app = self.make_app(None)
        with mock.patch.object(self.p2i.app.messagebox, "askyesno") as asked:
            self.assertTrue(app._confirm_capacity())
        asked.assert_not_called()

    def test_prompts_and_proceeds_on_yes(self):
        app = self.make_app({"over": 50, "selected": 150, "free": 100,
                             "total": 200, "used": 100})
        with self.ask(True):
            self.assertTrue(app._confirm_capacity())

    def test_prompts_and_aborts_on_no(self):
        app = self.make_app({"over": 50, "selected": 150, "free": 100,
                             "total": 200, "used": 100})
        with self.ask(False):
            self.assertFalse(app._confirm_capacity())
        self.assertTrue(any("cancelled" in line.lower() for line in app.logs),
                        app.logs)

    def test_the_prompt_reports_the_shortfall(self):
        app = self.make_app({"over": 50, "selected": 150, "free": 100,
                             "total": 200, "used": 100})
        seen = {}
        with self.ask(True, seen):
            app._confirm_capacity()
        self.assertIn("space", seen["title"].lower())
        self.assertIn("50B", seen["message"])
        self.assertIn("150B", seen["message"])
        self.assertIn("100B", seen["message"])


if __name__ == "__main__":
    unittest.main()


class CapacityCreditTests(IPodTestCase):
    """What a sync would move rather than download costs nothing, and what
    its deletions free counts toward the space the selection may use."""

    def make_app(self, tracks, sizes):
        app = self.bare_app()
        app._playlist_vars = {}
        app._gather_library_tracks = lambda: list(tracks)
        app._ipod_index = {rel: os.path.join(self.ipod.music_dir, rel)
                           for rel in sizes}
        app._set_ipod_sizes(dict(sizes))
        return app

    def test_a_hand_copied_track_costs_nothing(self):
        track = make_track(1, filename="01 - Song.flac", size=9000,
                           server_path="D:/Music/Release-xpost/01 - Song.flac")
        app = self.make_app([track], {"release-xpost/01 - song.flac": 8000})
        self.assertEqual(app._selection_bytes()[0], 0)

    def test_a_renamed_track_costs_nothing(self):
        track = make_track(1, album="New", filename="a.flac", size=9000)
        app = self.make_app([track], {"artist/old/a.flac": 9000})
        self.assertEqual(app._selection_bytes()[0], 0)

    def test_a_file_another_selected_track_owns_is_not_counted_twice(self):
        owner = make_track(1, album="One", filename="a.flac", size=9000)
        other = make_track(2, album="Two", filename="a.flac", size=9000)
        app = self.make_app([owner, other], {"artist/one/a.flac": 9000})
        self.assertEqual(app._selection_bytes()[0], 9000)

    def test_pending_deletions_are_credited(self):
        gone = self.ipod.add_track("Artist", "Album", "gone.flac", size=6000)
        app = self.make_app([], {"artist/album/gone.flac": 6000})
        app._baseline_paths = {"artist/album/gone.flac"}
        self.assertEqual(app._freed_bytes(), 6000)
        self.assertTrue(os.path.exists(gone))

    def test_nothing_is_credited_without_deletions(self):
        app = self.make_app([], {"artist/album/kept.flac": 6000})
        self.assertEqual(app._freed_bytes(), 0)


class RenamedCopyCapacityTests(IPodTestCase):
    def test_a_renamed_copy_costs_nothing(self):
        track = make_track(1, album="Bloodflowers", filename="1. Song.flac",
                           size=45159781)
        app = self.bare_app()
        app._playlist_vars = {}
        app._gather_library_tracks = lambda: [track]
        app._ipod_index = {}
        app._set_ipod_sizes(
            {"artist/bloodflowers (2000)/artist - 01 - song.flac": 45159781})
        self.assertEqual(app._selection_bytes()[0], 0)


class EstimatedSizeTests(unittest.TestCase):
    """What shrinking leaves of a file, against real conversions measured
    on hi-res tracks (see audio.estimated_size)."""

    def setUp(self):
        self.estimate = app_module().audio.estimated_size

    def test_ipod_sized_files_are_unchanged(self):
        self.assertEqual(self.estimate(1000, {"bit_depth": 16,
                                              "sample_rate": 44100}), 1000)

    def test_24_bit_same_rate(self):
        # Measured 56-60%; the estimate errs high.
        self.assertEqual(self.estimate(3000, {"bit_depth": 24,
                                              "sample_rate": 48000}), 2000)

    def test_24_bit_96k(self):
        # Measured 30-34%.
        self.assertEqual(self.estimate(3000, {"bit_depth": 24,
                                              "sample_rate": 96000}), 1000)

    def test_24_bit_192k(self):
        # Measured 15-19%.
        self.assertEqual(self.estimate(6000, {"bit_depth": 24,
                                              "sample_rate": 192000}), 1000)

    def test_16_bit_96k_is_only_resampled(self):
        self.assertEqual(self.estimate(1000, {"bit_depth": 16,
                                              "sample_rate": 96000}), 500)

    def test_an_unknown_format_is_unchanged(self):
        self.assertEqual(self.estimate(1000, {}), 1000)


class ShrinkAwareSelectionTests(IPodTestCase):
    """With the shrink box ticked, the selection costs what will actually
    land on the iPod."""

    def make_app(self, tracks, shrink=True, formats=None):
        app = self.bare_app()
        app.audio = type("A", (), {"available": True})()
        app._downsample_var = type("V", (), {
            "get": staticmethod(lambda: shrink)})()
        app._playlist_vars = {}
        app._gather_library_tracks = lambda: list(tracks)
        app._track_formats = dict(formats or {})
        app.plex = mock.Mock()
        app.plex.get_audio_formats = mock.Mock(return_value={})
        return app

    def hires(self, n, size=3000):
        return make_track(n, filename="%02d.flac" % n, size=size,
                          rating_key=str(n))

    def test_a_known_hi_res_track_counts_at_its_shrunk_size(self):
        app = self.make_app([self.hires(1)], formats={
            "1": {"bit_depth": 24, "sample_rate": 96000}})
        sizes = app._selection_sizes()
        self.assertEqual((sizes["add"], sizes["full"]), (1000, 3000))

    def test_unticked_shrink_counts_full_size(self):
        app = self.make_app([self.hires(1)], shrink=False, formats={
            "1": {"bit_depth": 24, "sample_rate": 96000}})
        self.assertEqual(app._selection_sizes()["add"], 3000)

    def test_an_unknown_format_counts_full_and_is_fetched(self):
        app = self.make_app([self.hires(1), self.hires(2)])
        app._fetch_formats = mock.Mock()
        sizes = app._selection_sizes()
        self.assertEqual(sizes["add"], 6000)
        self.assertTrue(sizes["estimating"])
        app._fetch_formats.assert_called_once_with({"1", "2"})

    def test_formats_are_fetched_once(self):
        app = self.make_app([self.hires(1)])
        with mock.patch.object(self.p2i.app.threading, "Thread") as thread:
            app._fetch_formats({"1"})
            app._fetch_formats({"1"})
        self.assertEqual(thread.call_count, 1)

    def test_storing_formats_updates_the_estimate(self):
        app = self.make_app([self.hires(1)])
        app._schedule_capacity_update = mock.Mock()
        app._formats_fetching = 1
        app._store_formats(["1"], {"1": {"bit_depth": 24,
                                         "sample_rate": 192000}})
        self.assertEqual(app._selection_sizes()["add"], 500)
        app._schedule_capacity_update.assert_called_once()

    def test_a_track_plex_says_nothing_about_counts_in_full(self):
        app = self.make_app([self.hires(1)])
        app._schedule_capacity_update = mock.Mock()
        app._store_formats(["1"], {})
        self.assertEqual(app._selection_sizes()["add"], 3000)

    def test_mp3s_are_never_shrunk(self):
        mp3 = make_track(1, filename="01.mp3", size=3000, container="mp3",
                         rating_key="1")
        app = self.make_app([mp3], formats={
            "1": {"bit_depth": 24, "sample_rate": 96000}})
        self.assertEqual(app._selection_sizes()["add"], 3000)


class AudioFormatParseTests(unittest.TestCase):
    def test_reads_bit_depth_and_rate_from_batched_metadata(self):
        from xml.etree import ElementTree
        plexapi = app_module().plexapi
        client = plexapi.PlexClient("http://x", "t")
        xml = ('<MediaContainer>'
               '<Track ratingKey="1"><Media><Part><Stream streamType="2" '
               'bitDepth="24" samplingRate="96000"/></Part></Media></Track>'
               '<Track ratingKey="2"><Media><Part><Stream streamType="2" '
               'samplingRate="44100"/></Part></Media></Track>'
               '<Track ratingKey="3"><Media><Part/></Media></Track>'
               '</MediaContainer>')
        client._request = mock.Mock(return_value=ElementTree.fromstring(xml))
        formats = client.get_audio_formats(["1", "2", "3"])
        self.assertEqual(formats, {
            "1": {"bit_depth": 24, "sample_rate": 96000},
            "2": {"bit_depth": None, "sample_rate": 44100},
            "3": {"bit_depth": None, "sample_rate": None}})
        client._request.assert_called_once_with("/library/metadata/1,2,3")

    def test_large_requests_are_batched(self):
        from xml.etree import ElementTree
        plexapi = app_module().plexapi
        client = plexapi.PlexClient("http://x", "t")
        client._request = mock.Mock(
            return_value=ElementTree.fromstring("<MediaContainer/>"))
        client.get_audio_formats([str(i) for i in range(450)])
        self.assertEqual(client._request.call_count, 3)
