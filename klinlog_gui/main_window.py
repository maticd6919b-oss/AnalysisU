"""
Главное окно приложения KlinLog GUI.
"""
import sys
import os
import logging
from pathlib import Path

from PyQt5.QtWidgets import (QMainWindow, QTabWidget, QVBoxLayout, QWidget,
                            QStatusBar, QAction, QMenu, QMenuBar, QFileDialog,
                            QMessageBox, QLabel, QToolBar, QProgressBar)
from PyQt5.QtGui import QIcon, QPixmap, QDesktopServices
from PyQt5.QtCore import Qt, QSize, QTimer, QThread, pyqtSignal, QUrl

from .analysis_tab import AnalysisTab
from .diagnostic_tab import DiagnosticTab
from .data_tab import DataTab
from .visualization_tab import VisualizationTab
from .settings_tab import SettingsTab
from .jump_correction_tab import JumpCorrectionTab
from .reports_tab import ReportsTab
from .file_list_widget import FileListWidget
from .utils import setup_logger, configure_styles, show_info_message
from gimbal_analyze.data.adapters.klin_log_adapter_v3 import KlinLogAdapterV3R


class LogLoaderWorker(QThread):
    """Поток для асинхронной загрузки лога."""
    
    # Сигналы
    progress = pyqtSignal(int, str)  # процент, сообщение
    finished = pyqtSignal(object, str)  # DataFrame, путь к файлу
    error = pyqtSignal(str, str)  # код ошибки, сообщение
    
    def __init__(self, file_path):
        super().__init__()
        self.file_path = file_path
    
    def run(self):
        """Загрузить лог в фоновом режиме."""
        try:
            self.progress.emit(10, "Инициализация адаптера...")
            adapter = KlinLogAdapterV3R()
            
            self.progress.emit(30, "Загрузка данных...")
            df = adapter.load(self.file_path)
            
            if df is None or df.empty:
                raise ValueError("Загруженный DataFrame пуст")
            
            self.progress.emit(90, "Обработка данных...")
            # Небольшая пауза для имитации обработки
            self.msleep(100)
            
            self.progress.emit(100, "Загрузка завершена")
            self.finished.emit(df, self.file_path)
            
        except Exception as e:
            self.error.emit("LOG_LOAD_ERROR", f"Не удалось загрузить лог: {str(e)}")


logger = logging.getLogger('klinlog_gui')

