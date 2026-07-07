import pandas as pd

from gimbal_analyze.analysis.integrator import AnalysisIntegrator


def test_integrator_exposes_configured_metrics_metadata():
    df = pd.DataFrame({
        "imu_angle_yaw": [179.0, -179.0, 180.0, -180.0],
        "target_angle_yaw": [1.0, 2.0, 3.0, 4.0],
        "target_angle_pitch": [0.5, 0.25, 0.0, -0.25],
        "tracker_state": [1, 1, 0, 1],
        "attack_state": [0, 0, 0, 0],
        "timestamp": [0.0, 0.1, 0.2, 0.3],
    })

    integrator = AnalysisIntegrator(paradigm="tracking", enable_diagnostics=False, enable_reduced_analyze=False)
    result = integrator.analyze_all(df, run_diagnostics=False, skip_attack_segmentation=True)

    assert "configured_metrics" in result.metadata
    configured_metrics = result.metadata["configured_metrics"]
    assert isinstance(configured_metrics, dict)
    assert any(level in configured_metrics for level in (1, 2, 4, 5, 6))
