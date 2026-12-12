"""VST3 bundle selection and a generic parameter editor with saved component state."""
from .i18n import Literal
from pathlib import Path
from PySide6.QtCore import QFileSystemWatcher, QSignalBlocker, Qt, QTimer
from PySide6.QtWidgets import QVBoxLayout, QHBoxLayout
from .i18n_widgets import QDialogButtonBox
from .i18n_widgets import QDialog, QComboBox, QPushButton, QLabel, QDoubleSpinBox, QFileDialog
from .amplitude_ui import EffectDialog, spin
from .plugins import read_registry, scan_plugin, PluginProcess
from .progress_ui import long_operation
from .icons import make_icon
from .theme import colors
from . import paths


def vst3_folders():
    """Standard VST3 locations of the platform, the first existing one is the starting folder."""
    if paths.WINDOWS:
        import os
        common=[os.environ.get(name) for name in ('COMMONPROGRAMFILES','CommonProgramW6432')]
        local=os.environ.get('LOCALAPPDATA')
        return [Path(p)/'VST3' for p in common if p]+([Path(local)/'Programs/Common/VST3'] if local else [])
    return [Path.home()/'.vst3',Path('/usr/lib/vst3'),Path('/usr/local/lib/vst3')]


class PluginControls:
    def add_plugin_controls(self, layout, model, saved=None):
        self.session = model
        self.saved = saved
        self.process = None
        self.values = {}
        self.parameters = []
        self.plugin_files = QFileSystemWatcher(self)
        self.plugin_files.fileChanged.connect(self.refresh_available)
        self.plugin_files.directoryChanged.connect(self.refresh_available)
        row=QHBoxLayout();self.plugin=QComboBox();row.addWidget(self.plugin,1)
        # LV2 and LADSPA are Linux plug-in formats; on Windows only VST3 remains.
        self.format=QComboBox();self.format.addItems(['VST3'] if paths.WINDOWS else ['VST3','LV2','LADSPA']);row.addWidget(self.format)
        self.format.setVisible(not paths.WINDOWS)
        add=QPushButton(make_icon('plugin',colors()),'Add Plug-in…');add.clicked.connect(self.add_bundle);row.addWidget(add);layout.addLayout(row)
        self.status=QLabel();self.status.setWordWrap(True);layout.addWidget(self.status)
        self.parameter=QComboBox();self.parameter.setEditable(True);self.parameter.setInsertPolicy(QComboBox.InsertPolicy.NoInsert)
        layout.addWidget(QLabel('Parameter'));layout.addWidget(self.parameter)
        row=QHBoxLayout();row.addWidget(QLabel('Normalized value'))
        self.value=QDoubleSpinBox();self.value.setRange(0,100);self.value.setDecimals(6);self.value.setSuffix(' %');self.value.setKeyboardTracking(False)
        row.addWidget(self.value);layout.addLayout(row)
        self.display=QLabel();layout.addWidget(self.display)
        self.editor_button=QPushButton('Open Plug-in Window');self.editor_button.clicked.connect(self.open_editor);layout.addWidget(self.editor_button)
        self.editor_timer=QTimer(self);self.editor_timer.setInterval(300);self.editor_timer.timeout.connect(self.poll_editor)
        self.dirty_values={}
        self.plugin.currentIndexChanged.connect(self.load_plugin);self.parameter.currentIndexChanged.connect(self.show_parameter)
        self.value.valueChanged.connect(self.change_value)

    def reload(self,key=None):
        registry = read_registry()
        self.watch_files(registry)
        with QSignalBlocker(self.plugin):
            self.plugin.clear()
            for identifier, entry in sorted(registry.items(), key=lambda item: item[1]['name'].casefold()):
                self.plugin.addItem(Literal(entry['name']), identifier)
            if key is not None:
                self.plugin.setCurrentIndex(self.plugin.findData(key))
        self.load_plugin()

    def watch_files(self, registry):
        desired = {entry['path'] for entry in registry.values()}
        desired.update(entry['bundle'] for entry in registry.values() if entry.get('format') == 'LV2')
        watched = set(self.plugin_files.files()) | set(self.plugin_files.directories())
        if watched - desired:
            self.plugin_files.removePaths(list(watched - desired))
        if desired - watched:
            self.plugin_files.addPaths(list(desired - watched))

    def refresh_available(self, *_):
        registry = read_registry()
        self.watch_files(registry)
        selected = self.plugin.currentData()
        with QSignalBlocker(self.plugin):
            for index in reversed(range(self.plugin.count())):
                if self.plugin.itemData(index) not in registry:
                    self.plugin.removeItem(index)
            if selected not in registry:
                self.plugin.setCurrentIndex(-1)
        if selected is not None and selected not in registry:
            self.load_plugin()

    @long_operation
    def add_bundle(self):
        format=self.format.currentText();folder={'VST3':'vst3','LV2':'lv2','LADSPA':'ladspa'}[format]
        folders=vst3_folders() if format=='VST3' else [Path.home()/('.'+folder),Path('/usr/lib')/folder,Path('/usr/local/lib')/folder]
        default=next((p for p in folders if p.is_dir()),Path.home())
        if paths.WINDOWS:
            # A Windows .vst3 is a single DLL or a bundle folder; inside a bundle, choose the .vst3 in Contents\x86_64-win.
            path=QFileDialog.getOpenFileName(self,'Choose a VST3 plug-in',str(default),'VST3 plug-ins (*.vst3)')[0]
        else:
            path=(QFileDialog.getOpenFileName(self,'Choose a LADSPA shared library',str(default),'Shared libraries (*.so)')[0]
                  if format=='LADSPA' else QFileDialog.getExistingDirectory(self,'Choose an installed plug-in bundle',str(default)))
        if not path:return
        try:
            entries = scan_plugin(path, format)
            saved_key = self.saved.get('plugin_id') if self.saved else None
            entry = next((item for item in entries if item['id'] == saved_key), entries[0])
            if self.saved and (entry['id'] != saved_key or
                               self.saved.get('fingerprint', entry['fingerprint']) != entry['fingerprint']):
                self.saved = None
            self.reload(entry['id'])
        except (ValueError,OSError,RuntimeError) as error:self.status.setText(str(error))

    def load_plugin(self,*_):
        self.editor_timer.stop();self.dirty_values={}
        if self.process is not None:self.process.close();self.process=None
        self.parameters=[];self.parameter.clear();key=self.plugin.currentData()
        self.display.setText('')
        saved_missing = self.saved is not None and self.plugin.findData(self.saved.get('plugin_id')) < 0
        self.plugin.setPlaceholderText('Missing plug-in' if saved_missing else '')
        self.button_box.button(QDialogButtonBox.StandardButton.Ok).setEnabled(False)
        try:
            if key is None:
                if saved_missing:
                    raise ValueError('This plug-in is missing. Add its installed bundle or library to restore the effect.')
                raise ValueError('Add an installed VST3 plug-in to choose an effect.' if paths.WINDOWS else 'Add an installed Linux plug-in to choose an effect.')
            entry=read_registry().get(key)
            if entry is None:
                self.refresh_available()
                raise ValueError('This plug-in is missing. Add its installed bundle or library to restore the effect.')
            settings=self.saved if self.saved and self.saved.get('plugin_id')==key else dict(plugin_id=key,name=entry['name'],fingerprint=entry['fingerprint'])
            self.process=PluginProcess(settings,self.session.sample_rate)
            self.parameters=self.process.info['parameters'];self.values={str(p['id']):p['value'] for p in self.parameters if not p['readonly']}
            self.values.update(settings.get('values',{}))
            for parameter in self.parameters:self.parameter.addItem(Literal(parameter['name']),str(parameter['id']))
            latency=self.process.info['latency']*1000/self.session.sample_rate
            self.status.setText(f"{entry['name']} · Plug-in delay: {latency:.2f} ms (automatically compensated)" if latency else Literal(entry['name']))
            self.editor_button.setEnabled(entry.get('format')!='LADSPA')
            self.button_box.button(QDialogButtonBox.StandardButton.Ok).setEnabled(True);self.show_parameter()
        except (ValueError,OSError,RuntimeError) as error:self.status.setText(str(error));self.value.setEnabled(False);self.editor_button.setEnabled(False)
        apply_button = self.button_box.button(QDialogButtonBox.StandardButton.Apply)
        if apply_button is not None:
            apply_button.setEnabled(self.process is not None)

    def show_parameter(self,*_):
        index=self.parameter.currentIndex()
        if not 0<=index<len(self.parameters):self.value.setEnabled(False);return
        parameter=self.parameters[index];self.value.blockSignals(True)
        self.value.setValue(self.values.get(str(parameter['id']),parameter['value'])*100)
        self.value.setSingleStep(100/parameter['steps'] if parameter['steps']>0 else .1)
        self.value.setEnabled(not parameter['readonly']);self.value.blockSignals(False)
        self.display.setText(Literal(parameter.get('display',parameter.get('unit',''))))

    def change_value(self,value):
        index=self.parameter.currentIndex()
        if 0<=index<len(self.parameters) and not self.parameters[index]['readonly']:
            self.values[str(self.parameters[index]['id'])]=value/100
            self.dirty_values[str(self.parameters[index]['id'])]=value/100

    def flush_values(self):
        if self.dirty_values:
            self.process.helper.request(dict(op='parameters',values=self.dirty_values))
            self.dirty_values={}

    def open_editor(self):
        if self.process is None:return
        try:
            self.flush_values();self.process.open_editor();self.editor_timer.start()
        except (ValueError,OSError,RuntimeError) as error:self.status.setText(str(error))

    def poll_editor(self):
        if self.process is None:return
        try:
            self.flush_values();snapshot=self.process.snapshot()
            self.parameters=snapshot['info']['parameters']
            self.values={str(p['id']):p['value'] for p in self.parameters if not p['readonly']}
            self.show_parameter()
        except (ValueError,OSError,RuntimeError) as error:
            self.editor_timer.stop();self.status.setText(str(error))

    def settings(self):
        if self.process is None:raise ValueError('Choose an available plug-in effect.')
        self.flush_values()
        key = self.plugin.currentData()
        entry = read_registry().get(key)
        if entry is None:
            self.refresh_available()
            raise ValueError('This plug-in is missing. Add its installed bundle or library to restore the effect.')
        snapshot=self.process.snapshot()
        self.values={str(p['id']):p['value'] for p in snapshot['info']['parameters'] if not p['readonly']}
        return dict(plugin_id=key,name=entry['name'],fingerprint=entry['fingerprint'],values=self.values.copy(),state=snapshot['state'])

    def close_processor(self):
        self.editor_timer.stop()
        if self.process is not None:self.process.close();self.process=None


