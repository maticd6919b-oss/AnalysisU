#!/usr/bin/env python3
"""
Диагностический тест согласования текущего runtime-отчёта с реальным логом.

Идея:
- прогнать текущий runtime по реальному KlinLog;
- убедиться, что per-episode путь и robust-агрегация реально формируются;
- зафиксировать ключевые численные и текстовые маркеры отчёта.

Это делает тест устойчивым к архитектурному переходу на эпизодный анализ и tracking/attack parity.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(TESTS_DIR))

import pytest

from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R

REAL_LOG_DIR = PROJECT_ROOT / "test_logs" / "full_test_logset"
REAL_LOG_PATH = REAL_LOG_DIR / "gimbal_bak_2.bin"
REAL_MESSAGES_PATH = REAL_LOG_DIR / "messages.xml"
OLD_REPORT_PATH = PROJECT_ROOT / "reports" / "old_ver_rep.txt"
NEW_REPORT_PATH = PROJECT_ROOT / "reports" / "new_ver_rep.txt"
OUTPUT_DIR = PROJECT_ROOT / "test_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

OVERALL_RE = re.compile(r"Общий скор:\s*(?P<value>[0-9.]+)%")
ROBUST_RE = re.compile(r"robust_score:\s*(?P<value>[0-9.]+)%", re.IGNORECASE)


def _extract_value(pattern: re.Pattern[str], text: str) -> float:
    match = pattern.search(text)
    assert match, f"Pattern not found: {pattern.pattern}"
    return float(match.group("value"))


def _load(path: Path) -> str:
    assert path.exists(), f"Missing file: {path}"
    return path.read_text(encoding="utf-8")


@pytest.mark.integration
def test_current_runtime_report_matches_real_log_episode_contract(tmp_path: Path):
    if not REAL_LOG_PATH.exists() or not REAL_MESSAGES_PATH.exists():
        pytest.skip("Real KlinLog test data not found")

    adapter = KlinLogAdapterV3R(messages_xml_path=str(REAL_MESSAGES_PATH))
    df = adapter.load(str(REAL_LOG_PATH))
    assert not df.empty

    integrator = AnalysisIntegrator(
        paradigm="attack",
        enable_diagnostics=False,
        enable_reduced_analyze=True,
        use_adaptive_analyzers=False,
    )
    result = integrator.analyze_all(df, run_diagnostics=False, use_reduced_mode=True, force_analyze=True)
    runtime_report = integrator.generate_comprehensive_report(result, include_diagnostics=False)

    runtime_overall = _extract_value(OVERALL_RE, runtime_report)
    runtime_robust = _extract_value(ROBUST_RE, runtime_report)

    attack_aggregation = result.metadata.get("attack_aggregation", {}) or {}
    episode_results = result.metadata.get("episode_results", []) or []

    payload = {
        "runtime_overall": runtime_overall,
        "runtime_robust": runtime_robust,
        "analysis_mode": result.metadata.get("analysis_mode"),
        "episode_count": attack_aggregation.get("episode_count", len(episode_results)),
        "robust_score": attack_aggregation.get("robust_score"),
        "runtime_report_head": runtime_report[:2000],
    }

    out_path = tmp_path / "runtime_real_log_episode_contract.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    visible_path = OUTPUT_DIR / "runtime_real_log_episode_contract.json"
    visible_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    assert runtime_overall >= 0.0
    assert runtime_robust >= 0.0
    assert "РОБАСТНАЯ СВОДКА ПО ЭПИЗОДАМ" in runtime_report
    assert "ЭПИЗОДЫ АТАКИ" in runtime_report
    assert attack_aggregation.get("episode_count", 0) >= 1
    assert len(episode_results) == attack_aggregation.get("episode_count", len(episode_results))
    assert result.metadata.get("analysis_mode") == "per_episode"


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
