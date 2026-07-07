#!/usr/bin/env python3
"""
Тестирование архитектурных контрактов:
- data_lineage
- data_suitability
- обновлённый отчёт
- tracking segmentation contract
"""

import os
import sys
from pathlib import Path

import pandas as pd

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(TESTS_DIR))

from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector
from gimbal_analyze.analysis.tracking_segmenter import TrackingSegmenter
from gimbal_analyze.report.report_generator import generate_report_from_result
from gimbal_analyze.data.mock_generator import MockDataGenerator


def test_lineage_and_suitability_metadata():
    """Проверка, что интегратор формирует lineage и suitability metadata."""
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=2.0)

    integrator = AnalysisIntegrator(
        paradigm="attack",
        enable_diagnostics=False,
        enable_reduced_analyze=True,
        use_adaptive_analyzers=False,
    )

    result = integrator.analyze_all(df, run_diagnostics=False, use_reduced_mode=True, force_analyze=True)
    metadata = result.metadata

    assert "data_lineage" in metadata, "data_lineage должен присутствовать в metadata"
    lineage = metadata["data_lineage"]
    assert lineage.get("normalization_contract") == "parser_level_normalization_before_segmentation"
    assert lineage.get("attack_segmentation_order") == "after_normalization"
    assert "att_state" in lineage.get("latch_like_fields", [])
    assert "trs_state" in lineage.get("latch_like_fields", [])

    assert "data_suitability" in metadata, "data_suitability должен присутствовать в metadata"
    suitability = metadata["data_suitability"]
    assert "average_suitability" in suitability
    assert "suitability_label" in suitability
    assert "analysis_recommendation" in suitability

    assert "availability_summary" in metadata, "availability_summary должен присутствовать в metadata"
    summary = metadata["availability_summary"]
    assert "average_suitability" in summary
    assert "critical_missing_fields" in summary


def test_availability_detector_suitability_contract():
    """Проверка сводной пригодности на детекторе доступности."""
    df = MockDataGenerator(seed=42).generate_comprehensive_data(duration_sec=1.0)
    detector = DataAvailabilityDetector()

    summary = detector.get_summary(df)

    assert "average_suitability" in summary
    assert "suitability_label" in summary
    assert "analysis_recommendation" in summary
    assert "critical_missing_fields" in summary
    assert summary["suitability_label"] in {"good", "warning", "poor"}


def test_report_contains_new_architecture_sections():
    """Проверка, что отчёт отражает новые архитектурные секции."""
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=2.0)

    integrator = AnalysisIntegrator(
        paradigm="attack",
        enable_diagnostics=False,
        enable_reduced_analyze=True,
        use_adaptive_analyzers=False,
    )
    result = integrator.analyze_all(df, run_diagnostics=False, use_reduced_mode=True, force_analyze=True)
    report = generate_report_from_result(result, "architecture_contract_test.log")

    assert "Пригодность данных" in report
    assert "Контракт пути данных" in report
    assert "data_lineage" not in report  # отчёт должен быть человекочитаемым, без сырого ключа
    assert "Latch-like поля" in report or "Latch-like" in report
    assert "Рекомендация" in report


def test_tracking_segmenter_contracts():
    """Проверка tracking segmenter для основного и fallback-пути."""
    segmenter = TrackingSegmenter()

    main_df = pd.DataFrame(
        {
            "timestamp": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0],
            "trs_status": [0, 1, 1, 0, 1, 0],
        }
    )
    main_episodes = segmenter.segment(main_df)
    assert len(main_episodes) == 2
    assert all(ep.detection_method == "trs_status" for ep in main_episodes)
    assert all(ep.quality_flags.get("segmenter") == "trs_status" for ep in main_episodes)
    assert all(ep.quality_flags.get("mode") == "tracking" for ep in main_episodes)

    fallback_df = pd.DataFrame(
        {
            "timestamp": [0.0, 1.0, 2.0, 3.0, 4.0],
            "trs_state": [0, 0, 1, 1, 0],
        }
    )
    fallback_episodes = segmenter.segment(fallback_df)
    assert len(fallback_episodes) == 1
    assert fallback_episodes[0].detection_method == "fallback:trs_state"
    assert fallback_episodes[0].quality_flags.get("fallback_field") == "trs_state"


def test_tracking_integrator_fallback_contract():
    """Проверка tracking-пути на данных без trs_status, но с trs_state."""
    df = pd.DataFrame(
        {
            "timestamp": [0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
            "trs_state": [0, 0, 1, 1, 0, 1, 1],
        }
    )

    integrator = AnalysisIntegrator(
        paradigm="tracking",
        enable_diagnostics=False,
        enable_reduced_analyze=True,
        use_adaptive_analyzers=False,
    )

    result = integrator.analyze_all(df, run_diagnostics=False, use_reduced_mode=True, force_analyze=True)
    metadata = result.metadata

    assert "tracking_episodes" in metadata
    assert isinstance(metadata["tracking_episodes"], list)
    assert len(metadata["tracking_episodes"]) >= 1
    assert "tracking_aggregation" in metadata
    assert metadata["analysis_mode"] == "per_episode"
    assert metadata.get("tracking_readiness") is not None
    assert metadata.get("tracking_readiness_rule") is not None


if __name__ == "__main__":
    test_lineage_and_suitability_metadata()
    test_availability_detector_suitability_contract()
    test_report_contains_new_architecture_sections()
    test_tracking_segmenter_contracts()
    test_tracking_integrator_fallback_contract()
    print("All architecture contract tests passed")
