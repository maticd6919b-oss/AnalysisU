"""
Улучшенный виджет коррекции скачков с использованием JumpCorrectionProcessorV3.
"""
import sys
import os
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
import logging

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QCheckBox,
    QPushButton, QLabel, QTextEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QSplitter, QProgressBar, QMessageBox, QDoubleSpinBox
)
from PyQt5.QtCore import Qt, pyqtSignal, QThread

# Добавляем путь к проекту
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gimbal_analyze.preprocessing.jump_correction_processor_v3 import JumpCorrectionProcessorV3

logger = logging.getLogger(__name__)


class JumpCorrectionWorkerV3(QThread):
    """Рабочий поток для выполнения коррекции скачков с использованием V3."""
    
    finished = pyqtSignal(pd.DataFrame, dict)  # df_corrected, summary
    progress = pyqtSignal(int, str)  # percent, message
    log_message = pyqtSignal(str)
    
    def __init__(self, df: pd.DataFrame, apply_scaling: bool = True,
                 min_improvement_ratio: float = 0.05,
                 max_corrected_range_deg: float = 10000.0,
                 min_wraps_for_force_correction: int = 10):
        super().__init__()
        self.df = df
        self.apply_scaling = apply_scaling
        self.min_improvement_ratio = min_improvement_ratio
        self.max_corrected_range_deg = max_corrected_range_deg
        self.min_wraps_for_force_correction = min_wraps_for_force_correction
    
    def run(self):
        try:
            self.log_message.emit("Начало улучшенной коррекции скачков (V3)...")
            self.progress.emit(10, "Инициализация процессора...")
            
            processor = JumpCorrectionProcessorV3(
                apply_scaling=self.apply_scaling,
                min_improvement_ratio=self.min_improvement_ratio,
                max_corrected_range_deg=self.max_corrected_range_deg,
                min_wraps_for_force_correction=self.min_wraps_for_force_correction
            )
            
            self.progress.emit(30, "Обработка данных...")
            df_corrected, summary = processor.process(self.df)
            
            self.progress.emit(90, "Формирование отчёта...")
            self.log_message.emit(f"Обработка завершена. Скорректировано {summary['corrected_fields']} полей.")
            
            self.progress.emit(100, "Готово")
            self.finished.emit(df_corrected, summary)
            
        except Exception as e:
            self.log_message.emit(f"Ошибка при обработке: {str(e)}")
            import traceback
            self.log_message.emit(traceback.format_exc())


