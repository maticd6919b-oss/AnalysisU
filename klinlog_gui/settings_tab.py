"""
Вкладка настроек.
"""
from PyQt5.QtWidgets import QWidget, QVBoxLayout

from .config_editor import ConfigEditorWidget


class SettingsTab(QWidget):
    """Вкладка настроек."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        self.config_editor = ConfigEditorWidget(self)
        layout.addWidget(self.config_editor)
