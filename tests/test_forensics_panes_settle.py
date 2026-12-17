"""The Forensics tab settles: with recovered records shown, the panes stop resizing at once
(setting the sashes re-wraps the record panel, which once re-laid the pane and set the
sashes again, ~25 times a second, redrawing the records grid without end)."""
import tests.helpers  # noqa: F401 - the src path
from tests.fixtures import make_fixtures as mf
from tests.test_review_ui import AppCase


class ForensicsPanesSettleTest(AppCase):
    def test_no_resize_loop_at_idle(self):
        path = mf.wal_states(self.tmp)

        def scenario():
            app = self.app
            app.state("normal")
            app.geometry("1200x750+-4000+0")    # the size the loop showed at
            self.pump(lambda: False, 0.5)
            app._open_db(path, wait=True)
            fx = app._forensics
            self.pump(lambda: fx._scanned, 40)  # the recovery that starts by itself
            app._nb.select(fx)
            self.pump(lambda: not fx._busy, 30)
            self.pump(lambda: False, 1.0)
            g = fx.carve_grid
            count = [0]
            g._cv.bind("<Configure>", lambda e: count.__setitem__(0, count[0] + 1), add="+")
            before = sum(g.frames.values())
            # the event loop for 2 s (a loop of resizes never lets update() return: the
            # nested mainloop with a timed quit measures it instead of hanging)
            app.after(2000, app.quit)
            app.mainloop()
            self.assertLessEqual(count[0], 2, "the records grid kept resizing at idle")
            self.assertLessEqual(sum(g.frames.values()) - before, 4,
                                 "the records grid kept redrawing at idle")
        self.run_app(scenario)


class TablesListByWidthTest(AppCase):
    def test_the_tables_list_hides_on_a_narrow_window_and_its_button_brings_it_back(self):
        path = mf.wal_states(self.tmp)

        def scenario():
            app = self.app
            app.state("normal")
            app.geometry("1200x750+-4000+0")
            fx = app._forensics
            fx.AUTO_DELAY_MS = 50
            app._open_db(path, wait=True)
            self.pump(lambda: fx._scanned and not fx._busy, 60)
            app._nb.select(fx)
            self.pump(lambda: False, 1.0)
            pane = fx._carve_pane
            self.assertLess(pane.winfo_width(), fx.TABLES_LIST_MIN_W)
            self.assertFalse(fx._tables_shown)
            self.assertEqual(len(pane.panes()), 2)
            self.assertIn("Tables", fx._tables_btn.cget("text"))
            wide = fx.carve_grid.winfo_width()
            fx._toggle_tables()                 # shown by choice, also on this width
            self.pump(lambda: False, 0.5)
            self.assertTrue(fx._tables_shown)
            self.assertEqual(len(pane.panes()), 3)
            self.assertLess(fx.carve_grid.winfo_width(), wide)
            self.assertTrue(fx.carve_overview.winfo_ismapped())
            fx._toggle_tables()
            self.pump(lambda: False, 0.5)
            self.assertEqual(len(pane.panes()), 2)
            # with no choice made the width decides: shown from TABLES_LIST_MIN_W on. The rule
            # is given the width (a small screen - a CI runner's - cannot hold a window that
            # wide, so resizing the window would test the screen, not the rule)
            fx._tables_choice = None
            fx._place_carve_panes(fx.TABLES_LIST_MIN_W + 200)
            self.pump(lambda: False, 0.5)
            self.assertTrue(fx._tables_shown)
            self.assertEqual(len(pane.panes()), 3)
            fx._place_carve_panes(fx.TABLES_LIST_MIN_W - 100)
            self.pump(lambda: False, 0.5)
            self.assertFalse(fx._tables_shown)
            self.assertEqual(len(pane.panes()), 2)
        self.run_app(scenario)


class HiddenTabSettlesTest(AppCase):
    """While the Forensics tab is not the one shown, its record panel never re-wraps: a tab
    that is not shown is sized by what its contents ask for, and a label that wraps to the
    width it was given asks for a width that follows from that wrap - the panel then flipped
    between a wide and a narrow layout (654, 276, 504, 254 ... px), each flip re-laying the
    panes and redrawing the records grid. Here it settled after 18 flips; on a 1024-pixel
    screen it never did, and the window stopped answering after a recovery."""

    def test_no_rewrapping_while_hidden_and_wrapped_once_shown(self):
        from tkinter import ttk
        from tests.test_forensics_compare import HideValuesStillLiveTest
        from engine import limits
        self.addCleanup(limits.reset)
        limits.load({"limits": {"live_hash_rows": 10}})     # a long status line, as there
        self.tmp_holder = self
        path = HideValuesStillLiveTest.make(self)
        app = self.app
        fx = app._forensics
        calls = {}
        real = ttk.Label.configure

        def spy(label, cnf=None, **kw):
            if "wraplength" in kw:
                calls.setdefault(str(label), []).append(kw["wraplength"])
            return real(label, cnf, **kw)
        ttk.Label.configure = spy
        self.addCleanup(setattr, ttk.Label, "configure", real)

        def scenario():
            fx.AUTO_DELAY_MS = 50
            app._open_db(path, wait=True)
            self.assertNotEqual(app._nb.select(), str(fx))          # another tab is shown
            self.assertTrue(self.pump(lambda: fx._scanned and not fx._busy, 120))
            self.pump(lambda: False, 1.0)
            panel = [fx.rec_title, fx.rec_where, fx.rec_note, fx.rec_diff]
            hidden = dict((str(w), len(calls.get(str(w), []))) for w in panel)
            self.assertLessEqual(max(hidden.values()), 1, calls)    # was 18 each
            drawn = fx.carve_grid.frames["drawn"]
            self.pump(lambda: False, 1.0)
            self.assertLessEqual(fx.carve_grid.frames["drawn"] - drawn, 1)   # settled
            # shown: the labels wrap to the panel's real width, once
            app._nb.select(fx)
            self.pump(lambda: False, 1.5)
            for w in (fx.rec_title, fx.rec_where):
                if w.winfo_ismapped() and w.winfo_width() > 90:
                    self.assertAlmostEqual(int(float(str(w.cget("wraplength")))),
                                           w.winfo_width() - 8, delta=2)
            shown = max(len(calls.get(str(w), [])) for w in panel)
            self.assertLessEqual(shown, 6, calls)
        self.run_app(scenario)
