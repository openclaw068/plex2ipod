"""Tests that need a real Tk display.

Skipped automatically when no display is available.

Two things worth knowing if you extend these:

  * Windows must be *mapped* for event_generate() to deliver anything.
    root.withdraw() silently swallows every generated event, which makes
    a broken binding look like it works. Park windows off-screen instead.
  * Worker threads call root.after(...), which needs a running mainloop.
    Pumping root.update() in a loop is not enough — the callback never
    registers. run_steps() below drives a real mainloop.
"""

import json
import os
import unittest

from helpers import (OFFSCREEN, StubPlex, TempAppDir, app_module,
                     destroy_tk, requires_tk)

try:
    import tkinter as tk
except Exception:                                  # pragma: no cover
    tk = None


PLAYLISTS = [{"id": "1", "title": "Workout", "leaf_count": 12,
              "smart": False}]
ARTISTS = [{"title": "Radiohead", "key": "/k/1", "rating_key": "1"},
           {"title": "Portishead", "key": "/k/2", "rating_key": "2"}]


@requires_tk
class WheelBindingTests(unittest.TestCase):
    """The wheel handler must be wired for all three event sequences and
    must not let Tk's own class binding scroll a second time."""

    def setUp(self):
        self.p2i = app_module()
        self.root = tk.Tk()
        self.root.geometry("240x120" + OFFSCREEN)
        self.root.update()
        self.addCleanup(self._destroy)

        self.canvas = tk.Canvas(self.root, width=240, height=120)
        self.inner = tk.Frame(self.canvas)
        self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.rows = []
        for i in range(40):
            row = tk.Frame(self.inner)
            row.pack(fill="x")
            tk.Label(row, text="row %d" % i).pack(side="left")
            self.rows.append(row)
        self.inner.update_idletasks()
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.pack()
        self.root.update()

        self.scrolls = []
        real = self.canvas.yview_scroll

        def recording(number, what):
            self.scrolls.append(number)
            return real(number, what)

        self.canvas.yview_scroll = recording
        self.app = self.p2i.App.__new__(self.p2i.App)

    def _destroy(self):
        destroy_tk(self.root)

    def top(self):
        return self.canvas.yview()[0]

    def test_all_three_sequences_are_bound(self):
        self.app._bind_mousewheel(self.canvas, self.canvas)
        bound = {str(seq) for seq in self.canvas.bind()}
        self.assertLessEqual({"<MouseWheel>", "<Button-4>", "<Button-5>"},
                             bound)

    def test_wheel_scrolls_the_canvas(self):
        self.app._bind_mousewheel(self.canvas, self.canvas)
        before = self.top()
        self.canvas.event_generate("<MouseWheel>", x=10, y=10, delta=-120)
        self.root.update()
        self.assertGreater(self.top(), before)
        self.assertEqual(self.scrolls, [1])

    def test_wheel_scrolls_back_up(self):
        self.app._bind_mousewheel(self.canvas, self.canvas)
        self.canvas.event_generate("<MouseWheel>", x=10, y=10, delta=-120)
        self.root.update()
        middle = self.top()
        self.canvas.event_generate("<MouseWheel>", x=10, y=10, delta=120)
        self.root.update()
        self.assertLess(self.top(), middle)

    def test_the_class_binding_does_not_double_scroll(self):
        # The handler returns "break"; without it Tk 9's built-in Canvas
        # binding would scroll a second time for one wheel notch.
        self.app._bind_mousewheel(self.canvas, self.canvas)
        self.canvas.event_generate("<MouseWheel>", x=10, y=10, delta=-120)
        self.root.update()
        self.assertEqual(len(self.scrolls), 1)

    def test_recurse_binds_row_children(self):
        # Rows contain a label; the pointer is usually over that, not over
        # the row frame itself.
        row = self.rows[0]
        self.app._bind_mousewheel(row, self.canvas, recurse=True)
        label = row.winfo_children()[0]
        before = self.top()
        label.event_generate("<MouseWheel>", x=3, y=3, delta=-120)
        self.root.update()
        self.assertGreater(self.top(), before)

    def test_without_recurse_children_are_not_bound(self):
        row = self.rows[1]
        self.app._bind_mousewheel(row, self.canvas)
        label = row.winfo_children()[0]
        self.assertNotIn("<MouseWheel>", {str(s) for s in label.bind()})


@requires_tk
class StyledWidgetTests(unittest.TestCase):
    def setUp(self):
        self.p2i = app_module()
        self.root = tk.Tk()
        self.root.geometry("300x200" + OFFSCREEN)
        self.root.update()
        self.addCleanup(self._destroy)
        self.frame = tk.Frame(self.root, bg="#ffffff")
        self.frame.pack()

    def _destroy(self):
        destroy_tk(self.root)

    def test_disabled_colors_come_from_the_theme(self):
        dark = self.p2i.StyledButton(self.frame, "X", self.p2i.THEMES["dark"])
        light = self.p2i.StyledButton(self.frame, "X",
                                      self.p2i.THEMES["light"])
        self.assertEqual(dark._disabled_bg,
                         self.p2i.THEMES["dark"]["check_off"])
        self.assertEqual(light._disabled_bg,
                         self.p2i.THEMES["light"]["check_off"])
        self.assertNotEqual(dark._disabled_bg, light._disabled_bg)
        self.assertNotEqual(dark._disabled_fg, light._disabled_fg)

    def test_set_state_round_trips(self):
        button = self.p2i.StyledButton(self.frame, "X",
                                       self.p2i.THEMES["dark"])
        self.assertFalse(button._disabled)
        button.set_state(False)
        self.assertTrue(button._disabled)
        button.set_state(True)
        self.assertFalse(button._disabled)

    def test_a_disabled_button_ignores_clicks(self):
        fired = []
        button = self.p2i.StyledButton(self.frame, "X",
                                       self.p2i.THEMES["dark"],
                                       command=lambda: fired.append(1))
        button.set_state(False)
        button._on_click(None)
        self.assertEqual(fired, [])
        button.set_state(True)
        button._on_click(None)
        self.assertEqual(fired, [1])

    def test_checkbox_draws_a_checkmark_only_when_checked(self):
        var = tk.BooleanVar(value=True)
        box = self.p2i.StyledCheckbutton(self.frame, "t", var,
                                         self.p2i.THEMES["dark"])
        box.pack()
        self.root.update()
        checked = len(box._box.find_all())
        var.set(False)
        self.root.update()
        unchecked = len(box._box.find_all())
        self.assertEqual(checked - unchecked, 1)   # the checkmark stroke

    def test_checkbox_enable_toggle_still_redraws(self):
        var = tk.BooleanVar(value=True)
        box = self.p2i.StyledCheckbutton(self.frame, "t", var,
                                         self.p2i.THEMES["dark"])
        box.pack()
        self.root.update()
        box.set_enabled(False)
        self.root.update()
        self.assertFalse(box._enabled)
        box._toggle()                              # must be inert
        self.assertTrue(var.get())
        box.set_enabled(True)
        box._toggle()
        self.assertFalse(var.get())


@requires_tk
class RealAppFixture:
    """A real App against a stub Plex, with no tests of its own."""

    def setUp(self):
        self.p2i = app_module()
        self._cfg = TempAppDir(self.p2i)
        self._cfg.__enter__()
        self.addCleanup(lambda: self._cfg.__exit__(None, None, None))
        self._plex_cls = self.p2i.app.PlexClient
        self.p2i.app.PlexClient = lambda *a, **k: StubPlex(
            playlists=PLAYLISTS, artists=ARTISTS)
        self.addCleanup(self._restore_plex)
        self.app = None

    def _restore_plex(self):
        self.p2i.app.PlexClient = self._plex_cls

    def tearDown(self):
        if self.app is not None:
            destroy_tk(self.app.root)

    def start_app(self):
        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        self.app.root.update()
        return self.app

    def run_steps(self, steps):
        """Drive a real mainloop through a list of (delay_ms, callable).

        A running mainloop is required: the app's workers call
        root.after() from other threads, which fails outright without one.
        """
        app = self.app

        def step(index=0):
            if index >= len(steps):
                app.root.quit()
                return
            delay, func = steps[index]
            func(app)
            app.root.after(delay, lambda: step(index + 1))

        app.root.after(50, step)
        app.root.mainloop()

    def artist_rows(self):
        return [self.app._tree.item(i, "text")
                for i in self.app._tree.get_children()]

    # -- construction --


