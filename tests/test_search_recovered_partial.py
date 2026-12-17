"""Search with 'Recovered records': how much of the deleted records was searched is said in
view - how many records, and, when the recovery stopped at its time limit, that the search
covered only part of them (never 'stopped at Max rows/table in 0 places'); a recovery that
stopped at the limit is kept for the session, not run again by every search."""

from tests.test_review_ui import AppCase
from tests.fixtures.forensic_fixtures import deleted_rows


class SearchRecoveredCoverageTest(AppCase):
    def search(self, term):
        app = self.app
        app._search_var.set(term)
        app._limit_var.set("All")
        app._search_free_var.set(True)
        app._do_search()
        self.assertTrue(self.pump(lambda: not (app._search_thread and
                                               app._search_thread.is_alive()), 120))
        self.pump(lambda: False, 0.3)

    def test_a_complete_recovery_says_how_many_records_were_searched(self):
        path = deleted_rows(self.tmp)

        def scenario():
            app = self.app
            app._forensics.AUTO_DELAY_MS = 10 ** 9
            app._open_db(path, wait=True)
            self.search("note number")
            text = app._search_status.cget("text")
            n = len(app.db._recovered_cache[1])
            self.assertGreater(n, 0)
            self.assertIn("%s recovered records searched" % format(n, ","), text)
            self.assertNotIn("stopped at", text)
            self.assertFalse(app._search_recover_note.winfo_manager())
        self.run_app(scenario)

    def test_a_recovery_stopped_at_the_limit_is_said_in_view_and_kept(self):
        path = deleted_rows(self.tmp)

        def scenario():
            app = self.app
            app._forensics.AUTO_DELAY_MS = 10 ** 9
            app._open_db(path, wait=True)
            fx = app.db.session.forensics
            real, calls = fx.carve, []

            def cut_short(*a, **k):                 # as a big database at the time limit
                calls.append(1)
                res = real(*a, **k)
                res.complete = False
                res.stats["stopped"] = "time limit reached"
                return res
            fx.carve = cut_short
            self.search("note number")
            self.assertEqual(len(calls), 1)
            text = app._search_status.cget("text")
            self.assertNotIn("Max rows/table", text)
            note = app._search_recover_note
            self.assertTrue(note.winfo_manager(), "the warning is not shown")
            said = note.cget("text")
            self.assertIn("only part", said)
            self.assertIn("search_recover_seconds", said)
            self.assertIn("Forensics", said)
            self.assertIn("records found by then", said)
            # the next search uses what was recovered: not another recovery to the limit
            self.search("note")
            self.assertEqual(len(calls), 1)
            self.assertTrue(app._search_recover_note.winfo_manager())
            # without 'Recovered records' the warning goes (the status says live rows only)
            app._search_free_var.set(False)
            app._do_search()
            self.assertTrue(self.pump(lambda: not (app._search_thread and
                                                   app._search_thread.is_alive()), 60))
            self.pump(lambda: False, 0.3)
            self.assertFalse(app._search_recover_note.winfo_manager())
            self.assertIn("not searched", app._search_status.cget("text"))
        self.run_app(scenario)


class SearchSaysItIsRecoveringTest(AppCase):
    """One database open: while the search recovers its deleted records the status says so
    (not only 'N/N tables'), with the limit it stops at."""

    def test_the_status_names_the_recovery_while_it_runs(self):
        import threading
        path = deleted_rows(self.tmp)
        go_on = threading.Event()
        self.addCleanup(go_on.set)

        def scenario():
            app = self.app
            app._forensics.AUTO_DELAY_MS = 10 ** 9
            app._open_db(path, wait=True)
            fx = app.db.session.forensics
            real = fx.carve

            def held(*a, **k):                  # as a big database: minutes of recovery
                go_on.wait(60)
                return real(*a, **k)
            fx.carve = held
            app._search_var.set("note number")
            app._limit_var.set("All")
            app._search_free_var.set(True)
            app._do_search()
            seen = []

            def recovering():
                text = app._search_status.cget("text")
                seen.append(text)
                return "recovering deleted records" in text
            ok = self.pump(recovering, 40)
            go_on.set()
            self.assertTrue(ok, seen[-1] if seen else "")
            self.assertIn("search_recover_seconds", seen[-1])
            self.assertTrue(self.pump(lambda: not (app._search_thread and
                                                   app._search_thread.is_alive()), 60))
            self.pump(lambda: False, 0.3)
            self.assertNotIn("recovering deleted records", app._search_status.cget("text"))
        self.run_app(scenario)


