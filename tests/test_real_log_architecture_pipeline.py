#!/usr/bin/env python3
"""
Интеграционный тест архитектурных изменений на реальном логе
`test_logs/full_test_logset/gimbal_bak_2.bin`.

Проверяет:
- parser-level нормализацию latch-like полей;
- наличие attack-эпизодов;
- протаскивание data_lineage / data_suitability / availability_summary;
- генерацию отчёта с новыми секциями.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(TESTS_DIR))

import pytest

from gimbal_analyze.analysis.attack_segmenter import AttackSegmenter
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R
from gimbal_analyze.report.report_generator import generate_report_from_result


REAL_LOG_DIR = PROJECT_ROOT / "test_logs" / "full_test_logset"
REAL_LOG_PATH = REAL_LOG_DIR / "gimbal_bak_2.bin"
REAL_MESSAGES_PATH = REAL_LOG_DIR / "messages.xml"
OUTPUT_DIR = PROJECT_ROOT / "test_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


@pytest.mark.integration
def test_real_log_attack_pipeline_contracts(tmp_path: Path):
    if not REAL_LOG_PATH.exists() or not REAL_MESSAGES_PATH.exists():
        pytest.skip("Real KlinLog test data not found")

    adapter = KlinLogAdapterV3R(messages_xml_path=str(REAL_MESSAGES_PATH))
    df = adapter.load(str(REAL_LOG_PATH))

    assert not df.empty
    assert "timestamp" in df.columns
    assert "attack_state" in df.columns
    assert df["attack_state"].notna().any()

    episodes = AttackSegmenter().segment(df[["timestamp", "attack_state"]].copy())
    assert len(episodes) == 6
    assert all(ep.duration >= 0.0 for ep in episodes)
    assert all(ep.end_idx >= ep.start_idx for ep in episodes)

    integrator = AnalysisIntegrator(
        paradigm="attack",
        enable_diagnostics=False,
        enable_reduced_analyze=True,
        use_adaptive_analyzers=False,
    )

    result = integrator.analyze_all(df, run_diagnostics=False, use_reduced_mode=True, force_analyze=True)
    metadata = result.metadata

    assert "data_lineage" in metadata
    assert metadata["data_lineage"].get("normalization_contract") == "parser_level_normalization_before_segmentation"
    assert metadata["data_lineage"].get("attack_segmentation_order") == "after_normalization"
    assert "data_suitability" in metadata
    assert "availability_summary" in metadata
    assert metadata.get("analysis_mode") in {"per_episode", "aggregate_l1_l5", "standard", "adaptive", None}

    suitability = metadata["data_suitability"]
    assert "average_suitability" in suitability
    assert "suitability_label" in suitability
    assert "analysis_recommendation" in suitability

    summary = metadata["availability_summary"]
    assert "average_suitability" in summary
    assert "analysis_recommendation" in summary
    assert "critical_missing_fields" in summary

    if metadata.get("analysis_mode") == "per_episode":
        assert "attack_aggregation" in metadata
        assert metadata["attack_aggregation"]["episode_count"] == 6
        assert len(metadata.get("episode_results", [])) == 6

    report = generate_report_from_result(result, REAL_LOG_PATH.name)
    assert "Пригодность данных" in report
    assert "Контракт пути данных" in report
    assert "ЭПИЗОДНЫЙ L6-АНАЛИЗ" in report or "РОБАСТНАЯ СВОДКА ПО ЭПИЗОДАМ" in report
    assert "Latch-like поля" in report
    assert "data_lineage" not in report

    payload = {
        "source": str(REAL_LOG_PATH),
        "episodes": int(len(episodes)),
        "analysis_mode": metadata.get("analysis_mode"),
        "overall_score": float(result.overall_score),
        "attack_readiness": bool(result.attack_readiness),
        "suitability": suitability,
        "summary": summary,
    }

    def _json_safe(value):
        if isinstance(value, np.bool_):
            return bool(value)
        if isinstance(value, np.integer):
            return int(value)
        if isinstance(value, np.floating):
            return float(value)
        if isinstance(value, dict):
            return {key: _json_safe(val) for key, val in value.items()}
        if isinstance(value, list):
            return [_json_safe(item) for item in value]
        return value

    payload = _json_safe(payload)
    out_path = tmp_path / "real_log_architecture_pipeline.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    visible_path = OUTPUT_DIR / "real_log_architecture_pipeline.json"
    visible_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    saved = json.loads(out_path.read_text(encoding="utf-8"))
    assert saved["episodes"] == 6
    assert saved["attack_readiness"] in {True, False}
    assert saved["suitability"]["suitability_label"] in {"good", "warning", "poor"}


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
