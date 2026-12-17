"""Overview: what recovery found is seen on the case's landing page - a Recovered column per
database ('not yet' until it ran) and a 'Deleted records' card that leads to Forensics; the
App / folder column only when the databases come from more than one."""

import os
import sqlite3

from tests.test_review_ui import AppCase


def make_db(path, table, deleted=True):
    c = sqlite3.connect(path)
    c.execute("PRAGMA secure_delete=OFF")
    c.execute("CREATE TABLE %s (id INTEGER PRIMARY KEY, body TEXT)" % table)
    c.executemany("INSERT INTO %s VALUES (?, ?)" % table,
                  [(i, "%s row %d %s" % (table, i, "x" * 60)) for i in range(1, 41)])
    c.commit()
    if deleted:
        c.execute("DELETE FROM %s WHERE id %% 4 = 0" % table)
        c.commit()
    c.close()


class OverviewRecoveredTest(AppCase):
    def test_the_recovered_column_and_card(self):
        a = os.path.join(self.tmp, "a.db")
        b = os.path.join(self.tmp, "b.db")
        make_db(a, "alpha")
        make_db(b, "beta")

        def scenario():
            app = self.app
            fx = app._forensics
            fx.AUTO_DELAY_MS = 50
            app._open_paths([a, b], wait=True, active=a)
            ov = app._overview
            app._nb.select(ov)
            self.assertTrue(self.pump(lambda: fx._scanned and not fx._busy, 120),
                            fx.carve_status.cget("text"))
            self.pump(lambda: False, 0.3)
            cols = [c[0] for c in __import__("overview_tab").COLUMNS]
            at = cols.index("recovered")
            cells = dict((r[0], r[at]) for r in ov.rows())
            n = len(fx._records)
            self.assertGreater(n, 0)
            self.assertEqual(cells["a.db"], format(n, ","))
            self.assertEqual(cells["b.db"], "not yet")
            _c, value, sub = ov.cards["deleted"]
            self.assertEqual(value.cget("text"), format(n, ","))
            self.assertIn("in a.db", sub.cget("text"))
            self.assertIn("1 not recovered yet", sub.cget("text"))
            # one folder: said once in the subtitle, not on every line
            self.assertNotIn("app", tuple(ov.tree["displaycolumns"]))
            self.assertIn(" in ", ov.subtitle.cget("text"))
            facts = dict((f["database"], f) for f in ov.facts_rows())
            self.assertEqual(facts["a.db"]["recovered_records"], n)
            self.assertEqual(facts["a.db"]["recovery_complete"], "yes")
            self.assertEqual(facts["b.db"]["recovery_complete"], "not recovered")
            # the card leads to the recovered records
            ov._card_click("deleted")
            self.pump(lambda: False, 0.2)
            self.assertEqual(app._nb.select(), str(fx))
            self.assertEqual(fx.nb.select(), str(fx._carve_page))
        self.run_app(scenario)

    def test_the_app_column_when_the_databases_come_from_several_folders(self):
        da, db = os.path.join(self.tmp, "userA"), os.path.join(self.tmp, "userB")
        os.makedirs(da)
        os.makedirs(db)
        a, b = os.path.join(da, "History"), os.path.join(db, "History")
        make_db(a, "urls", deleted=False)
        make_db(b, "urls", deleted=False)

        def scenario():
            app = self.app
            app._forensics.AUTO_DELAY_MS = 10 ** 9
            app._open_paths([a, b], wait=True)
            ov = app._overview
            ov.fill()
            shown = tuple(ov.tree["displaycolumns"])
            self.assertEqual(shown[:2], ("name", "app"))
            self.assertNotIn(" in ", ov.subtitle.cget("text"))
        self.run_app(scenario)


class RecoverTheRestTest(AppCase):
    def test_the_rest_recovered_from_the_overview_and_kept(self):
        a = os.path.join(self.tmp, "a.db")
        b = os.path.join(self.tmp, "b.db")
        make_db(a, "alpha")
        make_db(b, "beta")

        def scenario():
            app = self.app
            fx = app._forensics
            fx.AUTO_DELAY_MS = 50
            app._open_paths([a, b], wait=True, active=a)
            ov = app._overview
            app._nb.select(ov)
            self.assertTrue(self.pump(lambda: fx._scanned and not fx._busy, 120))
            ov.update_cards()
            self.assertEqual(ov.rest_btn.cget("text"), "Recover the other 1")
            self.assertTrue(ov.rest_btn.winfo_manager())
            ov._rest_click()
            self.assertTrue(self.pump(lambda: not ov.rest.busy() and not ov.rest._events,
                                      120))
            self.pump(lambda: False, 0.3)
            cols = [c[0] for c in __import__("overview_tab").COLUMNS]
            at = cols.index("recovered")
            cells = dict((r[0], r[at]) for r in ov.rows())
            mb = [m for m in app.case.members if m.name == "b.db"][0]
            kept = mb.db.recovered_full()
            self.assertIsNotNone(kept)
            self.assertTrue(kept["complete"])
            n = len(kept["records"])
            self.assertGreater(n, 0)
            self.assertEqual(cells["b.db"], format(n, ","))
            self.assertFalse(ov.rest_btn.winfo_manager())       # nothing left to recover
            self.assertIn("in 2 databases", ov.cards["deleted"][2].cget("text"))
            # b.db made active: its records at once, no recovery run again
            started = []
            real = fx.start_carve
            fx.start_carve = lambda: (started.append(1), real())[1]
            app.activate_member(mb)
            self.assertTrue(self.pump(lambda: fx._scanned, 30))
            self.assertEqual(started, [])
            self.assertEqual(len(fx._records), n)
            self.assertEqual(set(r.table for r in fx._records if r.index is None), {"beta"})
            self.assertIn("recovered earlier in this session", fx.carve_status.cget("text"))
            # and back to a.db: kept too
            ma = [m for m in app.case.members if m.name == "a.db"][0]
            app.activate_member(ma)
            self.assertTrue(self.pump(lambda: fx._scanned, 30))
            self.assertEqual(started, [])
            self.assertEqual(set(r.table for r in fx._records if r.index is None), {"alpha"})
        self.run_app(scenario)