@requires_tk
class AppLifecycleTests(RealAppFixture, unittest.TestCase):
    """Exercises the real App, including the connect path."""

    def test_builds_three_tabs_and_can_switch_between_them(self):
        app = self.start_app()
        self.assertEqual(len(app._tab_frames), 3)
        for index in (0, 1, 2):
            app._select_tab(index)
            app.root.update()
            self.assertEqual(app._active_tab.get(), index)

    def test_busy_state_drives_the_sync_and_cancel_buttons(self):
        app = self.start_app()
        app._set_busy(True)
        self.assertTrue(app._sync_btn._disabled)
        self.assertFalse(app._cancel_btn._disabled)
        app._set_busy(False)
        self.assertFalse(app._sync_btn._disabled)
        self.assertTrue(app._cancel_btn._disabled)

    def test_theme_toggle_rebuilds_the_ui(self):
        app = self.start_app()
        first = app._current_theme
        app._toggle_theme()
        app.root.update()
        self.assertNotEqual(app._current_theme, first)
        self.assertEqual(len(app._tab_frames), 3)
        app._toggle_theme()
        app.root.update()
        self.assertEqual(app._current_theme, first)

    def test_the_playlist_canvas_is_wheel_bound(self):
        app = self.start_app()
        bound = {str(seq) for seq in app._pl_canvas.bind()}
        self.assertLessEqual({"<MouseWheel>", "<Button-4>", "<Button-5>"},
                             bound)

    # -- the connect race --
    def test_artists_load_when_connecting_with_library_tab_active(self):
        """Regression: the tree used to sit empty until the user switched
        tabs, because the load only fired from _select_tab."""
        app = self.start_app()
        rows = {}
        self.run_steps([
            (50, lambda a: a._select_tab(1)),
            (50, lambda a: rows.__setitem__("before", self.artist_rows())),
            (1500, lambda a: (setattr(a, "plex", StubPlex(artists=ARTISTS)),
                              a._on_connected(PLAYLISTS, "3"))),
            (50, lambda a: rows.__setitem__("after", self.artist_rows())),
        ])
        self.assertEqual(rows["before"], [])
        self.assertEqual(len(rows["after"]), 2)

    def test_the_library_tab_still_loads_lazily(self):
        app = self.start_app()
        rows = {}
        self.run_steps([
            (50, lambda a: a._select_tab(0)),
            (1000, lambda a: (setattr(a, "plex", StubPlex(artists=ARTISTS)),
                              a._on_connected(PLAYLISTS, "3"))),
            (50, lambda a: rows.__setitem__("mid", self.artist_rows())),
            (1500, lambda a: a._select_tab(1)),
            (50, lambda a: rows.__setitem__("after", self.artist_rows())),
        ])
        self.assertEqual(rows["mid"], [])
        self.assertEqual(len(rows["after"]), 2)

    def test_reconnecting_does_not_duplicate_artist_rows(self):
        app = self.start_app()
        rows = {}
        self.run_steps([
            (50, lambda a: a._select_tab(1)),
            (1500, lambda a: (setattr(a, "plex", StubPlex(artists=ARTISTS)),
                              a._on_connected(PLAYLISTS, "3"))),
            (50, lambda a: rows.__setitem__("first", self.artist_rows())),
            (900, lambda a: a._select_tab(1)),
            (50, lambda a: rows.__setitem__("second", self.artist_rows())),
        ])
        self.assertEqual(len(rows["first"]), 2)
        self.assertEqual(len(rows["second"]), 2)

    def test_connecting_populates_the_playlist_tab(self):
        app = self.start_app()
        counts = {}
        self.run_steps([
            (50, lambda a: a._select_tab(0)),
            (1000, lambda a: (setattr(a, "plex", StubPlex(artists=ARTISTS)),
                              a._on_connected(PLAYLISTS, "3"))),
            (50, lambda a: counts.__setitem__(
                "n", len(a._playlist_vars))),
        ])
        self.assertEqual(counts["n"], 1)


@requires_tk
class ManageTreeTests(unittest.TestCase):
    """Selection gathering over the Manage tree, including the Playlists
    group that sits outside the artist/album/track hierarchy."""

    def setUp(self):
        from tkinter import ttk
        self.p2i = app_module()
        self.root = tk.Tk()
        self.root.geometry("600x400" + OFFSCREEN)
        self.root.update()
        self.addCleanup(lambda: destroy_tk(self.root))

        self.app = self.p2i.App.__new__(self.p2i.App)
        self.app._manage_tree = ttk.Treeview(self.root, columns=("info",))
        self.app._manage_checked = {}
        self.app._manage_data = {}
        self.app._manage_status_var = tk.StringVar()
        self.app._ipod_root_var = tk.StringVar(value="/fake/ipod")
        self.app._human_size = lambda n: "%dB" % n
        self.app._check_images = self.p2i.widgets.checkbox_images(
            self.root, self.p2i.theme.THEMES["dark"])

        data = [("Artist", "/m/Artist",
                 [("Album", "/m/Artist/Album",
                   [("01.flac", "/m/Artist/Album/01.flac", 10),
                    ("02.flac", "/m/Artist/Album/02.flac", 20)])])]
        playlists = [("Mix.m3u", "/p/Mix.m3u", 5),
                     ("Gym.m3u", "/p/Gym.m3u", 7)]
        self.app._populate_manage_tree(data, playlists, "/p")

    def iids_of(self, kind):
        return [iid for iid, info in self.app._manage_data.items()
                if info["type"] == kind]

    def test_playlists_appear_as_their_own_group(self):
        self.assertEqual(len(self.iids_of("playlist_group")), 1)
        self.assertEqual(len(self.iids_of("playlist")), 2)

    def test_nothing_checked_gathers_nothing(self):
        self.assertEqual(self.app._gather_manage_files(), set())

    def test_checking_one_playlist_gathers_only_it(self):
        iid = sorted(self.iids_of("playlist"))[0]
        self.app._manage_checked[iid] = True
        gathered = self.app._gather_manage_files()
        self.assertEqual(gathered, {self.app._manage_data[iid]["path"]})

    def test_checking_the_playlist_group_gathers_every_playlist(self):
        group = self.iids_of("playlist_group")[0]
        self.app._set_manage_checked(group, True)
        self.assertEqual(self.app._gather_manage_files(),
                         {"/p/Mix.m3u", "/p/Gym.m3u"})

    def test_checking_an_artist_gathers_its_tracks_only(self):
        artist = self.iids_of("artist")[0]
        self.app._set_manage_checked(artist, True)
        self.assertEqual(self.app._gather_manage_files(),
                         {"/m/Artist/Album/01.flac", "/m/Artist/Album/02.flac"})

    def test_container_paths_are_never_gathered_for_deletion(self):
        for iid in self.app._manage_checked:
            self.app._manage_checked[iid] = True
        gathered = self.app._gather_manage_files()
        self.assertNotIn("/m/Artist", gathered)
        self.assertNotIn("/m/Artist/Album", gathered)
        self.assertEqual(len(gathered), 4)      # 2 tracks + 2 playlists

    def test_the_status_line_mentions_playlists(self):
        self.assertIn("playlists", self.app._manage_status_var.get())

    def test_a_scan_with_no_playlists_adds_no_group(self):
        for iid in self.app._manage_tree.get_children():
            self.app._manage_tree.delete(iid)
        self.app._manage_checked.clear()
        self.app._manage_data.clear()
        self.app._populate_manage_tree([], [], "/p")
        self.assertEqual(self.iids_of("playlist_group"), [])


@requires_tk
class WorkAreaTests(unittest.TestCase):
    """Maximize used a hardcoded screenheight - 48 for the taskbar."""

    def setUp(self):
        self.p2i = app_module()
        self.root = tk.Tk()
        self.root.geometry("300x200" + OFFSCREEN)
        self.root.update()
        self.addCleanup(lambda: destroy_tk(self.root))
        self.app = self.p2i.App.__new__(self.p2i.App)
        self.app.root = self.root

    def test_returns_a_plausible_rectangle(self):
        x, y, width, height = self.app._work_area()
        self.assertGreater(width, 0)
        self.assertGreater(height, 0)
        self.assertLessEqual(width, self.root.winfo_screenwidth())
        self.assertLessEqual(height, self.root.winfo_screenheight())
        self.assertGreaterEqual(x, 0)
        self.assertGreaterEqual(y, 0)

    def test_all_four_values_are_integers(self):
        for value in self.app._work_area():
            self.assertIsInstance(value, int)


@requires_tk
class ManageTabGuardTests(unittest.TestCase):
    """_scan_ipod must refuse to run while another operation owns the busy
    state, or it would clear busy mid-sync and re-enable Sync and Eject."""

    def setUp(self):
        self.p2i = app_module()
        self._cfg = TempAppDir(self.p2i)
        self._cfg.__enter__()
        self.addCleanup(lambda: self._cfg.__exit__(None, None, None))
        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        self.app.root.update()
        self.addCleanup(self._destroy)

    def _destroy(self):
        destroy_tk(self.app.root)

    def test_scan_is_refused_while_syncing(self):
        self.app._syncing = True
        self.app._scan_ipod()
        self.assertIn("Busy", self.app._manage_status_var.get())

    def test_scan_is_refused_while_busy(self):
        self.app._busy = True
        self.app._scan_ipod()
        self.assertIn("Busy", self.app._manage_status_var.get())

    def test_a_refused_scan_leaves_busy_untouched(self):
        self.app._syncing = True
        self.app._busy = True
        self.app._scan_ipod()
        self.assertTrue(self.app._busy)

    def test_a_refused_scan_does_not_mark_the_tree_loaded(self):
        self.app._busy = True
        self.app._manage_loaded = False
        self.app._scan_ipod()
        self.assertFalse(self.app._manage_loaded)


