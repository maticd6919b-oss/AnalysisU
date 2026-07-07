"""
Вкладка данных с интеграцией существующих валидаторов.

Использует существующие модули валидации из gimbal_analyze
для проверки входных данных и конфигураций.
"""

import os
import logging
from typing import Optional, Dict, Any, List, Tuple

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFileDialog, QListWidget, QListWidgetItem, QMessageBox,
    QGroupBox, QFormLayout, QDoubleSpinBox,
    QComboBox, QTextEdit, QProgressBar, QSplitter
)
from PyQt5.QtGui import QFont, QColor
from PyQt5.QtCore import Qt, pyqtSignal, QThread

# Импортируем существующие валидаторы
from gimbal_analyze.config.config_manager import get_config_manager
from gimbal_analyze.config.validation_config import get_validation_config
from gimbal_analyze.utils.units import Units, validate_unit
from gimbal_analyze.utils.error_handler import ErrorHandler

logger = logging.getLogger(__name__)


class DataValidator:
    """Класс-обертка для существующих валидаторов."""
    
    def __init__(self):
        self.config_manager = get_config_manager()
        self.validation_config = get_validation_config()
        self.error_handler = ErrorHandler()
    
    def validate_file_path(self, file_path: str) -> Tuple[bool, Optional[str]]:
        """
        Валидировать путь к файлу (базовая проверка).
        
        Args:
            file_path: Путь к файлу
            
        Returns:
            Кортеж (is_valid, error_message)
        """
        if not file_path:
            return False, "Путь к файлу не указан"
        
        if not os.path.exists(file_path):
            return False, f"Файл не существует: {file_path}"
        
        if not os.path.isfile(file_path):
            return False, f"Указанный путь не является файлом: {file_path}"
        
        # Проверка расширения файла
        valid_extensions = ['.log', '.bin', '.tlog', '.json', '.yaml', '.yml']
        file_ext = os.path.splitext(file_path)[1].lower()
        
        if file_ext not in valid_extensions:
            return False, f"Неподдерживаемое расширение файла: {file_ext}. " \
                         f"Поддерживаемые расширения: {', '.join(valid_extensions)}"
        
        # Проверка размера файла (максимум 1 ГБ)
        file_size = os.path.getsize(file_path)
        max_size = 1024 * 1024 * 1024  # 1 ГБ
        
        if file_size > max_size:
            return False, f"Файл слишком большой: {file_size / (1024*1024):.2f} МБ. " \
                         f"Максимальный размер: {max_size / (1024*1024*1024):.1f} ГБ"
        
        if file_size == 0:
            return False, "Файл пустой"
        
        return True, None
    
    def validate_configuration(self, config: Dict[str, Any]) -> Tuple[bool, Optional[str]]:
        """
        Валидировать конфигурацию анализа с использованием существующих валидаторов.
        
        Args:
            config: Словарь с конфигурацией
            
        Returns:
            Кортеж (is_valid, error_message)
        """
        try:
            # Проверка обязательных полей
            required_fields = ['analysis_type', 'time_window', 'thresholds']
            
            for field in required_fields:
                if field not in config:
                    return False, f"Отсутствует обязательное поле: {field}"
            
            # Валидация типа анализа
            valid_analysis_types = ['level1', 'level2', 'level3', 'level4', 'level5', 'level6']
            analysis_type = config.get('analysis_type')
            
            if analysis_type not in valid_analysis_types:
                return False, f"Неизвестный тип анализа: {analysis_type}. " \
                             f"Допустимые значения: {', '.join(valid_analysis_types)}"
            
            # Валидация временного окна через существующие правила
            time_window = config.get('time_window')
            if not isinstance(time_window, (int, float)) or time_window <= 0:
                return False, f"Некорректное временное окно: {time_window}. " \
                             f"Должно быть положительным числом."
            
            # Валидация порогов через validation_config
            thresholds = config.get('thresholds', {})
            if not isinstance(thresholds, dict):
                return False, "Пороги должны быть словарем"
            
            for field_name, value in thresholds.items():
                # Используем существующий валидатор полей
                is_valid, error_msg = self.validation_config.validate_field_value(field_name, value)
                if not is_valid:
                    return False, f"Ошибка валидации порога '{field_name}': {error_msg}"
            
            return True, None
            
        except Exception as e:
            error_msg = self.error_handler.handle_error(e, "validate_configuration")
            return False, f"Ошибка валидации конфигурации: {error_msg}"
    
    def validate_unit_value(self, value: Any, unit: str) -> Tuple[bool, Optional[str]]:
        """
        Валидировать значение с единицей измерения.
        
        Args:
            value: Значение для проверки
            unit: Единица измерения
            
        Returns:
            Кортеж (is_valid, error_message)
        """
        try:
            # Проверка единицы измерения через модуль units
            is_valid, error_msg = validate_unit(unit)
            if not is_valid:
                return False, error_msg
            
            # Проверка значения
            try:
                float_value = float(value)
            except (ValueError, TypeError):
                return False, f"Некорректное значение: {value}. Ожидалось число."
            
            # Дополнительная валидация в зависимости от типа единицы
            if unit in [Units.DEGREES, Units.RADIANS]:
                # Углы
                if abs(float_value) > 360:
                    return False, f"Угол {float_value} {unit} выходит за допустимый диапазон [-360, 360]"
            
            elif unit in [Units.CELSIUS, Units.KELVIN, Units.FAHRENHEIT]:
                # Температура
                if unit == Units.KELVIN and float_value < 0:
                    return False, f"Температура {float_value} {unit} ниже абсолютного нуля"
                elif unit == Units.CELSIUS and float_value < -273.15:
                    return False, f"Температура {float_value} {unit} ниже абсолютного нуля"
                elif unit == Units.FAHRENHEIT and float_value < -459.67:
                    return False, f"Температура {float_value} {unit} ниже абсолютного нуля"
            
            elif unit in [Units.SECONDS, Units.MILLISECONDS, Units.MICROSECONDS]:
                # Время
                if float_value < 0:
                    return False, f"Время {float_value} {unit} не может быть отрицательным"
            
            return True, None
            
        except Exception as e:
            error_msg = self.error_handler.handle_error(e, "validate_unit_value")
            return False, f"Ошибка валидации значения: {error_msg}"


