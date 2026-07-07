"""
Вкладка анализа метрик гиростабилизатора.
"""
import sys
import traceback
import logging
from pathlib import Path
from typing import Optional

import pandas as pd
from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                             QTextEdit, QLabel, QGroupBox, QTableWidget,
                             QTableWidgetItem, QHeaderView, QProgressBar,
                             QFileDialog, QMessageBox, QRadioButton, QCheckBox)
from PyQt5.QtCore import Qt, QThread, pyqtSignal
from PyQt5.QtGui import QFont, QColor

import os


# Настройка логгера для AnalysisTab
logger = logging.getLogger('gimbal_analyze.gui.analysis_tab')
logger.setLevel(logging.DEBUG)

from gimbal_analyze.parser.simplebgc_parser import SimpleBGCParser
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator
from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3 as FieldMapper
try:
    from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
    REDUCED_ANALYZE_AVAILABLE = True
except ImportError:
    REDUCED_ANALYZE_AVAILABLE = False


class AnalysisWorker(QThread):
    """Поток для выполнения анализа в фоне."""
    progress = pyqtSignal(int, str)
    finished = pyqtSignal(object, str)  # AnalysisResult, отчёт

    def __init__(self, file_path=None, df=None, paradigm="attack", use_reduced_analyze=True, force_analyze=False,
                 use_klinlog_field_mapper=True, enable_attack_filtering=False):
        super().__init__()
        self.file_path = file_path
        self.df = df  # Опционально: готовый DataFrame
        self.paradigm = paradigm
        self.use_reduced_analyze = use_reduced_analyze
        self.force_analyze = force_analyze
        self.use_klinlog_field_mapper = use_klinlog_field_mapper
        self.enable_attack_filtering = enable_attack_filtering

    def run(self):
        try:
            if self.df is not None:
                # Используем готовый DataFrame
                df = self.df
                self.progress.emit(10, "Анализ объединённых данных...")
            else:
                # Загружаем данные из файла
                self.progress.emit(10, "Определение формата лога...")
                adapter = DataAdapterFactory.create_adapter(self.file_path)
                self.progress.emit(20, "Загрузка данных...")
                df = adapter.load(self.file_path)
            
            if df is None or df.empty:
                self.progress.emit(100, "Ошибка: не удалось загрузить данные")
                self.finished.emit(None, "")
                return

            # Применяем маппинг полей к стандартным именам
            self.progress.emit(25, "Маппинг полей...")
            field_mapper = FieldMapper()
            df = field_mapper.map_fields(df)
            
            self.progress.emit(30, "Выполнение комплексного анализа...")
            # Используем интегратор для анализа всех уровней с поддержкой ReducedAnalyze
            integrator = AnalysisIntegrator(
                paradigm=self.paradigm,
                enable_reduced_analyze=self.use_reduced_analyze,
                use_klinlog_field_mapper=self.use_klinlog_field_mapper,
                enable_attack_filtering=self.enable_attack_filtering,
                use_klinlog_processor=False  # Отключаем проблемный процессор
            )
            result = integrator.analyze_all(df, use_reduced_mode=self.use_reduced_analyze, force_analyze=self.force_analyze)

            self.progress.emit(90, "Генерация отчёта...")
            report = integrator.generate_comprehensive_report(result)

            self.progress.emit(100, "Анализ завершён")
            self.finished.emit(result, report)
        except Exception as e:
            self.progress.emit(100, f"Ошибка: {e}")
            traceback.print_exc()
            self.finished.emit(None, "")