if __name__ == "__main__":
    unittest.main()


ALBUMS = {"/k/1": [{"title": "Kid A", "key": "/a/1", "rating_key": "a1",
                    "year": "2000"}]}
ALBUM_TRACKS = {"/a/1": [
    {"title": "Everything", "artist": "Radiohead", "album": "Kid A",
     "duration_ms": 100000, "part_key": "/p/1", "filename": "01.flac",
     "container": "flac", "size": 4096}]}


@requires_tk
class ThemeTogglePreservationTests(unittest.TestCase):
    """Switching theme rebuilds every widget. That used to throw away the
    user's selections, the loaded library tree, the Manage listing and the
    busy state, and fire a fresh Plex round trip to repopulate."""

    def setUp(self):
        self.p2i = app_module()
        self._cfg = TempAppDir(self.p2i)
        self._cfg.__enter__()
        self.addCleanup(lambda: self._cfg.__exit__(None, None, None))
        self.stub = StubPlex(playlists=PLAYLISTS, artists=ARTISTS,
                             albums=ALBUMS, album_tracks=ALBUM_TRACKS)
        self._real_plex = self.p2i.app.PlexClient
        self.p2i.app.PlexClient = lambda *a, **k: self.stub
        self.addCleanup(self._restore)
        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        self.app.root.update()
        self.addCleanup(lambda: destroy_tk(self.app.root))

    def _restore(self):
        self.p2i.app.PlexClient = self._real_plex

    def run_steps(self, steps):
        app = self.app

        def step(index=0):
            if index >= len(steps):
                app.root.quit()
                return
            delay, func = steps[index]
            try:
                func(app)
            except BaseException as e:
                # Tk would only print it, and the loop would never end.
                failed.append(e)
                app.root.quit()
                return
            app.root.after(delay, lambda: step(index + 1))

        failed = []
        app.root.after(50, step)
        app.root.mainloop()
        if failed:
            raise failed[0]

    def connect(self, app):
        app.plex = self.stub
        app._on_connected(PLAYLISTS, "3")

    def artist_rows(self):
        return [self.app._tree.item(i, "text")
                for i in self.app._tree.get_children()]

    # -- settings fields --
    def test_connection_fields_survive(self):
        self.run_steps([
            (50, lambda a: (a._url_var.set("http://box:32400"),
                            a._token_var.set("secret-token"))),
            (300, lambda a: a._toggle_theme()),
        ])
        self.assertEqual(self.app._url_var.get(), "http://box:32400")
        self.assertEqual(self.app._token_var.get(), "secret-token")

    def test_an_unsaved_downsample_choice_survives(self):
        self.run_steps([
            (50, lambda a: a._downsample_var.set(False)),
            (300, lambda a: a._toggle_theme()),
        ])
        self.assertFalse(self.app._downsample_var.get())

    def test_the_update_m3u_choice_survives(self):
        self.run_steps([
            (50, lambda a: a._update_m3u_var.set(False)),
            (300, lambda a: a._toggle_theme()),
        ])
        self.assertFalse(self.app._update_m3u_var.get())

    # -- playlists --
    def test_playlist_rows_and_ticks_survive(self):
        checked = {}
        self.run_steps([
            (50, self.connect),
            (400, lambda a: [v.set(True) for v, _p in
                             a._playlist_vars.values()]),
            (300, lambda a: a._toggle_theme()),
            (300, lambda a: checked.update(
                {pid: v.get() for pid, (v, _p) in a._playlist_vars.items()})),
        ])
        self.assertEqual(len(self.app._playlist_vars), len(PLAYLISTS))
        self.assertTrue(all(checked.values()), checked)

    def test_unticked_playlists_stay_unticked(self):
        self.run_steps([
            (50, self.connect),
            (400, lambda a: a._toggle_theme()),
        ])
        self.assertTrue(self.app._playlist_vars)
        self.assertFalse(any(v.get() for v, _p in
                             self.app._playlist_vars.values()))

    # -- library tree --
    def test_the_loaded_artist_tree_survives(self):
        self.run_steps([
            (50, lambda a: a._select_tab(1)),
            (1200, self.connect),
            (300, lambda a: a._toggle_theme()),
        ])
        self.assertEqual(len(self.artist_rows()), len(ARTISTS))

    def test_library_ticks_survive(self):
        state = {}
        self.run_steps([
            (50, lambda a: a._select_tab(1)),
            (1200, self.connect),
            (300, lambda a: a._set_checked(a._tree.get_children()[0], True)),
            (900, lambda a: a._toggle_theme()),
            (300, lambda a: state.update(
                rows=self.artist_rows(),
                checked=[a._tree_checked[i]
                         for i in a._tree.get_children()],
                first_mark=a._row_mark(a._tree.get_children()[0]))),
        ])
        self.assertEqual(len(state["rows"]), len(ARTISTS))
        self.assertTrue(state["checked"][0])
        self.assertIs(state["first_mark"], True)

    def radiohead(self, app):
        """The artist the stub actually has albums for. Rows sort with
        Portishead first, so index 0 is the wrong one."""
        for iid in app._tree.get_children():
            if "Radiohead" in app._tree.item(iid, "text"):
                return iid
        raise AssertionError("Radiohead row not found")

    def test_an_expanded_branch_keeps_its_children(self):
        state = {}
        self.run_steps([
            (50, lambda a: a._select_tab(1)),
            (1200, self.connect),
            # Checking an artist lazily loads its albums, then its tracks.
            (300, lambda a: a._set_checked(self.radiohead(a), True)),
            (1500, lambda a: a._toggle_theme()),
            (400, lambda a: state.update(
                artists=list(a._tree.get_children()))),
        ])
        radiohead = [i for i in state["artists"]
                     if "Radiohead" in self.app._tree.item(i, "text")]
        self.assertEqual(len(radiohead), 1)
        albums = self.app._tree.get_children(radiohead[0])
        self.assertTrue(albums, "expanded albums were lost")
        self.assertIn("Kid A", self.app._tree.item(albums[0], "text"))

    def test_tree_data_is_still_usable_for_syncing(self):
        state = {}
        self.run_steps([
            (50, lambda a: a._select_tab(1)),
            (1200, self.connect),
            (300, lambda a: a._set_checked(self.radiohead(a), True)),
            (1500, lambda a: a._toggle_theme()),
            (400, lambda a: state.update(
                tracks=a._gather_library_tracks())),
        ])
        self.assertTrue(state["tracks"], "no tracks gathered after toggle")
        self.assertEqual(state["tracks"][0]["title"], "Everything")

    def test_no_reconnect_round_trip_is_made(self):
        # The old code re-ran the whole connect worker to repopulate.
        calls = {"n": 0}
        self.run_steps([
            (50, self.connect),
            (400, lambda a: (setattr(self.stub, "get_playlists",
                                     lambda: (calls.__setitem__(
                                         "n", calls["n"] + 1), PLAYLISTS)[1]),
                             a._toggle_theme())),
            (600, lambda a: None),
        ])
        self.assertEqual(calls["n"], 0)

    # -- manage tab --
    def test_the_manage_listing_survives_without_a_rescan(self):
        state = {}

        def fake_populate(a):
            a._populate_manage_tree(
                [("Radiohead", "/m/Radiohead",
                  [("Kid A", "/m/Radiohead/Kid A",
                    [("01.flac", "/m/Radiohead/Kid A/01.flac", 10)])])],
                [("Mix.m3u", "/p/Mix.m3u", 5)], "/p")

        self.run_steps([
            (50, lambda a: a._select_tab(2)),
            (600, fake_populate),
            (200, lambda a: setattr(a, "_scans", 0)),
            (100, lambda a: setattr(
                a, "_scan_ipod",
                lambda: setattr(a, "_scans", a._scans + 1))),
            (100, lambda a: a._toggle_theme()),
            (400, lambda a: state.update(
                top=[a._manage_tree.item(i, "text")
                     for i in a._manage_tree.get_children()],
                kinds=sorted({v["type"] for v in a._manage_data.values()}),
                scans=a._scans)),
        ])
        self.assertEqual(len(state["top"]), 2)          # Playlists + artist
        self.assertIn("playlist", state["kinds"])
        self.assertIn("track", state["kinds"])
        self.assertEqual(state["scans"], 0, "the tab rescanned the device")

    # -- transient state --
    def test_the_active_tab_survives(self):
        for index in (0, 1, 2):
            with self.subTest(tab=index):
                self.run_steps([
                    (50, lambda a, i=index: a._select_tab(i)),
                    (400, lambda a: a._toggle_theme()),
                ])
                self.assertEqual(self.app._active_tab.get(), index)

    def test_busy_state_survives(self):
        # Toggling mid-operation used to hand back an enabled Sync button
        # and a disabled Cancel button while the operation ran on.
        state = {}
        self.run_steps([
            (50, lambda a: a._set_busy(True)),
            (300, lambda a: a._toggle_theme()),
            (300, lambda a: state.update(
                busy=a._busy,
                sync_disabled=a._sync_btn._disabled,
                cancel_disabled=a._cancel_btn._disabled)),
        ])
        self.assertTrue(state["busy"])
        self.assertTrue(state["sync_disabled"])
        self.assertFalse(state["cancel_disabled"])

    def test_idle_state_is_not_made_busy(self):
        state = {}
        self.run_steps([
            (50, lambda a: a._toggle_theme()),
            (300, lambda a: state.update(
                sync_disabled=a._sync_btn._disabled)),
        ])
        self.assertFalse(state["sync_disabled"])

    def test_progress_survives(self):
        self.run_steps([
            (50, lambda a: a._set_progress(42)),
            (300, lambda a: a._toggle_theme()),
        ])
        self.assertEqual(self.app._progress_val, 42)

    def test_the_status_line_survives(self):
        self.run_steps([
            (50, self.connect),
            (400, lambda a: a._toggle_theme()),
        ])
        self.assertIn("Connected", self.app._status_var.get())

    def test_the_log_survives(self):
        self.run_steps([
            (50, lambda a: a._log_msg("a distinctive log line")),
            (300, lambda a: a._toggle_theme()),
        ])
        body = self.app._log.get("1.0", "end")
        self.assertIn("a distinctive log line", body)

    def test_toggling_twice_returns_to_the_original_theme(self):
        start = self.app._current_theme
        self.run_steps([
            (50, self.connect),
            (400, lambda a: a._toggle_theme()),
            (400, lambda a: a._toggle_theme()),
        ])
        self.assertEqual(self.app._current_theme, start)
        self.assertEqual(len(self.app._playlist_vars), len(PLAYLISTS))


