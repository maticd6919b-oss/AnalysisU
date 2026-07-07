"""
Unit-тесты для GUI вкладки анализа.
"""
import pytest
import sys
import tempfile
import numpy as np
from types import SimpleNamespace
from PyQt5.QtWidgets import QApplication, QWidget, QTableWidget
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtTest import QTest

from gimbal_analyze.gui.analysis_tab import AnalysisTab, AnalysisWorker
from klinlog_gui.analysis_tab_helpers import populate_metrics_table


# Создаём QApplication один раз для всех тестов
@pytest.fixture(scope="module")
def qapp():
    """Фикстура для QApplication."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    return app


class TestAnalysisTab:
    """Тесты вкладки анализа."""

    def test_analysis_tab_initialization(self, qapp):
        """Проверка инициализации вкладки анализа."""
        tab = AnalysisTab()
        
        # Проверяем наличие основных виджетов
        assert tab.btn_load is not None
        assert tab.btn_analyze is not None
        assert getattr(tab, 'btn_save', None) is not None or getattr(tab, 'btn_save_report', None) is not None
        assert tab.metrics_table is not None
        assert tab.report_edit is not None
        assert tab.progress_bar is not None
        
        # Проверяем начальное состояние
        assert not tab.btn_analyze.isEnabled()  # Кнопка анализа должна быть выключена
        if getattr(tab, 'btn_save', None) is not None:
            assert not tab.btn_save.isEnabled()     # Кнопка сохранения должна быть выключена
        if getattr(tab, 'btn_save_report', None) is not None:
            assert not tab.btn_save_report.isEnabled()  # Кнопка сохранения отчёта должна быть выключена
        assert not tab.progress_bar.isVisible() # Прогресс-бар должен быть скрыт
        
        tab.close()

    def test_analysis_worker_initialization(self):
        """Проверка инициализации рабочего потока."""
        worker = AnalysisWorker("test.log")
        assert worker.file_path == "test.log"
        assert worker.isRunning() == False

    def test_analysis_worker_with_mock_data(self, qapp):
        """Тест рабочего потока с mock-данными."""
        # Создаём временный файл с тестовыми данными
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.log', delete=False) as f:
            # Записываем минимальный валидный пакет (90 байт для CMD_REALTIME_DATA_4)
            import struct
            packet = b'>' + struct.pack('<f', 1.0) + b'\x19' + b'\x58' + bytes(90)
            f.write(packet)
            temp_path = f.name
        
        try:
            worker = AnalysisWorker(temp_path)
            
            # Подключаем сигналы
            progress_signals = []
            finished_signals = []
            
            def on_progress(percent, message):
                progress_signals.append((percent, message))
            
            def on_finished(result, report):
                finished_signals.append((result, report))
            
            worker.progress.connect(on_progress)
            worker.finished.connect(on_finished)
            
            # Запускаем поток
            worker.start()
            worker.wait()  # Ждём завершения
            
            # Проверяем, что сигналы были отправлены
            assert len(progress_signals) > 0
            assert len(finished_signals) == 1
            
            # Проверяем результат
            result, report = finished_signals[0]
            # Результат может быть None при ошибке парсинга
            # В этом тесте мы просто проверяем, что поток завершился
            assert isinstance(report, str)
            
        finally:
            import os
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_analysis_worker_empty_file(self, qapp):
        """Тест рабочего потока с пустым файлом."""
        with tempfile.NamedTemporaryFile(mode='wb', suffix='.log', delete=False) as f:
            temp_path = f.name
        
        try:
            worker = AnalysisWorker(temp_path)
            
            finished_signals = []
            def on_finished(result, report):
                finished_signals.append((result, report))
            
            worker.finished.connect(on_finished)
            worker.start()
            worker.wait()
            
            # Проверяем, что результат пустой
            assert len(finished_signals) == 1
            result, report = finished_signals[0]
            assert result is None
            assert report == ""
            
        finally:
            import os
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_analysis_tab_load_log(self, qapp):
        """Тест загрузки лога через диалог (мокируем диалог)."""
        tab = AnalysisTab()
        
        # Мокируем QFileDialog.getOpenFileName
        import gimbal_analyze.gui.analysis_tab as analysis_module
        original_getOpenFileName = analysis_module.QFileDialog.getOpenFileName
        
        test_file_path = "/tmp/test_log.log"
        analysis_module.QFileDialog.getOpenFileName = lambda *args, **kwargs: (test_file_path, "")
        
        try:
            # Вызываем загрузку лога
            tab.load_log()
            
            # Проверяем, что кнопка анализа стала активной
            assert tab.btn_analyze.isEnabled()
            # Проверяем, что статус обновился
            assert "test_log.log" in tab.status_label.text()
            
        finally:
            # Восстанавливаем оригинальную функцию
            analysis_module.QFileDialog.getOpenFileName = original_getOpenFileName
            tab.close()

    def test_analysis_tab_cancel_load(self, qapp):
        """Тест отмены загрузки лога."""
        tab = AnalysisTab()
        
        # Мокируем QFileDialog.getOpenFileName для возврата пустой строки
        import gimbal_analyze.gui.analysis_tab as analysis_module
        original_getOpenFileName = analysis_module.QFileDialog.getOpenFileName
        
        analysis_module.QFileDialog.getOpenFileName = lambda *args, **kwargs: ("", "")
        
        try:
            # Вызываем загрузку лога
            tab.load_log()
            
            # Проверяем, что кнопка анализа осталась выключенной
            assert not tab.btn_analyze.isEnabled()
            
        finally:
            analysis_module.QFileDialog.getOpenFileName = original_getOpenFileName
            tab.close()

    def test_analysis_tab_run_analysis_no_file(self, qapp):
        """Тест запуска анализа без загруженного файла."""
        tab = AnalysisTab()
        
        # Мокируем QMessageBox.warning
        import gimbal_analyze.gui.analysis_tab as analysis_module
        original_warning = analysis_module.QMessageBox.warning
        
        warning_called = []
        def mock_warning(parent, title, message):
            warning_called.append((title, message))
        
        analysis_module.QMessageBox.warning = mock_warning
        
        try:
            # Пытаемся запустить анализ без загруженного файла
            tab.run_analysis()
            
            # Проверяем, что было показано предупреждение
            assert len(warning_called) == 1
            assert "Ошибка" in warning_called[0][0]
            
        finally:
            analysis_module.QMessageBox.warning = original_warning
            tab.close()

    def test_analysis_tab_populate_metrics_table(self, qapp):
        """Тест заполнения таблицы метрик."""
        tab = AnalysisTab()
        
        # Создаём тестовый AnalysisResult
        from gimbal_analyze.analysis.integrator import AnalysisResult, LevelResult, MetricResult
        
        # Создаём метрики уровня 1
        metrics_l1 = [
            MetricResult("tracking_error_roll", 0.3, "°", 0.5, True),
            MetricResult("tracking_error_pitch", 0.45, "°", 0.5, True),
            MetricResult("pwm_saturation_ratio_roll", 0.08, "", 0.1, True)
        ]
        level1 = LevelResult(1, "САУ", 85.0, metrics_l1)
        
        # Создаём метрики уровня 2
        metrics_l2 = [
            MetricResult("target_lost_ratio", 0.04, "", 0.05, True),
            MetricResult("mean_correlation_score", 0.75, "", 0.7, True)
        ]
        level2 = LevelResult(2, "Слежение", 90.0, metrics_l2)
        
        # Создаём метрики уровня 3
        metrics_l3 = [
            MetricResult("max_los_rate", 0.035, "рад/с", 0.05, True),
            MetricResult("vibration_peaks_count", 2, "", 0, False)
        ]
        level3 = LevelResult(3, "Стабилизация", 75.0, metrics_l3)
        
        # Создаём полный результат
        tab.analysis_result = AnalysisResult(
            overall_score=83.33,
            levels=[level1, level2, level3],
            paradigm="tracking"
        )
        
        tab.report_text = "# Тестовый отчёт"
        
        # Заполняем таблицу
        tab.populate_metrics_table()
        
        # Проверяем, что строки добавлены
        assert tab.metrics_table.rowCount() > 0
        
        # Проверяем, что есть столбцы
        assert tab.metrics_table.columnCount() == 5
        
        # Проверяем заголовки
        headers = [tab.metrics_table.horizontalHeaderItem(i).text()
                  for i in range(tab.metrics_table.columnCount())]
        assert headers == ["Уровень", "Метрика", "Значение", "Порог", "Результат"]
        
        tab.close()

    def test_analysis_tab_get_threshold(self, qapp):
        """Тест получения пороговых значений."""
        tab = AnalysisTab()
        
        # Проверяем пороги для различных метрик
        assert tab.get_threshold("tracking_error_roll") == "0.5°"
        assert tab.get_threshold("tracking_error_pitch") == "0.5°"
        assert tab.get_threshold("tracking_error_yaw") == "1.0°"
        assert tab.get_threshold("pwm_saturation_ratio") == "0.1"
        assert tab.get_threshold("target_lost_ratio") == "0.05"
        assert tab.get_threshold("mean_correlation_score") == "0.7"
        assert tab.get_threshold("unknown_metric") == "N/A"
        
        tab.close()

    def test_analysis_tab_evaluate_result(self, qapp):
        """Тест оценки результата PASS/FAIL."""
        tab = AnalysisTab()
        
        # Тестирование различных сценариев
        assert "PASS" in tab.evaluate_result("tracking_error_roll", 0.3)
        assert "FAIL" in tab.evaluate_result("tracking_error_roll", 0.6)
        
        assert "PASS" in tab.evaluate_result("pwm_saturation_ratio", 0.05)
        assert "FAIL" in tab.evaluate_result("pwm_saturation_ratio", 0.15)
        
        assert "PASS" in tab.evaluate_result("target_lost_ratio", 0.03)
        assert "FAIL" in tab.evaluate_result("target_lost_ratio", 0.07)
        
        assert "PASS" in tab.evaluate_result("mean_correlation_score", 0.8)
        assert "FAIL" in tab.evaluate_result("mean_correlation_score", 0.6)
        
        # Неизвестная метрика
        assert tab.evaluate_result("unknown_metric", 0.5) == "N/A"
        
        # Ошибка при преобразовании
        assert tab.evaluate_result("tracking_error_roll", "invalid") == "N/A"
        
        tab.close()

    def test_analysis_tab_save_report(self, qapp):
        """Тест сохранения отчёта (мокируем диалог)."""
        tab = AnalysisTab()
        tab.report_text = "# Тестовый отчёт\n\nСодержимое."
        
        # Мокируем QFileDialog.getSaveFileName
        import gimbal_analyze.gui.analysis_tab as analysis_module
        original_getSaveFileName = analysis_module.QFileDialog.getSaveFileName
        
        test_save_path = "/tmp/test_report.md"
        analysis_module.QFileDialog.getSaveFileName = lambda *args, **kwargs: (test_save_path, "")
        
        # Мокируем open
        import builtins
        original_open = builtins.open
        
        file_written = []
        def mock_open(path, mode, encoding=None):
            if 'w' in mode:
                file_written.append(path)
                class MockFile:
                    def write(self, content):
                        self.content = content
                    def close(self):
                        pass
                return MockFile()
            return original_open(path, mode, encoding=encoding)
        
        try:
            builtins.open = mock_open
            
            # Вызываем сохранение отчёта
            tab.save_report()
            
            # Проверяем, что функция сохранения была вызвана
            assert len(file_written) == 1
            assert file_written[0] == test_save_path
            
            # Проверяем, что статус обновился
            assert "сохранён" in tab.status_label.text().lower()
            
        finally:
            builtins.open = original_open
            analysis_module.QFileDialog.getSaveFileName = original_getSaveFileName
            tab.close()

    def test_analysis_tab_save_report_cancel(self, qapp):
        """Тест отмены сохранения отчёта."""
        tab = AnalysisTab()
        tab.report_text = "# Тестовый отчёт"
        
        # Мокируем QFileDialog.getSaveFileName для возврата пустой строки
        import gimbal_analyze.gui.analysis_tab as analysis_module
        original_getSaveFileName = analysis_module.QFileDialog.getSaveFileName
        
        analysis_module.QFileDialog.getSaveFileName = lambda *args, **kwargs: ("", "")
        
        try:
            # Вызываем сохранение отчёта
            tab.save_report()
            
            # Проверяем, что статус не изменился
            assert tab.status_label.text() != "Отчёт сохранён"
            
        finally:
            analysis_module.QFileDialog.getSaveFileName = original_getSaveFileName
            tab.close()

    def test_analysis_tab_save_report_no_content(self, qapp):
        """Тест сохранения отчёта без содержимого."""
        tab = AnalysisTab()
        tab.report_text = ""
        
        # Мокируем QFileDialog.getSaveFileName
        import gimbal_analyze.gui.analysis_tab as analysis_module
        original_getSaveFileName = analysis_module.QFileDialog.getSaveFileName
        
        dialog_called = []
        analysis_module.QFileDialog.getSaveFileName = lambda *args, **kwargs: dialog_called.append(True) or ("", "")
        
        try:
            # Вызываем сохранение отчёта
            tab.save_report()
            
            # Проверяем, что диалог не был вызван (т.к. нет содержимого)
            assert len(dialog_called) == 0
            
        finally:
            analysis_module.QFileDialog.getSaveFileName = original_getSaveFileName
            tab.close()

    def test_analysis_tab_update_progress(self, qapp):
        """Тест обновления прогресса."""
        tab = AnalysisTab()
        
        # Изначально прогресс-бар скрыт
        assert not tab.progress_bar.isVisible()
        assert not tab.progress_label.isVisible()
        
        # Показываем прогресс
        tab.progress_bar.setVisible(True)
        tab.progress_label.setVisible(True)
        
        # Обновляем прогресс
        tab.update_progress(50, "Выполняется анализ...")
        
        # Проверяем, что значения установлены
        assert tab.progress_bar.value() == 50
        assert tab.progress_label.text() == "Выполняется анализ..."
        
        tab.close()

    def test_analysis_tab_on_analysis_finished(self, qapp):
        """Тест обработки завершения анализа."""
        tab = AnalysisTab()
        
        # Настраиваем начальное состояние
        tab.btn_load.setEnabled(False)
        tab.btn_analyze.setEnabled(False)
        if getattr(tab, 'btn_save', None) is not None:
            tab.btn_save.setEnabled(False)
        if getattr(tab, 'btn_save_report', None) is not None:
            tab.btn_save_report.setEnabled(False)
        tab.progress_bar.setVisible(True)
        
        # Создаём тестовый AnalysisResult и отчёт
        from gimbal_analyze.analysis.integrator import AnalysisResult, LevelResult, MetricResult
        
        metrics = [MetricResult("tracking_error_roll", 0.3, "°", 0.5, True)]
        level = LevelResult(1, "САУ", 85.0, metrics)
        result = AnalysisResult(overall_score=85.0, levels=[level], paradigm="tracking")
        report = "# Отчёт\n\nТестовый отчёт."
        
        # Вызываем обработчик завершения
        tab.on_analysis_finished(result, report)
        
        # Проверяем, что кнопки снова активны
        assert tab.btn_load.isEnabled()
        assert tab.btn_analyze.isEnabled()
        if getattr(tab, 'btn_save', None) is not None:
            assert tab.btn_save.isEnabled()
        if getattr(tab, 'btn_save_report', None) is not None:
            assert tab.btn_save_report.isEnabled()
        
        # Проверяем, что прогресс-бар скрыт
        assert not tab.progress_bar.isVisible()
        
        # Проверяем, что результат сохранён
        assert tab.analysis_result == result
        assert tab.report_text == report
        
        # Проверяем, что отчёт отображён
        assert tab.report_edit.toPlainText() == report
        
        # Проверяем, что статус обновился
        assert "успешно" in tab.status_label.text().lower()
        
        tab.close()

    def test_analysis_tab_on_analysis_failed(self, qapp):
        """Тест обработки неудачного анализа."""
        tab = AnalysisTab()
        
        # Мокируем QMessageBox.critical
        import gimbal_analyze.gui.analysis_tab as analysis_module
        original_critical = analysis_module.QMessageBox.critical
        
        critical_called = []
        def mock_critical(parent, title, message):
            critical_called.append((title, message))
        
        analysis_module.QMessageBox.critical = mock_critical
        
        try:
            # Вызываем обработчик с пустым результатом (неудача)
            tab.on_analysis_finished(None, "")
            
            # Проверяем, что было показано критическое сообщение
            assert len(critical_called) == 1
            assert "Ошибка" in critical_called[0][0]
            
            # Проверяем, что статус обновился
            assert "не удался" in tab.status_label.text().lower()
            
        finally:
            analysis_module.QMessageBox.critical = original_critical
            tab.close()


    def test_populate_metrics_table_adds_action_column_for_fail_metrics(self, qapp):
        """Проверяет, что для fail-метрик появляется action-колонка с кнопкой."""
        metrics_table = QTableWidget()
        fail_metric = SimpleNamespace(
            name="tracking_error_yaw",
            description="Yaw error",
            value=1.2,
            unit="°",
            threshold=0.5,
            passed=False,
            source_fields=["target_angle_yaw", "imu_angle_yaw"],
            provenance_type="derived"
        )
        pass_metric = SimpleNamespace(
            name="tracking_error_pitch",
            description="Pitch error",
            value=0.2,
            unit="°",
            threshold=0.5,
            passed=True,
            source_fields=[],
            provenance_type="derived"
        )
        level_result = SimpleNamespace(
            level=2,
            metrics=[fail_metric, pass_metric],
            metadata={"analysis_status": "full"}
        )
        analysis_result = SimpleNamespace(levels=[level_result])

        clicked = []

        def on_fail(metric, lr):
            clicked.append((metric.name, lr.level))

        populate_metrics_table(metrics_table, analysis_result, on_fail_metric_action=on_fail)

        assert metrics_table.columnCount() == 6
        assert metrics_table.rowCount() == 2
        assert metrics_table.cellWidget(0, 5) is not None
        assert metrics_table.cellWidget(1, 5) is None

        button = metrics_table.cellWidget(0, 5)
        button.clicked.emit()
        assert clicked == [("tracking_error_yaw", 2)]

    def test_analysis_tab_opens_visualization_with_metric_context(self, qapp):
        """Проверяет передачу контекста fail-метрики во вкладку визуализации."""
        tab = AnalysisTab()

        metric = SimpleNamespace(
            name="tracking_error_yaw",
            description="Yaw error",
            value=1.2,
            unit="°",
            threshold=0.5,
            passed=False,
            source_fields=["gyro_yaw"],
            provenance_type="derived"
        )
        level_result = SimpleNamespace(level=2)

        class DummyVisualizationTab(QWidget):
            def __init__(self):
                super().__init__()
                self.calls = []

            def show_metric_context(self, **kwargs):
                self.calls.append(kwargs)

        class DummyTabs:
            def __init__(self):
                self.last_widget = None

            def setCurrentWidget(self, widget):
                self.last_widget = widget

        class DummyWindow(QWidget):
            def __init__(self):
                super().__init__()
                self.visualization_tab = DummyVisualizationTab()
                self.tabs = DummyTabs()

        dummy_window = DummyWindow()
        tab.window = lambda: dummy_window
        tab.current_attack_episode_index = 0
        tab.attack_episode_results = [
            {
                "episode": {"start_time": 10.0, "end_time": 20.0},
                "levels": []
            }
        ]

        tab._open_metric_context(metric, level_result)

        assert dummy_window.tabs.last_widget is dummy_window.visualization_tab
        assert len(dummy_window.visualization_tab.calls) == 1
        payload = dummy_window.visualization_tab.calls[0]
        assert payload["metric_name"] == "tracking_error_yaw"
        assert payload["threshold"] == 0.5
        assert payload["episode_range"] == {"start": 10.0, "end": 20.0}
        assert payload["source_fields"] == ["gyro_yaw"]
        tab.close()
    def test_visualization_tab_context_uses_all_fields_and_handles_missing_sources(self, qapp):
        """Проверяет, что контекстная визуализация сама подбирает поля и объясняет отсутствие источников."""
        from klinlog_gui.visualization_tab import VisualizationTab

        viz = VisualizationTab()
        viz.set_log_data(pd.DataFrame({
            "gyro_pitch": [1.0, 1.1, 1.2, 1.3],
            "gyro_yaw": [0.5, 0.6, 0.4, 0.7],
            "timestamp": [0.0, 1.0, 2.0, 3.0],
        }))

        viz.show_metric_context(
            metric_name="l3_gyro_stability_pitch",
            source_fields=["gyro_pitch"],
            threshold=0.3,
            episode_range={"start": 0.0, "end": 2.0},
            provenance="native",
            description="Стабильность гироскопа по тангажу"
        )
        assert viz.field_list.selectedItems()
        assert viz.status_label.text().startswith("l3_gyro_stability_pitch")

        viz.show_metric_context(
            metric_name="missing_metric",
            source_fields=["does_not_exist"],
            threshold=1.0,
            episode_range=None,
            provenance="derived",
            description="Missing source field"
        )
        assert "Невозможно построить график" in viz.status_label.text()
        viz.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])