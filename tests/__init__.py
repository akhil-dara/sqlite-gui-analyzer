"""The test package.

A hang watchdog for unattended runs: on a CI runner (or with SGA_TEST_WATCHDOG=<seconds>) a
test that has not ended after that long writes every thread's stack and ends the process
with a failure. A stuck test then costs minutes and says where it is stuck, instead of
sitting silent until the job's time limit. On GitHub the stacks are also an error annotation
of the run (readable from the run's page without opening the log). Local runs are left alone
unless asked."""

import faulthandler
import os
import sys
import threading
import traceback
import unittest

WATCHDOG_SECONDS_ON_CI = 300        # the slowest test takes well under a minute there
ANNOTATION_CHARS = 3800             # of the stacks in the run's annotation (the log has all)


def _watchdog_seconds():
    asked = os.environ.get("SGA_TEST_WATCHDOG", "").strip()
    if asked:
        try:
            return max(0, int(asked))
        except ValueError:
            return 0
    if os.environ.get("GITHUB_ACTIONS") or os.environ.get("CI"):
        return WATCHDOG_SECONDS_ON_CI
    return 0


def _stacks_text(main_frames=40, other_frames=8):
    """Every thread's stack, the main thread first and deepest: 'file:line function' lines,
    innermost last."""
    frames = sys._current_frames()
    main = threading.main_thread().ident
    names = dict((t.ident, t.name) for t in threading.enumerate())
    out = []
    for ident in sorted(frames, key=lambda i: i != main):
        keep = main_frames if ident == main else other_frames
        out.append("-- %s%s" % (names.get(ident, ident), " (main)" if ident == main else ""))
        stack = [fs for fs in traceback.extract_stack(frames[ident])
                 if "runpy" not in fs.filename and
                 os.sep + "unittest" + os.sep not in fs.filename]    # the runner's own frames
        for fs in stack[-keep:]:
            out.append("%s:%s %s" % (os.path.basename(fs.filename), fs.lineno, fs.name))
    return "\n".join(out)


def _report_and_exit(test_id, seconds, out):
    try:
        text = "Test did not end in %d s: %s\n%s" % (seconds, test_id, _stacks_text())
        out.write("\n" + text + "\n")
        out.flush()
        if os.environ.get("GITHUB_ACTIONS"):
            cut = text[:ANNOTATION_CHARS]
            enc = cut.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
            sys.__stdout__.write("\n::error title=Test hung::%s\n" % enc)
            sys.__stdout__.flush()
    finally:
        os._exit(1)


def _install_watchdog(seconds):
    out = sys.__stderr__
    if not seconds or out is None:
        return False
    run = unittest.TestCase.run

    def watched(self, result=None):
        # armed per test. A Python timer says which test and where each thread is; the
        # interpreter's own dump a little later is the fallback when no Python thread can run
        timer = threading.Timer(seconds, _report_and_exit, (self.id(), seconds, out))
        timer.daemon = True
        timer.start()
        faulthandler.dump_traceback_later(seconds + 30, exit=True, file=out)
        try:
            return run(self, result)
        finally:
            timer.cancel()
            faulthandler.cancel_dump_traceback_later()
    unittest.TestCase.run = watched
    return True


WATCHDOG = _install_watchdog(_watchdog_seconds())