class AnalysisTab(QWidget):
    """Вкладка анализа."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.analysis_result = None
        self.report_text = ""
        self.worker = None
        self.paradigm = "attack"  # По умолчанию парадигма "атака"
        self.unified_data = None  # Объединённые данные после синхронизации
        self.loaded_files = []  # Список загруженных файлов: каждый элемент dict с path, type, adapter
        self.loaded_files_count = 0
        logger.info("AnalysisTab initialized (test mode=%s)", os.environ.get('KLINLOG_TEST_MODE', '0'))
        self.init_ui()
        # Временный код для имитации загрузки файла в тестовом режиме
        if os.environ.get('KLINLOG_TEST_MODE') == '1':
            dummy_file_path = "/home/shaban/Work/Klin/Problems/GimbalAnalyze/test_logs/full_test_logset/gimbal_bak_2.bin"
            try:
                adapter = DataAdapterFactory.create_adapter(dummy_file_path)
                file_type = adapter.__class__.__name__.replace('Adapter', '')
                self.loaded_files.append({
                    'path': dummy_file_path,
                    'type': file_type,
                    'adapter': adapter
                })
                self._update_file_status_display()
            except Exception as e:
                logger.debug(f"Ошибка при имитации загрузки файла: {e}", exc_info=True)

    def init_ui(self):
        layout = QVBoxLayout()

        # Заголовок
        title = QLabel("Анализ")
        title.setFont(QFont("Arial", 14, QFont.Bold))
        title.setAlignment(Qt.AlignCenter)
        layout.addWidget(title)

        # Управление
        control_group = QGroupBox("Управление")
        control_layout = QVBoxLayout()
        
        # Верхняя строка: кнопки
        button_layout = QHBoxLayout()
        self.btn_load = QPushButton("Загрузить лог")
        self.btn_load.clicked.connect(self.load_log)
        self.btn_analyze = QPushButton("Выполнить анализ")
        self.btn_analyze.clicked.connect(self.run_analysis)
        self.btn_analyze.setEnabled(False)
        self.btn_save = QPushButton("Сохранить отчёт")
        self.btn_save.clicked.connect(self.save_report)
        self.btn_save.setEnabled(False)
        self.btn_reset = QPushButton("Сбросить данные")
        self.btn_reset.clicked.connect(self.reset_data)
        self.btn_reset.setEnabled(False)
        button_layout.addWidget(self.btn_load)
        button_layout.addWidget(self.btn_analyze)
        button_layout.addWidget(self.btn_save)
        button_layout.addWidget(self.btn_reset)
        button_layout.addStretch()
        
        # Нижняя строка: выбор парадигмы
        paradigm_layout = QHBoxLayout()
        paradigm_layout.addWidget(QLabel("Парадигма анализа:"))
        self.radio_tracking = QRadioButton("Сопровождение")
        self.radio_attack = QRadioButton("Атака")
        self.radio_attack.setChecked(True)
        self.radio_tracking.toggled.connect(self.on_paradigm_changed)
        self.radio_attack.toggled.connect(self.on_paradigm_changed)
        paradigm_layout.addWidget(self.radio_tracking)
        paradigm_layout.addWidget(self.radio_attack)
        paradigm_layout.addStretch()
        
        # Строка опций анализа
        options_layout = QHBoxLayout()
        self.checkbox_force_analyze = QCheckBox("Принудительный анализ (даже при недостатке данных)")
        self.checkbox_force_analyze.setToolTip("Игнорировать порог покрытия данных и пытаться анализировать с доступными полями")
        options_layout.addWidget(self.checkbox_force_analyze)
        options_layout.addStretch()
        
        # Строка статуса загруженных файлов
        file_status_layout = QHBoxLayout()
        file_status_layout.addWidget(QLabel("Загружено файлов:"))
        self.file_count_label = QLabel("0")
        self.file_count_label.setStyleSheet("font-weight: bold; color: #007acc;")
        file_status_layout.addWidget(self.file_count_label)
        file_status_layout.addStretch()
        
        control_layout.addLayout(button_layout)
        control_layout.addLayout(paradigm_layout)
        control_layout.addLayout(options_layout)
        control_layout.addLayout(file_status_layout)
        control_group.setLayout(control_layout)
        layout.addWidget(control_group)
        
        # Группа "Доступность данных" (ReducedAnalyze)
        if REDUCED_ANALYZE_AVAILABLE:
            data_availability_group = QGroupBox("Доступность данных (ReducedAnalyze)")
            data_availability_layout = QVBoxLayout()
            
            # Строка с информацией о доступных уровнях
            self.availability_info_label = QLabel("Доступные уровни анализа: не определены")
            self.availability_info_label.setWordWrap(True)
            data_availability_layout.addWidget(self.availability_info_label)
            
            # Визуализация покрытия данных
            self.coverage_widget = QWidget()
            coverage_layout = QVBoxLayout()
            coverage_layout.setContentsMargins(5, 5, 5, 5)
            
            # Создаем индикаторы для каждого уровня
            self.level_indicators = {}
            levels = ['L1', 'L2', 'L3', 'L4', 'L5', 'L6']
            for level in levels:
                level_widget = QWidget()
                level_layout = QHBoxLayout()
                level_layout.setContentsMargins(0, 2, 0, 2)
                
                # Метка уровня
                level_label = QLabel(f"{level}:")
                level_label.setFixedWidth(30)
                level_layout.addWidget(level_label)
                
                # Индикатор прогресса
                progress_bar = QProgressBar()
                progress_bar.setRange(0, 100)
                progress_bar.setValue(0)
                progress_bar.setTextVisible(True)
                progress_bar.setFormat("%p%")
                progress_bar.setStyleSheet("""
                    QProgressBar {
                        border: 1px solid #ccc;
                        border-radius: 3px;
                        text-align: center;
                    }
                    QProgressBar::chunk {
                        background-color: #4CAF50;
                        border-radius: 3px;
                    }
                """)
                level_layout.addWidget(progress_bar)
                
                # Статус
                status_label = QLabel("Нет данных")
                status_label.setFixedWidth(80)
                level_layout.addWidget(status_label)
                
                level_widget.setLayout(level_layout)
                coverage_layout.addWidget(level_widget)
                
                self.level_indicators[level] = {
                    'progress_bar': progress_bar,
                    'status_label': status_label
                }
            
            self.coverage_widget.setLayout(coverage_layout)
            data_availability_layout.addWidget(self.coverage_widget)
            
            # Кнопка проверки доступности данных
            self.btn_check_availability = QPushButton("Проверить доступность данных")
            self.btn_check_availability.clicked.connect(self.check_data_availability)
            data_availability_layout.addWidget(self.btn_check_availability)
            
            data_availability_group.setLayout(data_availability_layout)
            layout.addWidget(data_availability_group)
        else:
            self.availability_info_label = None
            self.btn_check_availability = None
            self.coverage_widget = None
            self.level_indicators = {}

        # Прогресс
        self.progress_bar = QProgressBar()
        self.progress_bar.setVisible(False)
        self.progress_label = QLabel("")
        self.progress_label.setVisible(False)
        layout.addWidget(self.progress_bar)
        layout.addWidget(self.progress_label)

        # Таблица метрик
        self.metrics_table = QTableWidget()
        self.metrics_table.setColumnCount(5)
        self.metrics_table.setHorizontalHeaderLabels(["Уровень", "Метрика", "Значение", "Порог", "Результат"])
        header = self.metrics_table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        layout.addWidget(self.metrics_table)

        # Отчёт
        report_group = QGroupBox("Текст отчёта")
        report_layout = QVBoxLayout()
        self.report_edit = QTextEdit()
        self.report_edit.setReadOnly(True)
        self.report_edit.setFont(QFont("Monospace", 9))
        report_layout.addWidget(self.report_edit)
        report_group.setLayout(report_layout)
        layout.addWidget(report_group)

        # Статус
        self.status_label = QLabel("Готов")
        layout.addWidget(self.status_label)

        self.setLayout(layout)

    def _add_file(self, file_path):
        """Добавить файл в список загруженных, если его ещё нет."""
        # Проверка на дубликат
        for f in self.loaded_files:
            if f['path'] == file_path:
                return False
        # Определение типа адаптера
        try:
            adapter = DataAdapterFactory.create_adapter(file_path)
            file_type = adapter.__class__.__name__.replace('Adapter', '')
            # Для файлов .tlog отображаем как Telemetry, а не Ardupilot
            if file_path.lower().endswith('.tlog'):
                file_type = 'Telemetry'
        except Exception:
            adapter = None
            file_type = 'Unknown'
        self.loaded_files.append({
            'path': file_path,
            'type': file_type,
            'adapter': adapter
        })
        return True
    
    def _remove_file(self, file_path):
        """Удалить файл из списка загруженных."""
        self.loaded_files = [f for f in self.loaded_files if f['path'] != file_path]
    
    def _update_files_table(self):
        """Обновить таблицу загруженных файлов."""
        logger.info("🔄 Начинаю обновление таблицы файлов")
        count = len(self.loaded_files)
        logger.debug("Текущее число загруженных файлов: %d", count)
        logger.debug("Список файлов: %s", [f.get('path', '') for f in self.loaded_files])

        if count == 0:
            logger.info("📭 Нет загруженных файлов, скрываю таблицу")
            self.files_table.setRowCount(0)
            self.files_table.setVisible(False)
            return

        logger.info("📋 Отображаю таблицу с %d файлами", count)
        self.files_table.setVisible(True)
        self.files_table.setRowCount(count)

        for i, file_info in enumerate(self.loaded_files):
            file_path = file_info.get('path', '')
            file_name = Path(file_path).name if file_path else "(неизвестно)"
            file_type = file_info.get('type', 'Unknown')
            adapter = file_info.get('adapter')
            logger.debug(
                "Обработка строки таблицы: index=%d path=%r type=%r adapter=%s",
                i, file_path, file_type, type(adapter).__name__ if adapter is not None else None
            )

            self.files_table.setItem(i, 0, QTableWidgetItem(file_name))
            self.files_table.setItem(i, 1, QTableWidgetItem(file_type))

            row_count = "N/A"
            time_range = "N/A"
            df = None

            if adapter is None:
                logger.warning("Файл %s: адаптер не доступен", file_name)
            else:
                try:
                    logger.debug("Загрузка файла %s для диагностики таблицы", file_name)
                    df = adapter.load(file_path)
                    if df is None or df.empty:
                        logger.warning("Файл %s: адаптер вернул пустой DataFrame", file_name)
                    else:
                        row_count = str(len(df))
                        logger.info("Файл %s: загружено %s строк", file_name, row_count)
                        logger.debug("Файл %s: shape=%s columns=%s", file_name, df.shape, list(df.columns))
                        time_range = self._build_time_range(df, file_name)
                except Exception as e:
                    logger.exception("Ошибка загрузки файла %s для обновления таблицы: %s", file_name, e)

            self.files_table.setItem(i, 2, QTableWidgetItem(row_count))
            self.files_table.setItem(i, 3, QTableWidgetItem(time_range))

            delete_button = QPushButton("Удалить")
            delete_button.clicked.connect(lambda checked, path=file_path: self._remove_file_from_table(path))
            self.files_table.setCellWidget(i, 4, delete_button)
            logger.info("Файл %s обработан и добавлен в таблицу", file_name)

        table_height = min(200, count * 30 + 40)
        self.files_table.setMaximumHeight(table_height)
        logger.debug("Установлена высота таблицы: %dpx", table_height)
        logger.info("Таблица файлов успешно обновлена: %d файлов", count)
        logger.info("=" * 60)

    def _normalize_timestamp_series(self, series: pd.Series) -> pd.Series:
        """Нормализовать временную колонку в секунды и безопасно обработать типы."""
        numeric = pd.to_numeric(series, errors='coerce')
        numeric = numeric.dropna()
        if numeric.empty:
            return numeric

        max_abs = float(numeric.abs().max())
        min_abs = float(numeric.abs().min())

        # Эвристика для определения единиц времени
        if max_abs > 1e14:
            scale = 1e9  # наносекунды
            unit = 'ns'
        elif max_abs > 1e11:
            scale = 1e6  # микросекунды
            unit = 'us'
        elif max_abs > 1e8:
            scale = 1e3  # миллисекунды / unix seconds
            unit = 'ms_or_unix_s'
        elif max_abs > 1e4 and max_abs > min_abs * 10:
            scale = 1e3  # миллисекунды
            unit = 'ms'
        else:
            scale = 1.0  # уже секунды
            unit = 's'

        logger.debug(
            "Нормализация timestamp: max_abs=%s min_abs=%s scale=%s unit=%s",
            max_abs, min_abs, scale, unit
        )
        return numeric / scale

    def _build_time_range(self, df: pd.DataFrame, file_name: str) -> str:
        """Построить безопасный временной диапазон для отображения в таблице."""
        timestamp_col = None
        for candidate in ('timestamp', 'time', 'datetime'):
            if candidate in df.columns:
                timestamp_col = candidate
                break

        if timestamp_col is None:
            logger.warning("Файл %s не имеет временной колонки; доступные колонки: %s", file_name, list(df.columns))
            return "N/A"

        raw_series = df[timestamp_col]
        logger.debug("Файл %s: колонка времени=%s dtype=%s", file_name, timestamp_col, raw_series.dtype)

        normalized = self._normalize_timestamp_series(raw_series)
        if normalized.empty:
            logger.warning("Файл %s: не удалось нормализовать временную колонку %s", file_name, timestamp_col)
            return "N/A"

        normalized = normalized.sort_values()
        min_time = float(normalized.iloc[0])
        max_time = float(normalized.iloc[-1])
        duration = max_time - min_time

        logger.info(
            "Файл %s: время=%s, min=%.6f, max=%.6f, duration=%.6f с",
            file_name, timestamp_col, min_time, max_time, duration
        )

        if duration < 0:
            logger.error("Файл %s: отрицательная длительность после нормализации: %s", file_name, duration)
            return "N/A"

        if len(normalized) > 1:
            diffs = normalized.diff().dropna()
            if not diffs.empty:
                avg_diff = float(diffs.mean())
                max_diff = float(diffs.max())
                min_diff = float(diffs.min())
                logger.debug(
                    "Файл %s: интервалы между записями avg=%.6f max=%.6f min=%.6f",
                    file_name, avg_diff, max_diff, min_diff
                )
                if avg_diff > 0 and max_diff > avg_diff * 10:
                    logger.warning(
                        "Файл %s: обнаружены большие пропуски во времени (max=%.6f, avg=%.6f)",
                        file_name, max_diff, avg_diff
                    )

        return f"{min_time:.1f} - {max_time:.1f} ({duration:.1f} с)"
    
    def _update_coverage_visualization(self, availability):
        """Обновить визуализацию покрытия данных."""
        if not self.level_indicators:
            return
        
        for level, info in availability.items():
            if level in self.level_indicators:
                coverage = info['coverage'] * 100
                can_analyze = info['can_analyze']
                
                # Обновляем прогресс-бар
                progress_bar = self.level_indicators[level]['progress_bar']
                progress_bar.setValue(int(coverage))
                
                # Обновляем стиль в зависимости от покрытия
                if coverage >= 80:
                    color = "#4CAF50"  # Зелёный
                    status = "Отлично"
                elif coverage >= 50:
                    color = "#FFC107"  # Жёлтый
                    status = "Средне"
                elif coverage >= 20:
                    color = "#FF9800"  # Оранжевый
                    status = "Слабо"
                else:
                    color = "#F44336"  # Красный
                    status = "Очень слабо"
                
                # Если уровень можно анализировать, добавляем отметку
                if can_analyze:
                    status = "✅ " + status
                else:
                    status = "❌ " + status
                
                progress_bar.setStyleSheet(f"""
                    QProgressBar {{
                        border: 1px solid #ccc;
                        border-radius: 3px;
                        text-align: center;
                    }}
                    QProgressBar::chunk {{
                        background-color: {color};
                        border-radius: 3px;
                    }}
                """)
                
                # Обновляем статус
                self.level_indicators[level]['status_label'].setText(f"{coverage:.0f}% - {status}")
    
    def _remove_file_from_table(self, file_path):
        """Удалить файл из таблицы и списка загруженных."""
        # Подтверждение удаления
        reply = QMessageBox.question(
            self,
            "Подтверждение удаления",
            f"Удалить файл {file_path.split('/')[-1]}?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.No:
            return
        
        # Удаляем файл
        self._remove_file(file_path)
        
        # Если удалили текущий лог, сбрасываем анализ
        if self.current_log == file_path:
            self.current_log = None
            self.btn_analyze.setEnabled(False)
        
        # Обновляем отображение
        self._update_file_status_display()
        
        # Вывод в консоль
        logger.info(f"🗑️  Файл удалён: {file_path}")
        
        # Если файлов не осталось, скрываем таблицу
        if len(self.loaded_files) == 0:
            self.files_table.setVisible(False)
            self.btn_reset.setEnabled(False)
    
    def remove_file_from_table(self, file_path):
        """Публичный метод для удаления файла из таблицы (используется в analysis_tab_ui)."""
        self._remove_file_from_table(file_path)
    
    def _update_file_status_display(self):
        """Обновить отображение статуса загруженных файлов."""
        count = len(self.loaded_files)
        self.loaded_files_count = count
        
        if count == 0:
            text = "0 файлов"
            tooltip = "Нет загруженных файлов"
            # Обновляем информацию о доступности данных
            if self.availability_info_label:
                self.availability_info_label.setText("Доступные уровни анализа: не определены (файлы не загружены)")
        else:
            # Собираем статистику
            types = set(f['type'] for f in self.loaded_files)
            type_str = ', '.join(sorted(types))
            
            # Формируем детальный tooltip
            tooltip_lines = ["Загруженные файлы:"]
            for f in self.loaded_files:
                tooltip_lines.append(f"  • {f['type']}: {f['path']}")
            
            # Добавляем информацию о доступности данных, если есть объединённые данные
            if self.unified_data is not None:
                try:
                    from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
                    from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3 as FieldMapper
                    
                    # Применяем маппинг полей
                    field_mapper = FieldMapper()
                    df_mapped = field_mapper.map_fields(self.unified_data)
                    
                    # Проверяем доступность данных
                    detector = DataAvailabilityDetector()
                    availability = detector.detect(df_mapped)
                    summary = detector.get_summary(df_mapped)
                    
                    available_levels = [level for level, info in availability.items() if info['can_analyze']]
                    available_count = summary['available_levels']
                    total_levels = summary['total_levels']
                    field_coverage = summary['field_coverage_percent']
                    
                    tooltip_lines.append("")
                    tooltip_lines.append("Доступность данных:")
                    tooltip_lines.append(f"  • Доступно уровней: {available_count}/{total_levels}")
                    tooltip_lines.append(f"  • Покрытие полей: {field_coverage:.1f}%")
                    
                    if available_levels:
                        tooltip_lines.append(f"  • Доступные уровни: {', '.join(available_levels)}")
                    else:
                        tooltip_lines.append("  • Доступные уровни: нет")
                    
                    # Обновляем информацию о доступности данных в label
                    if self.availability_info_label:
                        if available_levels:
                            self.availability_info_label.setText(
                                f"Доступные уровни анализа: {', '.join(available_levels)} ({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)"
                            )
                        else:
                            self.availability_info_label.setText(
                                f"Доступные уровни анализа: нет ({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)"
                            )
                    
                    # Обновляем визуализацию покрытия данных
                    self._update_coverage_visualization(availability)
                    
                except Exception as e:
                    tooltip_lines.append("")
                    tooltip_lines.append(f"Ошибка проверки доступности данных: {e}")
                    if self.availability_info_label:
                        self.availability_info_label.setText("Доступные уровни анализа: ошибка проверки")
            
            tooltip = '\n'.join(tooltip_lines)
            
            # Формируем текст для label
            if len(type_str) < 30:
                text = f"{count} файлов ({type_str})"
            else:
                text = f"{count} файлов"
        
        self.file_count_label.setText(text)
        self.file_count_label.setToolTip(tooltip)
        
        # Обновление таблицы файлов
        self._update_files_table()
        
        # Вывод информации в консоль
        if count > 0:
            logger.info(f"📁 Загружено файлов: {count}")
            for f in self.loaded_files:
                logger.info(f"   • {f['type']}: {f['path']}")
    
    def load_log(self):
        file_paths, _ = QFileDialog.getOpenFileNames(
            self,
            "Выберите файлы логов",
            "",
            "Все поддерживаемые логи (*.log *.bin *.tlog);;"
            "Логи SimpleBGC (*.log);;"
            "Логи Klin Logger (*.bin);;"
            "Логи ArduPilot (*.bin *.tlog);;"
            "Все файлы (*)"
        )
        if not file_paths:
            return
        
        # Добавляем файлы в список
        added_count = 0
        for path in file_paths:
            if self._add_file(path):
                added_count += 1
        
        if added_count == 0:
            self.status_label.setText("Все выбранные файлы уже загружены")
            return
        
        if len(file_paths) == 1:
            self.current_log = file_paths[0]
            self.btn_analyze.setEnabled(True)
            self.btn_reset.setEnabled(True)
            self.status_label.setText(f"Загружен лог: {file_paths[0]}")
        else:
            # Множественная загрузка с синхронизацией
            self.load_multiple_logs(file_paths)
        
        # Обновляем отображение статуса файлов
        self._update_file_status_display()

    def load_multiple_logs(self, file_paths):
        """Загрузка и синхронизация нескольких логов."""
        self.progress_bar.setVisible(True)
        self.progress_label.setText("Синхронизация логов...")
        self.progress_bar.setValue(0)
        
        try:
            # Загрузка адаптеров и данных
            adapters = []
            for i, path in enumerate(file_paths):
                self.progress_bar.setValue(int((i / len(file_paths)) * 50))
                # Используем адаптер из загруженных файлов, если есть
                adapter = None
                for f in self.loaded_files:
                    if f['path'] == path:
                        adapter = f['adapter']
                        break
                if adapter is None:
                    adapter = DataAdapterFactory.create_adapter(path)
                df = adapter.load(path)
                adapters.append((adapter, df))
            
            # Синхронизация
            self.progress_label.setText("Интеграция данных...")
            integrator = DataIntegrator()
            unified_df = integrator.integrate([df for _, df in adapters])
            
            # Сохранение объединённых данных
            self.unified_data = unified_df
            self.current_log = "multiple_files"
            self.btn_analyze.setEnabled(True)
            self.btn_reset.setEnabled(True)
            
            self.progress_bar.setValue(100)
            self.status_label.setText(f"Загружено и синхронизировано {len(file_paths)} логов")
            # Обновляем отображение статуса файлов
            self._update_file_status_display()
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось синхронизировать логи: {e}")
        finally:
            self.progress_bar.setVisible(False)
            self.progress_label.setText("")

    def on_paradigm_changed(self):
        """Обработчик изменения парадигмы анализа."""
        if self.radio_tracking.isChecked():
            self.paradigm = "tracking"
        else:
            self.paradigm = "attack"
    
    def run_analysis(self):
        if not hasattr(self, 'current_log'):
            QMessageBox.warning(self, "Ошибка", "Сначала загрузите лог.")
            return

        # Сброс предыдущих результатов
        self.metrics_table.setRowCount(0)
        self.report_edit.clear()

        # Определяем, используем ли объединённые данные
        force_analyze = self.checkbox_force_analyze.isChecked()
        if self.current_log == "multiple_files" and self.unified_data is not None:
            # Анализ объединённых данных
            self.worker = AnalysisWorker(
                df=self.unified_data,
                paradigm=self.paradigm,
                force_analyze=force_analyze,
                use_klinlog_field_mapper=True,
                enable_attack_filtering=False
            )
            logger.info(f"🔍 Начинаю анализ объединённых данных ({len(self.loaded_files)} файлов)")
        else:
            # Анализ одного файла
            self.worker = AnalysisWorker(
                file_path=self.current_log,
                paradigm=self.paradigm,
                force_analyze=force_analyze,
                use_klinlog_field_mapper=True,
                enable_attack_filtering=False
            )
            logger.info(f"🔍 Начинаю анализ файла: {self.current_log}")
        
        # Вывод информации о параметрах анализа
        logger.info(f"📊 Параметры анализа:")
        logger.info(f"   • Парадигма: {self.paradigm}")
        logger.info(f"   • Принудительный анализ: {'Да' if force_analyze else 'Нет'}")
        logger.info(f"   • Использование ReducedAnalyze: {'Да' if REDUCED_ANALYZE_AVAILABLE else 'Нет'}")
        
        self.worker.progress.connect(self.update_progress)
        self.worker.finished.connect(self.on_analysis_finished)
        self.worker.start()

        self.btn_load.setEnabled(False)
        self.btn_analyze.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.progress_bar.setVisible(True)
        self.progress_label.setVisible(True)
        
        # Вывод в консоль о начале анализа
        logger.info("⏳ Анализ запущен...")

    def update_progress(self, percent, message):
        self.progress_bar.setValue(percent)
        self.progress_label.setText(message)
        
        # Вывод прогресса в консоль
        if percent % 10 == 0:  # Выводим каждые 10% для избежания спама
            logger.info(f"📈 Прогресс: {percent}% - {message}")

    def on_analysis_finished(self, result, report):
        self.btn_load.setEnabled(True)
        self.btn_analyze.setEnabled(True)
        self.btn_save.setEnabled(True)
        self.btn_reset.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_label.setVisible(False)

        self.analysis_result = result
        self.report_text = report

        if not report or result is None:
            self.status_label.setText("Анализ не удался")
            QMessageBox.critical(self, "Ошибка", "Не удалось выполнить анализ.")
            return

        self.report_edit.setPlainText(report)
        self.populate_metrics_table()
        self.status_label.setText(f"Анализ завершён успешно. Общий скор: {result.overall_score:.2%}")
        
        # Вывод информации в консоль
        logger.info(f"✅ Анализ завершён успешно. Общий скор: {result.overall_score:.2%}")
        logger.info(f"📊 Проанализировано уровней: {len(result.levels)} из 6")
        if result.metadata.get('reduced_analyze', False):
            skipped_levels = result.metadata.get('skipped_levels', [])
            if skipped_levels:
                logger.warning(f"⚠️  Пропущено уровней: {len(skipped_levels)}")
                for skipped in skipped_levels:
                    logger.warning(f"   - Уровень {skipped.get('level', 0)}: {skipped.get('reason', 'Неизвестная причина')}")

    def populate_metrics_table(self):
        """Заполнение таблицы метрик из AnalysisResult."""
        if self.analysis_result is None:
            return
            
        rows = []
        # Собираем метрики из всех уровней
        for level_result in self.analysis_result.levels:
            level_name = f"Уровень {level_result.level}: {level_result.name}"
            for metric in level_result.metrics:
                result_text = "✅ PASS" if metric.passed else "❌ FAIL"
                rows.append((
                    level_name,
                    metric.name,
                    f"{metric.value:.4f} {metric.unit}",
                    f"{metric.threshold:.4f}",
                    result_text
                ))
        
        self.metrics_table.setRowCount(len(rows))
        for i, (level, metric, value, threshold, result) in enumerate(rows):
            self.metrics_table.setItem(i, 0, QTableWidgetItem(level))
            self.metrics_table.setItem(i, 1, QTableWidgetItem(metric))
            self.metrics_table.setItem(i, 2, QTableWidgetItem(value))
            self.metrics_table.setItem(i, 3, QTableWidgetItem(threshold))
            self.metrics_table.setItem(i, 4, QTableWidgetItem(result))
            # Раскраска результата
            if "PASS" in result:
                self.metrics_table.item(i, 4).setBackground(QColor(200, 255, 200))
            elif "FAIL" in result:
                self.metrics_table.item(i, 4).setBackground(QColor(255, 200, 200))

    def get_threshold(self, metric_key):
        """Возвращает пороговое значение для метрики (упрощённо)."""
        thresholds = {
            "tracking_error_roll": "0.5°",
            "tracking_error_pitch": "0.5°",
            "tracking_error_yaw": "1.0°",
            "pwm_saturation_ratio": "0.1",
            "control_latency": "0.02 с",
            "resonance_detected": "0",
            "target_lost_ratio": "0.05",
            "mean_correlation_score": "0.7",
            "pwm_smoothness": "1e6",
            "max_los_rate": "0.05 рад/с",
            "gimbal_saturation_events": "10",
            "plane_saturation_events": "10",
            "vibration_peaks_count": "0",
        }
        return thresholds.get(metric_key, "N/A")

    def evaluate_result(self, metric_key, value):
        """Оценка результата (упрощённо)."""
        try:
            if metric_key.startswith("tracking_error_"):
                axis = metric_key.split("_")[-1]
                threshold = float(self.get_threshold(metric_key).replace("°", ""))
                if abs(float(value)) <= threshold:
                    return "✅ PASS"
                else:
                    return "❌ FAIL"
            elif metric_key == "pwm_saturation_ratio":
                threshold = float(self.get_threshold(metric_key))
                if float(value) <= threshold:
                    return "✅ PASS"
                else:
                    return "❌ FAIL"
            elif metric_key == "target_lost_ratio":
                threshold = float(self.get_threshold(metric_key))
                if float(value) <= threshold:
                    return "✅ PASS"
                else:
                    return "❌ FAIL"
            elif metric_key == "mean_correlation_score":
                threshold = float(self.get_threshold(metric_key))
                if float(value) >= threshold:
                    return "✅ PASS"
                else:
                    return "❌ FAIL"
            else:
                return "N/A"
        except:
            return "N/A"

    def check_data_availability(self):
        """Проверка доступности данных для анализа (ReducedAnalyze)."""
        if not hasattr(self, 'current_log'):
            QMessageBox.warning(self, "Ошибка", "Сначала загрузите лог.")
            return
        
        try:
            # Загружаем данные
            if self.current_log == "multiple_files" and self.unified_data is not None:
                df = self.unified_data
            else:
                adapter = DataAdapterFactory.create_adapter(self.current_log)
                df = adapter.load(self.current_log)
            
            if df is None or df.empty:
                QMessageBox.warning(self, "Ошибка", "Не удалось загрузить данные.")
                return
            
            # Применяем маппинг полей
            field_mapper = FieldMapper()
            df = field_mapper.map_fields(df)
            
            # Проверяем доступность данных
            detector = DataAvailabilityDetector()
            availability = detector.detect(df)
            summary = detector.get_summary(df)
            
            # Формируем информационное сообщение
            available_levels = [level for level, info in availability.items() if info['can_analyze']]
            total_levels = summary['total_levels']
            available_count = summary['available_levels']
            field_coverage = summary['field_coverage_percent']
            
            message = f"Доступные уровни анализа: {', '.join(available_levels) if available_levels else 'нет'}\n"
            message += f"Доступно уровней: {available_count}/{total_levels}\n"
            message += f"Покрытие полей: {field_coverage:.1f}%\n\n"
            
            # Детали по каждому уровню
            for level, info in availability.items():
                status = "✅" if info['can_analyze'] else "❌"
                coverage = info['coverage'] * 100
                message += f"{level}: {status} Покрытие {coverage:.1f}% "
                if not info['can_analyze'] and info['missing_fields']:
                    missing = ', '.join(info['missing_fields'][:3])
                    if len(info['missing_fields']) > 3:
                        missing += f" ... (+{len(info['missing_fields']) - 3})"
                    message += f"(отсутствуют: {missing})"
                message += "\n"
            
            # Обновляем label
            if self.availability_info_label:
                self.availability_info_label.setText(
                    f"Доступные уровни анализа: {', '.join(available_levels) if available_levels else 'нет'}"
                )
            
            # Показываем диалог с детальной информацией
            QMessageBox.information(self, "Доступность данных", message)
            
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось проверить доступность данных: {e}")
    
    def reset_data(self):
        """Сброс всех данных и результатов анализа."""
        # Подтверждение действия
        reply = QMessageBox.question(
            self,
            "Подтверждение сброса",
            "Вы уверены, что хотите сбросить все данные?\nВсе загруженные файлы и результаты анализа будут удалены.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        
        if reply == QMessageBox.No:
            return
        
        # Остановка текущего анализа, если он выполняется
        if self.worker and self.worker.isRunning():
            self.worker.terminate()
            self.worker.wait()
        
        # Сброс всех данных
        self.loaded_files = []
        self.loaded_files_count = 0
        self.unified_data = None
        self.analysis_result = None
        self.report_text = ""
        self.current_log = None
        
        # Очистка интерфейса
        self.metrics_table.setRowCount(0)
        self.report_edit.clear()
        self.file_count_label.setText("0")
        self.file_count_label.setToolTip("Нет загруженных файлов")
        
        # Обновление доступности кнопок
        self.btn_analyze.setEnabled(False)
        self.btn_save.setEnabled(False)
        self.btn_reset.setEnabled(False)
        
        # Обновление информации о доступности данных
        if self.availability_info_label:
            self.availability_info_label.setText("Доступные уровни анализа: не определены")
        
        # Сброс визуализации покрытия данных
        if self.level_indicators:
            for level, indicators in self.level_indicators.items():
                indicators['progress_bar'].setValue(0)
                indicators['progress_bar'].setStyleSheet("""
                    QProgressBar {
                        border: 1px solid #ccc;
                        border-radius: 3px;
                        text-align: center;
                    }
                    QProgressBar::chunk {
                        background-color: #4CAF50;
                        border-radius: 3px;
                    }
                """)
                indicators['status_label'].setText("Нет данных")
        
        # Обновление статуса
        self.status_label.setText("Данные сброшены. Готов к загрузке новых логов.")
        
        # Вывод сообщения в консоль
        logger.info("✅ Данные сброшены. Готов к загрузке новых логов.")
    
    def save_report(self):
        if not self.report_text:
            return
        file_path, _ = QFileDialog.getSaveFileName(
            self, "Сохранить отчёт", "gimbal_analysis_report.md", "Markdown (*.md);;Все файлы (*)"
        )
        if not file_path:
            return
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(self.report_text)
            self.status_label.setText(f"Отчёт сохранён в {file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить файл: {e}")


if __name__ == "__main__":
    # Тестирование вкладки
    from PyQt5.QtWidgets import QApplication
    app = QApplication(sys.argv)
    tab = AnalysisTab()
    tab.show()
    sys.exit(app.exec_())