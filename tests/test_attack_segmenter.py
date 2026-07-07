import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from gimbal_analyze.analysis.attack_segmenter import (
    AttackAggregationResult,
    AttackEpisode,
    AttackSegmenter,
)
from gimbal_analyze.analysis.adaptive_analyzer import AdaptiveLevel4Analyzer
from gimbal_analyze.analysis.base_analyzer import AnalysisResult, LevelResult, MetricResult
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R


def test_attack_segmenter_detects_multiple_attack_episodes():
    data = pd.DataFrame(
        {
            "timestamp": [0.0, 0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7],
            "attack_state": [0, 1, 1, 0, 0, 1, 1, 1],
        }
    )

    segmenter = AttackSegmenter()
    episodes = segmenter.segment(data)

    assert len(episodes) == 2
    assert episodes[0] == AttackEpisode(
        idx=1,
        start_idx=1,
        end_idx=2,
        start_time=0.1,
        end_time=0.2,
        duration=0.1,
        detection_method="attack_state",
        quality_flags={"has_timestamp": True, "length": 2},
    )
    assert episodes[1] == AttackEpisode(
        idx=2,
        start_idx=5,
        end_idx=7,
        start_time=0.5,
        end_time=0.7,
        duration=0.19999999999999996,
        detection_method="attack_state",
        quality_flags={"has_timestamp": True, "length": 3},
    )


def test_attack_segmenter_aggregates_episode_results_robustly():
    episode_results = [
        {"overall_score": 0.95, "duration": 10.0},
        {"overall_score": 0.80, "duration": 20.0},
        {"overall_score": 0.20, "duration": 5.0},
    ]

    aggregation = AttackSegmenter.aggregate_episode_results(episode_results)

    assert isinstance(aggregation, AttackAggregationResult)
    assert aggregation.episode_count == 3
    assert aggregation.worst_case == 0.20
    assert aggregation.median == 0.80
    assert aggregation.success_rate == 2 / 3
    assert aggregation.mean == (0.95 + 0.80 + 0.20) / 3
    assert aggregation.duration_weighted == (0.95 * 10.0 + 0.80 * 20.0 + 0.20 * 5.0) / 35.0
    assert aggregation.robust_score == (
        0.5 * aggregation.worst_case +
        0.3 * aggregation.median +
        0.2 * aggregation.duration_weighted
    )


def test_attack_segmenter_handles_missing_timestamp():
    data = pd.DataFrame(
        {
            "attack_state": [0, 1, 1, 0, 1],
        }
    )

    segmenter = AttackSegmenter()
    episodes = segmenter.segment(data)

    assert len(episodes) == 2
    assert episodes[0].start_time == 1.0
    assert episodes[0].end_time == 2.0
    assert episodes[0].quality_flags["has_timestamp"] is False
    assert episodes[1].start_time == 4.0
    assert episodes[1].end_time == 4.0
    assert episodes[1].quality_flags["has_timestamp"] is False


def test_integrator_routes_to_per_episode_analysis(monkeypatch):
    integrator = AnalysisIntegrator(paradigm="attack", enable_diagnostics=False, enable_reduced_analyze=False, use_adaptive_analyzers=False)

    data = pd.DataFrame(
        {
            "timestamp": [0.0, 0.1, 0.2, 0.3, 0.4],
            "attack_state": [0, 1, 1, 0, 0],
        }
    )

    monkeypatch.setattr(
        integrator,
        "_preprocess_data",
        lambda df: df.copy(),
    )

    monkeypatch.setattr(
        integrator.attack_segmenter,
        "segment",
        lambda df: [
            AttackEpisode(
                idx=1,
                start_idx=1,
                end_idx=2,
                start_time=0.1,
                end_time=0.2,
                duration=0.1,
                detection_method="attack_state",
                quality_flags={},
            ),
            AttackEpisode(
                idx=2,
                start_idx=3,
                end_idx=4,
                start_time=0.3,
                end_time=0.4,
                duration=0.1,
                detection_method="attack_state",
                quality_flags={},
            ),
        ],
    )

    called = {"count": 0}

    def fake_per_episode(data, attack_episodes, run_diagnostics=True, use_reduced_mode=None, force_analyze=False):
        called["count"] += 1
        assert len(attack_episodes) == 2
        result = AnalysisResult(paradigm="attack")
        level_result = LevelResult(
            level=6,
            name="attack",
            metrics=[
                MetricResult(
                    name="stub",
                    value=0.0,
                    threshold=1.0,
                    passed=True,
                )
            ],
            overall_score=1.0,
            passed=True,
        )
        result.add_level(level_result)
        result.calculate_overall_score()
        result.calculate_attack_readiness()
        result.metadata["analysis_mode"] = "per_episode"
        result.metadata["attack_aggregation"] = {
            "episode_count": 2,
            "robust_score": 1.0,
            "worst_case": 1.0,
            "median": 1.0,
            "mean": 1.0,
            "success_rate": 1.0,
            "duration_weighted": 1.0,
        }
        return result

    monkeypatch.setattr(integrator, "_analyze_attack_episodes", fake_per_episode)

    result = integrator.analyze_all(data, run_diagnostics=False, skip_attack_segmentation=False)

    assert called["count"] == 1
    assert result.metadata["analysis_mode"] == "per_episode"
    assert result.metadata["attack_aggregation"]["episode_count"] == 2
    assert result.metadata["attack_aggregation"]["robust_score"] == 1.0
    assert result.overall_score == 1.0


