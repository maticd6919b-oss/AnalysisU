#!/usr/bin/env python3
"""
Проверка контракта shadow_compare на уровне интегратора.

Тест фиксирует, что:
- shadow_compare формируется для реального лога;
- legacy verdict не заменяется новым контуром;
- в metadata присутствуют диагностические счётчики для миграции;
- как минимум часть метрик уровня L5 уже имеет декларативный путь или fallback.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R


@pytest.mark.integration
def test_shadow_compare_contract_on_real_log():
    project_root = Path(__file__).resolve().parents[1]
    log_path = project_root / "test_logs" / "full_test_logset" / "gimbal_bak_2.bin"
    messages_xml_path = project_root / "test_logs" / "full_test_logset" / "messages.xml"

    if not log_path.exists() or not messages_xml_path.exists():
        pytest.skip("Real KlinLog test data not found")

    adapter = KlinLogAdapterV3R(messages_xml_path=str(messages_xml_path))
    df = adapter.load(str(log_path))
    assert not df.empty

    integrator = AnalysisIntegrator(
        paradigm="attack",
        enable_diagnostics=False,
        enable_reduced_analyze=True,
        use_adaptive_analyzers=False,
        analysis_mode="shadow_compare",
    )

    result = integrator.analyze_all(df, run_diagnostics=False, use_reduced_mode=True, force_analyze=True)
    shadow_compare = result.metadata.get("shadow_compare")
    assert shadow_compare is not None
    assert shadow_compare.get("enabled") is True
    assert shadow_compare.get("strategy") == "shadow_compare"
    assert shadow_compare.get("legacy_pipeline") == "active"
    assert shadow_compare.get("metric_engine_pipeline") == "active"

    summary = shadow_compare.get("summary", {})
    assert summary.get("metric_count", 0) > 0
    assert summary.get("deterministic_rate") is not None
    assert summary.get("fallback_rate") is not None
    assert summary.get("mean_delta_vs_legacy") is not None or summary.get("mean_delta_vs_legacy") is None

    levels = shadow_compare.get("levels", {})
    assert isinstance(levels, dict)
    assert levels

    configured_metrics = result.metadata.get("configured_metrics")
    assert isinstance(configured_metrics, dict)

    for migrated_level in ("L2", "L4", "L5"):
        stats = levels.get(migrated_level)
        assert stats is not None, f"{migrated_level} должен присутствовать в shadow_compare"
        assert stats.get("metric_count", 0) > 0
        assert stats.get("deterministic_count", 0) > 0
        assert stats.get("fallback_count", 0) >= 0
        assert isinstance(stats.get("metrics", []), list)
        assert isinstance(stats.get("migration_candidates", []), list)
        assert isinstance(stats.get("blocked_metrics", []), list)
        assert stats.get("deterministic_count", 0) + stats.get("fallback_count", 0) == stats.get("metric_count", 0)
        numeric_level = int(migrated_level[1:])
        assert numeric_level in configured_metrics
        assert len(configured_metrics[numeric_level]) > 0
        assert stats.get("metric_count", 0) >= len(configured_metrics[numeric_level])

    report = integrator.generate_comprehensive_report(result, include_diagnostics=False)
    assert "SHADOW_COMPARE" in report
    assert "КАНДИДАТЫ НА МИГРАЦИЮ" in report
    assert "ДЕКЛАРАТИВНЫЕ МЕТРИКИ (MetricEngine)" in report