@requires_tk
class StaleCallbackTests(unittest.TestCase):
    """Item ids are per-widget and reused, so a library load that lands
    after a rebuild must be dropped rather than inserted somewhere else."""

    def setUp(self):
        self.p2i = app_module()
        self._cfg = TempAppDir(self.p2i)
        self._cfg.__enter__()
        self.addCleanup(lambda: self._cfg.__exit__(None, None, None))
        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        self.app.root.update()
        self.addCleanup(lambda: destroy_tk(self.app.root))

    def test_a_stale_artist_load_is_ignored(self):
        generation = self.app._ui_generation
        self.app._toggle_theme()
        self.app.root.update()
        self.app._populate_artists(ARTISTS, generation)
        self.assertEqual(self.app._tree.get_children(), ())

    def test_a_current_artist_load_is_applied(self):
        self.app._populate_artists(ARTISTS, self.app._ui_generation)
        self.assertEqual(len(self.app._tree.get_children()), len(ARTISTS))

    def test_a_load_with_no_generation_is_applied(self):
        self.app._populate_artists(ARTISTS)
        self.assertEqual(len(self.app._tree.get_children()), len(ARTISTS))

    def test_a_stale_album_load_is_ignored(self):
        self.app._populate_artists(ARTISTS)
        parent = self.app._tree.get_children()[0]
        generation = self.app._ui_generation
        self.app._toggle_theme()
        self.app.root.update()
        before = self.app._capture_tree(
            self.app._tree, self.app._tree_data, self.app._tree_checked)
        self.app._populate_albums(parent, [{"title": "Ghost", "key": "/x",
                                            "rating_key": "x", "year": ""}],
                                  generation)
        after = self.app._capture_tree(
            self.app._tree, self.app._tree_data, self.app._tree_checked)
        self.assertEqual(before, after)

    def test_an_album_load_for_a_vanished_parent_is_ignored(self):
        self.app._populate_artists(ARTISTS)
        parent = self.app._tree.get_children()[0]
        self.app._tree.delete(parent)
        self.app._populate_albums(parent, [{"title": "Ghost", "key": "/x",
                                            "rating_key": "x", "year": ""}],
                                  self.app._ui_generation)
        self.assertNotIn("Ghost", str(self.app._tree.get_children()))

    def test_the_generation_advances_on_each_rebuild(self):
        first = self.app._ui_generation
        self.app._toggle_theme()
        self.app.root.update()
        self.assertNotEqual(self.app._ui_generation, first)


@requires_tk
class CapacityBarTests(unittest.TestCase):
    """The bar draws used / to-be-added / free, and shows the overflow."""

    def setUp(self):
        self.p2i = app_module()
        self.root = tk.Tk()
        self.root.geometry("400x80" + OFFSCREEN)
        self.root.update()
        self.addCleanup(lambda: destroy_tk(self.root))
        self.bar = self.p2i.CapacityBar(self.root, self.p2i.THEMES["dark"])
        self.bar.pack(fill="x")
        self.root.update()

    def segments(self):
        return len(self.bar.find_all())

    def test_no_ipod_draws_only_the_empty_track(self):
        self.bar.set_values(0, 0, 0)
        self.root.update()
        empty = self.segments()
        self.bar.set_values(100, 50, 10)
        self.root.update()
        self.assertGreater(self.segments(), empty)

    def test_overflow_is_zero_when_the_selection_fits(self):
        self.bar.set_values(100, 40, 20)
        self.assertEqual(self.bar.overflow, 0)

    def test_overflow_is_reported_when_it_does_not_fit(self):
        self.bar.set_values(100, 90, 30)
        self.assertEqual(self.bar.overflow, 20)

    def test_overflow_is_zero_without_a_device(self):
        self.bar.set_values(0, 0, 500)
        self.assertEqual(self.bar.overflow, 0)

    def test_exactly_full_is_not_an_overflow(self):
        self.bar.set_values(100, 60, 40)
        self.assertEqual(self.bar.overflow, 0)

    def test_negative_inputs_are_clamped(self):
        self.bar.set_values(-5, -5, -5)
        self.root.update()
        self.assertEqual(self.bar.overflow, 0)

    def test_an_overflowing_bar_uses_the_error_colour(self):
        theme = self.p2i.THEMES["dark"]
        self.bar.set_values(100, 90, 30)
        self.root.update()
        colours = {self.bar.itemcget(i, "fill") for i in self.bar.find_all()}
        self.assertIn(theme["error"], colours)

    def test_a_fitting_bar_does_not_use_the_error_colour(self):
        theme = self.p2i.THEMES["dark"]
        self.bar.set_values(100, 40, 20)
        self.root.update()
        colours = {self.bar.itemcget(i, "fill") for i in self.bar.find_all()}
        self.assertNotIn(theme["error"], colours)

    def test_update_theme_repaints(self):
        self.bar.set_values(100, 40, 20)
        self.root.update()
        self.bar.update_theme(self.p2i.THEMES["light"])
        self.root.update()
        colours = {self.bar.itemcget(i, "fill") for i in self.bar.find_all()}
        self.assertIn(self.p2i.THEMES["light"]["cap_add"], colours)

    def colours(self):
        self.root.update()
        return {self.bar.itemcget(i, "fill") for i in self.bar.find_all()}

    def test_used_space_is_visible_against_the_empty_track(self):
        # It used to be drawn in a color one shade off the track itself.
        for name, theme in self.p2i.THEMES.items():
            with self.subTest(theme=name):
                self.assertNotEqual(theme["cap_used"].lower(),
                                    theme["progress_bg"].lower())
                self.bar.update_theme(theme)
                self.bar.set_values(100, 60, 0)
                self.assertIn(theme["cap_used"], self.colours())

    def test_removals_get_their_own_colour(self):
        theme = self.p2i.THEMES["dark"]
        self.bar.set_values(100, 60, 10, removing=20)
        self.assertIn(theme["cap_remove"], self.colours())

    def test_removals_make_room_for_additions(self):
        self.bar.set_values(100, 90, 30, removing=25)
        self.assertEqual(self.bar.overflow, 0)
        self.assertNotIn(self.p2i.THEMES["dark"]["error"], self.colours())

    def test_removing_more_than_is_used_is_clamped(self):
        self.bar.set_values(100, 10, 0, removing=50)
        self.assertEqual(self.bar._removing, 10)


