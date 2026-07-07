import numpy as np
import pandas as pd

from gimbal_analyze.analysis.metric_engine import FunctionRegistry, MetricEngine


def test_metric_engine_computes_circular_std_metric_from_config():
    engine = MetricEngine()
    df = pd.DataFrame({
        "imu_angle_yaw": [179.0, -179.0, 180.0, -180.0],
    })

    result = engine.compute_metric("l1_imu_stability_yaw", df)

    assert result.metric_name == "l1_imu_stability_yaw"
    assert result.level == 1
    assert np.isfinite(result.value)
    assert result.provenance_type == "native"
    assert "imu_angle_yaw" in result.source_fields


def test_metric_engine_hit_probability_fallback_when_disabled():
    engine = MetricEngine()
    df = pd.DataFrame({
        "error_yaw_raw": [0.2, 0.4, 0.6, 0.8],
        "error_pitch_raw": [0.1, 0.3, 0.5, 0.7],
    })

    result = engine.compute_metric("l6_hit_probability", df)

    assert result.is_fallback is True
    assert result.provenance_type == "fallback"


def test_metric_engine_uses_deterministic_fallback_note_for_missing_fields():
    engine = MetricEngine()
    df = pd.DataFrame({
        "target_angle_pitch": [1.0, 2.0, 3.0],
    })

    result = engine.compute_metric("l6_hit_probability", df)

    assert result.is_fallback is True
    assert result.provenance_type == "fallback"
    assert result.value != result.value  # NaN
    assert result.description


def test_function_registry_rejects_unregistered_functions():
    registry = FunctionRegistry()
    try:
        registry.evaluate("missing_function", 1)
        raised = False
    except KeyError:
        raised = True

    assert raised is True
