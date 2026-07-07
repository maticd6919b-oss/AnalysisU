import pytest
import numpy as np
import pandas as pd
from gimbal_analyze.analysis.level3 import Level3BoundaryAnalyzer
from gimbal_analyze.analysis.base_analyzer import LevelResult, MetricResult

@pytest.fixture
def mock_dataframe_full():
    n = 1000
    timestamps = np.linspace(0, 10, n)
    df = pd.DataFrame({
        'timestamp': timestamps,
        'tracking_detected': np.ones(n, dtype=int),
        'tracker_offset_x': 50 * np.sin(2 * np.pi * 0.3 * timestamps),
        'tracker_offset_y': 30 * np.cos(2 * np.pi * 0.3 * timestamps),
        'tracking_correlation_score': np.random.uniform(0.7, 0.95, n),
        'motor_power_roll': np.concatenate([np.zeros(400), 95 * np.ones(200), 50 * np.ones(400)]),
        'roll_pwm': np.concatenate([np.zeros(200), 92 * np.ones(200), np.zeros(600)]),
        'gyro_roll': np.sin(2 * np.pi * 25 * timestamps) + 0.1 * np.random.randn(n),
        'gyro_pitch': np.random.randn(n) * 0.5,
        'gyro_yaw': np.random.randn(n) * 0.5,
        'frc_stretcher': np.random.uniform(-10, 10, n),
        'frc_integral': np.random.uniform(-5, 5, n),
        'target_angle_yaw': np.random.uniform(-2, 2, n)
    })
    return df

@pytest.fixture
def mock_rt_data_full(mock_dataframe_full):
    df = mock_dataframe_full
    rt_data = {}
    for col in df.columns:
        if col == 'timestamp':
            rt_data['timestamps'] = df[col].values
        else:
            rt_data[col] = {
                'timestamps': df['timestamp'].values,
                'values': df[col].values
            }
    return rt_data

class TestLevel3BoundaryAnalyzer:
    def test_analyzer_initialization(self):
        analyzer = Level3BoundaryAnalyzer()
        assert analyzer.level == 3
        assert analyzer.name == "Boundary Modes"
        assert analyzer.paradigm == "attack"

    def test_analyze_with_dataframe(self, mock_dataframe_full):
        analyzer = Level3BoundaryAnalyzer()
        result = analyzer.analyze(mock_dataframe_full)
        assert isinstance(result, LevelResult)
        assert result.overall_score is not None
        assert result.passed is not None
        assert len(result.metrics) > 0

    def test_analyze_with_dict(self, mock_rt_data_full):
        analyzer = Level3BoundaryAnalyzer()
        result = analyzer.analyze(mock_rt_data_full)
        assert isinstance(result, LevelResult)
        assert result.overall_score is not None
        assert result.passed is not None
        assert len(result.metrics) > 0

    def test_compute_max_los_rate(self, mock_rt_data_full):
        analyzer = Level3BoundaryAnalyzer()
        max_los_rate = analyzer._compute_max_los_rate(mock_rt_data_full)
        assert isinstance(max_los_rate, float)
        assert max_los_rate > 0

    def test_compute_gimbal_vs_planes(self, mock_rt_data_full):
        analyzer = Level3BoundaryAnalyzer()
        gimbal_vs_planes = analyzer._compute_gimbal_vs_planes(mock_rt_data_full)
        assert isinstance(gimbal_vs_planes, dict)
        assert 'gimbal_saturation_events' in gimbal_vs_planes
        assert gimbal_vs_planes['gimbal_saturation_events'] > 0
        assert gimbal_vs_planes['plane_saturation_events'] > 0

    def test_detect_vibration_peaks(self, mock_rt_data_full):
        analyzer = Level3BoundaryAnalyzer()
        vibration_peaks = analyzer._detect_vibration_peaks(mock_rt_data_full)
        assert isinstance(vibration_peaks, dict)
        assert 'gyro_roll' in vibration_peaks
        assert len(vibration_peaks['gyro_roll']) > 0

    def test_analyze_forcing(self, mock_rt_data_full):
        analyzer = Level3BoundaryAnalyzer()
        forcing_analysis = analyzer._analyze_forcing(mock_rt_data_full)
        assert isinstance(forcing_analysis, dict)
        assert forcing_analysis['forcing_present'] is True
        assert len(forcing_analysis['forcing_components']) > 0
        assert 'frc_stretcher' in forcing_analysis['max_forcing_values']

    def test_metric_results_structure(self, mock_dataframe_full):
        analyzer = Level3BoundaryAnalyzer()
        result = analyzer.analyze(mock_dataframe_full)
        for metric in result.metrics:
            assert isinstance(metric, MetricResult)
            assert hasattr(metric, 'name')
            assert hasattr(metric, 'value')
            assert hasattr(metric, 'threshold')
            assert hasattr(metric, 'passed')
            assert hasattr(metric, 'unit')
            assert hasattr(metric, 'description')

    def test_dataframe_to_dict_conversion(self, mock_dataframe_full):
        analyzer = Level3BoundaryAnalyzer()
        rt_data = analyzer._dataframe_to_dict(mock_dataframe_full)
        assert 'timestamps' in rt_data
        assert 'tracking_detected' in rt_data
        assert 'values' in rt_data['tracking_detected']
        assert len(rt_data['timestamps']) == len(mock_dataframe_full)

