"""Browse › Export ▾ › Tables (CSV)…: every ticked table written as its own CSV with its
manifest, on a worker, and the end said in one message (the export once failed on a missing
import, and its end handler on a missing method, so nothing was ever written or said)."""

import csv
import os
import sqlite3
import tempfile
import time

from tests.test_review_ui import AppCase


class ExportTablesTest(AppCase):
    def make_db(self):
        path = os.path.join(self.tmp, "two.db")
        c = sqlite3.connect(path)
        c.execute("CREATE TABLE people (id INTEGER PRIMARY KEY, name TEXT)")
        c.execute("CREATE TABLE notes (id INTEGER PRIMARY KEY, body TEXT, pic BLOB)")
        c.executemany("INSERT INTO people VALUES (?, ?)", [(i, "p%d" % i) for i in range(1, 51)])
        c.executemany("INSERT INTO notes VALUES (?, ?, ?)",
                      [(i, "note %d" % i, b"\x00\x01") for i in range(1, 21)])
        c.commit()
        c.close()
        return path

    def out_dir(self):
        """A folder outside the evidence's (exports refuse to write next to evidence)."""
        import shutil
        out = tempfile.mkdtemp(prefix="sga_export_")
        self.addCleanup(shutil.rmtree, out, True)
        return out

    def test_every_ticked_table_is_written_and_the_end_is_said(self):
        import app as appmod
        import tkinter.filedialog as fd
        path = self.make_db()
        out = self.out_dir()
        shown = self.shown
        saved = (appmod.multi_table_options, fd.askdirectory)

        def restore():
            appmod.multi_table_options, fd.askdirectory = saved
        self.addCleanup(restore)
        appmod.multi_table_options = lambda parent, counts: {
            "tables": ["people", "notes"], "delimiter": ",", "encoding": "utf-8",
            "blob_mode": "hex", "spreadsheet_safe": True}
        fd.askdirectory = lambda **k: out

        def scenario():
            app = self.app
            app._open_db(path, wait=True)
            app._forensics.stop()
            app._browse_export_tables()
            self.assertTrue(self.pump(lambda: any("Export" in str(a[0]) for a in shown), 60),
                            shown)
            self.assertNotIn("Not exported", " ".join(str(a) for a in shown))
            with open(os.path.join(out, "people.csv"), newline="", encoding="utf-8") as f:
                rows = list(csv.reader(f))
            self.assertEqual(len(rows), 51)                 # the header and 50 rows
            self.assertIn("p50", rows[-1])
            with open(os.path.join(out, "notes.csv"), newline="", encoding="utf-8") as f:
                self.assertEqual(len(list(csv.reader(f))), 21)
            self.assertTrue(any(n.startswith("people") and "manifest" in n.lower()
                                for n in os.listdir(out)), os.listdir(out))
            said = " ".join(str(a) for a in shown)
            self.assertIn("people.csv", said)
            self.assertIn("notes.csv", said)
            self.assertNotIn("Not exported", said)
        self.run_app(scenario)

    def test_a_failure_is_said_not_swallowed(self):
        import app as appmod
        import tkinter.filedialog as fd
        from engine import export as ex
        path = self.make_db()
        out = self.out_dir()
        saved = (appmod.multi_table_options, fd.askdirectory, ex.write_rows)

        def restore():
            appmod.multi_table_options, fd.askdirectory, ex.write_rows = saved
        self.addCleanup(restore)
        appmod.multi_table_options = lambda parent, counts: {
            "tables": ["people"], "delimiter": ",", "encoding": "utf-8",
            "blob_mode": "hex", "spreadsheet_safe": True}
        fd.askdirectory = lambda **k: out

        def broken(*a, **k):
            raise OSError("disk full")
        ex.write_rows = broken

        def scenario():
            app = self.app
            app._open_db(path, wait=True)
            app._forensics.stop()
            app._browse_export_tables()
            self.assertTrue(self.pump(lambda: self.shown, 60))
            said = " ".join(str(a) for a in self.shown)
            self.assertIn("disk full", said)
            time.sleep(0.1)
        self.run_app(scenario)
