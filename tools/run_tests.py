"""Run the suite with a per-test deadlock trace instead of an endless CI job."""
import faulthandler
import os
import sys
import unittest


# SOUNDSAUSAGE_TEST_REPORT_EARLY=1 (Windows CI): print each traceback as it happens and report
# message boxes nobody answers instead of waiting for a click, so one hang cannot hide the other failures.
EARLY = os.environ.get('SOUNDSAUSAGE_TEST_REPORT_EARLY') == '1'


def _report_message_boxes():
    """Close a message box nobody answers within five seconds, and say which one it was."""
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QMessageBox
    for name in ('information', 'warning', 'critical', 'question'):
        original = getattr(QMessageBox, name)

        def show(parent, title, text, *args, _original=original, _name=name, **kwargs):
            def rescue():
                for widget in QApplication.topLevelWidgets():
                    if isinstance(widget, QMessageBox) and widget.isVisible() and widget.text() == text:
                        print(f'\nUNANSWERED MESSAGE BOX ({_name}): {title}: {text}', file=sys.stderr, flush=True)
                        widget.reject()
            QTimer.singleShot(5000, rescue)
            return _original(parent, title, text, *args, **kwargs)
        setattr(QMessageBox, name, staticmethod(show))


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


def _tolerate_open_workspaces():
    """On Windows a test's audio workspace keeps its lock file and memory maps open until the
    process exits, so deleting the test's temporary folder cannot remove those files."""
    import tempfile

    class TemporaryDirectory(tempfile.TemporaryDirectory):
        def __init__(self, *args, **kwargs):
            kwargs.setdefault('ignore_cleanup_errors', True)
            super().__init__(*args, **kwargs)
    tempfile.TemporaryDirectory = TemporaryDirectory


if __name__ == '__main__':
    if sys.platform == 'win32':
        _tolerate_open_workspaces()
    if EARLY:
        _report_message_boxes()
    arguments = sys.argv if len(sys.argv) > 1 else [sys.argv[0], 'discover', '-s', 'tests', '-v']
    try:
        unittest.main(module=None, argv=arguments, testRunner=TimedRunner)
    finally:
        faulthandler.cancel_dump_traceback_later()