class PluginDialog(PluginControls, QDialog):
    def __init__(self, session, parent=None, saved=None):
        super().__init__(parent)
        self.setWindowTitle('External Track Effect')
        self.resize(610, 330)
        layout = QVBoxLayout(self)
        self.add_plugin_controls(layout, session, saved)
        note=QLabel('Apply updates the track while playback continues.\nThe project keeps parameter values and the plug-in state. The plug-in itself stays installed separately.')
        note.setWordWrap(True);layout.addWidget(note)
        self.button_box=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept);self.button_box.rejected.connect(self.reject);layout.addWidget(self.button_box)
        self.reload(saved.get('plugin_id') if saved else None)

    def done(self,result):
        self.editor_timer.stop()
        # The rack reads settings immediately after Accepted; close after deleteLater.
        if result!=QDialog.DialogCode.Accepted and self.process is not None:self.process.close();self.process=None
        super().done(result)


class WavePluginDialog(PluginControls, EffectDialog):
    effect_name = 'plugin'

    def __init__(self, document, parent=None, no_audio=False):
        super().__init__(document, parent, no_audio)
        self.setWindowTitle('External Plug-in')
        self.resize(610, 390)
        self.accepted_settings = None
        layout = QVBoxLayout(self)
        self.add_plugin_controls(layout, document)
        row = QHBoxLayout()
        row.addWidget(QLabel('Maximum effect tail'))
        self.tail = spin(5, 0, 60, ' s', 2)
        row.addWidget(self.tail)
        layout.addLayout(row)
        note = QLabel('The tail mixes with the following audio and can extend the waveform.')
        note.setWordWrap(True)
        layout.addWidget(note)
        self.add_footer(layout)
        self.reload()

    def load_plugin(self, *_):
        self.stop_preview()
        super().load_plugin()
        self.preview_button.setEnabled(self.process is not None and not self.no_audio)

    def settings(self):
        if self.accepted_settings is not None:
            return self.accepted_settings
        return dict(plugin=super().settings(), tail_seconds=self.tail.value())

    def accept(self):
        try:
            self.accepted_settings = self.settings()
        except (ValueError, OSError, RuntimeError) as error:
            self.status.setText(str(error))
            return
        super().accept()

    def done(self, result):
        self.close_processor()
        super().done(result)
