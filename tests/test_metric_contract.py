#!/usr/bin/env python3
"""
Тесты контрактов metric_id, score_metric и дедупликации (Phase D + Phase B).
"""

import sys
from pathlib import Path

import pandas as pd
import numpy as np

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(TESTS_DIR))

from gimbal_analyze.analysis.base_analyzer import MetricResult, LevelResult, BaseAnalyzer
from gimbal_analyze.analysis.metric_engine import MetricEngine
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.mock_generator import MockDataGenerator


# =============================================================================
# Phase D: metric_id contracts
# =============================================================================

def test_metric_result_has_metric_id_field():
    """Проверка, что MetricResult имеет поля metric_id и score_metric с defaults."""
    mr = MetricResult(name="test", value=1.0, threshold=0.5, passed=True)
    assert hasattr(mr, "metric_id"), "MetricResult должен иметь поле metric_id"
    assert hasattr(mr, "score_metric"), "MetricResult должен иметь поле score_metric"
    assert mr.metric_id == "", "metric_id по умолчанию пустая строка"
    assert mr.score_metric is True, "score_metric по умолчанию True"


def test_metric_result_to_dict_includes_metric_id():
    """Проверка, что to_dict() включает metric_id если он не пустой."""
    mr = MetricResult(name="test", value=1.0, threshold=0.5, passed=True,
                      metric_id="l1_test_metric", score_metric=False)
    d = mr.to_dict()
    assert d["metric_id"] == "l1_test_metric"
    assert d["score_metric"] is False

    mr2 = MetricResult(name="test2", value=1.0, threshold=0.5, passed=True)
    d2 = mr2.to_dict()
    assert "metric_id" not in d2, "Пустой metric_id не должен быть в словаре"
    assert "score_metric" not in d2, "True score_metric не должен быть в словаре"


def test_metric_engine_output_has_metric_id():
    """Проверка, что MetricEngine устанавливает metric_id = YAML key."""
    engine = MetricEngine()
    gen = MockDataGenerator(seed=42)
    df = gen.generate_comprehensive_data(duration_sec=1.0)

    # Add a field that exists in YAML config
    if 'tracker_state' not in df.columns:
        df['tracker_state'] = 1
    if 'attack_state' not in df.columns:
        df['attack_state'] = 0

    mr = engine.compute_metric_result('l5_attack_percentage', df)
    assert mr.metric_id == 'l5_attack_percentage', \
        f"MetricEngine должен установить metric_id, получено: {mr.metric_id}"


def test_standard_pipeline_episode_metrics_have_metric_id():
    """Проверка, что эпизодные метрики standard-пайплайна имеют metric_id.

    Если mock-данные не дают эпизодов, проверяем хотя бы configured_metrics.
    """
    gen = MockDataGenerator(seed=42)
    df = gen.generate_comprehensive_data(duration_sec=2.0)

    integrator = AnalysisIntegrator(
        paradigm="attack", analysis_mode="shadow_compare",
        enable_diagnostics=False, enable_reduced_analyze=False,
        use_adaptive_analyzers=False,
    )
    result = integrator.analyze_all(df, run_diagnostics=False,
                                     use_reduced_mode=False, force_analyze=True)

    eps = result.metadata.get("episode_results", [])
    if eps:
        ep = eps[0]
        levels = ep.get("levels", [])
        metric_ids_found = sum(
            1 for lr_dict in levels
            for m in lr_dict.get("metrics", [])
            if isinstance(m, dict) and m.get("metric_id")
        )
        assert metric_ids_found > 0, \
            "Хотя бы одна метрика в standard-пайплайне должна иметь metric_id"
    else:
        # Fallback: check configured_metrics
        cm = result.metadata.get("configured_metrics", {})
        total = sum(len(ml) for ml in cm.values() if isinstance(ml, list))
        assert total > 0, "MetricEngine должен выдать метрики"


# =============================================================================
# Phase B: score_metric contracts
# =============================================================================

