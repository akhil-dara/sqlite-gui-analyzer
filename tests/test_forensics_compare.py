"""Forensics › Recovered Records: an older version is shown beside the row the table has now
(same rowid), the columns that changed marked and named; other records are shown as before."""

from tests.test_review_ui import AppCase
from tests.fixtures import forensic_fixtures as ff


class OlderVersionCompareTest(AppCase):
    def test_an_older_version_says_what_changed_against_the_live_row(self):
        path = ff.wal_history(self.tmp)

        def scenario():
            app = self.app
            fx = app._forensics
            fx.AUTO_DELAY_MS = 50
            app._open_db(path, wait=True)
            self.assertTrue(self.pump(lambda: fx._scanned and not fx._busy, 120),
                            fx.carve_status.cget("text"))
            g = fx.carve_grid
            self.assertTrue(self.pump(lambda: g.row_count() > 0, 20))
            rows = g.fetch_rows(0, g.row_count() - 1)
            older = deleted = None
            for i, (vals, _f) in enumerate(rows):
                rec = fx._record_at(vals)
                if rec is None or rec.table != "acct":
                    continue
                if rec.rowid == 5 and "prior_version" in rec.flags and older is None:
                    older = (i, rec)
                if rec.rowid == 7 and deleted is None:
                    deleted = (i, rec)
            self.assertIsNotNone(older, "no older version of acct rowid 5 listed")
            g.set_current_cell(older[0], 1)
            fx._show_selected_record()
            self.pump(lambda: False, 0.2)
            diff = fx.rec_diff.cget("text")
            self.assertIn("differ from the live row (rowid 5)", diff)
            self.assertIn("balance", diff)
            self.assertTrue(fx.rec_diff.winfo_manager())         # shown
            t = fx.rec_tree
            self.assertEqual(tuple(t["displaycolumns"]), ("col", "value", "now"))
            lines = dict((t.set(i, "col"), i) for i in t.get_children())
            self.assertEqual(t.set(lines["balance"], "now"), "777")
            self.assertIn("changed", t.item(lines["balance"], "tags"))
            self.assertIn("same", t.item(lines["owner"], "tags"))
            self.assertIn("Live row now: 777", fx._rec_hover(lines["balance"]))
            # a deleted row has no live row: no comparison, the panel as before
            self.assertIsNotNone(deleted, "rowid 7 (deleted) not listed")
            g.set_current_cell(deleted[0], 1)
            fx._show_selected_record()
            self.pump(lambda: False, 0.2)
            self.assertEqual(fx.rec_diff.cget("text"), "")
            self.assertFalse(fx.rec_diff.winfo_manager())
            self.assertNotIn("now", tuple(t["displaycolumns"]))
        self.run_app(scenario)


class HideValuesStillLiveTest(AppCase):
    """Rows saved again with the same values ('inserted again') can be hidden with one box
    that says how many there are; the list names for each older version what differs."""

    def make(self):
        import os
        import sqlite3
        path = os.path.join(self.tmp, "resaved.db")
        con = sqlite3.connect(path)
        con.execute("PRAGMA secure_delete=OFF")
        con.execute("CREATE TABLE msg (_id INTEGER PRIMARY KEY, chat INTEGER, key TEXT, "
                    "body TEXT, UNIQUE (chat, key))")
        for i in range(1, 401):
            con.execute("INSERT INTO msg VALUES (?, ?, ?, ?)",
                        (i, i % 5, "K%05d" % i, "text of message %d " % i + "x" * 40))
        con.commit()
        con.execute("INSERT OR REPLACE INTO msg (chat, key, body) VALUES (2, 'K00007', ?)",
                    ("text of message 7 " + "x" * 40,))        # the same values again
        con.execute("INSERT OR REPLACE INTO msg (chat, key, body) VALUES (4, 'K00009', ?)",
                    ("edited",))                                # another body
        con.commit()
        con.close()
        return path

    def test_the_box_hides_rows_inserted_again_and_the_list_says_what_differs(self):
        from engine import limits
        self.addCleanup(limits.reset)
        limits.load({"limits": {"live_hash_rows": 10}})         # as a table of millions
        path = self.make()

        def scenario():
            app = self.app
            fx = app._forensics
            fx.AUTO_DELAY_MS = 50
            app._open_db(path, wait=True)
            self.assertTrue(self.pump(lambda: fx._scanned and not fx._busy, 120),
                            fx.carve_status.cget("text"))
            g = fx.carve_grid
            self.assertTrue(self.pump(lambda: g.row_count() > 0, 20))

            def listed():
                self.pump(lambda: False, 0.3)
                cols = g.source.columns()
                rows = [dict(zip(cols, v)) for v, _f in g.fetch_rows(0, g.row_count() - 1)]
                return [r for r in rows if r["State"] != "index entry"]   # the table's rows
            rows = [r for r in listed() if "K0000" in str(r)]
            states = sorted(r["State"] for r in rows)
            self.assertEqual(states, ["inserted again", "older version"], rows)
            by = dict((r["State"], r["Differs from live"]) for r in rows)
            self.assertEqual(by["inserted again"], "nothing (values live)")
            self.assertEqual(by["older version"], "_id, body")
            self.assertEqual(fx.hide_live_cb.cget("text"), "Hide values still live (1)")
            fx.hide_live_var.set(True)
            fx._show_records()
            left = [r["State"] for r in listed() if "K0000" in str(r)]
            self.assertEqual(left, ["older version"])
            fx.hide_live_var.set(False)
            fx._show_records()
            self.assertEqual(len([r for r in listed() if "K0000" in str(r)]), 2)
        self.run_app(scenario)


class StoppedEarlyWordsTest(AppCase.__mro__[1]):
    """A recovery cut short says how much of the file it read (never '0 records' alone)."""

    def test_pages_read_of_how_many_and_what_to_do(self):
        from forensics_tab import early_hint, pages_text
        self.assertEqual(pages_text({"pages": 3922, "file_pages": 3922}, True), "3,922")
        cut = {"pages": 12, "file_pages": 898837, "stopped": "time limit reached"}
        self.assertEqual(pages_text(cut, False), "12 of 898,837 (0.001%)")
        self.assertIn("NOT read", early_hint(cut))
        self.assertIn("No limit", early_hint(cut))
        most = {"pages": 800000, "file_pages": 898837, "stopped": "time limit reached"}
        self.assertEqual(early_hint(most), "")
        self.assertEqual(early_hint(dict(cut, stopped="cancelled")), "")
        self.assertEqual(pages_text({"pages": "?"}, False), "?")