class FileLoaderThread(QThread):
    """Поток для загрузки и валидации файлов."""
    
    file_loaded = pyqtSignal(str, dict)  # file_path, validation_result
    progress_updated = pyqtSignal(int)   # progress percentage
    
    def __init__(self, file_paths: List[str]):
        super().__init__()
        self.file_paths = file_paths
        self.validator = DataValidator()
    
    def run(self):
        """Запуск потока загрузки."""
        total_files = len(self.file_paths)
        
        for i, file_path in enumerate(self.file_paths):
            # Обновляем прогресс
            progress = int((i / total_files) * 100)
            self.progress_updated.emit(progress)
            
            # Валидируем файл
            is_valid, error_msg = self.validator.validate_file_path(file_path)
            
            # Формируем результат
            result = {
                'file_path': file_path,
                'is_valid': is_valid,
                'error_message': error_msg,
                'file_size': os.path.getsize(file_path) if os.path.exists(file_path) else 0,
                'file_extension': os.path.splitext(file_path)[1].lower()
            }
            
            self.file_loaded.emit(file_path, result)
        
        # Завершаем прогресс
        self.progress_updated.emit(100)


class DataTab(QWidget):
    """Вкладка данных с валидацией."""
    
    # Сигналы
    files_validated = pyqtSignal(list)  # Список валидных файлов
    configuration_changed = pyqtSignal(dict)  # Новая конфигурация
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.file_paths = []
        self.valid_files = []
        self.configuration = {}
        self.validator = DataValidator()
        
        self.init_ui()
        self.setup_connections()
    
    def init_ui(self):
        """Инициализация пользовательского интерфейса."""
        main_layout = QVBoxLayout()
        
        # Заголовок
        title = QLabel("Загрузка и валидация данных")
        title.setFont(QFont("Arial", 16, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        title.setStyleSheet("color: #2c3e50; margin: 10px;")
        main_layout.addWidget(title)
        
        # Разделитель
        splitter = QSplitter(Qt.Vertical)
        
        # Верхняя панель: загрузка файлов
        file_group = QGroupBox("Загрузка файлов")
        file_layout = QVBoxLayout()
        
        # Кнопки загрузки
        button_layout = QHBoxLayout()
        
        self.load_button = QPushButton("Загрузить файлы")
        self.load_button.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                font-weight: bold;
                padding: 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
        """)
        
        self.clear_button = QPushButton("Очистить список")
        self.clear_button.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                font-weight: bold;
                padding: 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
        """)
        
        self.validate_button = QPushButton("Валидировать файлы")
        self.validate_button.setStyleSheet("""
            QPushButton {
                background-color: #2ecc71;
                color: white;
                font-weight: bold;
                padding: 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #27ae60;
            }
        """)
        
        button_layout.addWidget(self.load_button)
        button_layout.addWidget(self.clear_button)
        button_layout.addWidget(self.validate_button)
        button_layout.addStretch()
        
        file_layout.addLayout(button_layout)
        
        # Список файлов
        self.file_list = QListWidget()
        self.file_list.setSelectionMode(QListWidget.ExtendedSelection)
        file_layout.addWidget(self.file_list)
        
        # Прогресс-бар валидации
        self.validation_progress = QProgressBar()
        self.validation_progress.setVisible(False)
        file_layout.addWidget(self.validation_progress)
        
        # Статус валидации
        self.validation_status = QLabel("Файлы не загружены")
        self.validation_status.setAlignment(Qt.AlignCenter)
        file_layout.addWidget(self.validation_status)
        
        file_group.setLayout(file_layout)
        
        # Нижняя панель: настройки анализа
        config_group = QGroupBox("Настройки анализа")
        config_layout = QFormLayout()
        
        # Тип анализа
        self.analysis_type_combo = QComboBox()
        self.analysis_type_combo.addItems(['level1', 'level2', 'level3', 'level4', 'level5', 'level6'])
        config_layout.addRow("Тип анализа:", self.analysis_type_combo)
        
        # Временное окно
        self.time_window_spin = QDoubleSpinBox()
        self.time_window_spin.setRange(0.1, 1000.0)
        self.time_window_spin.setValue(1.0)
        self.time_window_spin.setSuffix(" с")
        self.time_window_spin.setDecimals(2)
        config_layout.addRow("Временное окно:", self.time_window_spin)
        
        # Единицы измерения
        self.unit_combo = QComboBox()
        self.unit_combo.addItems([Units.DEGREES, Units.RADIANS])
        config_layout.addRow("Единицы углов:", self.unit_combo)
        
        # Пороги
        threshold_group = QGroupBox("Пороги")
        threshold_layout = QFormLayout()
        
        self.threshold_roll = QDoubleSpinBox()
        self.threshold_roll.setRange(0.0, 90.0)
        self.threshold_roll.setValue(5.0)
        self.threshold_roll.setSuffix(" °")
        threshold_layout.addRow("Крен:", self.threshold_roll)
        
        self.threshold_pitch = QDoubleSpinBox()
        self.threshold_pitch.setRange(0.0, 90.0)
        self.threshold_pitch.setValue(5.0)
        self.threshold_pitch.setSuffix(" °")
        threshold_layout.addRow("Тангаж:", self.threshold_pitch)
        
        self.threshold_yaw = QDoubleSpinBox()
        self.threshold_yaw.setRange(0.0, 90.0)
        self.threshold_yaw.setValue(10.0)
        self.threshold_yaw.setSuffix(" °")
        threshold_layout.addRow("Рыскание:", self.threshold_yaw)
        
        threshold_group.setLayout(threshold_layout)
        config_layout.addRow(threshold_group)
        
        # Кнопка применения настроек
        self.apply_button = QPushButton("Применить настройки")
        self.apply_button.setStyleSheet("""
            QPushButton {
                background-color: #9b59b6;
                color: white;
                font-weight: bold;
                padding: 8px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #8e44ad;
            }
        """)
        config_layout.addRow(self.apply_button)
        
        config_group.setLayout(config_layout)
        
        # Добавляем группы в разделитель
        splitter.addWidget(file_group)
        splitter.addWidget(config_group)
        splitter.setSizes([300, 200])
        
        main_layout.addWidget(splitter)
        
        # Лог валидации
        self.validation_log = QTextEdit()
        self.validation_log.setReadOnly(True)
        self.validation_log.setMaximumHeight(150)
        self.validation_log.setPlaceholderText("Здесь будет отображаться лог валидации...")
        main_layout.addWidget(self.validation_log)
        
        self.setLayout(main_layout)
    
    def setup_connections(self):
        """Настройка соединений сигналов и слотов."""
        self.load_button.clicked.connect(self.load_files)
        self.clear_button.clicked.connect(self.clear_files)
        self.validate_button.clicked.connect(self.validate_files)
        self.apply_button.clicked.connect(self.apply_configuration)
        
        self.analysis_type_combo.currentTextChanged.connect(self.on_configuration_changed)
        self.time_window_spin.valueChanged.connect(self.on_configuration_changed)
        self.unit_combo.currentTextChanged.connect(self.on_configuration_changed)
        self.threshold_roll.valueChanged.connect(self.on_configuration_changed)
        self.threshold_pitch.valueChanged.connect(self.on_configuration_changed)
        self.threshold_yaw.valueChanged.connect(self.on_configuration_changed)
    
    def load_files(self):
        """Загрузить файлы через диалог выбора."""
        file_dialog = QFileDialog()
        file_dialog.setFileMode(QFileDialog.ExistingFiles)
        file_dialog.setNameFilter(
            "Лог файлы (*.log *.bin *.tlog);;"
            "Конфигурационные файлы (*.json *.yaml *.yml);;"
            "Все файлы (*.*)"
        )
        
        if file_dialog.exec_():
            selected_files = file_dialog.selectedFiles()
            self.add_files(selected_files)
    
    def add_files(self, file_paths):
        """Добавить файлы в список."""
        for file_path in file_paths:
            if file_path not in self.file_paths:
                self.file_paths.append(file_path)
                
                # Добавляем в список
                item = QListWidgetItem(file_path)
                
                # Проверяем базовую валидность
                is_valid, error_msg = self.validator.validate_file_path(file_path)
                
                if is_valid:
                    item.setForeground(QColor("#27ae60"))  # Зеленый
                    item.setToolTip("Файл готов к валидации")
                else:
                    item.setForeground(QColor("#e74c3c"))  # Красный
                    item.setToolTip(f"Ошибка: {error_msg}")
                
                self.file_list.addItem(item)
        
        self.update_validation_status()
    
    def clear_files(self):
        """Очистить список файлов."""
        self.file_paths.clear()
        self.file_list.clear()
        self.valid_files.clear()
        self.update_validation_status()
        self.validation_log.clear()
    
    def validate_files(self):
        """Запустить валидацию выбранных файлов."""
        if not self.file_paths:
            QMessageBox.warning(self, "Нет файлов", "Сначала загрузите файлы для валидации.")
            return
        
        # Сбрасываем предыдущие результаты
        self.valid_files.clear()
        self.validation_log.clear()
        
        # Показываем прогресс-бар
        self.validation_progress.setVisible(True)
        self.validation_progress.setValue(0)
        
        # Создаем и запускаем поток валидации
        self.loader_thread = FileLoaderThread(self.file_paths)
        self.loader_thread.file_loaded.connect(self.on_file_validated)
        self.loader_thread.progress_updated.connect(self.on_validation_progress)
        self.loader_thread.finished.connect(self.on_validation_finished)
        self.loader_thread.start()
    
    def on_file_validated(self, file_path: str, result: dict):
        """Обработка результата валидации файла."""
        is_valid = result['is_valid']
        error_msg = result['error_message']
        
        # Обновляем цвет элемента в списке
        for i in range(self.file_list.count()):
            item = self.file_list.item(i)
            if item.text() == file_path:
                if is_valid:
                    item.setForeground(QColor("#27ae60"))  # Зеленый
                    item.setToolTip("Файл валиден")
                    self.valid_files.append(file_path)
                else:
                    item.setForeground(QColor("#e74c3c"))  # Красный
                    item.setToolTip(f"Ошибка валидации: {error_msg}")
                break
        
        # Добавляем запись в лог
        log_entry = f"[{'✓' if is_valid else '✗'}] {os.path.basename(file_path)}"
        if not is_valid:
            log_entry += f" - {error_msg}"
        
        self.validation_log.append(log_entry)
    
    def on_validation_progress(self, progress: int):
        """Обновление прогресса валидации."""
        self.validation_progress.setValue(progress)
    
    def on_validation_finished(self):
        """Завершение валидации."""
        self.validation_progress.setVisible(False)
        self.update_validation_status()
        
        # Показываем результат
        valid_count = len(self.valid_files)
        total_count = len(self.file_paths)
        
        if valid_count == total_count:
            QMessageBox.information(
                self,
                "Валидация завершена",
                f"Все {valid_count} файлов успешно прошли валидацию."
            )
        elif valid_count > 0:
            QMessageBox.warning(
                self,
                "Валидация завершена",
                f"Валидация завершена. Успешно: {valid_count}/{total_count} файлов."
            )
        else:
            QMessageBox.critical(
                self,
                "Валидация завершена",
                "Ни один файл не прошел валидацию. Проверьте файлы и попробуйте снова."
            )
        
        # Отправляем сигнал с валидными файлами
        self.files_validated.emit(self.valid_files)
    
    def update_validation_status(self):
        """Обновить статус валидации."""
        valid_count = len(self.valid_files)
        total_count = len(self.file_paths)
        
        if total_count == 0:
            self.validation_status.setText("Файлы не загружены")
            self.validation_status.setStyleSheet("color: #7f8c8d;")
        elif valid_count == total_count:
            self.validation_status.setText(f"✓ Все {valid_count} файлов валидны")
            self.validation_status.setStyleSheet("color: #27ae60; font-weight: bold;")
        elif valid_count > 0:
            self.validation_status.setText(f"✓ {valid_count}/{total_count} файлов валидны")
            self.validation_status.setStyleSheet("color: #f39c12; font-weight: bold;")
        else:
            self.validation_status.setText(f"✗ {total_count} файлов требуют валидации")
            self.validation_status.setStyleSheet("color: #e74c3c; font-weight: bold;")
    
    def apply_configuration(self):
        """Применить настройки анализа."""
        try:
            # Собираем конфигурацию
            config = {
                'analysis_type': self.analysis_type_combo.currentText(),
                'time_window': self.time_window_spin.value(),
                'angle_units': self.unit_combo.currentText(),
                'thresholds': {
                    'roll': self.threshold_roll.value(),
                    'pitch': self.threshold_pitch.value(),
                    'yaw': self.threshold_yaw.value()
                }
            }
            
            # Валидируем конфигурацию
            is_valid, error_msg = self.validator.validate_configuration(config)
            
            if not is_valid:
                QMessageBox.warning(self, "Ошибка конфигурации", error_msg)
                return
            
            # Валидируем значения с единицами измерения
            for axis, value in config['thresholds'].items():
                is_valid, error_msg = self.validator.validate_unit_value(
                    value,
                    config['angle_units']
                )
                if not is_valid:
                    QMessageBox.warning(
                        self,
                        f"Ошибка порога {axis}",
                        f"{error_msg}. Порог: {value} {config['angle_units']}"
                    )
                    return
            
            # Сохраняем конфигурацию
            self.configuration = config
            
            # Показываем сообщение об успехе
            QMessageBox.information(
                self,
                "Настройки применены",
                "Конфигурация анализа успешно применена и валидирована."
            )
            
            # Отправляем сигнал
            self.configuration_changed.emit(config)
            
            # Логируем
            logger.info(f"Конфигурация применена: {config}")
            
        except Exception as e:
            error_msg = self.validator.error_handler.handle_error(e, "apply_configuration")
            QMessageBox.critical(self, "Ошибка", error_msg)
    
    def on_configuration_changed(self):
        """Обработка изменения конфигурации."""
        # Автоматически применяем настройки при изменении
        # (можно отключить, если нужно явное применение)
        pass
    
    def get_valid_files(self) -> List[str]:
        """Получить список валидных файлов."""
        return self.valid_files.copy()
    
    def get_configuration(self) -> Dict[str, Any]:
        """Получить текущую конфигурацию."""
        return self.configuration.copy()
    
    def has_valid_data(self) -> bool:
        """Проверить, есть ли валидные данные для анализа."""
        return len(self.valid_files) > 0 and bool(self.configuration)
    
    def reset(self):
        """Сбросить состояние вкладки."""
        self.clear_files()
        self.configuration = {}
        self.validation_log.clear()
        
        # Сброс настроек к значениям по умолчанию
        self.analysis_type_combo.setCurrentIndex(0)
        self.time_window_spin.setValue(1.0)
        self.unit_combo.setCurrentIndex(0)
        self.threshold_roll.setValue(5.0)
        self.threshold_pitch.setValue(5.0)
        self.threshold_yaw.setValue(10.0)