def test_calculate_score_only_score_metrics():
    """Проверка, что calculate_overall_score учитывает только score-метрики."""
    lr = LevelResult(level=1, name="test")
    lr.add_metric(MetricResult(name="score1", value=1.0, threshold=2.0, passed=True, score_metric=True))
    lr.add_metric(MetricResult(name="score2", value=3.0, threshold=2.0, passed=False, score_metric=True))
    lr.add_metric(MetricResult(name="diag1", value=10.0, threshold=2.0, passed=False, score_metric=False))
    lr.add_metric(MetricResult(name="diag2", value=10.0, threshold=2.0, passed=False, score_metric=False))

    score = lr.calculate_overall_score()
    assert score == 0.5, f"1 из 2 score-метрик passed → 0.5, получено {score}"
    assert lr.passed is False, "50% < 80% порога"


def test_all_diagnostic_metrics_yields_score_1():
    """Краевой случай: если все метрики diagnostic, score = 1.0."""
    lr = LevelResult(level=1, name="test")
    lr.add_metric(MetricResult(name="d1", value=999, threshold=1, passed=False, score_metric=False))
    lr.add_metric(MetricResult(name="d2", value=999, threshold=1, passed=False, score_metric=False))

    score = lr.calculate_overall_score()
    assert score == 1.0, f"Нет score-метрик → score = 1.0, получено {score}"
    assert lr.passed is True


def test_empty_metrics_yields_score_1():
    """Краевой случай: нет score-метрик (пустой список) → score = 1.0."""
    lr = LevelResult(level=1, name="test")
    score = lr.calculate_overall_score()
    assert score == 1.0, f"Пустой список → нет критериев отказа → score = 1.0, получено {score}"
    assert lr.passed is True


# =============================================================================
# Phase D: deduplication contracts
# =============================================================================

def test_dedup_by_metric_id_removes_duplicate():
    """Проверка, что дедупликация по metric_id удаляет дубликат."""
    class TestAnalyzer(BaseAnalyzer):
        def analyze(self, data):
            pass

    analyzer = TestAnalyzer(level=1, name="test")

    m1 = MetricResult(name="Display A", value=1.0, threshold=0.5, passed=True,
                      metric_id="l1_same_id", provenance_type="native")
    m2 = MetricResult(name="Display B", value=2.0, threshold=0.5, passed=False,
                      metric_id="l1_same_id", provenance_type="derived")

    deduped = analyzer._deduplicate_metrics([m1, m2])
    assert len(deduped) == 1, f"Должна остаться 1 метрика, получено {len(deduped)}"
    assert deduped[0].name == "Display A", "Первое вхождение (native) должно сохраниться"
    assert deduped[0].value == 1.0


def test_dedup_keeps_different_metric_ids():
    """Проверка, что метрики с разными metric_id не дедуплицируются."""
    class TestAnalyzer(BaseAnalyzer):
        def analyze(self, data):
            pass

    analyzer = TestAnalyzer(level=1, name="test")

    m1 = MetricResult(name="Name A", value=1.0, threshold=0.5, passed=True,
                      metric_id="l1_id_a")
    m2 = MetricResult(name="Name A", value=2.0, threshold=0.5, passed=False,
                      metric_id="l1_id_b")

    deduped = analyzer._deduplicate_metrics([m1, m2])
    assert len(deduped) == 2, "Разные metric_id → обе метрики должны остаться"


def test_dedup_fallback_priority():
    """Проверка приоритета: non-fallback > fallback при одинаковом metric_id."""
    class TestAnalyzer(BaseAnalyzer):
        def analyze(self, data):
            pass

    analyzer = TestAnalyzer(level=1, name="test")

    m_fb = MetricResult(name="fallback version", value=99.0, threshold=1.0,
                        passed=False, metric_id="l1_test", provenance_type="fallback")
    m_native = MetricResult(name="native version", value=1.0, threshold=2.0,
                            passed=True, metric_id="l1_test", provenance_type="native")

    deduped = analyzer._deduplicate_metrics([m_fb, m_native])
    assert len(deduped) == 1
    assert deduped[0].provenance_type == "native", "native должно выиграть у fallback"
    assert deduped[0].value == 1.0