class JumpCorrectionWidgetV2(QWidget):
    """Улучшенный виджет коррекции скачков."""
    
    correction_applied = pyqtSignal(pd.DataFrame)  # Сигнал о применённой коррекции
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.df = None
        self.df_corrected = None
        self.summary = None
        self.worker = None
        
        self.init_ui()
    
    def init_ui(self):
        """Инициализация интерфейса."""
        layout = QVBoxLayout()
        
        # Группа настроек
        settings_group = QGroupBox("Настройки улучшенной коррекции скачков")
        settings_layout = QVBoxLayout()
        
        # Чекбокс включения коррекции
        self.enable_checkbox = QCheckBox("Включить коррекцию скачков")
        self.enable_checkbox.setChecked(True)
        settings_layout.addWidget(self.enable_checkbox)
        
        # Чекбокс масштабирования
        self.scaling_checkbox = QCheckBox("Применять масштабирование перед анализом")
        self.scaling_checkbox.setChecked(True)
        self.scaling_checkbox.setToolTip("Масштабирование сырых значений в градусы с использованием field_scaling_mapping.json")
        settings_layout.addWidget(self.scaling_checkbox)
        
        # Параметры коррекции
        params_layout = QHBoxLayout()
        params_layout.addWidget(QLabel("Минимальное улучшение (%):"))
        self.min_improvement_spinbox = QDoubleSpinBox()
        self.min_improvement_spinbox.setRange(0.0, 100.0)
        self.min_improvement_spinbox.setValue(5.0)
        self.min_improvement_spinbox.setSingleStep(1.0)
        self.min_improvement_spinbox.setSuffix("%")
        params_layout.addWidget(self.min_improvement_spinbox)
        
        params_layout.addWidget(QLabel("Макс. диапазон (°):"))
        self.max_range_spinbox = QDoubleSpinBox()
        self.max_range_spinbox.setRange(100.0, 20000.0)
        self.max_range_spinbox.setValue(10000.0)
        self.max_range_spinbox.setSingleStep(100.0)
        self.max_range_spinbox.setSuffix("°")
        params_layout.addWidget(self.max_range_spinbox)
        
        params_layout.addWidget(QLabel("Мин. переполнений для принудит.:"))
        self.min_wraps_spinbox = QDoubleSpinBox()
        self.min_wraps_spinbox.setRange(0, 1000)
        self.min_wraps_spinbox.setValue(10)
        self.min_wraps_spinbox.setSingleStep(1)
        self.min_wraps_spinbox.setDecimals(0)
        params_layout.addWidget(self.min_wraps_spinbox)
        
        params_layout.addStretch()
        settings_layout.addLayout(params_layout)
        
        # Кнопки
        button_layout = QHBoxLayout()
        self.analyze_button = QPushButton("Анализировать скачки (V3)")
        self.analyze_button.clicked.connect(self.analyze_jumps)
        self.apply_button = QPushButton("Применить коррекцию")
        self.apply_button.clicked.connect(self.apply_correction)
        self.apply_button.setEnabled(False)
        
        button_layout.addWidget(self.analyze_button)
        button_layout.addWidget(self.apply_button)
        button_layout.addStretch()
        settings_layout.addLayout(button_layout)
        
        # Прогресс-бар и метка
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        settings_layout.addWidget(self.progress_bar)
        
        self.progress_label = QLabel("")
        self.progress_label.setVisible(False)
        settings_layout.addWidget(self.progress_label)
        
        settings_group.setLayout(settings_layout)
        layout.addWidget(settings_group)
        
        # Группа результатов
        results_group = QGroupBox("Результаты анализа")
        results_layout = QVBoxLayout()
        
        # Текстовое поле для отчёта
        self.report_text = QTextEdit()
        self.report_text.setReadOnly(True)
        self.report_text.setMaximumHeight(150)
        results_layout.addWidget(self.report_text)
        
        # Таблица с деталями по полям
        self.results_table = QTableWidget()
        self.results_table.setColumnCount(7)
        self.results_table.setHorizontalHeaderLabels([
            "Поле", "Тип", "Скачки", "Переполнения", "Wrap-кандидат", "Улучшение", "Скорректировано"
        ])
        self.results_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.results_table.setVisible(False)
        results_layout.addWidget(self.results_table)
        
        results_group.setLayout(results_layout)
        layout.addWidget(results_group)
        
        self.setLayout(layout)
    
    def set_data(self, df: pd.DataFrame):
        """Установка данных для анализа."""
        self.df = df
        self.df_corrected = None
        self.summary = None
        self.report_text.clear()
        self.results_table.setVisible(False)
        self.apply_button.setEnabled(False)
    
    def analyze_jumps(self):
        """Анализ скачков в данных."""
        if self.df is None or self.df.empty:
            QMessageBox.warning(self, "Ошибка", "Нет данных для анализа")
            return
        
        # Отключаем кнопки во время анализа
        self.analyze_button.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_label.setVisible(True)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        
        # Создаём и запускаем рабочий поток
        self.worker = JumpCorrectionWorkerV3(
            self.df,
            apply_scaling=self.scaling_checkbox.isChecked(),
            min_improvement_ratio=self.min_improvement_spinbox.value() / 100.0,
            max_corrected_range_deg=self.max_range_spinbox.value(),
            min_wraps_for_force_correction=int(self.min_wraps_spinbox.value())
        )
        self.worker.finished.connect(self.on_analysis_finished)
        self.worker.log_message.connect(self.on_log_message)
        self.worker.progress.connect(self.on_progress_update)
        self.worker.start()
    
    def on_log_message(self, message: str):
        """Обработка сообщений от рабочего потока."""
        self.report_text.append(message)
    
    def on_progress_update(self, percent: int, message: str):
        """Обновление прогресса."""
        self.progress_bar.setValue(percent)
        self.progress_label.setText(message)
    
    def on_analysis_finished(self, df_corrected: pd.DataFrame, summary: dict):
        """Обработка завершения анализа."""
        self.df_corrected = df_corrected
        self.summary = summary
        
        # Включаем кнопки
        self.analyze_button.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_label.setVisible(False)
        self.apply_button.setEnabled(True)
        
        # Отображаем результаты
        self.display_results(summary)
        
        # Сигнализируем о готовности коррекции
        if self.enable_checkbox.isChecked():
            self.correction_applied.emit(df_corrected)
    
    def display_results(self, summary: dict):
        """Отображение результатов анализа."""
        # Сводный отчёт
        report_lines = [
            f"=== Результаты улучшенной коррекции скачков ===",
            f"Всего полей: {summary['total_fields']}",
            f"Скорректировано полей: {summary['corrected_fields']}",
            f"Обнаружено переполнений: {summary['total_wraps_detected']}",
            f"Обнаружено скачков: {summary['total_jumps_detected']}",
            f"",
            f"Скорректированные поля: {', '.join(summary['corrected_field_names'][:10])}"
        ]
        if len(summary['corrected_field_names']) > 10:
            report_lines.append(f"  ... и ещё {len(summary['corrected_field_names']) - 10}")
        
        self.report_text.setText("\n".join(report_lines))
        
        # Заполняем таблицу
        field_results = summary['field_results']
        self.results_table.setRowCount(len(field_results))
        
        for i, result in enumerate(field_results):
            classification = result.get('classification')
            if classification:
                field_type = classification.type if hasattr(classification, 'type') else 'unknown'
                wrap_candidate = classification.wrap_candidate if hasattr(classification, 'wrap_candidate') else None
            else:
                field_type = 'unknown'
                wrap_candidate = None
            
            self.results_table.setItem(i, 0, QTableWidgetItem(result['field']))
            self.results_table.setItem(i, 1, QTableWidgetItem(field_type))
            self.results_table.setItem(i, 2, QTableWidgetItem(str(result['num_jumps'])))
            self.results_table.setItem(i, 3, QTableWidgetItem(str(result['num_wraps'])))
            self.results_table.setItem(i, 4, QTableWidgetItem(
                f"{wrap_candidate:.1f}" if wrap_candidate else "нет"
            ))
            self.results_table.setItem(i, 5, QTableWidgetItem(
                f"{result['improvement_ratio']:.1%}" if result['improvement_ratio'] else "0%"
            ))
            self.results_table.setItem(i, 6, QTableWidgetItem(
                "да" if result['correction_applied'] else "нет"
            ))
        
        self.results_table.setVisible(True)
    
    def apply_correction(self):
        """Применение коррекции к данным."""
        if self.df_corrected is None:
            QMessageBox.warning(self, "Ошибка", "Сначала выполните анализ скачков")
            return
        
        if not self.enable_checkbox.isChecked():
            # Если коррекция отключена, используем исходные данные
            self.correction_applied.emit(self.df)
            QMessageBox.information(self, "Информация", 
                                  "Коррекция скачков отключена. Используются исходные данные.")
        else:
            self.correction_applied.emit(self.df_corrected)
            QMessageBox.information(self, "Успех", 
                                  f"Коррекция применена к {self.summary['corrected_fields']} полям.")
    
    def get_corrected_data(self) -> Optional[pd.DataFrame]:
        """Получение скорректированных данных."""
        if self.enable_checkbox.isChecked() and self.df_corrected is not None:
            return self.df_corrected
        return self.df


