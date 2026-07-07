from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from gimbal_analyze.data.parsers.klin_log_parser_v4 import (
    KlinLogParserV4,
    ParserOptions,
)
from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import (
    KlinLogAdapterV3R,
)


def _make_parser() -> KlinLogParserV4:
    parser = object.__new__(KlinLogParserV4)
    parser.options = ParserOptions(
        fill_strategy="interp",
        zero_as_missing=True,
        zero_as_missing_columns=None,
        resample_dt_s=0.02,
        align_method="nearest",
        align_tolerance_ms=50,
        keep_raw_columns=True,
        add_gap_flags=True,
        apply_scaling=False,
        spike_threshold=3.5,
        spike_columns=None,
    )
    return parser


def test_attack_state_is_classified_as_latch_signal():
    assert KlinLogParserV4.classify_signal("attack_state") == "latch"
    assert KlinLogParserV4.classify_signal("attack_state_raw") == "latch"
    assert KlinLogParserV4.classify_signal("tracking_detected") == "latch"
    assert KlinLogParserV4.classify_signal("tracker_state") == "discrete"


def test_latch_like_attack_state_holds_state_through_missing_values():
    parser = _make_parser()
    series = pd.Series([0, 1, np.nan, np.nan, 0, 1, np.nan], name="attack_state")

    normalized = parser._clean_by_signal_kind(series, "latch")

    expected = pd.Series([0.0, 1.0, 1.0, 1.0, 0.0, 1.0, 1.0], name="attack_state")
    pd.testing.assert_series_equal(normalized, expected)


def test_klinlog_adapter_v3r_normalizes_attack_state_in_standard_format():
    adapter = KlinLogAdapterV3R(messages_xml_path=None)
    adapter.data = pd.DataFrame(
        {
            "timestamp": [0.0, 0.1, 0.2, 0.3, 0.4],
            "attack_state": [0, 1, np.nan, 0, np.nan],
            "tracker_state": [1, 1, 0, 0, 1],
        }
    )

    result = adapter.transform_to_standard_format()

    assert "attack_state" in result.columns
    assert result["attack_state"].tolist() == [0.0, 1.0, 1.0, 0.0, 0.0]


def test_klinlog_adapter_v3r_keeps_tracker_state_discrete_exact():
    adapter = KlinLogAdapterV3R(messages_xml_path=None)
    adapter.data = pd.DataFrame(
        {
            "timestamp": [0.0, 0.1, 0.2, 0.3, 0.4],
            "tracker_state": [1, np.nan, 0, np.nan, 1],
        }
    )

    result = adapter.transform_to_standard_format()

    assert "tracking_status" in result.columns
    expected = pd.Series([1.0, np.nan, 0.0, np.nan, 1.0], name="tracking_status")
    pd.testing.assert_series_equal(result["tracking_status"].reset_index(drop=True), expected)


@pytest.mark.integration
def test_real_log_attack_state_is_latched_in_standard_format():
    project_root = Path(__file__).resolve().parents[1]
    log_path = project_root / "test_logs" / "full_test_logset" / "gimbal_bak_2.bin"
    messages_xml_path = project_root / "test_logs" / "full_test_logset" / "messages.xml"

    if not log_path.exists() or not messages_xml_path.exists():
        pytest.skip("Real KlinLog test data not found")

    adapter = KlinLogAdapterV3R(messages_xml_path=str(messages_xml_path))
    df = adapter.load(str(log_path))
    standardized = adapter.transform_to_standard_format()

    assert not df.empty
    assert not standardized.empty
    assert "attack_state" in standardized.columns
    assert standardized["attack_state"].notna().any()
    assert set(pd.unique(standardized["attack_state"].dropna())) <= {0.0, 1.0}
    assert standardized["attack_state"].sum() > 0
