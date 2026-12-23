"""Hostile names, silent overwrites and damaged settings in files that users open and save."""
import gc
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import numpy as np
from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QContextMenuEvent
from PySide6.QtWidgets import QApplication, QMessageBox

from soundsausage import metadata, paths, storage
from soundsausage.audio import AudioError, read_wav, write_wav
from soundsausage.document import Document
from soundsausage.i18n import install_language, language
from soundsausage.i18n_widgets import QLabel, QMessageBox as AppMessageBox
from soundsausage.legacy import load_legacy_project
from soundsausage.mixing import Rack
from soundsausage.plugins import worker_command
from soundsausage.project import load_project, save_project
from soundsausage.recovery import Recovery, candidates, collect_orphans, discard, restore
from soundsausage.session import MAX_NAME, Session
from soundsausage.trackfx import effect
from soundsausage.trackfx_ui import TrackEffectsDialog
from soundsausage.window import MainWindow

ROOT = Path(__file__).resolve().parents[1]
MARKUP = '<img src="//host.invalid/share/a.png"><b>name</b>'
RATE = 48000


def audio(frames=600):
    return np.linspace(-.5, .5, frames * 2, dtype=np.float32).reshape(frames, 2)


def session_with_clip(name='Clip'):
    session = Session(RATE, 1)
    clip, = session.import_audio([(audio(), RATE, name)])
    return session, clip


def rewrite_project(path, change):
    with zipfile.ZipFile(path) as archive:
        entries = {name: archive.read(name) for name in archive.namelist()}
    record = json.loads(entries['project.json'])
    change(record)
    entries['project.json'] = json.dumps(record).encode()
    with zipfile.ZipFile(path, 'w') as archive:
        for name, raw in entries.items():
            archive.writestr(name, raw)


class FolderTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.addCleanup(gc.collect)
        self.folder = Path(temporary.name)


class FileTests(FolderTest):
    def test_plugin_helper_ignores_modules_in_the_working_directory(self):
        (self.folder / 'soundsausage').mkdir()
        for name in ('json.py', 'soundsausage/__init__.py', 'soundsausage/plugin_worker.py'):
            (self.folder / name).write_text('raise SystemExit(77)')
        env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
        result = subprocess.run([*worker_command('-')], cwd=self.folder, env=env, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=30)
        self.assertNotEqual(result.returncode, 77, result.stderr)

    @unittest.skipIf(paths.WINDOWS, 'Windows has no umask permissions')
    def test_new_files_follow_the_umask_and_replaced_files_keep_their_mode(self):
        session, _ = session_with_clip()
        previous = os.umask(0o077)
        try:
            write_wav(self.folder / 'a.wav', audio(), RATE)
            save_project(session, self.folder / 'a.celp')
            os.umask(0o027)
            write_wav(self.folder / 'b.wav', audio(), RATE)
            os.chmod(self.folder / 'a.wav', 0o604)
            write_wav(self.folder / 'a.wav', audio(), RATE)
        finally:
            os.umask(previous)
        modes = {name: stat.S_IMODE((self.folder / name).stat().st_mode) for name in ('a.wav', 'a.celp', 'b.wav')}
        self.assertEqual(modes, {'a.wav': 0o604, 'a.celp': 0o600, 'b.wav': 0o640})

    def test_unknown_clip_key_is_not_quoted_in_the_error(self):
        path = self.folder / 'a.celp'
        save_project(session_with_clip()[0], path)
        rewrite_project(path, lambda record: record['tracks'][0]['clips'][0].update({MARKUP: 1}))
        with self.assertRaises(AudioError) as caught:
            load_project(path)
        self.assertNotIn('<', str(caught.exception))

    def test_imported_track_name_of_spaces_becomes_a_default_and_reopens(self):
        source = ROOT / 'tests/fixtures'
        report = dict(chunks=[dict(kind=k) for k in ('hdr ', 'vers', 'stat', 'trks', 'LISTFILE', 'blk ', 'envp', 'cues')],
                      version='Cool Edit Pro 1.0', sample_bits=16, header_flags=1, header_left=1, header_right=1,
                      header_offset=0, cue_count=0, cue_bytes=4, envelopes=[], blocks=[], files=[], sample_rate=RATE,
                      warnings=[], tracks=[dict(name=name, flags=0, tail=[1, 1, 1, -1], left=1, right=1)
                                           for name in ('   ', 'Voice')])
        with patch('soundsausage.legacy.inspect_ses', return_value=report):
            session = load_legacy_project(source / 'x.ses')
        self.assertEqual([track.name for track in session.tracks], ['Track 1', 'Voice'])
        save_project(session, self.folder / 'a.celp')
        self.assertEqual(load_project(self.folder / 'a.celp').tracks[0].name, 'Track 1')

    def test_malformed_cue_and_loop_chunks_keep_their_complete_records(self):
        cue = struct.pack('<II4sIII', 7, 100, b'data', 0, 0, 100)
        loop = struct.pack('<6I', 1, 0, 50, 200, 0, 0)
        header = bytearray(36); struct.pack_into('<I', header, 28, 9)
        chunks = ((b'cue ', struct.pack('<I', 5) + cue + b'\0\0'), (b'smpl', bytes(header) + loop))
        moved = dict(metadata.replace(chunks, 0, 0, 10))
        self.assertEqual(struct.unpack('<I', moved[b'cue '][:4])[0], 1)
        self.assertEqual(struct.unpack('<II4sIII', moved[b'cue '][4:])[5], 110)
        self.assertEqual(struct.unpack_from('<I', moved[b'smpl'], 28)[0], 1)
        self.assertEqual(struct.unpack('<6I', moved[b'smpl'][36:])[2:4], (60, 210))

    def test_malformed_effect_settings_are_reported_as_audio_errors(self):
        session, _ = session_with_clip()
        for kind, settings in (('channel_mix', {}), ('channel_mix', {'matrix': {}}), ('dynamics', {'points': [['a', 'b'], [0, 0]]}),
                               ('parametric_eq', {'bands': [3]}), ('gain', {'initial': {}}), ('reverb', {'dry': []}),
                               ('plugin', {'plugin_id': []})):
            with self.subTest(kind=kind, settings=settings), self.assertRaises((AudioError, ValueError)):
                Rack(RATE, session.dsp).process(audio(), [effect(kind, settings)])

    def test_undo_on_disk_uses_at_most_half_of_the_available_space(self):
        with patch.object(storage, 'MEMORY_THRESHOLD', 100):
            document = Document(audio(), RATE)
            for _ in range(6):
                document.apply('gain', initial=.9)
            self.assertEqual(len(document.undo_stack), 6)
            with patch.object(storage, 'free_space', return_value=2 * audio().nbytes):
                document.apply('gain', initial=.9)
            self.assertEqual(len(document.undo_stack), 2)
            document.undo(); document.undo()
            with patch.object(storage, 'free_space', return_value=0):
                document.apply('gain', initial=.9)
            self.assertEqual(len(document.undo_stack), 1)


