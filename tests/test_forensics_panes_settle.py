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