class KlinLogGUI(QMainWindow):
    """Главное окно приложения KlinLog GUI."""
    
    def __init__(self):
        super().__init__()
        self.logger = setup_logger('klinlog_gui')
        self.styles = configure_styles()
        self.current_log_data = None  # общий DataFrame загруженного лога
        self.log_loader_worker = None  # поток загрузки лога
        self._last_loaded_path = None  # путь последнего загруженного лога
        self.init_ui()
        
    def init_ui(self):
        """Инициализация пользовательского интерфейса."""
        self.setWindowTitle('KlinLog GUI v1')
        self.setGeometry(100, 100, 1200, 800)
        
        # Центральный виджет
        central_widget = QWidget()
        self.setCentralWidget(central_widget)
        
        # Основной layout
        main_layout = QVBoxLayout(central_widget)
        
        # Виджет списка загруженных файлов остаётся в основной части окна,
        # сразу под меню и над вкладками. Он не дублируется внутри вкладки анализа.
        self.file_list_widget = FileListWidget()
        self.file_list_widget.file_removed.connect(self.on_file_removed)
        main_layout.addWidget(self.file_list_widget)
        
        # Создание вкладок
        self.tabs = QTabWidget()
        self.analysis_tab = AnalysisTab(self)
        self.reports_tab = ReportsTab(self)
        self.diagnostic_tab = DiagnosticTab(self)
        #self.data_tab = DataTab(self)
        self.visualization_tab = VisualizationTab(self)
        self.settings_tab = SettingsTab(self)
        self.jump_correction_tab = JumpCorrectionTab(self)
        
        # Добавление вкладок
        self.tabs.addTab(self.analysis_tab, "Анализ")
        self.tabs.addTab(self.reports_tab, "Отчёты")
        self.tabs.addTab(self.diagnostic_tab, "Диагностика")
        #self.tabs.addTab(self.data_tab, "Данные")
        self.tabs.addTab(self.visualization_tab, "Визуализация")
        self.tabs.addTab(self.jump_correction_tab, "Преобработка данных")
        self.tabs.addTab(self.settings_tab, "Настройки")
        
        main_layout.addWidget(self.tabs)
        
        # Создание строки состояния
        self.status_bar = QStatusBar()
        self.setStatusBar(self.status_bar)
        self.status_label = QLabel("Готов")
        self.status_bar.addWidget(self.status_label)
        
        # Прогресс-бар для загрузки лога
        self.load_progress_bar = QProgressBar()
        self.load_progress_bar.setMaximumWidth(200)
        self.load_progress_bar.setVisible(False)
        self.status_bar.addPermanentWidget(self.load_progress_bar)
        
        # Создание меню
        self.create_menu()
        
        # Создание панели инструментов
        self.create_toolbar()
        
        self.logger.info("Приложение KlinLog GUI запущено")
        
    def create_menu(self):
        """Создание главного меню."""
        menubar = self.menuBar()
        
        # Меню "Файл"
        file_menu = menubar.addMenu('Файл')
        
        # Действие "Открыть лог"
        open_action = QAction('Открыть лог', self)
        open_action.setShortcut('Ctrl+O')
        open_action.triggered.connect(self.open_log)
        file_menu.addAction(open_action)
        
        file_menu.addSeparator()
        
        # Действие "Выход"
        exit_action = QAction('Выход', self)
        exit_action.setShortcut('Ctrl+Q')
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)
        
        # Меню "Анализ"
        analysis_menu = menubar.addMenu('Анализ')
        
        # Действие "Проверить доступность данных"
        check_data_action = QAction('Проверить доступность данных', self)
        check_data_action.triggered.connect(self.check_data_availability)
        analysis_menu.addAction(check_data_action)
        
        # Меню "Справка"
        help_menu = menubar.addMenu('Справка')
        
        # Действие "Руководство пользователя"
        guide_action = QAction('Руководство пользователя', self)
        guide_action.setShortcut('F1')
        guide_action.triggered.connect(self.open_user_guide)
        help_menu.addAction(guide_action)

        # Действие "API GUI"
        api_action = QAction('API GUI', self)
        api_action.triggered.connect(self.open_gui_api_reference)
        help_menu.addAction(api_action)

        # Действие "Метрики"
        metrics_action = QAction('Метрики', self)
        metrics_action.triggered.connect(self.open_metrics_guide)
        help_menu.addAction(metrics_action)
        
        # Действие "О программе"
        about_action = QAction('О программе', self)
        about_action.triggered.connect(self.show_about)
        help_menu.addAction(about_action)
        
    def create_toolbar(self):
        """Создание панели инструментов."""
        toolbar = QToolBar("Основная панель")
        toolbar.setIconSize(QSize(24, 24))
        self.addToolBar(toolbar)
        # Панель инструментов оставлена для будущих кнопок, сейчас пустая
            
    def open_log(self):
        """Открыть файл лога и загрузить его во все вкладки (асинхронно)."""
        self.logger.info("Открытие файла лога")
        path, _ = QFileDialog.getOpenFileName(self, "Выберите файл лога", "", "Klin Logs (*.bin);;All Files (*)")
        if not path:
            return
        
        # Отключить UI во время загрузки
        self._disable_ui()
        
        # Показать прогресс-бар
        self.load_progress_bar.setVisible(True)
        self.load_progress_bar.setValue(0)
        self.status_label.setText(f"Загрузка лога: {os.path.basename(path)}")
        
        # Создать и запустить поток загрузки
        self.log_loader_worker = LogLoaderWorker(path)
        self.log_loader_worker.progress.connect(self.on_log_load_progress)
        self.log_loader_worker.finished.connect(self.on_log_load_finished)
        self.log_loader_worker.error.connect(self.on_log_load_error)
        self.log_loader_worker.start()
        
    def on_log_load_progress(self, percent, message):
        """Обработчик прогресса загрузки лога."""
        self.load_progress_bar.setValue(percent)
        self.status_label.setText(f"Загрузка лога: {message}")
        
    def on_log_load_finished(self, df, file_path):
        """Обработчик успешной загрузки лога."""
        self.logger.info(f"Лог загружен: {len(df)} строк, {len(df.columns)} колонок")
        self.current_log_data = df
        self._last_loaded_path = file_path  # сохраняем путь для последующего удаления
        if hasattr(self, 'reports_tab') and self.reports_tab is not None:
            self.reports_tab.clear_report()
        
        # Добавить файл в виджет списка загруженных файлов
        if hasattr(self, 'file_list_widget'):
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
                'path': file_path,
                'type': 'Klin Log (bin)',
                'rows': len(df),
                'time_range': time_range,
                'adapter': None,
                'skip_loading': False
            }
            self.file_list_widget.add_file(file_info)
        
        # Передать данные во вкладку анализа
        if hasattr(self.analysis_tab, 'set_log_data'):
            self.analysis_tab.set_log_data(df)
        else:
            self.analysis_tab.df = df  # fallback
        
        # Передать данные во вкладку диагностики
        if hasattr(self.diagnostic_tab, 'set_log_data'):
            self.diagnostic_tab.set_log_data(df)

        # Передать данные во вкладку визуализации
        if hasattr(self.visualization_tab, 'set_log_data'):
            self.visualization_tab.set_log_data(df)
        
        # Передать данные во вкладку коррекции скачков
        if hasattr(self.jump_correction_tab, 'set_data'):
            self.jump_correction_tab.set_data(df)
        
        # Подключить сигнал обновления данных
        if hasattr(self.jump_correction_tab, 'data_corrected'):
            # Отключаем предыдущие соединения, чтобы избежать дублирования
            try:
                self.jump_correction_tab.data_corrected.disconnect()
            except:
                pass
            self.jump_correction_tab.data_corrected.connect(self.on_data_corrected)
        
        # Переключиться на вкладку анализа (опционально)
        self.tabs.setCurrentWidget(self.analysis_tab)
        self.status_label.setText(f"Загружен лог: {os.path.basename(file_path)}")
        
        # Скрыть прогресс-бар и восстановить UI
        self.load_progress_bar.setVisible(False)
        self._enable_ui()
        
    def on_log_load_error(self, error_code, error_message):
        """Обработчик ошибки загрузки лога."""
        self.logger.error(f"Ошибка загрузки лога: {error_message}")
        QMessageBox.critical(self, "Ошибка загрузки", f"Не удалось загрузить лог:\n{error_message}")
        
        # Скрыть прогресс-бар и восстановить UI
        self.load_progress_bar.setVisible(False)
        self._enable_ui()
        self.status_label.setText("Ошибка загрузки лога")
        
    def _disable_ui(self):
        """Отключить элементы UI во время загрузки."""
        self.menuBar().setEnabled(False)
        self.tabs.setEnabled(False)
        # Отключить кнопки на панели инструментов
        for action in self.findChildren(QAction):
            action.setEnabled(False)
        
    def _enable_ui(self):
        """Включить элементы UI после загрузки."""
        self.menuBar().setEnabled(True)
        self.tabs.setEnabled(True)
        # Включить кнопки на панели инструментов
        for action in self.findChildren(QAction):
            action.setEnabled(True)
        
    def save_report(self):
        """Сохранить отчёт анализа."""
        self.logger.info("Сохранение отчёта")
        self.tabs.setCurrentWidget(self.reports_tab)
        self.reports_tab.save_report()
        
    def run_analysis(self):
        """Выполнить анализ."""
        self.logger.info("Запуск анализа")
        self.tabs.setCurrentWidget(self.analysis_tab)
        self.analysis_tab.run_analysis()
        
    def check_data_availability(self):
        """Проверить доступность данных."""
        self.logger.info("Проверка доступности данных")
        self.tabs.setCurrentWidget(self.diagnostic_tab)
        if hasattr(self.diagnostic_tab, 'check_data_availability'):
            self.diagnostic_tab.check_data_availability()
        
    def _open_html_doc(self, relative_path: str, title: str, fallback_message: str):
        """Открыть HTML-документ из собранной Sphinx-документации."""
        doc_path = Path(__file__).resolve().parents[1] / 'docs' / '_build' / 'html' / relative_path
        if doc_path.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(doc_path)))
        else:
            QMessageBox.information(
                self,
                title,
                fallback_message + "\n"
                "Сначала соберите документацию: docs/build_sphinx.sh\n"
                f"Ожидаемый файл:\n{doc_path}"
            )

    def open_user_guide(self):
        """Открыть пользовательское руководство в HTML-браузере."""
        self._open_html_doc(
            'user_guide.html',
            'Руководство пользователя',
            'HTML-руководство не найдено.'
        )

    def open_gui_api_reference(self):
        """Открыть API-документацию GUI."""
        self._open_html_doc(
            'api/klinlog_gui.html',
            'API GUI',
            'HTML-API документация GUI не найдена.'
        )

    def open_metrics_guide(self):
        """Открыть документацию по метрикам."""
        self._open_html_doc(
            'metrics.html',
            'Метрики',
            'HTML-документация по метрикам не найдена.'
        )

    def show_about(self):
        """Показать информацию о программе."""
        about_text = """
        <h2>KlinLog GUI v0.9.14</h2>
        <p>Приложение для анализа логов гиростабилизатора Клин.</p>
        <p>© 2026 Команда разработки GimbalAnalyze</p>
        <p>Поддерживаемые форматы логов:</p>
        <ul>
            <li>Логи Klin Logger (*.bin)</li>
            <li>Логи SimpleBGC (*.log)</li>
            <li>Логи ArduPilot (*.bin, *.tlog)</li>
        </ul>
        <p>Руководство пользователя доступно в меню «Справка» → «Руководство пользователя».</p>
        <p>API GUI доступно в меню «Справка» → «API GUI».</p>
        <p>Документация по метрикам доступна в меню «Справка» → «Метрики».</p>
        """
        show_info_message(self, "О программе", about_text)
        
    def on_data_corrected(self, df_corrected):
        """Обработка скорректированных данных из вкладки коррекции скачков."""
        self.logger.info("Получены скорректированные данные")
        self.current_log_data = df_corrected
        
        # Обновить данные во вкладке анализа
        if hasattr(self.analysis_tab, 'set_log_data'):
            self.analysis_tab.set_log_data(df_corrected)
        
        # Обновить данные во вкладке диагностики
        if hasattr(self.diagnostic_tab, 'set_log_data'):
            self.diagnostic_tab.set_log_data(df_corrected)
        
        # Обновить данные во вкладке визуализации
        if hasattr(self.visualization_tab, 'set_log_data'):
            self.visualization_tab.set_log_data(df_corrected)
        
        # Обновить данные во вкладке данных
        if hasattr(self.data_tab, 'set_data'):
            self.data_tab.set_data(df_corrected)
        
        self.status_label.setText("Данные скорректированы и обновлены во всех вкладках")
        self.logger.info("Данные обновлены во всех вкладках")
    
    def on_file_removed(self, file_path):
        """Обработчик удаления файла из списка."""
        self.logger.info(f"Удаление файла из системы: {file_path}")
        
        # Удалить файл из вкладки анализа, если он там есть
        if hasattr(self.analysis_tab, 'remove_file_from_table'):
            self.analysis_tab.remove_file_from_table(file_path)
        
        # Если удалённый файл соответствует текущему логу, сбросить current_log_data
        if self.current_log_data is not None and file_path == getattr(self, '_last_loaded_path', None):
            self.current_log_data = None
            self.logger.info("Текущие данные сброшены")
        
        # Обновить статус
        self.status_label.setText(f"Файл удалён: {os.path.basename(file_path)}")
    
    def update_status(self, message):
        """Обновить сообщение в строке состояния."""
        self.status_label.setText(message)
        self.logger.info(f"Статус: {message}")
        
    def closeEvent(self, event):
        """Обработка события закрытия окна."""
        self.logger.info("Завершение работы приложения")
        event.accept()