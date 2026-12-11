from pathlib import Path
import tempfile
import unittest

import numpy as np
from PySide6.QtCore import QSettings, QTimer
from PySide6.QtWidgets import QApplication, QLineEdit

from soundsausage.audio import write_wav
from soundsausage.open_dialog import OpenFileDialog
from soundsausage.project import save_project
from soundsausage.window import MainWindow



def same(path):
    """One spelling per folder: Qt writes forward slashes, and Windows temp paths may use 8.3 names."""
    return str(Path(path).resolve())

class OpenLocationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()  # long names, as the program stores them
        self.ini = str(self.root / "ui.ini")
        self.window = MainWindow(no_audio=True, ui_settings=self.settings())
        self.addCleanup(self.window.deleteLater)
        self.addCleanup(self.window.close)

    def settings(self):
        return QSettings(self.ini, QSettings.Format.IniFormat)

    def folder(self, name):
        folder = self.root / name
        folder.mkdir()
        return folder

    def open_from_action(self, action, path):
        state = {}

        def choose():
            dialog = self.app.activeModalWidget()
            try:
                state["start"] = dialog.directory().absolutePath()
                state["filters"] = dialog.nameFilters()
                dialog.findChild(QLineEdit, "fileNameEdit").setText(str(path))
                dialog.accept()
            finally:
                if dialog.isVisible():
                    dialog.reject()

        QTimer.singleShot(0, choose)
        self.window.actions[action].trigger()
        return state

    def test_waveform_and_session_actions_open_files_and_share_history(self):
        wave = self.folder("Audio takes") / "take.wav"
        write_wav(wave, np.zeros((32, 1), np.float32), 8000)
        project = self.folder("Projects") / "mix.celp"
        save_project(self.window.session, project)

        first = self.open_from_action("open", wave)
        self.assertIn("*.mp3", first["filters"][0])
        self.assertEqual(self.window.document.path, wave)
        second = self.open_from_action("open_session", project)
        self.assertEqual(same(second["start"]), same(wave.parent))
        self.assertIn("*.ses", second["filters"][0])
        self.assertEqual(self.window.session.path, project)
        self.assertEqual(self.window.mode, "multitrack")
        third = self.open_from_action("open", project)
        self.assertEqual(same(third["start"]), same(project.parent))
        self.assertEqual(third["filters"], second["filters"])
        self.assertEqual(self.settings().value(OpenFileDialog.settings_key),
                         [str(project.parent), str(wave.parent)])

    def test_browsed_folders_survive_cancel_and_restart_in_recency_order(self):
        dialog = OpenFileDialog(self.window, "Open a Waveform", "All files (*)")
        self.assertFalse(dialog.locations.isEnabled())
        folders = [str(self.folder(f"Take {i}")) for i in range(12)]
        for folder in folders:
            dialog.setDirectory(folder)
        dialog.locations.textActivated.emit(folders[3])
        self.assertEqual(same(dialog.directory().absolutePath()), same(folders[3]))
        QTimer.singleShot(0, dialog.reject)
        self.assertIsNone(dialog.choose_file())
        self.window.ui_settings.sync()
        self.window.ui_settings = self.settings()
        Path(folders[3]).rmdir()

        reopened = OpenFileDialog(self.window, "Open Multitrack Session", "All files (*)")
        expected = [folders[i] for i in (11, 10, 9, 8, 7, 6, 5, 4, 2)]
        self.assertEqual([same(reopened.locations.itemText(i)) for i in range(reopened.locations.count())],
                         [same(folder) for folder in expected])
        self.assertEqual(same(reopened.directory().absolutePath()), same(expected[0]))

    def test_cancel_without_browsing_leaves_empty_history(self):
        dialog = OpenFileDialog(self.window, "Open a Waveform", "All files (*)")
        QTimer.singleShot(0, dialog.reject)
        self.assertIsNone(dialog.choose_file())
        self.assertFalse(self.settings().contains(OpenFileDialog.settings_key))
