from pathlib import Path

from gimbal_analyze.config.runtime_config import get_runtime_config


def test_runtime_config_supports_shadow_compare_and_unlocked_selector(tmp_path: Path):
    config_path = tmp_path / "runtime_config.yaml"

    runtime_cfg = get_runtime_config(str(config_path), force_new=True)
    assert runtime_cfg.get_analysis_mode() == "metric_engine"
    assert runtime_cfg.is_analysis_mode_locked() is False
    assert runtime_cfg.should_show_analysis_mode_selector() is True

    runtime_cfg.set_analysis_mode("shadow_compare")
    assert runtime_cfg.get_analysis_mode() == "shadow_compare"
