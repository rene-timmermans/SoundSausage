"""File chooser shared by the waveform and session Open actions."""
from pathlib import Path

from PySide6.QtWidgets import QComboBox, QFileDialog, QFileSystemModel, QLabel, QSizePolicy

from .i18n import tr


class OpenFileDialog(QFileDialog):
    settings_key = "ui/recent_open_locations"
    limit = 10

    def __init__(self, parent, title, name_filter):
        super().__init__(parent)
        self.setOption(QFileDialog.Option.DontUseNativeDialog)
        self.setWindowTitle(tr(title))
        self.setFileMode(QFileDialog.FileMode.ExistingFile)
        self.setNameFilter(tr(name_filter))
        self.settings = parent.ui_settings

        self.locations = QComboBox(self)
        self.locations.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        label = QLabel(tr("Recent locations"), self)
        label.setBuddy(self.locations)
        layout = self.layout()
        row = layout.rowCount()
        layout.addWidget(label, row, 0)
        layout.addWidget(self.locations, row, 1)

        self.refresh_locations()
        if self.locations.count():
            self.setDirectory(self.locations.itemText(0))
        # Typed paths and the Back button also change the model's root.
        self.findChild(QFileSystemModel).rootPathChanged.connect(self.remember_directory)
        self.locations.textActivated.connect(self.visit_directory)

    def saved_locations(self):
        saved = self.settings.value(self.settings_key, [], type=list)
        return [folder for folder in saved if isinstance(folder, str) and Path(folder).is_absolute()]

    def refresh_locations(self):
        self.locations.clear()
        self.locations.addItems([folder for folder in self.saved_locations() if Path(folder).is_dir()])
        self.locations.setEnabled(self.locations.count() > 0)

    def visit_directory(self, folder):
        if Path(folder).is_dir():
            self.setDirectory(folder)
        else:
            self.refresh_locations()

    def remember_directory(self, folder):
        if not folder or not Path(folder).is_dir():
            return
        recent = [folder] + [other for other in self.saved_locations() if other != folder]
        self.settings.setValue(self.settings_key, recent[:self.limit])
        self.refresh_locations()

    def choose_file(self):
        try:
            if self.exec() == QFileDialog.DialogCode.Accepted:
                path = self.selectedFiles()[0]
                self.remember_directory(str(Path(path).parent))
                return path
            return None
        finally:
            self.deleteLater()