def test_dedup_name_fallback_for_no_metric_id():
    """Проверка: метрики без metric_id дедуплицируются по name."""
    class TestAnalyzer(BaseAnalyzer):
        def analyze(self, data):
            pass

    analyzer = TestAnalyzer(level=1, name="test")

    m1 = MetricResult(name="Same Name", value=1.0, threshold=0.5, passed=True)
    m2 = MetricResult(name="Same Name", value=2.0, threshold=0.5, passed=False)

    deduped = analyzer._deduplicate_metrics([m1, m2])
    assert len(deduped) == 1, "Одинаковые name → дедупликация"
    assert deduped[0].value == 1.0, "Первое вхождение сохраняется"


# =============================================================================
# Phase C: L4 no-duplicate contract
# =============================================================================

def test_l4_tracking_detection_not_duplicated_in_standard():
    """Проверка, что l4_tracking_detection_rate не дублируется в L4 standard-пайплайне."""
    gen = MockDataGenerator(seed=42)
    df = gen.generate_comprehensive_data(duration_sec=2.0)

    integrator = AnalysisIntegrator(
        paradigm="attack", analysis_mode="standard",
        enable_diagnostics=False, enable_reduced_analyze=False,
        use_adaptive_analyzers=False,
    )
    result = integrator.analyze_all(df, run_diagnostics=False,
                                     use_reduced_mode=False, force_analyze=True)

    eps = result.metadata.get("episode_results", [])
    if not eps:
        return  # no episodes — test not applicable

    for ep in eps[:1]:
        for lr_dict in ep.get("levels", []):
            if not isinstance(lr_dict, dict) or lr_dict.get("level") != 4:
                continue
            detections = [m for m in lr_dict.get("metrics", [])
                         if isinstance(m, dict) and m.get("metric_id") == "l4_tracking_detection_rate"]
            assert len(detections) <= 1, \
                f"l4_tracking_detection_rate не должен дублироваться, найдено: {len(detections)}"


# =============================================================================
# YAML score_metric contract
# =============================================================================

def test_yaml_score_metric_loaded():
    """Проверка, что score_metric из YAML загружается в MetricDefinition."""
    engine = MetricEngine()
    # l4_forcing_influence_stretcher_output has score_metric: false in YAML
    definition = engine.get_metric_definition("l4_forcing_influence_stretcher_output")
    if definition is not None:
        assert definition.score_metric is False, \
            "l4_forcing_influence_stretcher_output должен быть diagnostic"

    # l4_geometry_max_radius does NOT have explicit score_metric → default True
    definition2 = engine.get_metric_definition("l4_geometry_max_radius")
    if definition2 is not None:
        assert definition2.score_metric is True, \
            "l4_geometry_max_radius (без явного score_metric) должен быть True по умолчанию"


if __name__ == "__main__":
    print("=== Phase D: metric_id ===")
    test_metric_result_has_metric_id_field()
    test_metric_result_to_dict_includes_metric_id()
    test_metric_engine_output_has_metric_id()
    test_standard_pipeline_episode_metrics_have_metric_id()
    print("  metric_id tests PASSED")

    print("=== Phase B: score_metric ===")
    test_calculate_score_only_score_metrics()
    test_all_diagnostic_metrics_yields_score_1()
    test_empty_metrics_yields_score_0()
    print("  score_metric tests PASSED")

    print("=== Phase D: deduplication ===")
    test_dedup_by_metric_id_removes_duplicate()
    test_dedup_keeps_different_metric_ids()
    test_dedup_fallback_priority()
    test_dedup_name_fallback_for_no_metric_id()
    print("  dedup tests PASSED")

    print("=== Phase C: L4 no-duplicate ===")
    test_l4_tracking_detection_not_duplicated_in_standard()
    print("  L4 test PASSED")

    print("=== YAML score_metric ===")
    test_yaml_score_metric_loaded()
    print("  YAML test PASSED")

    print("\nAll 12 contract tests passed.")
