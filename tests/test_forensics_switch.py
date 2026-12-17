"""A Forensics job of one database never reports into another: making another database
active while a recovery runs once listed the first database's records under the second one
(said 'Stop was pressed', and kept the second from being recovered at all)."""

import os
import sqlite3
import time

from tests.test_review_ui import AppCase


def make_db(path, table):
    c = sqlite3.connect(path)
    c.execute("PRAGMA secure_delete=OFF")       # some SQLite builds zero deleted rows
    c.execute("CREATE TABLE %s (id INTEGER PRIMARY KEY, body TEXT)" % table)
    c.executemany("INSERT INTO %s VALUES (?, ?)" % table,
                  [(i, "%s row %d %s" % (table, i, "x" * 60)) for i in range(1, 41)])
    c.commit()
    c.execute("DELETE FROM %s WHERE id %% 3 = 0" % table)
    c.commit()
    c.close()


class ForensicsSwitchTest(AppCase):
    def test_a_recovery_stopped_by_a_switch_is_never_shown_for_the_next_database(self):
        a = os.path.join(self.tmp, "a.db")
        b = os.path.join(self.tmp, "b.db")
        make_db(a, "alpha")
        make_db(b, "beta")

        def scenario():
            app = self.app
            fx = app._forensics
            fx.AUTO_DELAY_MS = 50
            app._open_paths([a, b], wait=True, active=a)
            ma = [m for m in app.case.members if m.name == "a.db"][0]
            mb = [m for m in app.case.members if m.name == "b.db"][0]
            app.activate_member(ma)
            real = ma.db.carve_records

            def slow(tables=None, sources=None, cancel=None, *rest, **kw):
                end = time.time() + 15         # until Stop (the switch), as a big file would
                while time.time() < end and not (cancel and cancel()):
                    time.sleep(0.02)
                return real(tables, sources, cancel, *rest, **kw)
            ma.db.carve_records = slow
            self.assertTrue(self.pump(lambda: fx._runner.running_key() == "carve", 20),
                            "a.db's recovery never started")
            app.activate_member(mb)
            self.assertTrue(self.pump(lambda: fx._scanned and not fx._busy, 60),
                            fx.carve_status.cget("text"))
            self.pump(lambda: False, 0.5)       # a late result of a.db would land now
            tables = set(r.table for r in fx._records)
            self.assertNotIn("alpha", tables, "a.db's records listed for b.db")
            self.assertIn("beta", tables, "b.db was never recovered")
            status = fx.carve_status.cget("text")
            self.assertNotIn("Stop was pressed", status)
            self.assertNotIn("STOPPED", status)
        self.run_app(scenario)
