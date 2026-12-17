"""The test package.

A hang watchdog for unattended runs: on a CI runner (or with SGA_TEST_WATCHDOG=<seconds>) a
test that has not ended after that long writes every thread's stack to stderr and ends the
process with a failure. A stuck test then costs minutes and says where it is stuck, instead
of sitting silent until the job's time limit. Local runs are left alone unless asked."""

import faulthandler
import os
import sys
import unittest

WATCHDOG_SECONDS_ON_CI = 300        # the slowest test takes well under a minute there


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


def _install_watchdog(seconds):
    out = sys.__stderr__ if sys.__stderr__ is not None else None
    if not seconds or out is None:
        return False
    run = unittest.TestCase.run

    def watched(self, result=None):
        # armed per test: the stacks say which test, and where each thread is
        faulthandler.dump_traceback_later(seconds, exit=True, file=out)
        try:
            return run(self, result)
        finally:
            faulthandler.cancel_dump_traceback_later()
    unittest.TestCase.run = watched
    return True


WATCHDOG = _install_watchdog(_watchdog_seconds())