@requires_tk
class CapacityReadoutTests(unittest.TestCase):
    """The line under the bar, and the state the sync gate reads."""

    def setUp(self):
        self.p2i = app_module()
        self._cfg = TempAppDir(self.p2i)
        self._cfg.__enter__()
        self.addCleanup(lambda: self._cfg.__exit__(None, None, None))
        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        self.app.root.update()
        self.addCleanup(lambda: destroy_tk(self.app.root))

    def test_no_ipod_says_so(self):
        self.app._ipod_root_var.set("")
        self.app._recompute_capacity()
        self.assertIn("No iPod", self.app._capacity_var.get())
        self.assertIsNone(self.app._capacity)

    def test_a_real_volume_reports_used_and_free(self):
        self.app._ipod_root_var.set(os.path.abspath(os.sep))
        self.app._recompute_capacity()
        text = self.app._capacity_var.get()
        for word in ("Now:", "used", "free of", "After sync:"):
            self.assertIn(word, text)
        self.assertIsNotNone(self.app._capacity)
        self.assertEqual(self.app._capacity["over"], 0)

    def test_an_oversized_selection_is_flagged(self):
        self.app._ipod_root_var.set(os.path.abspath(os.sep))
        usage = self.p2i.disk_usage(os.path.abspath(os.sep))
        huge = {"title": "T", "artist": "A", "album": "B",
                "filename": "x.flac", "container": "flac",
                "duration_ms": 1, "part_key": "/p",
                "size": usage[2] + 10 ** 9}
        self.app._gather_library_tracks = lambda: [huge]
        self.app._recompute_capacity()
        self.assertGreater(self.app._capacity["over"], 0)
        self.assertIn("more than the iPod can hold", self.app._capacity_var.get())
        self.assertEqual(self.app._capacity_label.cget("fg"),
                         self.app.t["error"])

    def test_a_fitting_selection_is_not_flagged(self):
        self.app._ipod_root_var.set(os.path.abspath(os.sep))
        self.app._gather_library_tracks = lambda: []
        self.app._recompute_capacity()
        self.assertNotIn("over capacity", self.app._capacity_var.get())
        self.assertEqual(self.app._capacity_label.cget("fg"),
                         self.app.t["fg_dim"])

    def test_unsized_playlists_are_announced(self):
        self.app._ipod_root_var.set(os.path.abspath(os.sep))
        yes = tk.BooleanVar(value=True)
        self.app._playlist_vars = {"9": (yes, {"id": "9", "title": "P"})}
        self.app._playlist_track_cache = {}
        self.app._recompute_capacity()
        self.assertIn("sizing playlists", self.app._capacity_var.get())

    def test_the_bar_survives_a_theme_toggle(self):
        self.app._ipod_root_var.set(os.path.abspath(os.sep))
        self.app._recompute_capacity()
        self.app._toggle_theme()
        self.app.root.update()
        self.assertTrue(hasattr(self.app, "_capacity_bar"))
        self.app._recompute_capacity()
        self.assertIn("free of", self.app._capacity_var.get())


PRECHECK_ARTISTS = [{"title": "Radiohead", "key": "/k/rh", "rating_key": "1"},
                    {"title": "Portishead", "key": "/k/pt", "rating_key": "2"}]
PRECHECK_ALBUMS = {
    "/k/rh": [{"title": "Kid A", "key": "/a/kida", "rating_key": "1",
               "year": ""},
              {"title": "Amnesiac", "key": "/a/amn", "rating_key": "2",
               "year": ""}],
    "/k/pt": [{"title": "Dummy", "key": "/a/dum", "rating_key": "3",
               "year": ""}],
}


def _pt(title, album, filename, artist="Radiohead"):
    return {"title": title, "artist": artist, "album": album,
            "duration_ms": 1, "part_key": "/p/%s/%s" % (album, filename),
            "filename": filename, "container": "flac", "size": 4000,
            "rating_key": "%s/%s" % (album, filename)}


PRECHECK_TRACKS = {
    "/a/kida": [_pt("Everything", "Kid A", "01 Everything.flac"),
                _pt("Kid A", "Kid A", "02 Kid A.flac")],
    "/a/amn": [_pt("Packt", "Amnesiac", "01 Packt.flac"),
               _pt("Pyramid", "Amnesiac", "02 Pyramid.flac")],
    "/a/dum": [_pt("Roads", "Dummy", "01 Roads.flac", "Portishead")],
}


