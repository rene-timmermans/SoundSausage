"""Run the suite with a per-test deadlock trace instead of an endless CI job."""
import faulthandler
import os
import sys
import unittest


# SOUNDSAUSAGE_TEST_REPORT_EARLY=1 (Windows CI): print each traceback as it happens and report
# unexpected message boxes instead of waiting for a click, so one hang cannot hide the other failures.
EARLY = os.environ.get('SOUNDSAUSAGE_TEST_REPORT_EARLY') == '1'


def _report_message_boxes():
    from PySide6.QtWidgets import QMessageBox
    for name in ('information', 'warning', 'critical', 'question'):
        def report(parent, title, text, *args, _name=name, **kwargs):
            print(f'\nUNEXPECTED MESSAGE BOX ({_name}): {title}: {text}', file=sys.stderr, flush=True)
            return QMessageBox.StandardButton.Cancel if _name == 'question' else QMessageBox.StandardButton.Ok
        setattr(QMessageBox, name, staticmethod(report))


class TimedResult(unittest.TextTestResult):
    def addError(self, test, err):
        super().addError(test, err)
        if EARLY:
            print('\n' + self.errors[-1][1], file=sys.stderr, flush=True)

    def addFailure(self, test, err):
        super().addFailure(test, err)
        if EARLY:
            print('\n' + self.failures[-1][1], file=sys.stderr, flush=True)

    def startTest(self, test):
        super().startTest(test)
        faulthandler.dump_traceback_later(90, exit=True)

    def stopTest(self, test):
        faulthandler.cancel_dump_traceback_later()
        super().stopTest(test)


class TimedRunner(unittest.TextTestRunner):
    resultclass = TimedResult


if __name__ == '__main__':
    if EARLY:
        _report_message_boxes()
    arguments = sys.argv if len(sys.argv) > 1 else [sys.argv[0], 'discover', '-s', 'tests', '-v']
    try:
        unittest.main(module=None, argv=arguments, testRunner=TimedRunner)
    finally:
        faulthandler.cancel_dump_traceback_later()
