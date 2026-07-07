"""
Unit-тесты для генератора отчётов.
"""
import pytest
import tempfile
import os
from gimbal_analyze.report.report_generator import (
    generate_report,
    write_report_to_file,
    format_metrics_table,
    evaluate_pass_fail
)


class TestReportGenerator:
    """Тесты генератора отчётов."""

    def test_evaluate_pass_fail_basic(self):
        """Оценка PASS/FAIL для различных метрик."""
        # Тестирование метрик ошибки слежения (меньше лучше)
        assert evaluate_pass_fail("tracking_error_roll", 0.3) == "PASS"
        assert evaluate_pass_fail("tracking_error_roll", 0.6) == "FAIL"
        
        # Тестирование коэффициента насыщения (меньше лучше)
        assert evaluate_pass_fail("pwm_saturation_ratio_roll", 0.05) == "PASS"
        assert evaluate_pass_fail("pwm_saturation_ratio_roll", 0.15) == "FAIL"
        
        # Тестирование доли потерь цели (меньше лучше)
        assert evaluate_pass_fail("target_lost_ratio", 0.03) == "PASS"
        assert evaluate_pass_fail("target_lost_ratio", 0.07) == "FAIL"
        
        # Тестирование correlation score (больше лучше)
        assert evaluate_pass_fail("mean_correlation_score", 0.8) == "PASS"
        assert evaluate_pass_fail("mean_correlation_score", 0.6) == "FAIL"
        
        # Тестирование резонанса (False лучше)
        assert evaluate_pass_fail("resonance_detected_x", False) == "PASS"
        assert evaluate_pass_fail("resonance_detected_x", True) == "FAIL"
        
        # Неизвестная метрика
        assert evaluate_pass_fail("unknown_metric", 0.5) == "N/A"

    def test_format_metrics_table(self):
        """Форматирование таблицы метрик."""
        metrics_l1 = {
            "tracking_error_roll": 0.3,
            "tracking_error_pitch": 0.4,
            "pwm_saturation_ratio_roll": 0.08
        }
        
        metrics_l2 = {
            "target_lost_ratio": 0.04,
            "mean_correlation_score": 0.75
        }
        
        metrics_l3 = {
            "max_los_rate": 0.02,
            "vibration_peaks_count": 3
        }
        
        table = format_metrics_table(metrics_l1, metrics_l2, metrics_l3)
        
        assert isinstance(table, str)
        assert "Уровень 1" in table
        assert "Уровень 2" in table
        assert "Уровень 3" in table
        assert "PASS" in table or "FAIL" in table
        assert "|" in table  # Markdown таблица

    def test_generate_report_basic(self):
        """Генерация базового отчёта."""
        metrics_l1 = {
            "tracking_error_roll": 0.25,
            "tracking_error_pitch": 0.35,
            "tracking_error_yaw": 0.45,
            "pwm_saturation_ratio_roll": 0.07,
            "control_latency_roll": 0.015,
            "resonance_detected_x": False
        }
        
        metrics_l2 = {
            "target_lost_ratio": 0.03,
            "mean_correlation_score": 0.78,
            "pwm_smoothness_roll": 1.2e6
        }
        
        metrics_l3 = {
            "max_los_rate": 0.035,
            "vibration_peaks_count": 2,
            "gimbal_saturation_roll": {"gimbal_saturation_events": 1},
            "plane_saturation_x": {"plane_saturation_events": 0}
        }
        
        report = generate_report(metrics_l1, metrics_l2, metrics_l3, "test.log")
        
        assert isinstance(report, str)
        assert "# Отчёт анализа гиростабилизатора" in report
        assert "test.log" in report
        assert "## Метрики производительности" in report
        assert "## Заключение" in report
        
        # Проверяем наличие всех уровней
        assert "### Уровень 1: Базовое управление" in report
        assert "### Уровень 2: Режим атаки" in report
        assert "### Уровень 3: Граничные режимы" in report

    def test_generate_report_with_nan_values(self):
        """Генерация отчёта с NaN значениями."""
        metrics_l1 = {
            "tracking_error_roll": 0.3,
            "tracking_error_pitch": float('nan'),
            "pwm_saturation_ratio_roll": 0.08
        }
        
        metrics_l2 = {}
        metrics_l3 = {}
        
        report = generate_report(metrics_l1, metrics_l2, metrics_l3, "test.log")
        
        # Отчёт должен быть сгенерирован без ошибок
        assert isinstance(report, str)
        assert "NaN" in report or "N/A" in report

    def test_generate_report_empty_metrics(self):
        """Генерация отчёта с пустыми метриками."""
        report = generate_report({}, {}, {}, "test.log")
        
        assert isinstance(report, str)
        assert "Отчёт анализа гиростабилизатора" in report
        # Должно быть сообщение об отсутствии данных
        assert "Нет данных" in report or "No data" in report

    def test_write_report_to_file(self):
        """Запись отчёта в файл."""
        report_text = "# Тестовый отчёт\n\nСодержимое отчёта."
        
        with tempfile.NamedTemporaryFile(mode='w', suffix='.md', delete=False) as f:
            temp_path = f.name
        
        try:
            # Записываем отчёт
            write_report_to_file(report_text, temp_path)
            
            # Проверяем, что файл создан и содержит текст
            assert os.path.exists(temp_path)
            with open(temp_path, 'r', encoding='utf-8') as f:
                content = f.read()
                assert content == report_text
        finally:
            if os.path.exists(temp_path):
                os.unlink(temp_path)

    def test_write_report_to_file_directory(self):
        """Запись отчёта с созданием директории."""
        with tempfile.TemporaryDirectory() as tmpdir:
            report_path = os.path.join(tmpdir, "subdir", "report.md")
            report_text = "# Отчёт\n\nТест."
            
            # Должен создать поддиректорию автоматически
            write_report_to_file(report_text, report_path)
            
            assert os.path.exists(report_path)
            with open(report_path, 'r', encoding='utf-8') as f:
                assert f.read() == report_text

    def test_report_structure_comprehensive(self):
        """Проверка полной структуры отчёта."""
        # Создаём комплексные метрики
        metrics_l1 = {
            "tracking_error_roll": 0.28,
            "tracking_error_pitch": 0.42,
            "tracking_error_yaw": 0.55,
            "pwm_saturation_ratio_roll": 0.09,
            "pwm_saturation_ratio_pitch": 0.11,
            "pwm_saturation_ratio_yaw": 0.06,
            "control_latency_roll": 0.018,
            "control_latency_pitch": 0.022,
            "control_latency_yaw": 0.015,
            "resonance_detected_x": False,
            "resonance_detected_y": True,
            "resonance_detected_z": False
        }
        
        metrics_l2 = {
            "target_lost_ratio": 0.042,
            "mean_correlation_score": 0.72,
            "pwm_smoothness_roll": 1.5e6,
            "pwm_smoothness_pitch": 2.1e6,
            "pwm_smoothness_yaw": 0.8e6
        }
        
        metrics_l3 = {
            "max_los_rate": 0.048,
            "vibration_peaks_count": 5,
            "gimbal_saturation_roll": {
                "gimbal_saturation_events": 3,
                "plane_saturation_events": 1,
                "transition_points": [1.2, 3.4, 5.6]
            },
            "vibration_peaks_x": {
                "peaks_count": 2,
                "dominant_freq": 35.5,
                "peak_amplitudes": [0.3, 0.2]
            }
        }
        
        report = generate_report(metrics_l1, metrics_l2, metrics_l3, "flight_2023.log")
        
        # Проверяем основные разделы
        sections = [
            "# Отчёт анализа гиростабилизатора",
            "## Общая информация",
            "## Метрики производительности",
            "### Уровень 1: Базовое управление",
            "### Уровень 2: Режим атаки",
            "### Уровень 3: Граничные режимы",
            "## Заключение",
            "flight_2023.log"
        ]
        
        for section in sections:
            assert section in report
        
        # Проверяем наличие статистики PASS/FAIL
        assert "PASS" in report
        assert "FAIL" in report
        
        # Проверяем форматирование чисел
        assert "0.28" in report  # tracking_error_roll
        assert "0.042" in report  # target_lost_ratio
        assert "0.048" in report  # max_los_rate

    def test_edge_cases(self):
        """Проверка граничных случаев."""
        # Метрики на границе порога
        assert evaluate_pass_fail("tracking_error_roll", 0.5) == "PASS"  # граница
        assert evaluate_pass_fail("tracking_error_roll", 0.5001) == "FAIL"  # чуть выше
        
        assert evaluate_pass_fail("pwm_saturation_ratio_roll", 0.1) == "PASS"  # граница
        assert evaluate_pass_fail("pwm_saturation_ratio_roll", 0.1001) == "FAIL"
        
        assert evaluate_pass_fail("mean_correlation_score", 0.7) == "PASS"  # граница
        assert evaluate_pass_fail("mean_correlation_score", 0.6999) == "FAIL"
        
        # Отрицательные значения
        assert evaluate_pass_fail("tracking_error_roll", -0.1) == "PASS"  # отрицательная ошибка невозможна, но если есть
        
        # Очень большие значения
        assert evaluate_pass_fail("pwm_smoothness_roll", 1e9) == "FAIL"  # очень негладкий
        
        # Специальные значения
        metrics = {
            "tracking_error_roll": float('inf'),
            "pwm_saturation_ratio_roll": float('-inf'),
            "mean_correlation_score": float('nan')
        }
        
        report = generate_report(metrics, {}, {}, "test.log")
        # Должен обработать специальные значения без ошибок
        assert isinstance(report, str)

    def test_unicode_and_special_chars(self):
        """Проверка обработки Unicode и специальных символов."""
        metrics_l1 = {
            "tracking_error_roll": 0.3,
            "tracking_error_pitch": 0.4
        }
        
        # Имя файла с Unicode
        filename = "тестовый_лог_2023-12-19_αβγ.log"
        report = generate_report(metrics_l1, {}, {}, filename)
        
        assert isinstance(report, str)
        # Должен корректно обработать Unicode в имени файла
        assert filename in report
        
        # Проверяем кодировку
        try:
            report.encode('utf-8')
        except UnicodeEncodeError:
            pytest.fail("Отчёт содержит некорректные Unicode символы")

    def test_performance_large_report(self):
        """Проверка производительности при генерации большого отчёта."""
        # Создаём много метрик
        metrics_l1 = {f"metric_{i}": i * 0.1 for i in range(50)}
        metrics_l2 = {f"metric_{i}": i * 0.05 for i in range(30)}
        metrics_l3 = {f"metric_{i}": i * 0.02 for i in range(20)}
        
        import time
        start = time.time()
        report = generate_report(metrics_l1, metrics_l2, metrics_l3, "large_test.log")
        elapsed = time.time() - start
        
        # Генерация должна быть быстрой
        assert elapsed < 1.0  # 1 секунда
        assert isinstance(report, str)
        assert len(report) > 1000  # Должен быть достаточно длинным


if __name__ == "__main__":
    pytest.main([__file__, "-v"])