"""
Виджет списка загруженных файлов с возможностью удаления и отображения статуса.
"""
import os
import logging
from typing import List, Dict, Any

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                            QLabel, QGroupBox, QTableWidget, QHeaderView,
                            QTableWidgetItem, QMessageBox)
from PyQt5.QtCore import Qt, pyqtSignal

logger = logging.getLogger(__name__)


class FileListWidget(QWidget):
    """Виджет списка загруженных файлов."""
    
    # Сигнал при удалении файла
    file_removed = pyqtSignal(str)  # путь к файлу
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.loaded_files = []  # список dict с ключами: path, type, rows, time_range, adapter, skip_loading
        self.init_ui()
    
    def init_ui(self):
        layout = QVBoxLayout()
        
        # Группа "Загруженные файлы"
        group = QGroupBox("Загруженные файлы")
        group_layout = QVBoxLayout()
        
        # Таблица файлов
        self.files_table = QTableWidget()
        self.files_table.setColumnCount(5)
        self.files_table.setHorizontalHeaderLabels(["Имя файла", "Тип", "Строк", "Временной диапазон", "Действия"])
        self.files_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.files_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.files_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        self.files_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.files_table.setMaximumHeight(200)
        self.files_table.setVisible(False)  # Показываем только когда есть файлы
        
        group_layout.addWidget(self.files_table)
        group.setLayout(group_layout)
        layout.addWidget(group)
        
        # Статус загрузки
        self.status_label = QLabel("Нет загруженных файлов")
        self.status_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.status_label)
        
        self.setLayout(layout)
    
    def add_file(self, file_info: Dict[str, Any]):
        """Добавить файл в список."""
        # Проверяем, нет ли уже такого файла
        for f in self.loaded_files:
            if f['path'] == file_info['path']:
                logger.warning(f"Файл уже загружен: {file_info['path']}")
                return False
        
        self.loaded_files.append(file_info)
        self._update_table()
        self._update_status()
        logger.info(f"Файл добавлен в список: {file_info['path']}")
        return True
    
    def remove_file(self, file_path: str):
        """Удалить файл из списка."""
        removed = False
        for i, f in enumerate(self.loaded_files):
            if f['path'] == file_path:
                self.loaded_files.pop(i)
                removed = True
                break
        
        if removed:
            self._update_table()
            self._update_status()
            self.file_removed.emit(file_path)
            logger.info(f"Файл удалён из списка: {file_path}")
        return removed
    
    def clear_files(self):
        """Очистить список файлов."""
        self.loaded_files.clear()
        self._update_table()
        self._update_status()
        logger.info("Список файлов очищен")
    
    def get_files(self) -> List[Dict[str, Any]]:
        """Получить список загруженных файлов."""
        return self.loaded_files.copy()
    
    def _update_table(self):
        """Обновить таблицу файлов."""
        self.files_table.setRowCount(len(self.loaded_files))
        
        for row, file_info in enumerate(self.loaded_files):
            # Имя файла
            name = os.path.basename(file_info['path']) if file_info['path'] != "Загружено из меню" else file_info['path']
            self.files_table.setItem(row, 0, QTableWidgetItem(name))
            
            # Тип
            self.files_table.setItem(row, 1, QTableWidgetItem(file_info.get('type', 'неизвестно')))
            
            # Количество строк
            rows = str(file_info.get('rows', 0))
            self.files_table.setItem(row, 2, QTableWidgetItem(rows))
            
            # Временной диапазон
            time_range = file_info.get('time_range', 'неизвестно')
            self.files_table.setItem(row, 3, QTableWidgetItem(time_range))
            
            # Кнопка удаления
            btn = QPushButton("Удалить")
            btn.clicked.connect(lambda checked, fp=file_info['path']: self._on_delete_clicked(fp))
            self.files_table.setCellWidget(row, 4, btn)
        
        # Показывать таблицу, если есть файлы
        self.files_table.setVisible(len(self.loaded_files) > 0)
    
    def _update_status(self):
        """Обновить статусную строку."""
        count = len(self.loaded_files)
        if count == 0:
            self.status_label.setText("Нет загруженных файлов")
        elif count == 1:
            file_info = self.loaded_files[0]
            name = os.path.basename(file_info['path']) if file_info['path'] != "Загружено из меню" else file_info['path']
            self.status_label.setText(f"Загружен файл: {name}")
        else:
            self.status_label.setText(f"Загружено файлов: {count}")
    
    def _on_delete_clicked(self, file_path: str):
        """Обработчик нажатия кнопки удаления."""
        reply = QMessageBox.question(self, "Удаление файла",
                                     f"Удалить файл '{os.path.basename(file_path)}' из списка?",
                                     QMessageBox.Yes | QMessageBox.No,
                                     QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.remove_file(file_path)