class RecoveryTests(FolderTest):
    def setUp(self):
        super().setUp()
        env = patch.dict(os.environ, {'SOUNDSAUSAGE_CACHE_DIR': str(self.folder / 'work')})
        env.start(); self.addCleanup(env.stop)

    def journal(self, document):
        """Leave a journal behind as a crashed instance does."""
        recovery = Recovery(); recovery.checkpoint(document, Session(RATE, 1)); recovery.owner.close()
        entries = candidates()
        self.assertEqual(len(entries), 1)
        return entries[0]

    def test_too_long_name_of_an_older_version_still_restores(self):
        document = Document(audio(), RATE); document.apply('gain', initial=.5)
        document.display_name = 'x' * (MAX_NAME + 12)
        owner = self.journal(document)
        self.assertEqual(restore(owner)[0].display_name, 'x' * MAX_NAME)
        discard(owner)

    def test_file_stamp_survives_recovery(self):
        document = Document(audio(), RATE); document.apply('gain', initial=.5)
        document.file_stamp = (123, 456)
        owner = self.journal(document)
        self.assertEqual(restore(owner)[0].file_stamp, (123, 456))
        discard(owner)

    def test_restored_folder_stays_locked_while_undo_uses_its_buffers(self):
        code = '''
import os, numpy as np
from soundsausage.document import Document
from soundsausage.session import Session
from soundsausage.recovery import Recovery
document=Document(np.ones((600,2),np.float32)/2,48000);document.apply('gain',initial=.5)
Recovery().checkpoint(document,Session(48000,1));os._exit(23)
'''
        env = {**os.environ, 'PYTHONPATH': str(ROOT / 'src')}
        self.assertEqual(subprocess.run([sys.executable, '-c', code], env=env).returncode, 23)
        owner, = candidates()
        document, session, mode, editing = restore(owner)
        folders = {storage.lease_of(piece).path.parent for piece in document._pieces}
        recovery = Recovery(); recovery.checkpoint(document, session, mode, editing)
        discard(owner); owner.close()
        document.apply('gain', initial=.5)
        recovery.checkpoint(document, session, mode, editing)
        collect = [sys.executable, '-c', 'from soundsausage.recovery import collect_orphans; collect_orphans()']
        subprocess.run(collect, env=env, check=True)
        self.assertTrue(all(list(folder.glob('*.buffer')) for folder in folders))
        document.undo()
        recovery.checkpoint(document, session, mode, editing)  # The journal needs the old buffer again.
        self.assertTrue(all(storage.lease_of(piece).path.is_file() for piece in document._pieces))
        recovery.close()


