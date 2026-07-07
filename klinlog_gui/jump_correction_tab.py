"""
Вкладка коррекции скачков для GUI.
"""
import sys
import os
import logging
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QGroupBox,
                            QCheckBox, QPushButton, QLabel, QTextEdit,
                            QTableWidget, QTableWidgetItem, QHeaderView,
                            QProgressBar, QMessageBox, QSplitter)
from PyQt5.QtCore import Qt, pyqtSignal

from .jump_correction_widget_v2 import JumpCorrectionWidgetV2

logger = logging.getLogger(__name__)

class JumpCorrectionTab(QWidget):
    """Вкладка коррекции скачков."""
    
    data_corrected = pyqtSignal(object)  # Сигнал о скорректированных данных
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.parent_window = parent
        self.df = None
        self.df_corrected = None
        
        self.init_ui()
    
    def init_ui(self):
        """Инициализация интерфейса."""
        layout = QVBoxLayout()
        
        # Заголовок
        title_label = QLabel("<h2>Преобработка данных лога Klin</h2>")
        title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_label)
        
        # Описание
        desc_label = QLabel(
            "Улучшенный модуль коррекции скачков (V3) обнаруживает и корректирует скачки, "
            "вызванные переполнением (wrap-around) в данных лога Klin. Использует адаптивный "
            "детектор, учитывает масштабирование полей и физические ограничения углов. "
            "Поддерживаются угловые величины (360°, 180°), 16-битные целые (32768, 65536) "
            "и другие типы переполнения."
        )
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet("padding: 10px; background-color: #f0f0f0; border-radius: 5px;")
        layout.addWidget(desc_label)
        
        # Разделитель
        splitter = QSplitter(Qt.Vertical)
        
        # Виджет коррекции (улучшенная версия V2)
        self.jump_widget = JumpCorrectionWidgetV2()
        splitter.addWidget(self.jump_widget)
        
        # Группа предпросмотра данных
        preview_group = QGroupBox("Предпросмотр данных")
        preview_layout = QVBoxLayout()
        
        # Кнопки предпросмотра
        preview_buttons = QHBoxLayout()
        self.preview_original_btn = QPushButton("Показать исходные данные")
        self.preview_original_btn.clicked.connect(self.preview_original)
        self.preview_corrected_btn = QPushButton("Показать скорректированные данные")
        self.preview_corrected_btn.clicked.connect(self.preview_corrected)
        self.preview_corrected_btn.setEnabled(False)
        
        preview_buttons.addWidget(self.preview_original_btn)
        preview_buttons.addWidget(self.preview_corrected_btn)
        preview_buttons.addStretch()
        preview_layout.addLayout(preview_buttons)
        
        # Таблица предпросмотра
        self.preview_table = QTableWidget()
        self.preview_table.setColumnCount(6)
        self.preview_table.setHorizontalHeaderLabels([
            "Поле", "Min (исх.)", "Max (исх.)", "Min (корр.)", "Max (корр.)", "Изменение"
        ])
        self.preview_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.preview_table.setMaximumHeight(200)
        preview_layout.addWidget(self.preview_table)
        
        preview_group.setLayout(preview_layout)
        splitter.addWidget(preview_group)
        
        layout.addWidget(splitter)
        
        # Кнопки управления
        control_layout = QHBoxLayout()
        
        self.apply_to_analysis_btn = QPushButton("Применить к анализу")
        self.apply_to_analysis_btn.clicked.connect(self.apply_to_analysis)
        self.apply_to_analysis_btn.setEnabled(False)
        self.apply_to_analysis_btn.setStyleSheet("background-color: #4CAF50; color: white; font-weight: bold;")
        
        self.reset_btn = QPushButton("Сбросить коррекцию")
        self.reset_btn.clicked.connect(self.reset_correction)
        self.reset_btn.setEnabled(False)
        
        control_layout.addWidget(self.apply_to_analysis_btn)
        control_layout.addWidget(self.reset_btn)
        control_layout.addStretch()
        
        layout.addLayout(control_layout)
        
        self.setLayout(layout)
        
        # Подключаем сигналы
        self.jump_widget.correction_applied.connect(self.on_correction_applied)
    
    def set_data(self, df):
        """Установка данных для анализа."""
        self.df = df
        self.df_corrected = None
        self.jump_widget.set_data(df)
        self.preview_table.setRowCount(0)
        self.apply_to_analysis_btn.setEnabled(False)
        self.preview_corrected_btn.setEnabled(False)
        self.reset_btn.setEnabled(False)
        
        if df is not None:
            logger.info(f"Данные установлены во вкладку коррекции: {len(df)} строк")
    
    def on_correction_applied(self, df_corrected):
        """Обработка применения коррекции."""
        self.df_corrected = df_corrected
        self.apply_to_analysis_btn.setEnabled(True)
        self.preview_corrected_btn.setEnabled(True)
        self.reset_btn.setEnabled(True)
        
        # Обновляем предпросмотр
        self.update_preview()
        
        logger.info(f"Коррекция применена, данные готовы для анализа")
    
    def update_preview(self):
        """Обновление предпросмотра данных."""
        if self.df is None or self.df_corrected is None:
            return
        
        # Выбираем ключевые поля для отображения
        key_fields = ['uav_yaw', 'TARGET_ANGLE_YAW', 'yaw_control_angle',
                     'pitch_control_angle', 'ground_distance_target', 'tracker_offset_x',
                     'IMU_ANGLE_ROLL', 'IMU_ANGLE_PITCH', 'IMU_ANGLE_YAW']
        
        # Фильтруем только существующие поля
        existing_fields = [f for f in key_fields if f in self.df.columns and f in self.df_corrected.columns]
        
        self.preview_table.setRowCount(len(existing_fields))
        
        for i, field in enumerate(existing_fields):
            # Исходные значения
            orig_min = self.df[field].min()
            orig_max = self.df[field].max()
            
            # Скорректированные значения
            corr_min = self.df_corrected[field].min()
            corr_max = self.df_corrected[field].max()
            
            # Изменение
            change = "да" if not (orig_min == corr_min and orig_max == corr_max) else "нет"
            
            self.preview_table.setItem(i, 0, QTableWidgetItem(field))
            self.preview_table.setItem(i, 1, QTableWidgetItem(f"{orig_min:.2f}"))
            self.preview_table.setItem(i, 2, QTableWidgetItem(f"{orig_max:.2f}"))
            self.preview_table.setItem(i, 3, QTableWidgetItem(f"{corr_min:.2f}"))
            self.preview_table.setItem(i, 4, QTableWidgetItem(f"{corr_max:.2f}"))
            self.preview_table.setItem(i, 5, QTableWidgetItem(change))
    
    def preview_original(self):
        """Предпросмотр исходных данных."""
        if self.df is None:
            QMessageBox.information(self, "Информация", "Нет данных для предпросмотра")
            return
        
        # Показываем статистику
        stats_text = "=== Статистика исходных данных ===\n"
        stats_text += f"Всего записей: {len(self.df)}\n"
        stats_text += f"Всего полей: {len(self.df.columns)}\n"
        stats_text += f"Поля: {', '.join(list(self.df.columns)[:10])}...\n"
        
        QMessageBox.information(self, "Исходные данные", stats_text)
    
    def preview_corrected(self):
        """Предпросмотр скорректированных данных."""
        if self.df_corrected is None:
            QMessageBox.information(self, "Информация", "Нет скорректированных данных")
            return
        
        # Показываем статистику
        stats_text = "=== Статистика скорректированных данных ===\n"
        stats_text += f"Всего записей: {len(self.df_corrected)}\n"
        stats_text += f"Всего полей: {len(self.df_corrected.columns)}\n"
        
        # Считаем изменённые поля
        changed_fields = []
        for col in self.df.columns:
            if col in self.df_corrected.columns:
                if not self.df[col].equals(self.df_corrected[col]):
                    changed_fields.append(col)
        
        stats_text += f"Изменено полей: {len(changed_fields)}\n"
        if changed_fields:
            stats_text += f"Изменённые поля: {', '.join(changed_fields[:10])}"
            if len(changed_fields) > 10:
                stats_text += "..."
        
        QMessageBox.information(self, "Скорректированные данные", stats_text)
    
    def apply_to_analysis(self):
        """Применить скорректированные данные к анализу."""
        if self.df_corrected is None:
            QMessageBox.warning(self, "Ошибка", "Сначала выполните коррекцию скачков")
            return
        
        # Отправляем сигнал с скорректированными данными
        self.data_corrected.emit(self.df_corrected)
        
        # Обновляем данные в родительском окне
        if self.parent_window and hasattr(self.parent_window, 'current_log_data'):
            self.parent_window.current_log_data = self.df_corrected
        
        QMessageBox.information(self, "Успех", 
                              "Скорректированные данные применены к анализу. "
                              "Теперь все вкладки будут работать с исправленными данными.")
        
        logger.info("Скорректированные данные применены к анализу")
    
    def reset_correction(self):
        """Сброс коррекции к исходным данным."""
        reply = QMessageBox.question(self, "Сброс коррекции",
                                   "Вы уверены, что хотите сбросить коррекцию? "
                                   "Все изменения будут потеряны.",
                                   QMessageBox.Yes | QMessageBox.No)
        
        if reply == QMessageBox.Yes:
            self.df_corrected = None
            self.apply_to_analysis_btn.setEnabled(False)
            self.preview_corrected_btn.setEnabled(False)
            self.reset_btn.setEnabled(False)
            self.preview_table.setRowCount(0)
            
            # Возвращаем исходные данные
            if self.df is not None:
                self.jump_widget.set_data(self.df)
            
            logger.info("Коррекция сброшена")


