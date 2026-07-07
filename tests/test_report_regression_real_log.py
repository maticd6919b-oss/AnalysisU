#!/usr/bin/env python3
"""
Регрессионный тест сравнения старого и нового отчёта на одном и том же реальном логе.

Цель:
- зафиксировать расхождения между baseline-отчётом и текущим отчётом;
- проверить, что изменения действительно затрагивают ключевые агрегаты;
- сохранить машинно-читаемую сводку для дальнейшего анализа.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import List, Tuple

TESTS_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = TESTS_DIR.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(TESTS_DIR))

import pytest


OLD_REPORT_PATH = PROJECT_ROOT / "reports" / "old_ver_rep.txt"
NEW_REPORT_PATH = PROJECT_ROOT / "reports" / "new_ver_rep.txt"
OUTPUT_DIR = PROJECT_ROOT / "test_results"
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)


EPISODE_LINE_RE = re.compile(
    r"^\d+\.\s+Эпизод\s+#(?P<idx>\d+)\s+\|.*?оценка=(?P<score>[0-9.]+)%.*?$"
)
CEP_RE = re.compile(r"CEP=(?P<value>-?[0-9.]+)")
ROBUST_RE = re.compile(r"robust_score:\s*(?P<value>[0-9.]+)%", re.IGNORECASE)
OVERALL_RE = re.compile(r"Общий скор:\s*(?P<value>[0-9.]+)%")
SUITABILITY_RE = re.compile(r"сводная_пригодность:\s*(?P<value>[0-9.]+)%")
RECOMMENDATION_RE = re.compile(r"рекомендация_анализа:\s*(?P<value>\w+)")


def _load_report(path: Path) -> str:
    assert path.exists(), f"Report file not found: {path}"
    return path.read_text(encoding="utf-8")


def _extract_overall_score(report_text: str) -> float:
    match = OVERALL_RE.search(report_text)
    assert match, "Overall score not found in report"
    return float(match.group("value"))


def _extract_robust_score(report_text: str) -> float:
    match = ROBUST_RE.search(report_text)
    assert match, "Robust score not found in report"
    return float(match.group("value"))


def _extract_episode_order(report_text: str) -> List[int]:
    order: List[int] = []
    for line in report_text.splitlines():
        match = EPISODE_LINE_RE.match(line.strip())
        if match:
            order.append(int(match.group("idx")))
    return order


def _extract_episode_scores(report_text: str) -> List[Tuple[int, float]]:
    items: List[Tuple[int, float]] = []
    for line in report_text.splitlines():
        match = EPISODE_LINE_RE.match(line.strip())
        if match:
            items.append((int(match.group("idx")), float(match.group("score"))))
    return items


def _extract_cep_values(report_text: str) -> List[float]:
    values: List[float] = []
    for line in report_text.splitlines():
        if "L6:" not in line:
            continue
        match = CEP_RE.search(line)
        if match:
            values.append(float(match.group("value")))
    return values


def _extract_suitability(report_text: str) -> Tuple[float | None, str | None]:
    value_match = SUITABILITY_RE.search(report_text)
    rec_match = RECOMMENDATION_RE.search(report_text)
    value = float(value_match.group("value")) if value_match else None
    recommendation = rec_match.group("value") if rec_match else None
    return value, recommendation


@pytest.mark.integration
def test_regression_old_vs_new_report_real_log_snapshots(tmp_path: Path):
    if not OLD_REPORT_PATH.exists() or not NEW_REPORT_PATH.exists():
        pytest.skip("Baseline report files not found")

    old_report = _load_report(OLD_REPORT_PATH)
    new_report = _load_report(NEW_REPORT_PATH)

    old_overall = _extract_overall_score(old_report)
    new_overall = _extract_overall_score(new_report)
    old_robust = _extract_robust_score(old_report)
    new_robust = _extract_robust_score(new_report)
    old_order = _extract_episode_order(old_report)
    new_order = _extract_episode_order(new_report)
    old_scores = dict(_extract_episode_scores(old_report))
    new_scores = dict(_extract_episode_scores(new_report))
    old_cep = _extract_cep_values(old_report)
    new_cep = _extract_cep_values(new_report)
    old_suitability, old_recommendation = _extract_suitability(old_report)
    new_suitability, new_recommendation = _extract_suitability(new_report)

    payload = {
        "old_overall": old_overall,
        "new_overall": new_overall,
        "old_robust": old_robust,
        "new_robust": new_robust,
        "old_order": old_order,
        "new_order": new_order,
        "old_scores": old_scores,
        "new_scores": new_scores,
        "old_cep": old_cep,
        "new_cep": new_cep,
        "old_suitability": old_suitability,
        "new_suitability": new_suitability,
        "old_recommendation": old_recommendation,
        "new_recommendation": new_recommendation,
    }

    out_path = tmp_path / "report_regression_real_log.json"
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    visible_path = OUTPUT_DIR / "report_regression_real_log.json"
    visible_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Зафиксированные значения baseline и текущего снимка.
    assert old_overall == pytest.approx(55.69, abs=0.01)
    assert new_overall == pytest.approx(15.01, abs=0.01)
    assert old_robust == pytest.approx(55.69, abs=0.01)
    assert new_robust == pytest.approx(15.01, abs=0.01)

    assert old_order == [1, 2, 3, 6, 4, 5]
    assert new_order == [3, 1, 2, 4, 6, 5]

    assert old_scores[1] == pytest.approx(58.70, abs=0.01)
    assert old_scores[5] == pytest.approx(54.63, abs=0.01)
    assert new_scores[3] == pytest.approx(18.33, abs=0.01)
    assert new_scores[5] == pytest.approx(13.89, abs=0.01)

    assert len(old_cep) == 6
    assert len(new_cep) == 6
    assert max(abs(v) for v in old_cep) < 100.0
    assert max(abs(v) for v in new_cep) > 100.0

    assert old_suitability is None
    assert old_recommendation is None
    assert new_suitability == pytest.approx(85.40, abs=0.01)
    assert new_recommendation == "full"

    assert old_report != new_report
    assert abs(old_overall - new_overall) > 30.0
    assert abs(old_robust - new_robust) > 30.0


if __name__ == "__main__":
    raise SystemExit(pytest.main([__file__, "-q"]))
