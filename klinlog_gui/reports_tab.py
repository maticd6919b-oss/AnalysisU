"""
Вкладка для просмотра и сохранения отчётов анализа.
"""

import logging
from typing import Optional

from PyQt5.QtWidgets import QWidget, QVBoxLayout, QPushButton, QTextEdit, QFileDialog, QMessageBox, QLabel
from PyQt5.QtGui import QFont
from PyQt5.QtCore import Qt

logger = logging.getLogger(__name__)


class ReportsTab(QWidget):
    """Вкладка, предназначенная только для текста отчёта и его сохранения."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.report_text = ""
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout()

        title = QLabel("Отчёты")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        self.report_edit = QTextEdit()
        self.report_edit.setReadOnly(True)
        self.report_edit.setFont(QFont("Monospace", 9))
        self.report_edit.setPlaceholderText("Отчёт появится после выполнения анализа")
        layout.addWidget(self.report_edit, stretch=1)

        button_row = QVBoxLayout()
        self.btn_save_report = QPushButton("Сохранить отчёт")
        self.btn_save_report.clicked.connect(self.save_report)
        self.btn_save_report.setEnabled(False)
        button_row.addWidget(self.btn_save_report)
        layout.addLayout(button_row)

        self.setLayout(layout)

    def set_report_text(self, report: Optional[str]):
        """Установить текст отчёта и обновить доступность сохранения."""
        self.report_text = report or ""
        self.report_edit.setPlainText(self.report_text)
        self.report_edit.moveCursor(self.report_edit.textCursor().Start)
        self.btn_save_report.setEnabled(bool(self.report_text))

    def clear_report(self):
        """Очистить отчёт."""
        self.set_report_text("")

    def save_report(self):
        """Сохранить текущий отчёт в файл."""
        if not self.report_text:
            QMessageBox.warning(self, "Ошибка", "Нет отчёта для сохранения.")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить отчёт",
            "",
            "Markdown (*.md);;Текстовые файлы (*.txt);;Все файлы (*)"
        )

        if not file_path:
            return

        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(self.report_text)
            logger.info("Отчёт сохранён в %s", file_path)
            QMessageBox.information(self, "Отчёт сохранён", f"Отчёт сохранён в {file_path}")
        except Exception as e:
            logger.exception("Не удалось сохранить отчёт")
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить отчёт: {e}")
