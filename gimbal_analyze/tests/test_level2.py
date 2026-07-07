"""
Unit-тесты для модуля анализа Уровня 2.
"""
import pytest
import numpy as np
from gimbal_analyze.analysis.level2 import (
    compute_target_lost_ratio,
    compute_mean_correlation_score,
    compute_pwm_smoothness,
    compute_level2_metrics
)


class TestLevel2Analysis:
    """Тесты метрик Уровня 2."""

    def test_compute_target_lost_ratio_basic(self):
        """Вычисление доли потерь цели."""
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": np.array([0.0, 0.1, 0.2, 0.3, 0.4]),
                "values": np.array([0, 1, 0, 1, 1])  # 3 из 5 = 0.6
            }
        }
        
        ratio = compute_target_lost_ratio(rt_data)
        assert isinstance(ratio, float)
        assert abs(ratio - 0.6) < 1e-6

    def test_compute_target_lost_ratio_no_data(self):
        """Доля потерь цели при отсутствии данных."""
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": np.array([]),
                "values": np.array([])
            }
        }
        
        ratio = compute_target_lost_ratio(rt_data)
        assert np.isnan(ratio)

    def test_compute_target_lost_ratio_all_zeros(self):
        """Доля потерь цели, когда цель никогда не терялась."""
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": np.array([0.0, 0.1, 0.2]),
                "values": np.array([0, 0, 0])
            }
        }
        
        ratio = compute_target_lost_ratio(rt_data)
        assert ratio == 0.0

    def test_compute_target_lost_ratio_all_ones(self):
        """Доля потерь цели, когда цель всегда терялась."""
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": np.array([0.0, 0.1, 0.2]),
                "values": np.array([1, 1, 1])
            }
        }
        
        ratio = compute_target_lost_ratio(rt_data)
        assert ratio == 1.0

    def test_compute_mean_correlation_score_basic(self):
        """Вычисление среднего correlation score."""
        rt_data = {
            "CORRELATION_SCORE": {
                "timestamps": np.array([0.0, 0.1, 0.2]),
                "values": np.array([0.7, 0.8, 0.9])
            }
        }
        
        score = compute_mean_correlation_score(rt_data)
        assert isinstance(score, float)
        assert abs(score - 0.8) < 1e-6  # (0.7+0.8+0.9)/3 = 0.8

    def test_compute_mean_correlation_score_no_data(self):
        """Средний correlation score при отсутствии данных."""
        rt_data = {
            "CORRELATION_SCORE": {
                "timestamps": np.array([]),
                "values": np.array([])
            }
        }
        
        score = compute_mean_correlation_score(rt_data)
        assert np.isnan(score)

    def test_compute_mean_correlation_score_with_nan(self):
        """Средний correlation score с NaN значениями."""
        rt_data = {
            "CORRELATION_SCORE": {
                "timestamps": np.array([0.0, 0.1, 0.2]),
                "values": np.array([0.7, np.nan, 0.9])
            }
        }
        
        score = compute_mean_correlation_score(rt_data)
        # Должен игнорировать NaN: (0.7 + 0.9)/2 = 0.8
        assert abs(score - 0.8) < 1e-6

    def test_compute_pwm_smoothness_basic(self):
        """Вычисление плавности ШИМ."""
        # Создаём плавный сигнал (малые производные)
        t = np.linspace(0, 1, 100)
        smooth_signal = np.sin(2 * np.pi * 1 * t)  # 1 Гц
        
        rt_data = {
            "PWM_SURFACE_ROLL": {
                "timestamps": t,
                "values": smooth_signal
            }
        }
        
        smoothness = compute_pwm_smoothness(rt_data, "ROLL")
        assert isinstance(smoothness, float)
        # Для плавного сигнала smoothness должен быть небольшим
        assert smoothness >= 0

    def test_compute_pwm_smoothness_noisy(self):
        """Вычисление плавности для зашумленного сигнала."""
        t = np.linspace(0, 1, 100)
        # Сигнал с шумом (большие производные)
        np.random.seed(42)
        noisy_signal = np.sin(2 * np.pi * 1 * t) + 0.5 * np.random.randn(len(t))
        
        rt_data = {
            "PWM_SURFACE_ROLL": {
                "timestamps": t,
                "values": noisy_signal
            }
        }
        
        smoothness = compute_pwm_smoothness(rt_data, "ROLL")
        # Зашумленный сигнал должен иметь большую smoothness (менее плавный)
        assert smoothness >= 0

    def test_compute_pwm_smoothness_insufficient_data(self):
        """Плавность при недостаточных данных."""
        rt_data = {
            "PWM_SURFACE_ROLL": {
                "timestamps": np.array([0.0]),
                "values": np.array([0.5])
            }
        }
        
        smoothness = compute_pwm_smoothness(rt_data, "ROLL")
        # При одной точке производная не определена, должно вернуть 0 или NaN
        # В текущей реализации возвращает 0
        assert smoothness == 0.0

    def test_compute_pwm_smoothness_all_axes(self):
        """Вычисление плавности по всем осям."""
        t = np.linspace(0, 1, 50)
        
        rt_data = {
            "PWM_SURFACE_ROLL": {
                "timestamps": t,
                "values": np.sin(t)
            },
            "PWM_SURFACE_PITCH": {
                "timestamps": t,
                "values": np.cos(t)
            },
            "PWM_SURFACE_YAW": {
                "timestamps": t,
                "values": 0.5 * np.sin(2 * t)
            }
        }
        
        smoothness_roll = compute_pwm_smoothness(rt_data, "ROLL")
        smoothness_pitch = compute_pwm_smoothness(rt_data, "PITCH")
        smoothness_yaw = compute_pwm_smoothness(rt_data, "YAW")
        
        assert isinstance(smoothness_roll, float)
        assert isinstance(smoothness_pitch, float)
        assert isinstance(smoothness_yaw, float)
        assert smoothness_roll >= 0
        assert smoothness_pitch >= 0
        assert smoothness_yaw >= 0

    def test_compute_level2_metrics_complete(self):
        """Полный расчёт метрик Уровня 2."""
        n = 200
        t = np.linspace(0, 10, n)
        
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": t,
                "values": (np.sin(t) > 0.5).astype(float)  # Периодические потери
            },
            "CORRELATION_SCORE": {
                "timestamps": t,
                "values": 0.7 + 0.2 * np.sin(0.5 * t)  # Колебания вокруг 0.7
            },
            "PWM_SURFACE_ROLL": {
                "timestamps": t,
                "values": np.sin(0.5 * t)
            },
            "PWM_SURFACE_PITCH": {
                "timestamps": t,
                "values": np.cos(0.5 * t)
            },
            "PWM_SURFACE_YAW": {
                "timestamps": t,
                "values": 0.3 * np.sin(0.2 * t)
            }
        }
        
        metrics = compute_level2_metrics(rt_data)
        
        # Проверяем структуру результата
        assert isinstance(metrics, dict)
        expected_keys = [
            "target_lost_ratio",
            "mean_correlation_score",
            "pwm_smoothness_roll",
            "pwm_smoothness_pitch",
            "pwm_smoothness_yaw"
        ]
        
        for key in expected_keys:
            assert key in metrics
            value = metrics[key]
            assert isinstance(value, (float, np.floating))
            assert not np.isnan(value)
        
        # Проверяем диапазоны значений
        assert 0 <= metrics["target_lost_ratio"] <= 1
        assert 0 <= metrics["mean_correlation_score"] <= 1
        assert metrics["pwm_smoothness_roll"] >= 0
        assert metrics["pwm_smoothness_pitch"] >= 0
        assert metrics["pwm_smoothness_yaw"] >= 0

    def test_compute_level2_metrics_partial_data(self):
        """Расчёт метрик при частично отсутствующих данных."""
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": np.array([0.0, 0.1]),
                "values": np.array([0, 1])
            }
            # Нет данных correlation score и PWM
        }
        
        metrics = compute_level2_metrics(rt_data)
        
        assert isinstance(metrics, dict)
        assert "target_lost_ratio" in metrics
        assert metrics["target_lost_ratio"] == 0.5
        
        # Остальные метрики должны быть NaN
        assert np.isnan(metrics["mean_correlation_score"])
        assert np.isnan(metrics["pwm_smoothness_roll"])
        assert np.isnan(metrics["pwm_smoothness_pitch"])
        assert np.isnan(metrics["pwm_smoothness_yaw"])

    def test_compute_level2_metrics_empty_data(self):
        """Расчёт метрик при полностью пустых данных."""
        rt_data = {}
        
        metrics = compute_level2_metrics(rt_data)
        
        assert isinstance(metrics, dict)
        # Все метрики должны быть NaN
        for key in metrics:
            if isinstance(metrics[key], (float, np.floating)):
                assert np.isnan(metrics[key])

    def test_edge_cases(self):
        """Проверка граничных случаев."""
        # Данные с одним значением
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": np.array([0.0]),
                "values": np.array([1])
            },
            "CORRELATION_SCORE": {
                "timestamps": np.array([0.0]),
                "values": np.array([0.5])
            },
            "PWM_SURFACE_ROLL": {
                "timestamps": np.array([0.0]),
                "values": np.array([0.5])
            }
        }
        
        metrics = compute_level2_metrics(rt_data)
        
        # При одном значении target_lost_ratio должен быть 0 или 1
        assert metrics["target_lost_ratio"] in [0.0, 1.0]
        # Correlation score должен быть равен единственному значению
        assert metrics["mean_correlation_score"] == 0.5
        # Плавность при одной точке должна быть 0
        assert metrics["pwm_smoothness_roll"] == 0.0
        
        # Данные с постоянным значением (нулевая производная)
        t = np.linspace(0, 1, 10)
        rt_data = {
            "PWM_SURFACE_ROLL": {
                "timestamps": t,
                "values": np.full_like(t, 0.5)
            }
        }
        
        smoothness = compute_pwm_smoothness(rt_data, "ROLL")
        # Для постоянного сигнала производная нулевая, smoothness должен быть 0
        assert smoothness == 0.0

    def test_performance_large_dataset(self):
        """Проверка производительности на большом наборе данных."""
        n = 10000
        t = np.linspace(0, 100, n)
        
        rt_data = {
            "TARGET_LOST_FLAG": {
                "timestamps": t,
                "values": (np.random.rand(n) > 0.9).astype(float)
            },
            "CORRELATION_SCORE": {
                "timestamps": t,
                "values": 0.8 + 0.1 * np.random.randn(n)
            },
            "PWM_SURFACE_ROLL": {
                "timestamps": t,
                "values": np.sin(0.1 * t) + 0.1 * np.random.randn(n)
            }
        }
        
        import time
        start = time.time()
        metrics = compute_level2_metrics(rt_data)
        elapsed = time.time() - start
        
        # Проверяем, что вычисления завершились за разумное время
        assert elapsed < 2.0  # 2 секунды для 10000 точек
        assert isinstance(metrics, dict)
        
        # Проверяем корректность вычислений
        assert 0 <= metrics["target_lost_ratio"] <= 1
        assert 0 <= metrics["mean_correlation_score"] <= 1
        assert metrics["pwm_smoothness_roll"] >= 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])