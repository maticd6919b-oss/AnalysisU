"""
Вкладка анализа метрик гиростабилизатора с улучшенной обработкой ошибок.
"""
import sys
import traceback
import logging
import os
from typing import Optional, Dict, Any
from types import SimpleNamespace

from PyQt5.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
                            QLabel, QGroupBox, QTableWidget,
                            QTableWidgetItem, QHeaderView, QProgressBar,
                            QFileDialog, QMessageBox, QRadioButton, QCheckBox,
                            QComboBox, QSplitter)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont

from .analysis_worker import AnalysisWorker, AvailabilityWorker
from .analysis_tab_helpers import (
    add_file_to_list, populate_metrics_table, load_multiple_logs
)
from gimbal_analyze.config.runtime_config import get_runtime_config
from .analysis_tab_ui import update_file_status_display

# Импортируем обработчик ошибок
from gimbal_analyze.utils.error_handler import (
    ErrorHandler, ErrorSeverity, ErrorCategory,
    get_error_handler, handle_exception, safe_execute
)

try:
    from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
    REDUCED_ANALYZE_AVAILABLE = True
except ImportError:
    REDUCED_ANALYZE_AVAILABLE = False

logger = logging.getLogger(__name__)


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
        self.current_log = None
        self.attack_episode_summary = None
        self.attack_episode_results = []
        self.attack_episode_index_map = []
        self.current_metric_level = None
        self.current_attack_episode_index = None
        self._syncing_episode_widgets = False
        
        # Инициализация обработчика ошибок
        self.error_handler = get_error_handler()
        self.init_ui()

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
        self.btn_analyze = QPushButton("Выполнить анализ")
        self.btn_analyze.clicked.connect(self.run_analysis)
        self.btn_analyze.setEnabled(False)
        self.btn_reset = QPushButton("Сбросить данные")
        self.btn_reset.clicked.connect(self.reset_data)
        self.btn_reset.setEnabled(False)
        self.btn_save_results = QPushButton("Сохранить результаты анализа")
        self.btn_save_results.clicked.connect(self.save_analysis_results_csv)
        self.btn_save_results.setEnabled(False)
        button_layout.addWidget(self.btn_analyze)
        button_layout.addWidget(self.btn_reset)
        button_layout.addWidget(self.btn_save_results)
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

        runtime_cfg = get_runtime_config()
        self.analysis_mode_combo = QComboBox()
        self.analysis_mode_combo.addItem("metric_engine", "metric_engine")
        self.analysis_mode_combo.addItem("legacy", "legacy")
        self.analysis_mode_combo.addItem("shadow_compare", "shadow_compare")
        current_mode = runtime_cfg.get_analysis_mode()
        mode_index = max(0, self.analysis_mode_combo.findData(current_mode))
        self.analysis_mode_combo.setCurrentIndex(mode_index)
        self.analysis_mode_combo.setEnabled(True)
        self.analysis_mode_combo.setVisible(runtime_cfg.should_show_analysis_mode_selector())
        self.analysis_mode_combo.currentIndexChanged.connect(self.on_analysis_mode_changed)
        self.analysis_mode_title = QLabel("Режим движка:")
        self.analysis_mode_title.setVisible(runtime_cfg.should_show_analysis_mode_selector())
        options_layout.addWidget(self.analysis_mode_title)
        options_layout.addWidget(self.analysis_mode_combo)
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
        
        # Внутренняя таблица загруженных файлов нужна только для логики обновления
        # и удаления. Она не добавляется в основной layout и не должна становиться
        # отдельным видимым виджетом в GUI.
        
        self.files_table = QTableWidget(self)
        #self.files_table.setColumnCount(5)
        #self.files_table.setHorizontalHeaderLabels(["Имя файла", "Тип", "Строк", "Временной диапазон", "Действия"])
        #self.files_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        #self.files_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeToContents)
        #self.files_table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeToContents)
        #self.files_table.horizontalHeader().setSectionResizeMode(3, QHeaderView.Stretch)
        #self.files_table.horizontalHeader().setSectionResizeMode(4, QHeaderView.ResizeToContents)
        self.files_table.setVisible(False)
        
        # Группа диагностики доступности данных переехала во вкладку "Диагностика".
        # Здесь остаются только результаты анализа и post-analysis представление.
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

        # Блок управления отображением уровней метрик и эпизодов
        metrics_control_group = QGroupBox("Метрики")
        metrics_control_layout = QVBoxLayout()

        self.analysis_mode_label = QLabel("Режим анализа: attack")
        self.analysis_mode_label.setStyleSheet("font-weight: bold;")
        metrics_control_layout.addWidget(self.analysis_mode_label)

        self.metric_config_label = QLabel("Конфигурация метрик: metric_config_klinlog.yaml")
        self.metric_config_label.setWordWrap(True)
        self.metric_config_label.setToolTip("GUI использует metric_config_klinlog.yaml; для tracking/attack меняется парадигма и эпизодная сегментация, а не сам файл конфигурации")
        metrics_control_layout.addWidget(self.metric_config_label)

        controls_row = QHBoxLayout()
        controls_row.addWidget(QLabel("Уровень метрик:"))
        self.metric_level_combo = QComboBox()
        self.metric_level_combo.addItem("Все уровни", None)
        for level in range(1, 7):
            self.metric_level_combo.addItem(f"L{level}", level)
        self.metric_level_combo.currentIndexChanged.connect(self.on_metric_level_changed)
        controls_row.addWidget(self.metric_level_combo)

        controls_row.addWidget(QLabel("Эпизод:"))
        self.attack_episode_combo = QComboBox()
        self.attack_episode_combo.currentIndexChanged.connect(self.on_attack_episode_combo_changed)
        controls_row.addWidget(self.attack_episode_combo)
        controls_row.addStretch()
        metrics_control_layout.addLayout(controls_row)
        metrics_control_group.setLayout(metrics_control_layout)
        layout.addWidget(metrics_control_group)

        self._refresh_analysis_mode_label()

        # Таблица метрик
        self.metrics_table = QTableWidget()
        self.metrics_table.setColumnCount(5)
        self.metrics_table.setHorizontalHeaderLabels(["Уровень", "Метрика", "Значение (ед.)", "Порог (ед.)", "Результат"])
        header = self.metrics_table.horizontalHeader()
        header.setSectionResizeMode(1, QHeaderView.Stretch)
        # Добавляем подсказки к столбцам
        self.metrics_table.horizontalHeaderItem(2).setToolTip("Значение метрики с единицей измерения")
        self.metrics_table.horizontalHeaderItem(3).setToolTip("Пороговое значение с единицей измерения")
        layout.addWidget(self.metrics_table)

        # Эпизоды анализа и отчёт: компактный двухпанельный layout
        attack_and_report_splitter = QSplitter(Qt.Vertical)

        self.attack_group = QGroupBox("Эпизоды анализа")
        attack_layout = QVBoxLayout()

        self.attack_episodes_table = QTableWidget()
        self.attack_episodes_table.setColumnCount(7)
        self.attack_episodes_table.setHorizontalHeaderLabels([
            "Эпизод", "Старт", "Конец", "Длительность", "Баллы", "Вес", "Статус"
        ])
        self.attack_episodes_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.attack_episodes_table.itemSelectionChanged.connect(self.on_attack_episode_table_selection_changed)
        attack_layout.addWidget(self.attack_episodes_table)

        self.attack_aggregation_label = QLabel("Агрегация: не рассчитана")
        self.attack_aggregation_label.setWordWrap(True)
        attack_layout.addWidget(self.attack_aggregation_label)

        self.attack_group.setLayout(attack_layout)
        attack_and_report_splitter.addWidget(self.attack_group)

        # Текстовый отчёт больше не показываем во вкладке Анализ.
        # Он сохраняется в self.report_text и передаётся во вкладку ReportsTab.
        attack_and_report_splitter.setStretchFactor(0, 1)
        layout.addWidget(attack_and_report_splitter)

        # Статус
        self.status_label = QLabel("Готов")
        layout.addWidget(self.status_label)

        self.setLayout(layout)
    
    def show_error_dialog(self, title: str, error_message: str,
                         details: Optional[str] = None,
                         suggestion: Optional[str] = None):
        """
        Показать диалог с детализированной информацией об ошибке.
        
        Args:
            title: Заголовок диалога
            error_message: Основное сообщение об ошибке
            details: Детали ошибки (трассировка, код и т.д.)
            suggestion: Предложение по исправлению
        """
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Critical)
        dialog.setWindowTitle(title)
        dialog.setText(error_message)
        
        # Добавляем детали, если они есть
        if details or suggestion:
            detailed_text = ""
            if suggestion:
                detailed_text += f"<b>Предложение по исправлению:</b><br>{suggestion}<br><br>"
            if details:
                detailed_text += f"<b>Детали ошибки:</b><br>{details}"
            
            dialog.setInformativeText(detailed_text)
        
        dialog.setStandardButtons(QMessageBox.Ok)
        dialog.exec_()
    
    def show_warning_dialog(self, title: str, warning_message: str,
                           details: Optional[str] = None):
        """
        Показать диалог с предупреждением.
        
        Args:
            title: Заголовок диалога
            warning_message: Сообщение с предупреждением
            details: Детали предупреждения
        """
        dialog = QMessageBox(self)
        dialog.setIcon(QMessageBox.Warning)
        dialog.setWindowTitle(title)
        dialog.setText(warning_message)
        
        if details:
            dialog.setInformativeText(f"<b>Детали:</b><br>{details}")
        
        dialog.setStandardButtons(QMessageBox.Ok)
        dialog.exec_()
    
    def handle_analysis_error(self, error_code: str, error_message: str,
                            exception: Optional[Exception] = None,
                            severity: ErrorSeverity = ErrorSeverity.ERROR,
                            category: ErrorCategory = ErrorCategory.UNKNOWN,
                            details: Optional[Dict[str, Any]] = None,
                            show_dialog: bool = True) -> bool:
        """
        Обработать ошибку анализа.
        
        Args:
            error_code: Код ошибки
            error_message: Сообщение об ошибке
            exception: Исключение (если есть)
            severity: Уровень серьезности
            category: Категория ошибки
            details: Дополнительные детали
            show_dialog: Показывать ли диалог пользователю
            
        Returns:
            True если ошибка обработана успешно
        """
        try:
            # Если включен "Принудительный анализ", понижаем серьезность некоторых ошибок
            force_analyze = hasattr(self, 'checkbox_force_analyze') and self.checkbox_force_analyze.isChecked()
            
            if force_analyze:
                # Ошибки связанные с недостатком данных или валидацией становятся предупреждениями
                if error_code in ["DATA_VALIDATION_ERROR", "FIELD_MAPPING_ERROR",
                                 "ANALYSIS_FAILED", "NO_DATA_ERROR", "DATA_QUALITY_ERROR",
                                 "ANALYSIS_EXECUTION_ERROR", "PARADIGM_ERROR"]:
                    severity = ErrorSeverity.WARNING
                    error_message = f"{error_message} (игнорировано из-за принудительного анализа)"
            
            # Создаем структурированную ошибку
            if exception:
                error = self.error_handler.handle_exception(
                    exception=exception,
                    code=error_code,
                    message=error_message,
                    severity=severity,
                    category=category,
                    details=details,
                    source="analysis_tab"
                )
            else:
                error = self.error_handler.create_error(
                    code=error_code,
                    message=error_message,
                    severity=severity,
                    category=category,
                    details=details or {},
                    source="analysis_tab"
                )
            
            # Логируем ошибку
            log_level = "error" if severity in [ErrorSeverity.CRITICAL, ErrorSeverity.ERROR] else "warning"
            getattr(logger, log_level)(f"Ошибка анализа: {error}")
            
            # Показываем диалог пользователю (если нужно)
            if show_dialog:
                if severity == ErrorSeverity.CRITICAL:
                    # Критические ошибки всегда показываем
                    self.show_error_dialog(
                        title="Критическая ошибка анализа",
                        error_message=error_message,
                        details=self._format_error_details(error_code, exception, details),
                        suggestion=self._get_error_suggestion(error_code, error_message)
                    )
                elif severity == ErrorSeverity.ERROR and not force_analyze:
                    # Обычные ошибки показываем, если не включен принудительный анализ
                    self.show_error_dialog(
                        title="Ошибка анализа",
                        error_message=error_message,
                        details=self._format_error_details(error_code, exception, details),
                        suggestion=self._get_error_suggestion(error_code, error_message)
                    )
                elif severity == ErrorSeverity.WARNING:
                    # Предупреждения показываем как информационные сообщения
                    self.show_warning_dialog(
                        title="Предупреждение анализа",
                        warning_message=error_message,
                        details=self._format_error_details(error_code, exception, details)
                    )
            
            # Обновляем статус
            status_prefix = {
                ErrorSeverity.CRITICAL: "Критическая ошибка: ",
                ErrorSeverity.ERROR: "Ошибка: ",
                ErrorSeverity.WARNING: "Предупреждение: ",
                ErrorSeverity.INFO: "Информация: ",
                ErrorSeverity.DEBUG: "Отладка: "
            }.get(severity, "")
            
            self.status_label.setText(f"{status_prefix}{error_message[:50]}...")
            
            return True
            
        except Exception as e:
            # Резервная обработка ошибки
            logger.error(f"Ошибка при обработке ошибки: {e}")
            if show_dialog:
                QMessageBox.critical(self, "Ошибка", error_message)
            return False
    
    def _format_error_details(self, error_code: str, exception: Optional[Exception] = None,
                             details: Optional[Dict[str, Any]] = None) -> str:
        """Форматировать детали ошибки для отображения."""
        error_details = f"Код ошибки: {error_code}<br>"
        
        if exception:
            error_details += f"Тип исключения: {type(exception).__name__}<br>"
            error_details += f"Сообщение: {str(exception)}<br>"
        
        if details:
            for key, value in details.items():
                if key not in ['exception_traceback']:  # Не показываем трассировку пользователю
                    error_details += f"{key}: {value}<br>"
        
        return error_details
    
    def _get_error_suggestion(self, error_code: str, error_message: str) -> str:
        """
        Получить предложение по исправлению для ошибки.
        
        Args:
            error_code: Код ошибки
            error_message: Сообщение об ошибке
            
        Returns:
            Предложение по исправлению
        """
        suggestions = {
            "FILE_LOAD_ERROR": "Проверьте путь к файлу и его формат. Убедитесь, что файл не поврежден.",
            "FILE_PARSE_ERROR": "Файл может быть поврежден или иметь неподдерживаемый формат. Попробуйте другой файл.",
            "DATA_SYNC_ERROR": "Проверьте временные метки в логах. Убедитесь, что логи записаны в один период времени.",
            "ANALYSIS_FAILED": "Проверьте наличие необходимых полей в данных. Возможно, требуется другой тип анализа.",
            "NO_DATA_ERROR": "Загрузите данные перед выполнением анализа.",
            "CONFIG_ERROR": "Проверьте настройки анализа в конфигурационных файлах.",
            "MEMORY_ERROR": "Данные слишком большие. Попробуйте уменьшить размер лога или использовать фильтрацию.",
            "THREAD_ERROR": "Перезапустите приложение и попробуйте снова.",
        }
        
        # Ищем подходящее предложение
        for key, suggestion in suggestions.items():
            if key in error_code or key.lower() in error_message.lower():
                return suggestion
        
        # Общее предложение
        return "Попробуйте перезагрузить данные или перезапустить приложение. Если ошибка повторяется, обратитесь к разработчикам."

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
            added, self.loaded_files = add_file_to_list(self.loaded_files, path)
            if added:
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
        update_file_status_display(self)

    def set_log_data(self, df):
        """Устанавливает DataFrame лога (переданный из главного окна)."""
        self.unified_data = df
        self.current_log = "loaded_from_main"
        self.btn_analyze.setEnabled(True)
        self.btn_reset.setEnabled(True)
        self.status_label.setText(f"Данные установлены: {len(df)} строк, {len(df.columns)} колонок")
        
        # Сбрасываем устаревшие эпизоды атаки при новой загрузке данных
        self._clear_attack_episode_results(update_view=True)
        
        # Добавляем фиктивную запись в список загруженных файлов для отображения,
        # но с adapter=None, чтобы избежать попытки загрузки
        import os
        from datetime import datetime
        fake_path = "Загружено из меню"
        # Определяем временной диапазон
        time_col = None
        if 'timestamp' in df.columns:
            time_col = 'timestamp'
        elif 'time' in df.columns:
            time_col = 'time'
        if time_col:
            time_range = f"{df[time_col].min():.1f} - {df[time_col].max():.1f} с"
        else:
            time_range = "неизвестно"
        file_info = {
            'path': fake_path,
            'type': 'Klin Log (bin)',
            'rows': len(df),
            'time_range': time_range,
            'adapter': None,  # Важно: None, чтобы избежать загрузки
            'skip_loading': True
        }
        # Проверяем, нет ли уже такой записи
        if not any(f['path'] == fake_path for f in self.loaded_files):
            self.loaded_files.append(file_info)
            self.loaded_files_count = len(self.loaded_files)
        
        # Обновляем отображение статуса файлов
        from .analysis_tab_ui import update_file_status_display
        update_file_status_display(self)
        
        logger.info(f"Данные лога установлены во вкладке анализа")

    def load_multiple_logs(self, file_paths):
        """Загрузка и синхронизация нескольких логов с улучшенной обработкой ошибок."""
        self.progress_bar.setVisible(True)
        self.progress_label.setText("Синхронизация логов...")
        self.progress_bar.setValue(0)
        
        # Используем безопасное выполнение с обработкой ошибок
        result = safe_execute(
            func=lambda: load_multiple_logs(
                self.loaded_files, file_paths, self.progress_bar, self.progress_label
            ),
            error_code="DATA_SYNC_ERROR",
            error_message="Не удалось синхронизировать логи",
            severity=ErrorSeverity.ERROR,
            category=ErrorCategory.PARSING,
            default_return=(None, False),
            source="analysis_tab.load_multiple_logs"
        )
        
        unified_df, success = result
        
        if success is True:
            # Сохранение объединённых данных
            self.unified_data = unified_df
            self.current_log = "multiple_files"
            self.btn_analyze.setEnabled(True)
            self.btn_reset.setEnabled(True)
            
            self.progress_bar.setValue(100)
            self.status_label.setText(f"Загружено и синхронизировано {len(file_paths)} логов")
            
            # Сбрасываем устаревшие эпизоды атаки при новой синхронизации данных
            self._clear_attack_episode_results(update_view=True)
            
            # Обновляем отображение статуса файлов
            update_file_status_display(self)
            
            # Логируем успех
            logger.info(f"Успешно загружено и синхронизировано {len(file_paths)} логов")
        else:
            # Обрабатываем ошибку синхронизации
            self.handle_analysis_error(
                error_code="DATA_SYNC_FAILED",
                error_message="Не удалось синхронизировать логи",
                details={"file_count": len(file_paths), "success": str(success)},
                show_dialog=True
            )
            
            # Сбрасываем прогресс
            self.progress_bar.setVisible(False)
            self.progress_label.setText("")
            
            # Восстанавливаем состояние кнопок
            self.btn_analyze.setEnabled(False)
            self.btn_reset.setEnabled(False)

    def on_paradigm_changed(self):
        """Обработчик изменения парадигмы анализа."""
        if self.radio_tracking.isChecked():
            self.paradigm = "tracking"
        else:
            self.paradigm = "attack"

        self._refresh_analysis_mode_label()

        if hasattr(self, 'metric_config_label') and self.metric_config_label is not None:
            self.metric_config_label.setText(
                "Конфигурация метрик: metric_config_klinlog.yaml (общая; режим=" + self.paradigm + ")"
            )

        if hasattr(self, 'attack_group') and self.attack_group is not None:
            self.attack_group.setVisible(True)
        if hasattr(self, 'attack_episode_combo') and self.attack_episode_combo is not None:
            self.attack_episode_combo.setEnabled(len(self.attack_episode_results) > 0)
        if hasattr(self, 'attack_episodes_table') and self.attack_episodes_table is not None:
            self.attack_episodes_table.setEnabled(len(self.attack_episode_results) > 0)
        if self.paradigm == "tracking":
            self._clear_attack_episode_results(update_view=False)
        elif self.attack_episode_results:
            self._sync_attack_episode_selection(0)
        self._refresh_metrics_view()

    def on_analysis_mode_changed(self):
        """Обновить runtime-режим анализа из GUI selector."""
        combo = getattr(self, 'analysis_mode_combo', None)
        if combo is None:
            return
        mode = combo.currentData()
        runtime_cfg = get_runtime_config()
        runtime_cfg.set_analysis_mode(mode)
        runtime_cfg.save()
        self._refresh_analysis_mode_label()

    def _refresh_analysis_mode_label(self):
        """Синхронизировать подпись режима анализа и конфиг метрик."""
        runtime_mode = get_runtime_config().get_analysis_mode()
        paradigm_text = "tracking" if self.paradigm == "tracking" else "attack"
        if hasattr(self, 'analysis_mode_label') and self.analysis_mode_label is not None:
            self.analysis_mode_label.setText(f"Режим анализа: {paradigm_text} / {runtime_mode}")

        if hasattr(self, 'metric_config_label') and self.metric_config_label is not None:
            self.metric_config_label.setText(
                "Конфигурация метрик: metric_config_klinlog.yaml "
                f"(общая; парадигма={self.paradigm}; режим={runtime_mode})"
            )

    def on_metric_level_changed(self):
        """Обработчик смены отображаемого уровня метрик."""
        combo = getattr(self, 'metric_level_combo', None)
        if combo is None:
            self.current_metric_level = None
        else:
            self.current_metric_level = combo.currentData()
        self._refresh_metrics_view()

    def _refresh_metrics_view(self):
        """Обновить таблицу метрик с учётом выбранного уровня и эпизода."""
        payload = self._get_metrics_payload()
        if payload is None:
            self.metrics_table.setRowCount(0)
            if hasattr(self, 'btn_save_results'):
                self.btn_save_results.setEnabled(False)
            return
        level_filter = getattr(self, 'current_metric_level', None)
        populate_metrics_table(
            self.metrics_table,
            payload,
            level_filter=level_filter,
            on_fail_metric_action=self._open_metric_context
        )
        if hasattr(self, 'btn_save_results'):
            self.btn_save_results.setEnabled(self.metrics_table.rowCount() > 0)

    def save_analysis_results_csv(self):
        """Сохранить текущую таблицу результатов анализа в CSV.

        Предлагает выбор: стандартный экспорт (только видимые колонки) или
        расширенный (с metric_id, provenance_type, score_metric, source_fields).
        """
        if self.metrics_table.rowCount() == 0:
            QMessageBox.information(self, "Нет данных", "Таблица метрик пуста, сохранять нечего.")
            return

        default_name = "analysis_metrics.csv"
        if self.current_log and self.current_log not in {"loaded_from_main", "multiple_files"}:
            import os
            base = os.path.splitext(os.path.basename(self.current_log))[0]
            default_name = f"{base}_analysis_metrics.csv"

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Сохранить результаты анализа в CSV",
            default_name,
            "CSV файлы (*.csv);;Все файлы (*)"
        )
        if not file_path:
            return

        use_extended = QMessageBox.question(
            self,
            "Расширенный экспорт",
            "Включить технические поля (metric_id, provenance_type, score_metric, source_fields)?\n\n"
            "Да — расширенный CSV для отладки и анализа.\nНет — только видимые колонки таблицы.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        ) == QMessageBox.Yes

        import csv

        with open(file_path, 'w', newline='', encoding='utf-8-sig') as csvfile:
            writer = csv.writer(csvfile, delimiter=';')

            if use_extended and hasattr(self.metrics_table, '_extended_rows'):
                writer.writerow([
                    "Уровень", "Метрика", "Значение", "Порог", "Результат",
                    "metric_id", "provenance_type", "score_metric", "source_fields",
                    "Описание"
                ])
                for row_data in self.metrics_table._extended_rows:
                    val = row_data['value']
                    val_str = f"{val:.4f}" if isinstance(val, float) and val == val else str(val if val is not None else '')
                    thr = row_data['threshold']
                    thr_str = f"{thr:.4f}" if isinstance(thr, float) and thr == thr else str(thr if thr is not None else '')
                    writer.writerow([
                        row_data['level'],
                        row_data['name'],
                        f"{val_str} {row_data['unit']}".strip(),
                        f"{thr_str} {row_data['unit']}".strip(),
                        'PASS' if row_data['passed'] else 'FAIL',
                        row_data['metric_id'],
                        row_data['provenance_type'],
                        'score' if row_data['score_metric'] else 'diagnostic',
                        row_data['source_fields'],
                        row_data['description'],
                    ])
            else:
                headers = []
                for col in range(self.metrics_table.columnCount()):
                    header_item = self.metrics_table.horizontalHeaderItem(col)
                    headers.append(header_item.text() if header_item is not None else f"column_{col}")
                writer.writerow(headers)
                for row in range(self.metrics_table.rowCount()):
                    row_values = []
                    for col in range(self.metrics_table.columnCount()):
                        item = self.metrics_table.item(row, col)
                        row_values.append(item.text() if item is not None else "")
                    writer.writerow(row_values)

        self.status_label.setText(f"Результаты анализа сохранены: {file_path}")

    def _open_metric_context(self, metric, level_result):
        """Открыть вкладку визуализации с контекстом метрики."""
        window = self.window()
        if window is None or not hasattr(window, 'visualization_tab'):
            QMessageBox.warning(self, "Визуализация недоступна", "Не найдена вкладка визуализации.")
            return

        source_fields = list(getattr(metric, 'source_fields', []) or [])
        if not source_fields:
            source_fields = self._resolve_metric_source_fields(getattr(metric, 'name', ''))

        episode_range = self._get_current_episode_range()
        threshold = getattr(metric, 'threshold', None)
        provenance = getattr(metric, 'provenance_type', None)
        description = getattr(metric, 'description', None)

        window.tabs.setCurrentWidget(window.visualization_tab)
        window.visualization_tab.show_metric_context(
            metric_name=getattr(metric, 'name', 'unknown_metric'),
            source_fields=source_fields,
            threshold=threshold,
            episode_range=episode_range,
            provenance=provenance,
            description=description,
        )

    def _resolve_metric_source_fields(self, metric_id: str):
        """Fallback для source_fields через YAML-конфиг метрик."""
        try:
            from pathlib import Path
            import yaml

            config_path = Path(__file__).resolve().parents[1] / 'gimbal_analyze' / 'config' / 'data' / 'metric_config_klinlog.yaml'
            if not config_path.exists():
                return []
            with config_path.open('r', encoding='utf-8') as f:
                config = yaml.safe_load(f) or {}
            metric_cfg = (config.get('metrics', {}) or {}).get(metric_id, {})
            source_fields = list(metric_cfg.get('source_fields', []) or [])
            if not source_fields:
                source_fields = list(metric_cfg.get('required_fields', []) or [])
            return source_fields
        except Exception as exc:
            logger.warning("Не удалось получить source_fields для %s: %s", metric_id, exc)
            return []

    def _get_current_episode_range(self):
        """Вернуть границы текущего эпизода атаки, если они доступны."""
        if self.current_attack_episode_index is None:
            return None
        if self.current_attack_episode_index < 0 or self.current_attack_episode_index >= len(self.attack_episode_results):
            return None
        episode = self.attack_episode_results[self.current_attack_episode_index]
        if not isinstance(episode, dict):
            return None
        episode_info = episode.get('episode', {}) or {}
        start = episode_info.get('start_time')
        end = episode_info.get('end_time')
        if start is None or end is None:
            return None
        return {'start': start, 'end': end}

    def _get_metrics_payload(self):
        """Вернуть объект с уровнем метрик для текущего режима."""
        if self.attack_episode_results:
            index = getattr(self, 'current_attack_episode_index', None)
            if index is None or index < 0 or index >= len(self.attack_episode_results):
                index = 0
            episode = self.attack_episode_results[index]
            if isinstance(episode, dict) and episode.get('levels'):
                return self._adapt_episode_levels(episode.get('levels', []))
        return self.analysis_result


    def _clear_attack_episode_results(self, update_view: bool = False):
        """Очистить UI и состояние per-episode attack-представления."""
        self.attack_episode_summary = None
        self.attack_episode_results = []
        self.attack_episode_index_map = []
        self.current_attack_episode_index = None

        if hasattr(self, 'attack_episode_combo') and self.attack_episode_combo is not None:
            self.attack_episode_combo.blockSignals(True)
            self.attack_episode_combo.clear()
            self.attack_episode_combo.addItem("Нет эпизодов", None)
            self.attack_episode_combo.setCurrentIndex(0)
            self.attack_episode_combo.setEnabled(False)
            self.attack_episode_combo.blockSignals(False)

        if hasattr(self, 'attack_episodes_table') and self.attack_episodes_table is not None:
            self.attack_episodes_table.setRowCount(0)
            self.attack_episodes_table.setEnabled(False)

        if hasattr(self, 'attack_aggregation_label') and self.attack_aggregation_label is not None:
            self.attack_aggregation_label.setText("Агрегация: не рассчитана")

        if update_view:
            self._refresh_metrics_view()

    def _sync_attack_episode_selection(self, index: int):
        """Синхронизировать выбранный эпизод между combo и таблицей."""
        if index < 0 or index >= len(self.attack_episode_results):
            return
        self.current_attack_episode_index = index
        if hasattr(self, 'attack_episode_combo') and self.attack_episode_combo is not None:
            self.attack_episode_combo.blockSignals(True)
            self.attack_episode_combo.setCurrentIndex(index)
            self.attack_episode_combo.blockSignals(False)
        if hasattr(self, 'attack_episodes_table') and self.attack_episodes_table is not None:
            self.attack_episodes_table.selectRow(index)
        self.on_attack_episode_selected(index)

    def _adapt_episode_levels(self, levels):
        """Преобразует уровни эпизода в объект, совместимый с populate_metrics_table()."""
        adapted_levels = []
        for level in levels or []:
            if isinstance(level, dict):
                metrics = []
                for metric in level.get('metrics', []) or []:
                    if isinstance(metric, dict):
                        metrics.append(SimpleNamespace(**metric))
                    else:
                        metrics.append(metric)
                adapted_levels.append(SimpleNamespace(
                    level=level.get('level'),
                    metrics=metrics,
                    metadata=level.get('metadata', {}),
                    name=level.get('name', '')
                ))
            else:
                adapted_levels.append(level)
        return SimpleNamespace(levels=adapted_levels)
    
    def run_analysis(self):
        """Запустить анализ с улучшенной обработкой ошибок."""
        # Проверка наличия данных
        if not hasattr(self, 'current_log') or self.current_log is None:
            self.handle_analysis_error(
                error_code="NO_DATA_ERROR",
                error_message="Сначала загрузите лог для анализа",
                severity=ErrorSeverity.WARNING,
                category=ErrorCategory.VALIDATION,
                show_dialog=True
            )
            return

        # Сброс предыдущих результатов
        self.metrics_table.setRowCount(0)
        parent = self.parent()
        if parent is not None and hasattr(parent, 'reports_tab'):
            parent.reports_tab.clear_report()

        try:
            # Определяем, используем ли объединённые данные
            force_analyze = self.checkbox_force_analyze.isChecked()
            
            # Логируем параметры анализа
            logger.info(f"Запуск анализа с параметрами: парадигма={self.paradigm}, "
                       f"принудительный анализ={force_analyze}, "
                       f"ReducedAnalyze доступен={REDUCED_ANALYZE_AVAILABLE}")
            
            # Определяем, используем ли объединённые данные
            use_unified_data = False
            if self.unified_data is not None:
                # Если current_log указывает на фиктивный путь или multiple_files, используем unified_data
                if (self.current_log == "multiple_files" or
                    self.current_log == "loaded_from_main" or
                    self.current_log == "loaded_from_menu" or
                    not ('.' in self.current_log and os.path.exists(self.current_log))):
                    use_unified_data = True
            
            attack_filtering_enabled = self.paradigm == "attack"
            
            runtime_mode = get_runtime_config().get_analysis_mode()
            use_adaptive_analyzers = (runtime_mode == "adaptive")

            if use_unified_data:
                # Анализ объединённых данных
                self.worker = AnalysisWorker(
                    df=self.unified_data,
                    paradigm=self.paradigm,
                    force_analyze=force_analyze,
                    enable_attack_filtering=attack_filtering_enabled,
                    use_adaptive_analyzers=use_adaptive_analyzers,
                    analysis_mode=runtime_mode,
                )
                logger.info(f"Начинаю анализ объединённых данных ({len(self.loaded_files)} файлов), runtime_mode={runtime_mode}")
            else:
                # Анализ одного файла
                self.worker = AnalysisWorker(
                    file_path=self.current_log,
                    paradigm=self.paradigm,
                    force_analyze=force_analyze,
                    enable_attack_filtering=attack_filtering_enabled,
                    use_adaptive_analyzers=use_adaptive_analyzers,
                    analysis_mode=runtime_mode,
                )
                logger.info(f"Начинаю анализ файла: {self.current_log}, runtime_mode={runtime_mode}")
            
            # Подключаем сигналы
            self.worker.progress.connect(self.update_progress)
            self.worker.finished.connect(self.on_analysis_finished)
            self.worker.error_occurred.connect(self.on_analysis_error)
            
            # Запускаем анализ
            self.worker.start()

            # Блокируем кнопки во время анализа
            self.btn_analyze.setEnabled(False)
            self.progress_bar.setVisible(True)
            self.progress_label.setVisible(True)
            
            # Обновляем статус
            self.status_label.setText("Анализ запущен...")
            
        except Exception as e:
            # Обработка ошибок при запуске анализа
            self.handle_analysis_error(
                error_code="ANALYSIS_START_ERROR",
                error_message="Не удалось запустить анализ",
                exception=e,
                severity=ErrorSeverity.ERROR,
                category=ErrorCategory.COMPUTATION,
                show_dialog=True
            )
            
            # Восстанавливаем состояние кнопок
            self.btn_analyze.setEnabled(True)

    def update_progress(self, percent, message):
        self.progress_bar.setValue(percent)
        self.progress_label.setText(message)
        
        # Вывод прогресса в консоль
        if percent % 10 == 0:  # Выводим каждые 10% для избежания спама
            print(f"📈 Прогресс: {percent}% - {message}")

    def on_analysis_error(self, error_code: str, error_message: str, details: Dict[str, Any]):
        """Обработчик ошибок анализа из потока."""
        self.handle_analysis_error(
            error_code=error_code,
            error_message=error_message,
            severity=ErrorSeverity.ERROR,
            category=ErrorCategory.COMPUTATION,
            details=details,
            show_dialog=True
        )
        
        # Восстанавливаем состояние
        self.btn_analyze.setEnabled(True)
        self.progress_bar.setVisible(False)
        self.progress_label.setVisible(False)
        
        # Обновляем статус
        self.status_label.setText("Анализ завершен с ошибками")

    def on_analysis_finished(self, result, report):
        """Обработчик завершения анализа с улучшенной обработкой ошибок."""
        # Восстанавливаем состояние кнопок
        self.btn_analyze.setEnabled(True)
        self.btn_reset.setEnabled(True)
        self.btn_save_results.setEnabled(False)
        self.progress_bar.setVisible(False)
        self.progress_label.setVisible(False)

        # Сохраняем результаты
        self.analysis_result = result
        self.report_text = report

        # Проверяем успешность анализа
        if not report or result is None:
            self.handle_analysis_error(
                error_code="ANALYSIS_FAILED",
                error_message="Не удалось выполнить анализ",
                severity=ErrorSeverity.ERROR,
                category=ErrorCategory.COMPUTATION,
                details={"result_type": type(result).__name__, "report_length": len(report) if report else 0},
                show_dialog=True
            )
            return

        try:
            # Отображаем результаты только во вкладке ReportsTab
            window = self.window()
            if window is not None and hasattr(window, 'reports_tab'):
                window.reports_tab.set_report_text(report)

            # Заполняем per-episode данные атаки
            self.render_attack_episode_results(result)
            
            # Заполняем таблицу метрик
            self.current_metric_level = self.metric_level_combo.currentData() if hasattr(self, 'metric_level_combo') else None
            self._refresh_metrics_view()
            self.btn_save_results.setEnabled(self.metrics_table.rowCount() > 0)
            
            # Обновляем статус
            self.status_label.setText("Анализ завершён успешно")
            
            # Логируем успех
            logger.info("Анализ успешно завершен")
            
            # Показываем информационное сообщение (опционально)
            if len(self.loaded_files) > 1:
                self.show_warning_dialog(
                    title="Анализ завершен",
                    warning_message=f"Анализ {len(self.loaded_files)} файлов успешно завершен",
                    details=f"Сгенерирован отчет длиной {len(report)} символов"
                )
                
        except Exception as e:
            # Обработка ошибок при отображении результатов
            self.handle_analysis_error(
                error_code="RESULT_DISPLAY_ERROR",
                error_message="Не удалось отобразить результаты анализа",
                exception=e,
                severity=ErrorSeverity.WARNING,
                category=ErrorCategory.GUI,
                show_dialog=True
            )
            
            # Показываем хотя бы отчет во вкладке ReportsTab
            if report:
                window = self.window()
                if window is not None and hasattr(window, 'reports_tab'):
                    window.reports_tab.set_report_text(report)
                self.status_label.setText("Анализ завершен (ошибки отображения)")

    def save_report(self):
        """Совместимость: сохранить отчёт через вкладку ReportsTab."""
        parent = self.parent()
        if parent is not None and hasattr(parent, 'reports_tab'):
            parent.reports_tab.save_report()
            return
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
            self.status_label.setText(f"Отчёт сохранён в {file_path}")
            print(f"💾 Отчёт сохранён в {file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Ошибка", f"Не удалось сохранить отчёт: {e}")

    def check_data_availability(self):
        """Проверить доступность данных для анализа."""
        if not hasattr(self, 'current_log') or self.current_log is None:
            if not self.loaded_files:
                QMessageBox.warning(self, "Ошибка", "Сначала загрузите лог.")
                return
        
        # Определяем DataFrame для проверки
        if self.unified_data is not None:
            df = self.unified_data
        elif self.current_log and self.current_log != "multiple_files":
            try:
                from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
                from gimbal_analyze.data.adapters.klin_log_adapter_v2 import KlinLogAdapterV2
                adapter = DataAdapterFactory.create_adapter(self.current_log)
                if adapter.__class__.__name__ == 'KlinLogAdapter':
                    adapter = KlinLogAdapterV2()
                df = adapter.load(self.current_log)
            except Exception as e:
                QMessageBox.critical(self, "Ошибка", f"Не удалось загрузить данные: {e}")
                return
        else:
            QMessageBox.warning(self, "Ошибка", "Нет данных для проверки.")
            return
        
        # Запускаем проверку в отдельном потоке
        self.availability_worker = AvailabilityWorker(df=df)
        self.availability_worker.finished.connect(self.on_availability_checked)
        self.availability_worker.start()
        self.status_label.setText("Проверка доступности данных...")
    
    def on_availability_checked(self, availability, summary):
        """Обработчик завершения проверки доступности с информацией о недостающих данных."""
        if not availability:
            self.status_label.setText("Ошибка проверки доступности")
            return
            
        # Обновляем визуализацию
        from .analysis_tab_ui import update_coverage_visualization
        update_coverage_visualization(self.level_indicators, availability)
        
        # Обновляем информацию о доступных уровнях
        available_levels = [level for level, info in availability.items() if info['can_analyze']]
        available_count = summary['available_levels']
        total_levels = summary['total_levels']
        field_coverage = summary['field_coverage_percent']
        
        # Вычисляем средний процент недостающих данных по всем уровням
        missing_percentages = []
        for level, info in availability.items():
            quality = info.get('quality', 1.0)
            missing_percent = (1.0 - quality) * 100
            missing_percentages.append(missing_percent)
        
        avg_missing_percent = sum(missing_percentages) / len(missing_percentages) if missing_percentages else 0.0
        
        # Определяем уровень проблемы с недостающими данными
        if avg_missing_percent >= 70:
            missing_status = "Критически высокая доля пропущенных значений"
            missing_color = "#F44336"
        elif avg_missing_percent >= 50:
            missing_status = "Высокая доля пропущенных значений"
            missing_color = "#FF9800"
        elif avg_missing_percent >= 30:
            missing_status = "Средняя доля пропущенных значений"
            missing_color = "#FFC107"
        elif avg_missing_percent >= 10:
            missing_status = "Низкая доля пропущенных значений"
            missing_color = "#8BC34A"
        else:
            missing_status = "Минимальная доля пропущенных значений"
            missing_color = "#4CAF50"
        
        # Формируем текст с информацией о недостающих данных
        missing_info = f"{missing_status}: {avg_missing_percent:.1f}%"
        suitability_label = summary.get('suitability_label', 'unknown')
        average_suitability = summary.get('average_suitability', 0.0)
        critical_missing = summary.get('critical_missing_fields', []) or []
        recommendation = summary.get('analysis_recommendation')
        
        if available_levels:
            self.availability_info_label.setText(
                f"Доступные уровни анализа: {', '.join(available_levels)} ({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)\n"
                f"Недостающие данные: {missing_info}\n"
                f"Пригодность данных: {suitability_label} ({average_suitability:.2f}/1.00)"
            )
        else:
            self.availability_info_label.setText(
                f"Доступные уровни анализа: нет ({available_count}/{total_levels}, покрытие: {field_coverage:.1f}%)\n"
                f"Недостающие данные: {missing_info}\n"
                f"Пригодность данных: {suitability_label} ({average_suitability:.2f}/1.00)"
            )
        
        # Устанавливаем цвет текста в зависимости от уровня проблемы
        if avg_missing_percent >= 50:
            self.availability_info_label.setStyleSheet(f"color: {missing_color}; font-weight: bold;")
        else:
            self.availability_info_label.setStyleSheet("")
        
        self.status_label.setText("Проверка доступности данных завершена")
        
        # Логируем информацию о недостающих данных
        logger.info(f"Проверка доступности данных завершена. {missing_info}")
        logger.info(f"Средний процент недостающих данных по уровням: {avg_missing_percent:.1f}%")
        logger.info(f"Сводная пригодность данных: {suitability_label} ({average_suitability:.2f}/1.00)")
        if recommendation:
            logger.info(f"Рекомендация по режиму анализа: {recommendation}")
        if critical_missing:
            logger.info(f"Критически отсутствующие поля: {', '.join(critical_missing[:8])}")
        for level, info in availability.items():
            quality = info.get('quality', 1.0)
            missing_percent = (1.0 - quality) * 100
            coverage = info.get('coverage', 0.0) * 100
            logger.info(f"Уровень {level}: покрытие {coverage:.1f}%, недостающие данные {missing_percent:.1f}%")

    def remove_file_from_table(self, file_path):
        """Удалить файл из таблицы и списка загруженных файлов."""
        # Удаляем файл из списка
        self.loaded_files = [f for f in self.loaded_files if f['path'] != file_path]
        
        # Если удалённый файл был текущим логом, сбрасываем current_log
        if self.current_log == file_path:
            self.current_log = None
            self.btn_analyze.setEnabled(False)
            self.btn_reset.setEnabled(False)
        
        # Если удалили фиктивную запись "Загружено из меню", не трогаем unified_data
        if file_path == "Загружено из меню":
            # Оставляем unified_data, но сбрасываем current_log
            pass
        elif self.unified_data is not None and len(self.loaded_files) == 0:
            # Если больше нет файлов, сбрасываем unified_data
            self.unified_data = None
        
        # Обновляем отображение статуса файлов
        from .analysis_tab_ui import update_file_status_display
        update_file_status_display(self)
        
        self.status_label.setText(f"Файл удалён: {file_path}")
        logger.info(f"Файл удалён из таблицы: {file_path}")

    def render_attack_episode_results(self, result):
        """Отобразить per-episode результаты анализа в GUI."""
        metadata = {}
        if hasattr(result, 'metadata') and isinstance(getattr(result, 'metadata'), dict):
            metadata = result.metadata
        elif isinstance(result, dict):
            metadata = result

        episodes = metadata.get('episode_results') or []
        aggregation = metadata.get('attack_aggregation') or metadata.get('tracking_aggregation') or {}
        episode_key_label = 'attack'
        if metadata.get('tracking_aggregation') and not metadata.get('attack_aggregation'):
            episode_key_label = 'tracking'

        # Всегда очищаем старое состояние перед новой отрисовкой
        self._clear_attack_episode_results(update_view=False)

        best_episode = None
        worst_episode = None
        if episodes:
            scored = []
            for ep in episodes:
                score = ep.get('overall_score', ep.get('score', None)) if isinstance(ep, dict) else None
                try:
                    score_value = float(score) if score is not None else float('nan')
                except (TypeError, ValueError):
                    score_value = float('nan')
                scored.append((score_value, ep))
            valid_scored = [(score, ep) for score, ep in scored if not (score != score)]
            if valid_scored:
                best_episode = max(valid_scored, key=lambda item: item[0])[1]
                worst_episode = min(valid_scored, key=lambda item: item[0])[1]

        self.attack_episode_summary = {
            'episode_count': len(episodes),
            'aggregation': aggregation,
            'best_episode': best_episode,
            'worst_episode': worst_episode,
            'paradigm': getattr(result, 'paradigm', self.paradigm),
            'aggregation_key': episode_key_label,
        }
        self.attack_episode_results = episodes
        self.attack_episode_index_map = list(range(len(episodes)))
        if hasattr(self, 'attack_episode_combo') and self.attack_episode_combo is not None:
            self.attack_episode_combo.blockSignals(True)
            self.attack_episode_combo.clear()
            if episodes:
                for row, ep in enumerate(episodes):
                    episode_info = ep.get('episode', {}) if isinstance(ep, dict) else {}
                    episode_idx = episode_info.get('idx', row + 1)
                    self.attack_episode_combo.addItem(f"Эпизод #{episode_idx}", row)
                self.attack_episode_combo.setEnabled(bool(episodes))
                self.attack_episode_combo.setCurrentIndex(0)
            else:
                self.attack_episode_combo.addItem("Нет эпизодов", None)
                self.attack_episode_combo.setEnabled(False)
            self.attack_episode_combo.blockSignals(False)

        self.attack_episodes_table.setRowCount(len(episodes))
        self.attack_episodes_table.setEnabled(bool(episodes))
        for row, ep in enumerate(episodes):
            episode_info = ep.get('episode', {}) if isinstance(ep, dict) else {}
            episode_idx = episode_info.get('idx', row + 1)
            self.attack_episodes_table.setItem(row, 0, QTableWidgetItem(str(episode_idx)))
            self.attack_episodes_table.setItem(row, 1, QTableWidgetItem(str(episode_info.get('start_time', episode_info.get('start_idx', '')))))
            self.attack_episodes_table.setItem(row, 2, QTableWidgetItem(str(episode_info.get('end_time', episode_info.get('end_idx', '')))))
            self.attack_episodes_table.setItem(row, 3, QTableWidgetItem(f"{episode_info.get('duration', ep.get('duration', ''))}"))
            self.attack_episodes_table.setItem(row, 4, QTableWidgetItem(f"{ep.get('overall_score', ep.get('score', ''))}"))
            self.attack_episodes_table.setItem(row, 5, QTableWidgetItem(f"{ep.get('weight', episode_info.get('weight', '1.0'))}"))
            status = ep.get('attack_readiness', ep.get('status', 'ok'))
            self.attack_episodes_table.setItem(row, 6, QTableWidgetItem(str(status)))

        if aggregation:
            summary_bits = [
                f"mode={episode_key_label}",
                f"robust_score={aggregation.get('robust_score', 'n/a')}",
                f"median={aggregation.get('median', 'n/a')}",
                f"worst_case={aggregation.get('worst_case', 'n/a')}",
                f"mean={aggregation.get('mean', 'n/a')}",
                f"success_rate={aggregation.get('success_rate', 'n/a')}",
                f"episodes={aggregation.get('episode_count', len(episodes))}",
                f"fallback={aggregation.get('fallback_used', False)}",
            ]
            if best_episode:
                summary_bits.append(f"best=#{best_episode.get('episode', {}).get('idx', '?')}:{float(best_episode.get('overall_score', best_episode.get('score', 0.0))):.2%}")
            if worst_episode:
                summary_bits.append(f"worst=#{worst_episode.get('episode', {}).get('idx', '?')}:{float(worst_episode.get('overall_score', worst_episode.get('score', 0.0))):.2%}")
            self.attack_aggregation_label.setText("Агрегация: " + ", ".join(summary_bits))
        else:
            self.attack_aggregation_label.setText(f"Агрегация: не рассчитана (эпизодов: {len(episodes)})")

        if episodes:
            self._sync_attack_episode_selection(0)
        else:
            self.current_attack_episode_index = None

        # Сразу отражаем текущий режим в интерфейсе
        if hasattr(self, 'attack_group') and self.attack_group is not None:
            self.attack_group.setVisible(bool(episodes))
        if hasattr(self, 'attack_aggregation_label') and self.attack_aggregation_label is not None and not episodes:
            self.attack_aggregation_label.setText("Агрегация: нет эпизодов анализа")

    def on_attack_episode_selected(self, index: int):
        """Показать краткую детализацию выбранного эпизода атаки."""
        if index < 0 or index >= len(self.attack_episode_results):
            self.current_attack_episode_index = None
            self._refresh_metrics_view()
            return

        self.current_attack_episode_index = index
        ep = self.attack_episode_results[index]
        episode_info = ep.get('episode', {}) if isinstance(ep, dict) else {}
        summary = (
            f"Эпизод #{episode_info.get('idx', index + 1)} | "
            f"Start idx: {episode_info.get('start_idx', '?')} | "
            f"End idx: {episode_info.get('end_idx', '?')} | "
            f"Duration: {float(ep.get('duration', episode_info.get('duration', 0.0))):.2f} s | "
            f"Score: {float(ep.get('overall_score', 0.0)):.2%} | "
            f"Readiness: {'ДА' if ep.get('attack_readiness') else 'НЕТ'}"
        )
        if hasattr(self, 'attack_aggregation_label') and self.attack_aggregation_label is not None:
            self.attack_aggregation_label.setText(f"Агрегация: {summary}")
        self._refresh_metrics_view()

    def on_attack_episode_combo_changed(self, index: int):
        """Синхронизировать выбор эпизода из универсального виджета метрик."""
        if self._syncing_episode_widgets:
            return
        if index < 0 or index >= len(self.attack_episode_results):
            self.current_attack_episode_index = None
            return
        self.current_attack_episode_index = index
        self._syncing_episode_widgets = True
        try:
            if hasattr(self, 'attack_episodes_table') and self.attack_episodes_table is not None:
                self.attack_episodes_table.selectRow(index)
            self.on_attack_episode_selected(index)
        finally:
            self._syncing_episode_widgets = False

    def on_attack_episode_table_selection_changed(self):
        """Синхронизировать выбор эпизода при клике по таблице эпизодов."""
        if self._syncing_episode_widgets:
            return
        if not hasattr(self, 'attack_episodes_table') or self.attack_episodes_table is None:
            return
        selection_model = self.attack_episodes_table.selectionModel()
        if selection_model is None:
            return
        selected_rows = selection_model.selectedRows()
        if not selected_rows:
            return
        row = selected_rows[0].row()
        if row < 0 or row >= len(self.attack_episode_results):
            return
        self._syncing_episode_widgets = True
        try:
            if hasattr(self, 'attack_episode_combo') and self.attack_episode_combo is not None:
                self.attack_episode_combo.setCurrentIndex(row)
            self.on_attack_episode_selected(row)
        finally:
            self._syncing_episode_widgets = False

    def reset_data(self):
        """Сбросить все данные и вернуть вкладку в исходное состояние."""
        reply = QMessageBox.question(
            self,
            "Подтверждение сброса",
            "Вы уверены, что хотите сбросить все данные?\nВсе загруженные файлы и результаты анализа будут удалены.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )

        if reply == QMessageBox.No:
            return

        if self.worker and getattr(self.worker, 'isRunning', lambda: False)():
            self.worker.terminate()
            self.worker.wait()

        self.analysis_result = None
        self.report_text = ""
        self.btn_save_results.setEnabled(False)
        self.unified_data = None
        parent = self.parent()
        if parent is not None and hasattr(parent, 'reports_tab'):
            parent.reports_tab.clear_report()
        self.loaded_files = []
        self.loaded_files_count = 0
        self.current_log = None
        self.attack_episode_summary = None

        self.metrics_table.setRowCount(0)
        self._clear_attack_episode_results(update_view=False)
        self.file_count_label.setText("0")
        self.file_count_label.setToolTip("Нет загруженных файлов")
        self.current_metric_level = None
        if hasattr(self, 'metric_level_combo'):
            self.metric_level_combo.blockSignals(True)
            self.metric_level_combo.setCurrentIndex(0)
            self.metric_level_combo.blockSignals(False)

        self.btn_analyze.setEnabled(False)
        self.btn_reset.setEnabled(False)

        self.progress_bar.setVisible(False)
        self.progress_bar.setValue(0)
        self.progress_label.setVisible(False)
        self.progress_label.setText("")

        if self.availability_info_label:
            self.availability_info_label.setText("Доступные уровни анализа: не определены")
            self.availability_info_label.setStyleSheet("")

        if self.level_indicators:
            for indicators in self.level_indicators.values():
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

        if hasattr(self, 'files_table') and self.files_table is not None:
            self.files_table.setRowCount(0)
            self.files_table.setVisible(False)

        self.status_label.setText("Данные сброшены. Готов к загрузке новых логов.")
        logger.info("✅ Данные сброшены. Готов к загрузке новых логов.")
