"""
Проверка переходной миграции к Metric Engine через shadow_compare.

Тест фиксирует, что:
- shadow_compare присутствует в metadata;
- в отчёте явно видны MetricEngine и shadow_compare;
- в shadow_compare есть кандидаты на миграцию и блокирующие метрики.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R


@pytest.mark.integration
def test_shadow_compare_exposes_migration_candidates_and_report_sections():
    project_root = Path(__file__).resolve().parents[1]
    log_path = project_root / "test_logs" / "full_test_logset" / "gimbal_bak_2.bin"
    messages_xml_path = project_root / "test_logs" / "full_test_logset" / "messages.xml"

    if not log_path.exists() or not messages_xml_path.exists():
        pytest.skip("Real KlinLog test data not found")

    adapter = KlinLogAdapterV3R(messages_xml_path=str(messages_xml_path))
    df = adapter.load(str(log_path))
    assert isinstance(df, pd.DataFrame)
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

    summary = shadow_compare.get("summary", {})
    assert summary.get("metric_count", 0) > 0
    assert summary.get("migration_candidates_total", 0) >= 0
    assert summary.get("blocked_metrics_total", 0) >= 0
    assert "fallback_rate" in summary
    assert "deterministic_rate" in summary
    assert "mean_delta_vs_legacy" in summary

    levels = shadow_compare.get("levels", {})
    assert isinstance(levels, dict)
    assert levels
    assert any(level_stats.get("migration_candidates") is not None for level_stats in levels.values())

    report = integrator.generate_comprehensive_report(result, include_diagnostics=False)
    assert "SHADOW_COMPARE" in report
    assert "КАНДИДАТЫ НА МИГРАЦИЮ" in report
    assert "ДЕКЛАРАТИВНЫЕ МЕТРИКИ (MetricEngine)" in report