#!/usr/bin/env python3
"""
Интеграционные тесты совместимости актуальных анализаторов L2-L6 с KlinLog-подобным DataFrame.

Этот файл заменяет устаревшую проверку, завязанную на удалённый KlinLogAdapterV2,
и проверяет, что текущие анализаторы:
- принимают стандартный набор полей;
- не падают на circular-aware / tracking-only путях;
- возвращают конечные числовые значения;
- генерируют отчёты в актуальной структуре.
"""

from __future__ import annotations

import logging

import numpy as np
import pandas as pd
import pytest

from gimbal_analyze.analysis.level2 import Level2ControlAnalyzer
from gimbal_analyze.analysis.level3 import Level3BoundaryAnalyzer
from gimbal_analyze.analysis.level4 import Level4TrackingAnalyzer
from gimbal_analyze.analysis.level5 import Level5BallisticAnalyzer
from gimbal_analyze.analysis.level6 import Level6AttackReadinessAnalyzer

logger = logging.getLogger(__name__)


@pytest.fixture(scope="session")
def compatibility_dataframe() -> pd.DataFrame:
    """Синтетический DataFrame в формате, близком к KlinLog."""
    n = 500
    timestamps = np.linspace(0.0, 5.0, n)

    attack_state = np.zeros(n, dtype=int)
    attack_state[100:180] = 1
    attack_state[300:360] = 1

    df = pd.DataFrame(
        {
            "timestamp": timestamps,
            "attack_state": attack_state,
            "tracking_detected": np.ones(n, dtype=int),
            "tracking_correlation_score": np.clip(np.linspace(0.8, 0.98, n), 0.0, 1.0),
            "tracker_offset_x": np.sin(np.linspace(0, 12 * np.pi, n)) * 4.0,
            "tracker_offset_y": np.cos(np.linspace(0, 12 * np.pi, n)) * 3.0,
            "target_angle_yaw": np.where(np.arange(n) % 80 < 40, 179.0, -179.0),
            "target_angle_pitch": np.where(np.arange(n) % 60 < 30, 12.0, 11.5),
            "roll_pwm": np.linspace(1500, 1560, n),
            "pitch_pwm": np.linspace(1500, 1540, n),
            "yaw_pwm": np.linspace(1500, 1480, n),
            "gas_pwm": np.linspace(1400, 1450, n),
            "motor_power_roll": np.linspace(20, 95, n),
            "motor_power_pitch": np.linspace(15, 90, n),
            "motor_power_yaw": np.linspace(10, 85, n),
            "stretcher_output": np.sin(np.linspace(0, 6 * np.pi, n)) * 5.0,
            "integral_output": np.cos(np.linspace(0, 6 * np.pi, n)) * 2.0,
            "sum_output": np.sin(np.linspace(0, 4 * np.pi, n)) * 6.0,
            "prop_output": np.cos(np.linspace(0, 4 * np.pi, n)) * 4.0,
            "diff_output": np.sin(np.linspace(0, 8 * np.pi, n)) * 3.0,
            "ballistic_correction_applied": np.ones(n, dtype=int),
            "wind_compensation": np.linspace(-3.0, 3.0, n),
            "temperature_compensation": np.linspace(-2.0, 2.0, n),
            "altitude_compensation": np.linspace(-100.0, 100.0, n),
            "lead_angle": np.sin(np.linspace(0, 4 * np.pi, n)) * 2.0,
            "correction_accuracy": np.linspace(88.0, 96.0, n),
            "uav_airspeed": np.linspace(12.0, 24.0, n),
            "uav_alt": np.linspace(150.0, 950.0, n),
            "uav_roll": np.sin(np.linspace(0, 5 * np.pi, n)) * 4.0,
            "uav_pitch": np.cos(np.linspace(0, 5 * np.pi, n)) * 2.0,
            "uav_yaw": np.linspace(-170.0, 170.0, n),
        }
    )

    return df