def test_attack_segmenter_exports_episode_scores_to_json(tmp_path, monkeypatch):
    integrator = AnalysisIntegrator(
        paradigm="attack",
        enable_diagnostics=False,
        enable_reduced_analyze=False,
        use_adaptive_analyzers=False,
    )

    data = pd.DataFrame(
        {
            "timestamp": [0.0, 0.1, 0.2, 0.3, 0.4],
            "attack_state": [0, 1, 1, 0, 1],
        }
    )

    monkeypatch.setattr(integrator, "_preprocess_data", lambda df: df.copy())
    monkeypatch.setattr(
        integrator.attack_segmenter,
        "segment",
        lambda df: [
            AttackEpisode(
                idx=1,
                start_idx=1,
                end_idx=2,
                start_time=0.1,
                end_time=0.2,
                duration=0.1,
                detection_method="attack_state",
                quality_flags={"has_timestamp": True},
            ),
            AttackEpisode(
                idx=2,
                start_idx=4,
                end_idx=4,
                start_time=0.4,
                end_time=0.4,
                duration=0.0,
                detection_method="attack_state",
                quality_flags={"has_timestamp": True},
            ),
        ],
    )

    def fake_analyze_level(level, mapped_data, enrich_me=True, level_results=None):
        score = 0.9 if len(mapped_data) == 2 else 0.6
        return LevelResult(
            level=level,
            name=f"L{level}",
            metrics=[
                MetricResult(
                    name=f"stub_{level}",
                    value=0.0,
                    threshold=1.0,
                    passed=True,
                )
            ],
            overall_score=score,
            passed=True,
        )

    monkeypatch.setattr(integrator, "_analyze_level", fake_analyze_level)

    result = integrator.analyze_all(data, run_diagnostics=False, skip_attack_segmentation=False)

    output_path = tmp_path / "synthetic_attack_episode_scores.json"
    payload = {
        "analysis_mode": result.metadata["analysis_mode"],
        "attack_aggregation": result.metadata["attack_aggregation"],
        "episode_results": [
            {
                "episode_idx": item["episode"]["idx"],
                "overall_score": item["overall_score"],
                "attack_readiness": item["attack_readiness"],
                "duration": item["duration"],
            }
            for item in result.metadata["episode_results"]
        ],
    }
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    visible_path = Path("test_results/synthetic_attack_episode_scores.json")
    visible_path.parent.mkdir(parents=True, exist_ok=True)
    visible_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    saved = json.loads(output_path.read_text(encoding="utf-8"))

    assert saved["analysis_mode"] == "per_episode"
    assert saved["attack_aggregation"]["episode_count"] == 2
    assert len(saved["episode_results"]) == 2
    assert saved["episode_results"][0]["overall_score"] != saved["episode_results"][1]["overall_score"]


