"""An iPod that drops off or goes read-only mid-sync pauses the sync, which
carries on from the same track once the iPod is back, rather than failing
every track that is left."""

import os
import threading
import unittest

from helpers import make_track
from test_sync import SyncTestCase


class PauseTestCase(SyncTestCase):
    def build(self, tracks, **kw):
        app = super().build(tracks, **kw)
        app.IPOD_WAIT_POLL_S = 0.25
        return app

    def set_writable(self, writable):
        """Stand-in for the iPod going read-only and being repaired."""
        mode = 0o755 if writable else 0o555
        for root, dirs, _files in os.walk(self.ipod.path):
            for name in dirs:
                os.chmod(os.path.join(root, name), mode)
        os.chmod(self.ipod.path, mode)

    def lock_on_fetch(self, app, n, unlock_after=None, cancel_after=None):
        """Lock the iPod as the nth download starts; optionally unlock it,
        or cancel, a little later from another thread."""
        real = app._fetch_track
        calls = []

        def fetch(track, dst, downsample, staging):
            calls.append(track["title"])
            if len(calls) == n:
                self.set_writable(False)
                self.addCleanup(self.set_writable, True)
                if os.access(self.ipod.path, os.W_OK):
                    self.skipTest("running with permission to write anyway")
                if unlock_after is not None:
                    threading.Timer(unlock_after, self.set_writable,
                                    (True,)).start()
                if cancel_after is not None:
                    threading.Timer(cancel_after, setattr,
                                    (app, "_cancel", True)).start()
            return real(track, dst, downsample, staging)

        app._fetch_track = fetch
        return calls

    def logged(self, app, text):
        return [line for line in app.logs if text in line]


class PauseAndResumeTests(PauseTestCase):
    def test_every_track_lands_despite_the_interruption(self):
        app = self.build([make_track(n) for n in range(5)])
        self.lock_on_fetch(app, 3, unlock_after=0.6)
        self.sync(app)
        self.assertEqual(len(self.ipod.basenames()), 5)

    def test_the_interrupted_track_is_tried_again_not_failed(self):
        app = self.build([make_track(n) for n in range(5)])
        calls = self.lock_on_fetch(app, 3, unlock_after=0.6)
        self.sync(app)
        self.assertEqual(self.logged(app, "Failed"), [])
        self.assertEqual(calls.count("Track 2"), 2)
        self.assertEqual(len(self.logged(app, "Retrying (3/5)")), 1)

    def test_the_log_says_it_paused_and_resumed(self):
        app = self.build([make_track(n) for n in range(3)])
        self.lock_on_fetch(app, 2, unlock_after=0.6)
        self.sync(app)
        self.assertEqual(len(self.logged(app, "Sync paused")), 1)
        self.assertEqual(len(self.logged(app, "read-only")), 1)
        self.assertEqual(len(self.logged(app, "Resuming")), 1)

    def test_the_playlist_lists_every_track(self):
        app = self.build([make_track(n) for n in range(4)])
        self.lock_on_fetch(app, 2, unlock_after=0.6)
        self.sync(app)
        self.assertEqual(len(self.ipod.m3u_entries("Mix")), 4)

    def test_cancel_ends_a_paused_sync(self):
        app = self.build([make_track(n) for n in range(5)])
        self.lock_on_fetch(app, 2, cancel_after=0.6)
        self.sync(app)
        self.assertTrue(self.logged(app, "Sync cancelled by user."))
        self.assertEqual(self.logged(app, "Failed"), [])


class IpodReadyTests(PauseTestCase):
    def test_a_writable_ipod_is_ready(self):
        app = self.build([])
        self.assertTrue(app._ipod_ready())

    def test_a_missing_ipod_is_not(self):
        app = self.build([])
        self.ipod.cleanup()
        self.assertFalse(app._ipod_ready())

    def test_an_unmounted_mount_point_is_not(self):
        # The folder stays behind on this computer; writing into it would
        # fill the laptop instead of the iPod.
        app = self.build([])
        app._sync_root_was_mount = True
        self.assertFalse(app._ipod_ready())


class RemountTests(PauseTestCase):
    def setUp(self):
        super().setUp()
        self.module = self.p2i.app
        self.parts = []
        self.mounts = []
        self.elsewhere = os.path.join(self.ipod.path, "elsewhere")
        os.makedirs(self.elsewhere)
        for name, stub in (("ipod_partitions", lambda: list(self.parts)),
                           ("mount_partition", self.mount)):
            self.addCleanup(setattr, self.module, name,
                            getattr(self.module, name))
            setattr(self.module, name, stub)

    def mount(self, device):
        self.mounts.append(device)
        return self.elsewhere, None

    def test_an_unmounted_ipod_is_mounted_and_followed(self):
        app = self.build([])
        self.parts = [{"device": "/dev/sdz2", "mountpoint": None}]
        app._remount_for_sync(set())
        self.assertEqual(self.mounts, ["/dev/sdz2"])
        self.assertEqual(app.sync_engine.ipod_root, self.elsewhere)
        self.assertEqual(app._ipod_root_var.get(), self.elsewhere)

    def test_a_failing_partition_is_tried_once_per_appearance(self):
        app = self.build([])
        self.parts = [{"device": "/dev/sdz2", "mountpoint": None}]
        tried = set()
        self.module.mount_partition = lambda device: (
            self.mounts.append(device) or (None, "busy"))
        app._remount_for_sync(tried)
        app._remount_for_sync(tried)
        self.assertEqual(self.mounts, ["/dev/sdz2"])
        # Unplugged and plugged back in: worth another go.
        self.parts = []
        app._remount_for_sync(tried)
        self.parts = [{"device": "/dev/sdz2", "mountpoint": None}]
        app._remount_for_sync(tried)
        self.assertEqual(self.mounts, ["/dev/sdz2", "/dev/sdz2"])

    def test_an_ipod_mounted_by_the_desktop_is_followed(self):
        app = self.build([])
        self.parts = [{"device": "/dev/sdz2", "mountpoint": self.elsewhere}]
        app._remount_for_sync(set())
        self.assertEqual(self.mounts, [])
        self.assertEqual(app.sync_engine.ipod_root, self.elsewhere)


if __name__ == "__main__":
    unittest.main()