def test_level2_tracking_compatibility(compatibility_dataframe):
    """L2 tracking/управление должен работать на актуальном наборе полей без NaN."""
    analyzer = Level2ControlAnalyzer(paradigm="tracking")
    result = analyzer.analyze(compatibility_dataframe)

    assert result is not None
    assert result.level == 2
    assert len(result.metrics) > 0
    assert all(np.isfinite(metric.value) for metric in result.metrics)

    report = analyzer.generate_detailed_report(result)
    assert isinstance(report, str)
    assert "ОТЧЁТ УРОВНЯ 2" in report


def test_level3_boundary_modes_compatibility(compatibility_dataframe):
    """L3 boundary modes должен работать на актуальном наборе полей без NaN."""
    analyzer = Level3BoundaryAnalyzer()
    result = analyzer.analyze(compatibility_dataframe)

    assert result is not None
    assert result.level == 3
    assert len(result.metrics) > 0
    assert all(np.isfinite(metric.value) for metric in result.metrics)

    # У L3 сейчас нет отдельного генератора отчёта, проверяем только результат анализа.


def test_level4_tracking_compatibility(compatibility_dataframe):
    """L4 tracking должен работать на актуальном наборе полей без NaN."""
    analyzer = Level4TrackingAnalyzer(paradigm="tracking")
    result = analyzer.analyze(compatibility_dataframe)

    assert result is not None
    assert result.level == 4
    assert len(result.metrics) > 0
    assert all(np.isfinite(metric.value) for metric in result.metrics)

    report = analyzer.generate_detailed_report(result)
    assert isinstance(report, str)
    assert "ОТЧЁТ УРОВНЯ 4" in report


def test_level5_ballistic_compatibility(compatibility_dataframe):
    """L5 ballistic должен работать на актуальном наборе полей без NaN."""
    analyzer = Level5BallisticAnalyzer(paradigm="attack")
    result = analyzer.analyze(compatibility_dataframe)

    assert result is not None
    assert result.level == 5
    assert len(result.metrics) > 0
    assert all(np.isfinite(metric.value) for metric in result.metrics)

    report = analyzer.generate_detailed_report(result)
    assert isinstance(report, str)
    assert "ОТЧЁТ УРОВНЯ 5" in report


def test_level6_attack_readiness_compatibility(compatibility_dataframe):
    """L6 агрегатор боевой готовности должен работать на актуальном наборе полей без NaN."""
    analyzer = Level6AttackReadinessAnalyzer(paradigm="attack")
    result = analyzer.analyze(compatibility_dataframe)

    assert result is not None
    assert result.level == 6
    assert len(result.metrics) > 0
    assert np.isfinite(result.overall_score)
    assert all(np.isfinite(metric.value) for metric in result.metrics)

    report = analyzer.generate_detailed_report(result)
    assert isinstance(report, str)
    assert "ОТЧЁТ УРОВНЯ 6" in report
    assert "L6 агрегирует результаты L1-L5" in report


def test_full_analysis_pipeline_compatibility(compatibility_dataframe):
    """Проверка полного актуального пайплайна L2-L6."""
    analyzers = [
        Level2ControlAnalyzer(paradigm="tracking"),
        Level3BoundaryAnalyzer(),
        Level4TrackingAnalyzer(paradigm="tracking"),
        Level5BallisticAnalyzer(paradigm="attack"),
        Level6AttackReadinessAnalyzer(paradigm="attack"),
    ]

    results = []
    for analyzer in analyzers:
        result = analyzer.analyze(compatibility_dataframe)
        results.append(result)

        assert result is not None
        assert len(result.metrics) > 0
        assert np.isfinite(result.overall_score)

        if hasattr(analyzer, "generate_detailed_report"):
            report = analyzer.generate_detailed_report(result)
            assert isinstance(report, str)
            assert f"ОТЧЁТ УРОВНЯ {analyzer.level}" in report

    assert len(results) == 5
    assert [r.level for r in results] == [2, 3, 4, 5, 6]

    logger.info("Актуальный compatibility-пайплайн L2-L6 успешно протестирован")