class WindowTests(FolderTest):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        super().setUp()
        self.window = MainWindow(Document(audio(), RATE), no_audio=True)
        self.addCleanup(self.close_window)
        self.errors = []
        self.window.error = lambda title, message: self.errors.append(str(message))

    def close_window(self):
        self.window.document.mark_saved(); self.window.session.mark_saved()
        self.window.close(); self.app.processEvents()

    def answer(self, button):
        return patch('soundsausage.window.QMessageBox.question', return_value=button)

    def choose(self, path, kind=''):
        return patch('soundsausage.i18n_widgets.QFileDialog.getSaveFileName', return_value=(str(path), kind))

    def test_messages_and_labels_show_markup_literally(self):
        seen = []

        def inspect():
            for box in self.app.topLevelWidgets():
                if isinstance(box, QMessageBox) and box.isVisible():
                    seen.append((box.textFormat(), box.text())); box.reject()
        QTimer.singleShot(0, inspect)
        AppMessageBox.warning(self.window, 'Open Session', MARKUP)
        self.assertEqual(seen, [(Qt.TextFormat.PlainText, MARKUP)])
        self.assertEqual(QLabel(MARKUP).textFormat(), Qt.TextFormat.PlainText)
        session, _ = session_with_clip()
        session.configure_track(session.tracks[0].id, name=MARKUP)
        self.window.multitrack.set_session(session)
        dialog = TrackEffectsDialog(self.window.multitrack, session.tracks[0].id)
        self.assertEqual((dialog.name.textFormat(), dialog.name.text()), (Qt.TextFormat.PlainText, MARKUP))
        dialog.close(); dialog.deleteLater()

    def test_language_can_change_while_a_window_with_a_list_is_open(self):
        manager = install_language(self.app); previous = language()
        self.addCleanup(manager.set_language, previous, False)
        session, _ = session_with_clip()
        self.window.multitrack.set_session(session)
        dialog = TrackEffectsDialog(self.window.multitrack, session.tracks[0].id)
        self.addCleanup(dialog.deleteLater)
        for code, title in (('nl', 'Spooreffecten'), ('en', 'Track Effects')):
            manager.set_language(code, False)
            self.assertEqual(dialog.windowTitle(), title)

    def test_question_returns_the_chosen_button_and_escape_cancels(self):
        kinds = QMessageBox.StandardButton
        for action, expected in ((lambda box: box.button(kinds.Yes).click(), kinds.Yes),
                                 (lambda box: box.reject(), kinds.Cancel)):
            def press():
                for box in self.app.topLevelWidgets():
                    if isinstance(box, QMessageBox) and box.isVisible():
                        action(box)
            QTimer.singleShot(0, press)
            self.assertEqual(AppMessageBox.question(self.window, 'a', 'b', kinds.Yes | kinds.Cancel, kinds.Cancel), expected)

    def test_session_save_as_asks_before_the_completed_name_replaces_a_project(self):
        existing = self.folder / 'song.celp'; existing.write_bytes(b'keep')
        self.window.session = session_with_clip()[0]
        with self.choose(self.folder / 'song'):
            with self.answer(QMessageBox.StandardButton.Cancel) as question:
                self.assertFalse(self.window.save_session(True))
            question.assert_called_once()
            self.assertEqual(existing.read_bytes(), b'keep')
            with self.answer(QMessageBox.StandardButton.Yes):
                self.assertTrue(self.window.save_session(True))
        load_project(existing)
        with self.choose(self.folder / 'song.v2'), self.answer(QMessageBox.StandardButton.Cancel) as question:
            self.assertTrue(self.window.save_session(True))
        question.assert_not_called()
        self.assertTrue((self.folder / 'song.v2.celp').is_file())

    def test_save_asks_when_another_program_changed_the_file(self):
        path = self.folder / 'a.wav'; write_wav(path, audio(), RATE)
        self.assertTrue(self.window.load_path(path))
        with self.answer(QMessageBox.StandardButton.Cancel) as question:
            self.window.document.apply('gain', initial=.5)
            self.assertTrue(self.window.save_waveform()); self.assertTrue(self.window.save_waveform())
            question.assert_not_called()
            write_wav(path, audio(900), RATE); outside = path.read_bytes()
            self.window.document.apply('gain', initial=.5)
            self.assertFalse(self.window.save_waveform())
            question.assert_called_once()
        self.assertEqual(path.read_bytes(), outside)
        self.assertTrue(self.window.document.dirty)
        with self.answer(QMessageBox.StandardButton.Yes):
            self.assertTrue(self.window.save_waveform())
        self.assertEqual(len(read_wav(path).samples), 600)

    def test_project_save_asks_when_another_program_changed_it(self):
        path = self.folder / 'a.celp'; save_project(session_with_clip()[0], path)
        self.assertTrue(self.window.load_path(path))
        os.utime(path, (1, 1))
        with self.answer(QMessageBox.StandardButton.Cancel) as question:
            self.assertFalse(self.window.save_session())
        question.assert_called_once()

    def test_mp3_with_a_lower_sample_rate_needs_a_choice(self):
        for rate, asked in ((96000, True), (48000, False), (22050, False)):
            self.window.document = Document(audio(), rate)
            with self.choose(self.folder / 'a.mp3', 'x'), self.answer(QMessageBox.StandardButton.Cancel) as question:
                path, _ = self.window._save_path('Save a Waveform', encoding='mp3_192')
            self.assertEqual((question.called, path is None), (asked, asked), rate)

    def test_apply_to_clip_keeps_unsaved_edits_of_a_saved_copy_dirty(self):
        session, clip = session_with_clip('n' * MAX_NAME)
        self.window.session = session
        self.window.edit_clip_copy(clip)
        self.assertEqual(len(self.window.document.display_name), MAX_NAME)
        self.window.document.apply('gain', initial=.5)
        self.window.apply_waveform_to_clip()
        self.assertFalse(self.window.document.dirty)
        self.window.document.path = self.folder / 'copy.wav'
        self.window.document.apply('gain', initial=.5)
        self.window.apply_waveform_to_clip()
        self.assertTrue(self.window.document.dirty)

    def test_restore_covered_audio_from_the_clip_menu(self):
        session, clip = session_with_clip()
        session.configure_clip(clip, punch_ranges=((100, 200, 10),))
        self.window.session = session; self.window.set_mode('multitrack')
        self.window.show(); self.app.processEvents()
        timeline = self.window.multitrack.timeline
        rectangle = timeline.clip_rect(session.find_clip(clip)[1], 0)
        point = QPoint(int(rectangle.center().x()), int(rectangle.top()) + 8)

        def choose(menu, *_):
            next(a for a in menu.actions() if 'Covered' in a.text() or 'edekte' in a.text()).trigger()
        with patch('soundsausage.multitrack.QMenu.exec', choose):
            timeline.contextMenuEvent(QContextMenuEvent(QContextMenuEvent.Reason.Mouse, point, timeline.mapToGlobal(point)))
        self.assertEqual(session.find_clip(clip)[1].punch_ranges, ())
        session.undo()
        self.assertTrue(session.find_clip(clip)[1].punch_ranges)

    def test_selftest_recording_leaves_the_users_settings_alone(self):
        window = self.window
        window.no_audio = False
        for remember, expected in ((False, []), (True, ['recording/offset_ms'])):
            with patch.object(window.audio_devices, 'settings') as settings, \
                    patch.object(window.recorder, 'start', return_value=False):
                window.start_recording(rate=RATE, remember=remember)
            self.assertEqual([call.args[0] for call in settings.setValue.call_args_list], expected)
        window.no_audio = True

    def test_damaged_effect_reports_an_error_in_mixdown_and_editor(self):
        session, _ = session_with_clip()
        session.configure_track(session.tracks[0].id, effects=(effect('channel_mix'),))
        self.window.session = session; self.window.set_mode('multitrack')
        target = self.folder / 'mix.wav'
        with patch.object(self.window, '_save_path', return_value=(target, 'pcm16')):
            self.window.mixdown()
        self.assertEqual(len(self.errors), 1); self.assertFalse(target.exists())
        dialog = TrackEffectsDialog(self.window.multitrack, session.tracks[0].id)
        dialog.effects.setCurrentRow(0)
        with patch('soundsausage.trackfx_ui.QMessageBox.warning') as warning:
            dialog.edit_selected()
        warning.assert_called_once(); dialog.close(); dialog.deleteLater()


if __name__ == '__main__':
    unittest.main()