class SearchAsksBeforeRecoveringTest(AppCase):
    """Search pressed with 'Recovered records' ticked and the database not recovered yet: the
    user is asked first (recover completely / up to the limit / live rows only / cancel)."""

    def setUp(self):
        AppCase.setUp(self)
        import app as appmod
        self.asked = []
        self.answer = "limit"
        saved = appmod.ask_recover_first

        def fake(parent, what, minutes, partial=False):
            self.asked.append((what, minutes, partial))
            return self.answer
        appmod.ask_recover_first = fake
        self.addCleanup(setattr, appmod, "ask_recover_first", saved)

    def wait(self):
        app = self.app
        self.assertTrue(self.pump(lambda: not (app._search_thread and
                                               app._search_thread.is_alive()), 120))
        self.pump(lambda: False, 0.3)

    def test_each_answer_does_what_it_says(self):
        path = deleted_rows(self.tmp)

        def scenario():
            app = self.app
            app._forensics.AUTO_DELAY_MS = 10 ** 9
            app._open_db(path, wait=True)
            self.assertIn("not recovered yet", app._search_free_cb.cget("text"))
            app._search_var.set("note number")
            app._limit_var.set("All")
            # cancel: nothing is searched, nothing recovered
            app._search_free_var.set(True)
            self.answer = None
            app._search_clicked()
            self.assertEqual(len(self.asked), 1)
            self.assertIn("not recovered yet", self.asked[0][0])
            self.assertFalse(self.asked[0][2])
            self.assertFalse(app._search_thread is not None and app._search_thread.is_alive())
            self.assertIsNone(app.db.recovered_coverage())
            # live rows only: the box is unticked, the status says what was left out
            self.answer = "live"
            app._search_clicked()
            self.wait()
            self.assertFalse(app._search_free_var.get())
            self.assertIn("not searched", app._search_status.cget("text"))
            self.assertIsNone(app.db.recovered_coverage())
            # recover completely: no time limit, the box then says how many are recovered
            app._search_free_var.set(True)
            self.answer = "full"
            app._search_clicked()
            self.wait()
            self.assertTrue(app.db.search_recover_full)
            n, why, _who = app.db.recovered_coverage()
            self.assertIsNone(why)
            self.assertGreater(n, 0)
            self.assertEqual(app._search_free_cb.cget("text"),
                             "Recovered records (%s)" % format(n, ","))
            self.assertIn("recovered records searched", app._search_status.cget("text"))
            # recovered: no question any more
            asked = len(self.asked)
            app._search_clicked()
            self.wait()
            self.assertEqual(len(self.asked), asked)
        self.run_app(scenario)

    def test_the_dialog_itself_names_each_action(self):
        import jobs
        app = self.app
        dlg = jobs.RecoverFirstDialog(app, "The deleted records of x.db are not recovered "
                                           "yet.", 5)
        app.update()
        texts = []

        def walk(w):
            for c in w.winfo_children():
                try:
                    texts.append(str(c.cget("text")))
                except Exception:       # noqa: BLE001 - a frame
                    pass
                walk(c)
        walk(dlg)
        for want in ("Recover completely, then search", "Recover up to 5 min, then search",
                     "Search live rows only", "Cancel"):
            self.assertIn(want, texts)
        dlg._choose("limit")
        self.assertEqual(dlg.result, "limit")
        app.destroy()