def integrate_with_main_gui_v2(main_window):
    """
    Интеграция улучшенного виджета коррекции скачков с главным окном GUI.
    
    Args:
        main_window: экземпляр главного окна GUI
    
    Returns:
        Экземпляр виджета коррекции скачков V2.
    """
    # Создаём виджет
    jump_widget = JumpCorrectionWidgetV2()
    
    # Подключаем сигналы
    def on_data_loaded(df):
        jump_widget.set_data(df)
    
    # Если в главном окне есть сигнал о загрузке данных, подключаем
    if hasattr(main_window, 'data_loaded'):
        main_window.data_loaded.connect(on_data_loaded)
    
    # Если есть метод для получения данных, устанавливаем их
    if hasattr(main_window, 'get_current_data'):
        df = main_window.get_current_data()
        if df is not None:
            jump_widget.set_data(df)
    
    return jump_widget


if __name__ == "__main__":
    # Тестирование виджета
    from PyQt5.QtWidgets import QApplication
    import sys
    
    app = QApplication(sys.argv)
    
    # Создаём тестовые данные
    np.random.seed(42)
    n = 1000
    test_df = pd.DataFrame({
        'timestamp': np.arange(0, n, 1),
        'IMU_ANGLE_YAW': np.sin(np.arange(0, n, 1) * 0.1) * 10000 + np.random.normal(0, 100, n),
        'TARGET_ANGLE_PITCH': np.cos(np.arange(0, n, 1) * 0.15) * 20000 + np.random.normal(0, 200, n),
    })
    
    # Добавляем переполнения
    test_df.loc[300:, 'IMU_ANGLE_YAW'] += 65536
    test_df.loc[600:, 'IMU_ANGLE_YAW'] += 65536
    test_df.loc[400:, 'TARGET_ANGLE_PITCH'] += 360000
    
    # Создаём виджет
    widget = JumpCorrectionWidgetV2()
    widget.set_data(test_df)
    widget.show()
    
    sys.exit(app.exec_())