def add_jump_correction_tab(main_window):
    """
    Добавление вкладки преобработки данных в главное окно.
    
    Args:
        main_window: экземпляр главного окна KlinLogGUI
    
    Returns:
        Экземпляр вкладки преобработки данных.
    """
    # Создаём вкладку
    jump_tab = JumpCorrectionTab(main_window)
    
    # Добавляем вкладку в главное окно
    if hasattr(main_window, 'tabs'):
        main_window.tabs.addTab(jump_tab, "Преобработка данных")
        
        # Подключаем сигнал обновления данных
        def on_data_loaded(df):
            jump_tab.set_data(df)
        
        # Если в главном окне есть метод загрузки данных, подключаем
        if hasattr(main_window, 'current_log_data'):
            if main_window.current_log_data is not None:
                jump_tab.set_data(main_window.current_log_data)
        
        # Подключаем сигнал data_corrected для обновления данных в других вкладках
        jump_tab.data_corrected.connect(lambda df: update_all_tabs(main_window, df))
    
    return jump_tab


def update_all_tabs(main_window, df_corrected):
    """
    Обновление данных во всех вкладках.
    
    Args:
        main_window: главное окно
        df_corrected: скорректированный DataFrame
    """
    # Обновляем общие данные
    main_window.current_log_data = df_corrected
    
    # Обновляем вкладку анализа
    if hasattr(main_window, 'analysis_tab') and hasattr(main_window.analysis_tab, 'set_log_data'):
        main_window.analysis_tab.set_log_data(df_corrected)
    
    # Обновляем вкладку визуализации
    if hasattr(main_window, 'visualization_tab') and hasattr(main_window.visualization_tab, 'set_log_data'):
        main_window.visualization_tab.set_log_data(df_corrected)
    
    # Обновляем вкладку данных
    if hasattr(main_window, 'data_tab') and hasattr(main_window.data_tab, 'set_data'):
        main_window.data_tab.set_data(df_corrected)
    
    logger.info("Данные обновлены во всех вкладках")


if __name__ == "__main__":
    # Тестирование вкладки
    from PyQt5.QtWidgets import QApplication
    import sys
    import pandas as pd
    import numpy as np
    
    app = QApplication(sys.argv)
    
    # Создаём тестовые данные
    test_df = pd.DataFrame({
        'timestamp': np.arange(0, 100, 1),
        'angle': np.sin(np.arange(0, 100, 1) * 0.1) * 180,
        'raw_16bit': np.mod(np.arange(0, 100, 1), 65536),
    })
    
    # Создаём вкладку
    tab = JumpCorrectionTab()
    tab.set_data(test_df)
    tab.show()
    
    sys.exit(app.exec_())