class PrecheckFixture:
    """A device holding Kid A, half of Amnesiac and a Workout.m3u,
    connected to a library that also has Portishead."""

    # The tracks Plex reports for the Workout playlist.
    playlist_tracks = ()
    # Whether the Library tab is open when the connection lands.
    open_library = True
    # Whether the iPod is already selected when the connection lands.
    ipod_at_connect = True

    def setUp(self):
        import shutil, tempfile
        self.p2i = app_module()
        self._cfg = TempAppDir(self.p2i)
        self._cfg.__enter__()
        self.addCleanup(lambda: self._cfg.__exit__(None, None, None))

        # Kid A complete, Amnesiac half, Portishead absent.
        self.ipod = tempfile.mkdtemp(prefix="plex2ipod-precheck-")
        self.addCleanup(lambda: shutil.rmtree(self.ipod, ignore_errors=True))
        music = os.path.join(self.ipod, "Music")
        for album, names in (("Kid A", ["01 Everything.flac",
                                        "02 Kid A.flac"]),
                             ("Amnesiac", ["01 Packt.flac"])):
            folder = os.path.join(music, "Radiohead", album)
            os.makedirs(folder)
            for name in names:
                with open(os.path.join(folder, name), "wb") as fh:
                    fh.write(b"\0" * 4000)
        os.makedirs(os.path.join(self.ipod, "Playlists"))
        with open(os.path.join(self.ipod, "Playlists", "Workout.m3u"),
                  "w") as fh:
            fh.write("#EXTM3U\n")

        self.stub = StubPlex(tracks=self.playlist_tracks,
                             playlists=PLAYLISTS, artists=PRECHECK_ARTISTS,
                             albums=PRECHECK_ALBUMS,
                             album_tracks=PRECHECK_TRACKS)
        self._real = self.p2i.app.PlexClient
        self.p2i.app.PlexClient = lambda *a, **k: self.stub
        self.addCleanup(self._restore)

        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        if self.ipod_at_connect:
            self.app._ipod_root_var.set(self.ipod)
        self.app.root.update()
        self.addCleanup(lambda: destroy_tk(self.app.root))
        self._connect()

    def _restore(self):
        self.p2i.app.PlexClient = self._real

    def _connect(self):
        app = self.app

        def step():
            app.plex = self.stub
            if self.open_library:
                app._select_tab(1)
            app._on_connected(PLAYLISTS, "3")
            app.root.after(2500, app.root.quit)

        app.root.after(100, step)
        app.root.mainloop()

    def pump(self, ms=2500):
        """Run the mainloop long enough for worker callbacks to land."""
        self.app.root.after(ms, self.app.root.quit)
        self.app.root.mainloop()

    def row(self, label, parent="", wait_ms=5000):
        """The row whose text contains `label`. Loads land from worker
        threads, so on a busy machine a row can still be on its way: keep
        the event loop running for up to `wait_ms` before giving up."""
        for _ in range(max(wait_ms // 100, 1)):
            for iid in self.app._tree.get_children(parent):
                if label in self.app._tree.item(iid, "text"):
                    return iid
            self.pump(100)
        return None

    def mark(self, iid):
        return {True: "☑", False: "☐",
                "partial": "☒"}[self.app._row_mark(iid)]


@requires_tk
class PrecheckTests(PrecheckFixture, unittest.TestCase):
    """On connect the tree should already show what is on the device:
    fully-synced albums ticked, partly-synced ones half-ticked, and
    artists that are not there left alone and never loaded."""

    def test_a_fully_synced_album_is_ticked(self):
        album = self.row("Kid A", self.row("Radiohead"))
        self.assertEqual(self.mark(album), "☑")

    def test_a_partly_synced_album_is_half_ticked(self):
        album = self.row("Amnesiac", self.row("Radiohead"))
        self.assertEqual(self.mark(album), "☒")

    def test_the_artist_reflects_its_albums(self):
        self.assertEqual(self.mark(self.row("Radiohead")), "☒")

    def test_present_tracks_are_ticked_and_absent_ones_are_not(self):
        album = self.row("Amnesiac", self.row("Radiohead"))
        marks = {self.app._tree.item(t, "text").strip(): self.mark(t)
                 for t in self.app._tree.get_children(album)}
        self.assertEqual(marks, {"Packt": "☑", "Pyramid": "☐"})

    def test_an_artist_not_on_the_device_is_untouched(self):
        portishead = self.row("Portishead")
        self.assertEqual(self.mark(portishead), "☐")

    def test_an_artist_not_on_the_device_is_not_loaded(self):
        # It must not cost a Plex round trip just to leave it alone.
        portishead = self.row("Portishead")
        children = self.app._tree.get_children(portishead)
        self.assertEqual(
            [self.app._tree.item(c, "text") for c in children], ["Loading..."])

    def test_the_baseline_is_exactly_what_is_on_the_device(self):
        self.assertEqual(sorted(self.app._baseline_paths), [
            "radiohead/amnesiac/01 packt.flac",
            "radiohead/kid a/01 everything.flac",
            "radiohead/kid a/02 kid a.flac"])

    def test_a_playlist_on_the_device_is_ticked(self):
        var, _pl = self.app._playlist_vars["1"]
        self.assertTrue(var.get())
        self.assertIn("1", self.app._baseline_playlists)

    def test_gathering_returns_each_track_once(self):
        gathered = self.app._gather_library_tracks()
        names = sorted(t["filename"] for t in gathered)
        self.assertEqual(names, ["01 Everything.flac", "01 Packt.flac",
                                 "02 Kid A.flac"])

    def test_nothing_is_queued_for_deletion_before_the_user_unticks(self):
        self.assertEqual(self.app._pending_deletions(), ([], []))

    def test_unticking_an_album_queues_its_tracks(self):
        album = self.row("Kid A", self.row("Radiohead"))
        self.app._set_checked(album, False)
        tracks, _playlists = self.app._pending_deletions()
        self.assertEqual(sorted(os.path.basename(p) for p in tracks),
                         ["01 Everything.flac", "02 Kid A.flac"])

    def test_unticking_the_artist_queues_everything_it_had(self):
        self.app._set_checked(self.row("Radiohead"), False)
        tracks, _playlists = self.app._pending_deletions()
        self.assertEqual(len(tracks), 3)

    def test_ticking_a_missing_track_does_not_queue_a_deletion(self):
        album = self.row("Amnesiac", self.row("Radiohead"))
        pyramid = self.row("Pyramid", album)
        self.app._set_checked(pyramid, True)
        self.assertEqual(self.app._pending_deletions(), ([], []))

    def test_precheck_runs_only_once(self):
        before = sorted(self.app._baseline_paths)
        self.app._maybe_precheck()
        self.assertEqual(sorted(self.app._baseline_paths), before)

    def test_the_marks_survive_a_theme_toggle(self):
        self.app._toggle_theme()
        self.app.root.update()
        self.assertEqual(self.mark(self.row("Radiohead")), "☒")
        album = self.row("Kid A", self.row("Radiohead"))
        self.assertEqual(self.mark(album), "☑")


WORKOUT_TRACKS = [PRECHECK_TRACKS["/a/kida"][0],     # 01 Everything
                  PRECHECK_TRACKS["/a/amn"][0]]      # 01 Packt


@requires_tk
class PlaylistUntickTests(PrecheckFixture, unittest.TestCase):
    """Un-ticking a playlist that is on the device removes its music, not
    just its .m3u: its tracks are un-ticked in the library as well."""

    playlist_tracks = WORKOUT_TRACKS

    def untick_workout(self):
        self.app._playlist_vars["1"][0].set(False)

    def track(self, album, title):
        return self.row(title, self.row(album, self.row("Radiohead")))

    def queued(self):
        tracks, playlists = self.app._pending_deletions()
        return (sorted(os.path.basename(p) for p in tracks),
                [os.path.basename(p) for p in playlists])

    def test_the_playlist_tracks_are_unticked_in_the_library(self):
        self.untick_workout()
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☐")
        self.assertEqual(self.mark(self.track("Amnesiac", "Packt")), "☐")

    def test_tracks_outside_the_playlist_stay_ticked(self):
        self.untick_workout()
        self.assertEqual(self.mark(self.track("Kid A", "Kid A")), "☑")
        self.assertEqual(self.mark(self.row("Kid A", self.row("Radiohead"))),
                         "☒")

    def test_its_tracks_and_its_m3u_are_queued_for_deletion(self):
        self.untick_workout()
        self.assertEqual(self.queued(),
                         (["01 Everything.flac", "01 Packt.flac"],
                          ["Workout.m3u"]))

    def test_retick_in_the_library_to_keep_a_track(self):
        self.untick_workout()
        self.app._set_checked(self.track("Kid A", "Everything"), True)
        self.assertEqual(self.queued()[0], ["01 Packt.flac"])

    def test_reticking_the_playlist_queues_nothing(self):
        self.untick_workout()
        self.app._playlist_vars["1"][0].set(True)
        self.assertEqual(self.queued(), ([], []))

    def test_rewriting_an_unticked_var_does_not_cascade(self):
        # "Select none", or a theme rebuild, writes False to playlists that
        # were never ticked; that must not touch the library.
        self.untick_workout()
        self.app._set_checked(self.track("Kid A", "Everything"), True)
        self.app._pl_deselect_all()
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☑")

    def test_sync_removes_the_files_from_the_device(self):
        from unittest import mock
        self.untick_workout()
        music = os.path.join(self.ipod, "Music", "Radiohead")
        with mock.patch.object(self.p2i.app.messagebox, "askyesno",
                               return_value=True):
            self.app._on_sync()
            self.pump(4000)
        self.assertFalse(self.app._syncing)
        on_device = sorted(
            os.path.relpath(os.path.join(d, f), music).replace(os.sep, "/")
            for d, _dirs, files in os.walk(music) for f in files)
        self.assertEqual(on_device, ["Kid A/02 Kid A.flac"])
        self.assertFalse(os.path.exists(
            os.path.join(self.ipod, "Playlists", "Workout.m3u")))


@requires_tk
class PlaylistOnlyUntickTests(PrecheckFixture, unittest.TestCase):
    """The same, for someone who never opens the Library tab."""

    playlist_tracks = WORKOUT_TRACKS
    open_library = False

    def test_its_tracks_are_queued_without_the_library_loaded(self):
        self.app._playlist_vars["1"][0].set(False)
        tracks, playlists = self.app._pending_deletions()
        self.assertEqual(sorted(os.path.basename(p) for p in tracks),
                         ["01 Everything.flac", "01 Packt.flac"])
        self.assertEqual([os.path.basename(p) for p in playlists],
                         ["Workout.m3u"])

    def test_opening_the_library_later_does_not_retick_them(self):
        self.app._playlist_vars["1"][0].set(False)
        self.app._select_tab(1)
        self.pump()
        kid_a = self.row("Kid A", self.row("Radiohead"))
        self.assertEqual(self.mark(self.row("Everything", kid_a)), "☐")
        self.assertEqual(self.mark(self.row("Kid A", kid_a)), "☑")
        self.assertEqual(
            sorted(os.path.basename(p)
                   for p in self.app._pending_deletions()[0]),
            ["01 Everything.flac", "01 Packt.flac"])


@requires_tk
class LateIpodTests(PrecheckFixture, unittest.TestCase):
    """The iPod turns up after connecting to Plex: plugged in later, or
    mounted late at the path saved from last time. What is on it must
    still show up ticked."""

    ipod_at_connect = False
    open_library = False

    def attach(self):
        # What the heartbeat sees once the saved path becomes valid.
        self.app._ipod_root_var.set(self.ipod)
        self.app._poll_ipod()
        self.pump(1500)

    def test_nothing_is_ticked_before_the_ipod_appears(self):
        self.assertFalse(self.app._playlist_vars["1"][0].get())

    def test_its_playlists_are_ticked_when_it_appears(self):
        self.attach()
        self.assertTrue(self.app._playlist_vars["1"][0].get())
        self.assertIn("1", self.app._baseline_playlists)

    def test_its_music_is_ticked_when_the_library_opens_later(self):
        self.attach()
        self.app._select_tab(1)
        self.pump()
        self.assertEqual(self.mark(self.row("Radiohead")), "☒")
        self.assertEqual(self.mark(self.row("Kid A", self.row("Radiohead"))),
                         "☑")

    def test_its_music_is_ticked_with_the_library_already_open(self):
        self.app._select_tab(1)
        self.pump()
        self.app._set_checked(self.row("Radiohead"), False)  # loads nothing
        self.attach()
        self.pump()
        self.assertEqual(self.mark(self.row("Kid A", self.row("Radiohead"))),
                         "☑")

    def test_already_loaded_artists_are_ticked_too(self):
        # Library open and Radiohead expanded before the iPod appears: its
        # rows are loaded, so the pre-check must not wait for a lazy load
        # that will never come.
        self.app._select_tab(1)
        self.pump()
        radiohead = self.row("Radiohead")
        self.app._trigger_lazy_load(radiohead)
        self.pump()
        for album in self.app._tree.get_children(radiohead):
            self.app._trigger_lazy_load(album)
        self.pump()
        self.attach()
        self.pump()
        self.assertEqual(self.mark(self.row("Kid A", radiohead)), "☑")
        self.assertEqual(len(self.app._baseline_paths), 3)

    def test_a_different_device_replaces_the_baseline(self):
        self.attach()
        self.assertIn("1", self.app._baseline_playlists)
        import shutil, tempfile
        other = tempfile.mkdtemp(prefix="plex2ipod-other-")
        self.addCleanup(shutil.rmtree, other, True)
        os.makedirs(os.path.join(other, "Music"))
        self.app._ipod_root_var.set(other)
        self.app._poll_ipod()
        self.pump(1500)
        self.assertEqual(self.app._baseline_playlists, set())
        self.assertEqual(self.app._baseline_paths, set())


@requires_tk
class SignedInStateTests(RealAppFixture, unittest.TestCase):
    """A saved sign-in connects by itself at startup and says so, so the
    Sign in button is never needed twice."""

    def setUp(self):
        super().setUp()
        self._account = self.p2i.app.plex_account_name
        self.p2i.app.plex_account_name = lambda cid, token: "grayson"
        self.addCleanup(setattr, self.p2i.app, "plex_account_name",
                        self._account)

    def save_sign_in(self, token="tok"):
        import json
        with open(os.path.join(self._cfg.dir, "config.json"), "w") as fh:
            json.dump({"plex_url": "http://127.0.0.1:32400",
                       "plex_token": token}, fh)

    def settle(self, ms=1500):
        self.run_steps([(ms, lambda a: None)])

    def test_a_saved_sign_in_connects_at_startup(self):
        self.save_sign_in()
        app = self.start_app()
        self.settle()
        self.assertIsNotNone(app.plex)
        self.assertEqual(app._status_var.get(),
                         "✓ Signed in as grayson  •  Connected to "
                         "Test Server  •  1 playlists")

    def test_the_sign_in_button_offers_to_switch_account(self):
        self.save_sign_in()
        app = self.start_app()
        self.settle()
        self.assertEqual(app._signin_btn._text, "Switch account")

    def test_it_survives_a_theme_toggle(self):
        self.save_sign_in()
        app = self.start_app()
        self.settle()
        app._toggle_theme()
        app.root.update()
        self.assertEqual(app._signin_btn._text, "Switch account")
        self.assertIn("Signed in as grayson", app._status_var.get())

    def test_without_a_sign_in_it_says_what_to_do(self):
        self.save_sign_in(token="")
        app = self.start_app()
        self.settle(600)
        self.assertIsNone(app.plex)
        self.assertIn("Not signed in", app._status_var.get())
        self.assertEqual(app._signin_btn._text, "Sign in to Plex")


@requires_tk
class SettingsCardFitTests(RealAppFixture, unittest.TestCase):
    """Nothing in the settings card is cut off: its height follows its
    content instead of a guess measured against Windows fonts."""

    def assert_fully_visible(self, app):
        card = app._settings_card
        inner = card.inner
        self.assertGreaterEqual(card.winfo_height(),
                                inner.winfo_reqheight() + 2 * card.pad)
        for widget in (app._connect_btn, app._status_label, app._signin_btn):
            bottom = (widget.winfo_rooty() + widget.winfo_height()
                      - inner.winfo_rooty())
            self.assertLessEqual(bottom, inner.winfo_height(),
                                 f"{widget} is cut off")

    def test_at_the_default_size(self):
        app = self.start_app()
        for _ in range(5):
            app.root.update()
        self.assert_fully_visible(app)

    def test_at_the_minimum_size(self):
        app = self.start_app()
        app.root.geometry("750x550" + OFFSCREEN)
        for _ in range(5):
            app.root.update()
        self.assert_fully_visible(app)


@requires_tk
class LibrarySizeTests(PrecheckFixture, unittest.TestCase):
    """Radiohead has two albums of two 4000-byte tracks, Portishead one
    track; one track is made bigger here."""

    def setUp(self):
        original = PRECHECK_TRACKS["/a/amn"]
        self.addCleanup(PRECHECK_TRACKS.__setitem__, "/a/amn", original)
        PRECHECK_TRACKS["/a/amn"] = [original[0],
                                     dict(original[1], size=9000)]
        super().setUp()

    def names(self, parent=""):
        return [self.app._tree.item(i, "text").strip()
                for i in self.app._tree.get_children(parent)]

    def size(self, iid):
        return self.app._tree.set(iid, "size")

    def test_every_level_shows_its_size(self):
        artist = self.row("Radiohead")
        album = self.row("Amnesiac", artist)
        self.assertEqual(self.size(artist), "20.5 KB")
        self.assertEqual(self.size(album), "12.7 KB")
        self.assertEqual(self.size(self.row("Pyramid", album)), "8.8 KB")
        # Never opened, still sized.
        self.assertEqual(self.size(self.row("Portishead")), "3.9 KB")

    def test_sorting_by_size_and_back(self):
        artist = self.row("Radiohead")
        album = self.row("Amnesiac", artist)
        self.assertEqual(self.names(), ["Portishead", "Radiohead"])
        self.app._on_sort_library("size")
        self.assertEqual(self.names(), ["Radiohead", "Portishead"])
        self.assertEqual(self.names(artist), ["Amnesiac", "Kid A"])
        self.assertEqual(self.names(album), ["Pyramid", "Packt"])
        self.assertIn("\u25bc", self.app._tree.heading("size", "text"))
        self.app._on_sort_library("size")
        self.assertEqual(self.names(), ["Portishead", "Radiohead"])
        self.assertEqual(self.names(artist), ["Kid A", "Amnesiac"])
        self.app._on_sort_library("name")
        self.assertEqual(self.names(artist), ["Amnesiac", "Kid A"])
        self.assertEqual(self.names(album), ["Packt", "Pyramid"])

    def test_sorting_keeps_the_ticks(self):
        self.app._on_sort_library("size")
        album = self.row("Amnesiac", self.row("Radiohead"))
        self.assertEqual(self.mark(self.row("Packt", album)), "☑")
        self.assertEqual(self.mark(self.row("Pyramid", album)), "☐")
        self.assertEqual(self.app._pending_deletions(), ([], []))

    def test_the_order_and_sizes_survive_a_theme_change(self):
        self.app._on_sort_library("size")
        self.app._toggle_theme()
        self.assertEqual(self.names(), ["Radiohead", "Portishead"])
        self.assertEqual(self.size(self.row("Radiohead")), "20.5 KB")
        self.assertIn("\u25bc", self.app._tree.heading("size", "text"))

    def test_a_track_gone_from_the_server_is_no_unsynced_change(self):
        # Pyramid is the one track of Amnesiac not on the iPod.
        album = self.row("Amnesiac", self.row("Radiohead"))
        pyramid = self.row("Pyramid", album)
        self.app._tree_data[pyramid]["data"]["missing"] = True
        self.assertEqual(self.app._library_removals(), [])
        self.app._toggle_row(album)     # half-ticked: un-ticks it
        self.app._toggle_row(album)
        self.assertEqual(self.app._library_additions(), {})

    def test_a_failed_read_is_retried_from_the_heading(self):
        self.app._plex_sizes = {}
        self.app._sizes_token = token = object()
        self.app._set_sizes(None, token, OSError("timed out"))
        self.assertEqual(self.app._plex_sizes, {})
        self.app._on_sort_library("size")
        self.pump(500)
        self.assertEqual(self.names(), ["Radiohead", "Portishead"])


@requires_tk
class SavedTicksTests(PrecheckFixture, unittest.TestCase):
    """Changes to the ticks are written to selection.json the moment they
    are made, and a restart applies them on top of what the iPod holds."""

    def selection_path(self):
        return os.path.join(self._cfg.dir, "selection.json")

    def saved(self):
        self.pump(800)          # past the save debounce
        with open(self.selection_path(), encoding="utf-8") as fh:
            return json.load(fh)

    def write_saved(self, data):
        with open(self.selection_path(), "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def restart(self):
        """Close the app and open it again on the same device."""
        self.pump(800)
        destroy_tk(self.app.root)
        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        self.app._ipod_root_var.set(self.ipod)
        self.app.root.update()
        self.addCleanup(lambda app=self.app: destroy_tk(app.root))
        self._connect()
        self.pump()

    def track(self, album, title):
        return self.row(title, self.row(album, self.row("Radiohead")))

    def queued(self):
        tracks, playlists = self.app._pending_deletions()
        return (sorted(os.path.basename(p) for p in tracks),
                [os.path.basename(p) for p in playlists])

    def test_a_click_is_saved_straight_away(self):
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.app._toggle_row(self.track("Amnesiac", "Pyramid"))
        saved = self.saved()
        self.assertEqual(saved["playlists"], {"add": [], "remove": []})
        self.assertEqual(saved["library"], {
            "add": {"1": {"2": True}},       # Amnesiac, now complete
            "remove": ["Kid A/01 Everything.flac"]})

    def test_only_changes_are_saved(self):
        # Ticking something already on the iPod is no change at all.
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.assertEqual(self.saved()["library"], {"add": {}, "remove": []})

    def test_a_whole_artist_is_saved_as_one_entry(self):
        self.app._toggle_row(self.row("Portishead"))
        self.assertIs(self.saved()["library"]["add"]["2"], True)

    def test_unticking_a_track_shows_its_album_as_partial(self):
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.assertEqual(self.mark(self.row("Kid A", self.row("Radiohead"))),
                         "☒")

    def test_ticks_come_back_after_a_restart(self):
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.app._toggle_row(self.row("Portishead"))
        self.restart()
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☐")
        self.assertEqual(self.mark(self.track("Kid A", "Kid A")), "☑")
        self.assertEqual(self.mark(self.track("Amnesiac", "Packt")), "☑")
        self.assertEqual(self.mark(self.track("Amnesiac", "Pyramid")), "☐")
        self.assertEqual(self.mark(self.row("Portishead")), "☑")
        self.assertIn("Roads", [
            t["title"] for t in self.app._gather_library_tracks()])

    def test_a_saved_untick_beats_what_is_on_the_ipod(self):
        self.app._toggle_row(self.row("Kid A", self.row("Radiohead")))
        self.restart()
        self.assertEqual(self.mark(self.row("Kid A", self.row("Radiohead"))),
                         "☐")
        # Still on the device, so the next sync removes it, as it would
        # have before the restart.
        self.assertEqual(self.queued()[0],
                         ["01 Everything.flac", "02 Kid A.flac"])

    def test_a_saved_playlist_untick_beats_the_ipod(self):
        self.app._playlist_vars["1"][0].set(False)
        self.restart()
        self.assertFalse(self.app._playlist_vars["1"][0].get())
        self.assertEqual(self.queued()[1], ["Workout.m3u"])

    def test_restoring_does_not_unmark_the_playlist_tracks(self):
        # Putting a saved un-tick back is not the user un-ticking it now,
        # so it must not cascade into the library a second time.
        self.app._playlist_vars["1"][0].set(False)
        self.restart()
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☑")

    def test_what_is_on_the_ipod_is_ticked_after_a_restart(self):
        self.app._toggle_row(self.row("Portishead"))
        self.restart()
        self.assertEqual(self.mark(self.row("Kid A", self.row("Radiohead"))),
                         "☑")
        self.assertEqual(self.mark(self.track("Amnesiac", "Packt")), "☑")
        self.assertTrue(self.app._playlist_vars["1"][0].get())
        self.assertEqual(self.queued(), ([], []))

    def test_a_file_from_the_older_version_is_ignored(self):
        # It held the whole selection: "library": {} meant nothing ticked,
        # and once saved it hid everything on the iPod at every start.
        self.write_saved({"playlists": [], "library": {}})
        self.restart()
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☑")
        self.assertTrue(self.app._playlist_vars["1"][0].get())
        self.assertEqual(self.queued(), ([], []))

    def test_changes_for_a_different_ipod_are_not_applied(self):
        self.write_saved({"version": 2, "ipod": "OTHER-IPOD",
                          "playlists": {"add": [], "remove": ["1"]},
                          "library": {"add": {"2": True},
                                      "remove": ["Kid A/01 Everything.flac"]}})
        from unittest import mock
        with mock.patch.object(self.p2i.app, "volume_id",
                               return_value="THIS-IPOD"):
            self.restart()
            self.assertEqual(self.mark(self.track("Kid A", "Everything")),
                             "☑")
            self.assertEqual(self.mark(self.row("Portishead")), "☐")
            self.assertTrue(self.app._playlist_vars["1"][0].get())
            self.assertEqual(self.queued(), ([], []))
            # The next save is for this iPod.
            self.app._toggle_row(self.track("Kid A", "Kid A"))
            saved = self.saved()
        self.assertEqual(saved["ipod"], "THIS-IPOD")
        self.assertEqual(saved["library"],
                         {"add": {}, "remove": ["Kid A/02 Kid A.flac"]})

    def test_changes_for_this_ipod_are_applied(self):
        self.write_saved({"version": 2, "ipod": "THIS-IPOD",
                          "library": {"add": {"2": True},
                                      "remove": ["Kid A/01 Everything.flac"]}})
        from unittest import mock
        with mock.patch.object(self.p2i.app, "volume_id",
                               return_value="THIS-IPOD"):
            self.restart()
            self.assertEqual(self.mark(self.track("Kid A", "Everything")),
                             "☐")
            self.assertEqual(self.mark(self.row("Portishead")), "☑")
            self.assertEqual(self.saved()["ipod"], "THIS-IPOD")

    def test_a_sync_leaves_no_changes_saved(self):
        from unittest import mock
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.assertEqual(self.saved()["library"]["remove"],
                         ["Kid A/01 Everything.flac"])
        with mock.patch.object(self.p2i.app.messagebox, "askyesno",
                               return_value=True):
            self.app._on_sync()
            self.pump(4000)
        self.assertFalse(self.app._syncing)
        self.assertEqual(self.saved()["library"], {"add": {}, "remove": []})
        self.assertEqual(self.queued(), ([], []))

    def test_music_removed_outside_a_sync_is_unticked(self):
        # Deleted from the Manage tab, say: ticked, it would be copied
        # straight back by the next sync.
        os.remove(os.path.join(self.ipod, "Music", "Radiohead", "Kid A",
                               "01 Everything.flac"))
        self.app._maybe_refresh_ipod_index(force=True)
        self.pump(1500)
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☐")
        self.assertEqual(self.mark(self.track("Kid A", "Kid A")), "☑")
        self.assertEqual(self.saved()["library"], {"add": {}, "remove": []})

    def reset(self, answer=True):
        from unittest import mock
        with mock.patch.object(self.p2i.app.messagebox, "askyesno",
                               return_value=answer):
            self.app._on_reset_ticks()

    def assert_matches_ipod(self):
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☑")
        self.assertEqual(self.mark(self.track("Kid A", "Kid A")), "☑")
        self.assertEqual(self.mark(self.track("Amnesiac", "Packt")), "☑")
        self.assertEqual(self.mark(self.track("Amnesiac", "Pyramid")), "☐")
        self.assertEqual(self.mark(self.row("Radiohead")), "☒")
        self.assertEqual(self.mark(self.row("Portishead")), "☐")
        self.assertTrue(self.app._playlist_vars["1"][0].get())
        self.assertEqual(self.queued(), ([], []))

    def make_changes(self):
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.app._toggle_row(self.track("Amnesiac", "Pyramid"))
        self.app._toggle_row(self.row("Portishead"))
        self.app._playlist_vars["1"][0].set(False)

    def test_reset_ticks_exactly_what_is_on_the_ipod(self):
        self.make_changes()
        self.pump(800)
        self.reset()
        self.pump(1500)
        self.assert_matches_ipod()
        saved = self.saved()
        self.assertEqual(saved["library"], {"add": {}, "remove": []})
        self.assertEqual(saved["playlists"], {"add": [], "remove": []})
        self.restart()
        self.assert_matches_ipod()

    def test_reset_beats_changes_still_loading(self):
        # Portishead's albums and the playlist's tracks are still on their
        # way when the reset lands.
        self.make_changes()
        self.reset()
        self.pump(2500)
        self.assert_matches_ipod()

    def test_reset_after_deselect_all(self):
        self.app._lib_deselect_all()
        self.app._pl_deselect_all()
        self.reset()
        self.pump(1500)
        self.assert_matches_ipod()

    def test_declining_the_reset_keeps_the_changes(self):
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.reset(answer=False)
        self.pump(1500)
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☐")

    def test_a_reset_that_cannot_read_the_ipod_changes_nothing(self):
        from unittest import mock
        self.app._toggle_row(self.track("Kid A", "Everything"))
        before = self.saved()
        with mock.patch.object(self.app, "_ipod_index_worker",
                               lambda root: None):
            self.reset()
        self.app._ipod_read_failed(self.ipod, OSError("I/O error"))
        self.assertFalse(self.app._reset_requested)
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☐")
        self.assertEqual(self.mark(self.track("Kid A", "Kid A")), "☑")
        self.assertEqual(self.saved(), before)

    def test_an_unreadable_ipod_ticks_and_saves_nothing(self):
        self.app._toggle_row(self.row("Portishead"))
        before = self.saved()
        self.app._ipod_read_failed(self.ipod, OSError("I/O error"))
        self.app._toggle_row(self.track("Kid A", "Everything"))
        self.pump(800)
        self.assertEqual(self.saved(), before)
        self.assertIn("Could not read the iPod", "\n".join(
            self.app._log_history))

    def test_ticks_saved_for_another_library_are_ignored(self):
        self.write_saved({"version": 2,
                          "library": {"add": {"999": True}, "remove": []}})
        self.restart()
        # Back to what the iPod holds, not "nothing ticked".
        self.assertEqual(self.mark(self.track("Kid A", "Everything")), "☑")
        self.assertEqual(self.queued(), ([], []))

    def test_the_library_loads_without_opening_its_tab(self):
        self.app._toggle_row(self.row("Portishead"))
        self.pump(800)
        destroy_tk(self.app.root)
        self.app = self.p2i.App()
        self.app.root.geometry("900x700" + OFFSCREEN)
        self.app._ipod_root_var.set(self.ipod)
        self.app.root.update()
        self.addCleanup(lambda app=self.app: destroy_tk(app.root))
        self.open_library = False
        self._connect()
        self.pump()
        self.assertIn("Roads", [
            t["title"] for t in self.app._gather_library_tracks()])


@requires_tk
class SavedTicksBeforeTheIpodTests(PrecheckFixture, unittest.TestCase):
    """Ticks made before the iPod is plugged in are saved once it has been
    read: changes can only be worked out against what it holds."""

    ipod_at_connect = False

    def selection(self):
        path = os.path.join(self._cfg.dir, "selection.json")
        if not os.path.exists(path):
            return {}
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)

    def attach(self):
        self.app._ipod_root_var.set(self.ipod)
        self.app._poll_ipod()
        self.pump(2500)

    def test_nothing_is_saved_without_the_ipod(self):
        self.app._toggle_row(self.row("Portishead"))
        self.app._playlist_vars["1"][0].set(False)
        self.pump(1500)
        self.assertEqual(self.selection(), {})

    def test_they_are_saved_with_the_ipod_contents_once_it_appears(self):
        self.app._toggle_row(self.row("Portishead"))
        self.pump(800)
        self.attach()
        saved = self.selection()
        self.assertEqual(saved["playlists"], {"add": [], "remove": []})
        self.assertEqual(saved["library"], {"add": {"2": True}, "remove": []})

