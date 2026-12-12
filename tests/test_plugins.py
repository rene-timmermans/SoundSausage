"""An independent VST3 binary exercises discovery, ABI, state and process isolation."""
from dataclasses import replace
import json
import os
from pathlib import Path
import shutil
import tempfile
import time
import unittest
from unittest.mock import patch
import numpy as np
from PySide6.QtWidgets import QApplication, QDialogButtonBox
from PySide6.QtCore import Qt,QEvent
from PySide6.QtGui import QKeyEvent

from soundsausage.plugins import scan_plugin, PluginProcess, read_registry
from soundsausage.trackfx import effect
from soundsausage.session import Session
from soundsausage.project import save_project,load_project
from soundsausage.mixing import SessionStream
from soundsausage.plugins_ui import PluginDialog, WavePluginDialog
from soundsausage.document import Document
from soundsausage.recovery import Recovery,restore
from native_build import vst3_fixture, PLUGIN_SUFFIX, PLUGIN_ARCHITECTURE, WINDOWS

ROOT=Path(__file__).resolve().parents[1]


class PluginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app=QApplication.instance() or QApplication([])
        cls.binary=ROOT/('build/vst3-test-gain'+PLUGIN_SUFFIX)
        vst3_fixture(cls.binary)
        cls.auxiliary=ROOT/('build/vst3-test-auxiliary'+PLUGIN_SUFFIX)
        cls.required_auxiliary=ROOT/('build/vst3-test-required-auxiliary'+PLUGIN_SUFFIX)
        for binary,extra in ((cls.auxiliary,[]),(cls.required_auxiliary,['SOUNDSAUSAGE_TEST_REQUIRED_AUX'])):
            vst3_fixture(binary,'SOUNDSAUSAGE_TEST_AUX_BUSES',*extra)
    def setUp(self):
        self.folder=tempfile.TemporaryDirectory();self.path=Path(self.folder.name)
        self.env=patch.dict(os.environ,{'SOUNDSAUSAGE_PLUGIN_REGISTRY':str(self.path/'registry.json'),
                                      'SOUNDSAUSAGE_CACHE_DIR':str(self.path/'work')});self.env.start()
        self.entry=scan_plugin(self.binary)[0]
        self.settings=dict(plugin_id=self.entry['id'],name=self.entry['name'],fingerprint=self.entry['fingerprint'],values={'0':.25})
    def tearDown(self):self.env.stop();self.folder.cleanup()

    def test_bundle_scan_metadata_and_stereo_audio_cross_real_vst3_abi(self):
        bundle=self.path/'Gain.vst3/Contents'/PLUGIN_ARCHITECTURE;bundle.mkdir(parents=True)
        shutil.copy2(self.binary,bundle/('Gain'+PLUGIN_SUFFIX));entry=scan_plugin(bundle.parents[1])[0]
        self.assertEqual(entry['name'],'SoundSausage Test Gain')
        processor=PluginProcess(self.settings,48000)
        try:
            data=np.arange(6000,dtype=np.float32).reshape(3000,2)/10000
            actual=data.copy();processor.process(actual);np.testing.assert_array_equal(actual,data*.5)
            self.assertEqual(processor.info['parameters'][0]['name'],'Gain')
        finally:processor.close()

    def test_optional_auxiliary_buses_stay_inactive_across_processing_and_state_restore(self):
        entry=scan_plugin(self.auxiliary)[0]
        settings=dict(plugin_id=entry['id'],fingerprint=entry['fingerprint'],values={'0':.25})
        data=np.linspace(-.6,.6,6000,dtype=np.float32).reshape(3000,2)
        processor=PluginProcess(settings,48000)
        try:
            actual=data.copy();processor.process(actual);np.testing.assert_array_equal(actual,data*.5)
            snapshot=processor.snapshot()
        finally:processor.close()
        # State deliberately reactivates the fixture's auxiliary buses. Restoring
        # must disable them again and keep their distinct pointer arrays valid.
        processor=PluginProcess(dict(settings,state=snapshot['state'],values={}),48000)
        try:
            actual=data.copy();processor.process(actual);np.testing.assert_array_equal(actual,data*.5)
            np.testing.assert_array_equal(data,np.linspace(-.6,.6,6000,dtype=np.float32).reshape(3000,2))
        finally:processor.close()

    def test_a_plugin_that_requires_auxiliary_routing_is_rejected(self):
        entry=scan_plugin(self.required_auxiliary)[0]
        with self.assertRaisesRegex(ValueError,'one stereo input and output bus'):
            PluginProcess(dict(plugin_id=entry['id'],fingerprint=entry['fingerprint']),48000)

    def test_parameter_and_component_state_survive_helper_restart_project_and_recovery(self):
        processor=PluginProcess(self.settings,8000)
        try:snapshot=processor.snapshot()
        finally:processor.close()
        self.assertTrue(snapshot['state'])
        # Restore only binary component state, without replaying parameter values.
        saved=dict(self.settings,state=snapshot['state'],values={})
        processor=PluginProcess(saved,8000)
        try:
            data=np.ones((27,2),np.float32);processor.process(data);np.testing.assert_array_equal(data,.5)
        finally:processor.close()
        s=Session(8000,1);s.import_audio([(np.full((2000,2),.2,np.float32),8000,'Source')])
        s.configure_track(s.selected_track,effects=(effect('plugin',saved),))
        path=self.path/'Project.celp';save_project(s,path);opened=load_project(path)
        self.assertEqual(opened.tracks,s.tracks);np.testing.assert_array_equal(opened.render(),s.render())
        s.configure_track(s.selected_track,gain=.75);manager=Recovery()
        try:
            manager.checkpoint(Document(),s);_,recovered,_,_=restore(manager.owner)
            self.assertEqual(recovered.tracks,s.tracks);np.testing.assert_array_equal(recovered.render(),s.render())
        finally:manager.close()

    def test_live_parameter_updates_reuse_the_helper_and_leave_source_unmodified(self):
        s=Session(8000,1);source=np.full((4096,2),.25,np.float32);s.import_audio([(source,8000,'Source')])
        spec=effect('plugin',self.settings);s.configure_track(s.selected_track,effects=(spec,))
        stream=SessionStream(s)
        try:
            np.testing.assert_array_equal(stream.read(1024),.125)
            helper=stream.racks[s.selected_track].processors[spec.id].plugin.helper.process.pid
            settings=dict(self.settings,values={'0':.75});s.configure_track(s.selected_track,effects=(effect('plugin',settings,key=spec.id),))
            np.testing.assert_array_equal(stream.read(1024),.375)
            self.assertEqual(stream.racks[s.selected_track].processors[spec.id].plugin.helper.process.pid,helper)
            np.testing.assert_array_equal(next(iter(s.media.values())).samples,source)
        finally:stream.close()

    def test_crashing_and_hanging_plugin_stops_only_the_helper(self):
        for key in ('3','4'):
            with self.subTest(parameter=key):
                settings=dict(self.settings,values={'0':.25,key:1})
                processor=PluginProcess(settings,8000)
                try:
                    with self.assertRaises(ValueError):processor.process(np.ones((16,2),np.float32))
                    self.assertIsNotNone(processor.helper.process.poll())
                finally:processor.close()
        safe=PluginProcess(self.settings,8000)
        try:
            data=np.ones((2,2),np.float32);safe.process(data);np.testing.assert_array_equal(data,.5)
        finally:safe.close()

    def test_missing_or_changed_plugin_is_not_executed_or_silently_bypassed(self):
        s=Session(8000,1);s.import_audio([(np.ones((100,2),np.float32),8000,'Source')])
        s.configure_track(s.selected_track,effects=(effect('plugin',self.settings),))
        path=self.path/'Project.celp';save_project(s,path);(self.path/'registry.json').unlink()
        opened=load_project(path);self.assertEqual(opened.tracks,s.tracks)
        with self.assertRaisesRegex(ValueError,'Missing plug-in'):opened.render()
        self.assertEqual(opened.frames,100)
        self.entry=scan_plugin(self.binary)[0]
        altered=dict(self.settings,fingerprint='0'*64)
        with self.assertRaisesRegex(ValueError,'differs'):PluginProcess(altered,8000)
        disabled=replace(opened.tracks[0].effects[0],enabled=False)
        opened.configure_track(opened.selected_track,effects=(disabled,));np.testing.assert_array_equal(opened.render(),1)

    def test_removed_binary_is_pruned_without_substituting_a_saved_track_effect(self):
        registry_path = self.path / 'registry.json'
        records = read_registry()
        missing = dict(self.entry, id='vst3:removed', name='Missing Fixture', path=str(self.path / 'removed'))
        records[missing['id']] = missing
        registry_path.write_text(json.dumps(records), 'utf-8')
        saved = dict(self.settings, plugin_id=missing['id'], name=missing['name'])
        session = Session(8000, 1)
        session.configure_track(session.selected_track, effects=(effect('plugin', saved),))
        for dialog in (WavePluginDialog(Document(), no_audio=True), PluginDialog(session, saved=saved)):
            try:
                self.assertEqual(dialog.plugin.count(), 1)
                self.assertEqual(dialog.plugin.itemData(0), self.entry['id'])
                if isinstance(dialog, PluginDialog):
                    self.assertIsNone(dialog.plugin.currentData())
                    self.assertFalse(dialog.button_box.button(QDialogButtonBox.StandardButton.Ok).isEnabled())
                    self.assertIn('missing', dialog.status.text().lower())
                else:
                    self.assertEqual(dialog.plugin.currentData(), self.entry['id'])
            finally:
                dialog.reject()
                dialog.deleteLater()
        self.assertEqual(json.loads(registry_path.read_text('utf-8')), {self.entry['id']: self.entry})
        self.assertEqual(session.tracks[0].effects[0].settings, saved)

    def test_disappearing_file_is_removed_from_an_open_picker_without_resetting_edits(self):
        other_file = self.path / ('other' + PLUGIN_SUFFIX)
        other_file.touch()
        other = dict(self.entry, id='vst3:other', name='Z Other', path=str(other_file))
        registry_path = self.path / 'registry.json'
        registry_path.write_text(json.dumps({self.entry['id']: self.entry, other['id']: other}), 'utf-8')
        dialog = WavePluginDialog(Document(), no_audio=True)
        try:
            dialog.value.setValue(67)
            processor = dialog.process
            self.assertEqual(dialog.plugin.count(), 2)
            other_file.unlink()
            deadline = time.monotonic() + 3
            while dialog.plugin.count() == 2 and time.monotonic() < deadline:
                self.app.processEvents()
                time.sleep(0.01)
            self.assertEqual(dialog.plugin.count(), 1)
            self.assertIs(dialog.process, processor)
            self.assertEqual(dialog.value.value(), 67)
        finally:
            dialog.reject()
            dialog.deleteLater()

    def test_readding_moved_bundle_restores_saved_track_parameters(self):
        registry_path = self.path / 'registry.json'
        registry_path.write_text(json.dumps({self.entry['id']: dict(self.entry, path=str(self.path / 'gone'))}), 'utf-8')
        bundle = self.path / 'Moved.vst3'
        binary = bundle / 'Contents' / PLUGIN_ARCHITECTURE / ('Moved' + PLUGIN_SUFFIX)
        binary.parent.mkdir(parents=True)
        shutil.copy2(self.binary, binary)
        dialog = PluginDialog(Session(8000, 1), saved=self.settings)
        try:
            self.assertEqual(dialog.plugin.count(), 0)
            picker = 'getOpenFileName' if WINDOWS else 'getExistingDirectory'
            choice = (str(binary), '') if WINDOWS else str(bundle)
            with patch('soundsausage.plugins_ui.QFileDialog.' + picker, return_value=choice):
                dialog.add_bundle()
            self.assertEqual(dialog.plugin.currentData(), self.entry['id'])
            self.assertEqual(dialog.value.value(), 25)
            self.assertTrue(binary.samefile(read_registry()[self.entry['id']]['path']))
        finally:
            dialog.reject()
            dialog.deleteLater()

    def test_waveform_dialog_snapshots_settings_and_skips_a_silent_tail(self):
        audio = np.full((3000, 2), 0.4, dtype=np.float32)
        document = Document(audio, 8000)
        document.select(900, 3000)
        dialog = WavePluginDialog(document, no_audio=True)
        try:
            dialog.value.setValue(25)
            dialog.tail.setValue(0.5)
            preview = dialog.preview_samples()
            np.testing.assert_array_equal(preview, audio[900:] * 0.5)
            dialog.accept()
            self.assertIsNone(dialog.process)
            document.apply(dialog.effect_name, **dialog.settings())
            self.assertEqual(document.frames, len(audio))
            np.testing.assert_array_equal(document.view(900), preview)
            np.testing.assert_array_equal(document.view(0, 900), audio[:900])
        finally:
            dialog.close_processor()
            dialog.deleteLater()

    def test_generic_parameter_editor_saves_applied_value_and_binary_state(self):
        s=Session(8000,1);dialog=PluginDialog(s,saved=self.settings)
        try:
            self.assertEqual(dialog.parameter.currentText(),'Gain');self.assertEqual(dialog.value.value(),25)
            dialog.value.setValue(75);settings=dialog.settings()
            self.assertEqual(settings['values']['0'],.75);self.assertTrue(settings['state'])
        finally:dialog.close_processor();dialog.reject();dialog.deleteLater();self.app.processEvents()

    @unittest.skipUnless(os.environ.get('SOUNDSAUSAGE_PLUGIN_UI_TEST')=='1','Native window check is enabled on the CI runners.')
    def test_custom_window_runs_native_callbacks_resizes_and_saves_changes(self):
        if not WINDOWS:self.assertTrue(os.environ.get('DISPLAY'),'Run the plug-in window checks under Xvfb.')
        processor=PluginProcess(self.settings,8000)
        try:
            processor.open_editor();deadline=time.monotonic()+4
            while time.monotonic()<deadline:
                snapshot=processor.snapshot()
                if snapshot['info']['parameters'][0]['value']==.75 and snapshot['editor_size']==[400,220]:break
                time.sleep(.02)
            self.assertEqual(snapshot['info']['parameters'][0]['value'],.75)
            self.assertEqual(snapshot['editor_size'],[400,220])
            self.assertTrue(processor.helper.request(dict(op='editor_key',key=65,code=145,modifiers=4))['handled'])
            snapshot=processor.snapshot();self.assertEqual(snapshot['info']['parameters'][0]['value'],.375)
            processor.close_editor();self.assertIsNone(processor.snapshot()['editor_size'])
            saved=dict(self.settings,values={},state=snapshot['state'])
        finally:processor.close()
        restored=PluginProcess(saved,8000)
        try:
            data=np.ones((100,2),np.float32);restored.process(data);np.testing.assert_array_equal(data,.75)
        finally:restored.close()

    def test_native_editor_keyboard_mapping_preserves_text_and_control_shortcuts(self):
        from soundsausage.plugin_editor import key_message
        event=QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier|Qt.KeyboardModifier.ShiftModifier,'A')
        self.assertEqual(key_message(event),(65,145,5))
        event=QKeyEvent(QEvent.Type.KeyPress,Qt.Key.Key_Return,Qt.KeyboardModifier.NoModifier,'\r')
        self.assertEqual(key_message(event),(0,4,0))

    def test_unregistered_project_cannot_supply_an_executable_path(self):
        with self.assertRaisesRegex(ValueError,'Unknown plug-in setting'):
            PluginProcess(dict(self.settings,path=str(self.binary)),8000)
        broken=self.path/('broken'+PLUGIN_SUFFIX);broken.write_text('not a shared object')
        with self.assertRaises(ValueError):scan_plugin(broken)
        self.assertEqual(list(read_registry()),[self.entry['id']])