def test_real_log_attack_episode_scores(tmp_path):
    log_path = Path("test_logs/full_test_logset/gimbal_bak_2.bin")
    messages_xml_path = Path("test_logs/full_test_logset/messages.xml")

    if not log_path.exists() or not messages_xml_path.exists():
        pytest.skip("Real KlinLog test data not found")

    adapter = KlinLogAdapterV3R(messages_xml_path=str(messages_xml_path))
    data = adapter.load(str(log_path))
    assert not data.empty
    assert "attack_state" in data.columns

    segmenter = AttackSegmenter()
    episodes = segmenter.segment(data[["timestamp", "attack_state"]].copy())

    payload = {
        "source": str(log_path),
        "episode_count": len(episodes),
        "episodes": [
            {
                "episode_idx": ep.idx,
                "start_time": ep.start_time,
                "end_time": ep.end_time,
                "duration": ep.duration,
                "quality_flags": ep.quality_flags,
            }
            for ep in episodes
        ],
    }

    output_path = tmp_path / "real_attack_episode_scores.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    visible_path = Path("test_results/real_attack_episode_scores.json")
    visible_path.parent.mkdir(parents=True, exist_ok=True)
    visible_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    saved = json.loads(output_path.read_text(encoding="utf-8"))

    assert saved["episode_count"] == 6
    assert len(saved["episodes"]) == 6
    assert [ep["start_time"] for ep in saved["episodes"]] == pytest.approx(
        [51.94, 364.08, 636.26, 878.56, 1058.36, 1368.36]
    )
    assert [ep["end_time"] for ep in saved["episodes"]] == pytest.approx(
        [86.64, 399.68, 674.0, 904.0, 1089.4, 1401.36]
    )
    assert all(ep["duration"] > 0.0 for ep in saved["episodes"])


def test_real_log_yaw_pwm_zero_contract(tmp_path):
    """Регрессия: PWM-канал `yaw_pwm` не должен терять нули как missing.

    На `gimbal_bak_1.bin` старый parser_klin2.py показывает, что `yaw_pwm` живой
    и значения в целевых точках равны 0.0. В основном проекте нули раньше
    схлопывались в NaN из-за `zero_as_missing=True`.
    """
    log_path = Path("test_logs/full_test_logset/gimbal_bak_1.bin")
    messages_xml_path = Path("test_logs/full_test_logset/messages.xml")

    if not log_path.exists() or not messages_xml_path.exists():
        pytest.skip("Real KlinLog test data not found")

    adapter = KlinLogAdapterV3R(messages_xml_path=str(messages_xml_path))
    assert adapter.options.zero_as_missing is True

    raw_df = adapter.load(str(log_path))
    assert not raw_df.empty
    assert "yaw_pwm" in raw_df.columns, list(raw_df.columns)

    parser_series = pd.to_numeric(raw_df["yaw_pwm"], errors="coerce")
    assert parser_series.notna().any(), {
        "parser_non_na": int(parser_series.notna().sum()),
        "parser_head": parser_series.head(8).tolist(),
    }

    standard_df = adapter.transform_to_standard_format()
    assert not standard_df.empty
    assert "pwm_yaw" in standard_df.columns, list(standard_df.columns)
    adapter_series = pd.to_numeric(standard_df["pwm_yaw"], errors="coerce")
    assert adapter_series.notna().any(), {
        "adapter_non_na": int(adapter_series.notna().sum()),
        "adapter_head": adapter_series.head(8).tolist(),
    }

    payload = {
        "parser_non_na": int(parser_series.notna().sum()),
        "parser_non_zero": int((parser_series.fillna(0) != 0).sum()),
        "parser_head": parser_series.head(8).tolist(),
        "adapter_non_na": int(adapter_series.notna().sum()),
        "adapter_non_zero": int((adapter_series.fillna(0) != 0).sum()),
        "adapter_head": adapter_series.head(8).tolist(),
        "total_rows": int(len(standard_df)),
    }

    output_path = tmp_path / "real_yaw_pwm_zero_contract.json"
    output_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    visible_path = Path("test_results/real_yaw_pwm_zero_contract.json")
    visible_path.parent.mkdir(parents=True, exist_ok=True)
    visible_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    saved = json.loads(output_path.read_text(encoding="utf-8"))
    assert saved["parser_non_na"] > 0, saved
    assert saved["parser_non_zero"] == 0, saved
    assert saved["adapter_non_na"] > 0, saved
    assert saved["adapter_non_zero"] == 0, saved
    assert all(pd.isna(v) or v == 0.0 for v in saved["parser_head"]), saved
    assert all(pd.isna(v) or v == 0.0 for v in saved["adapter_head"]), saved
