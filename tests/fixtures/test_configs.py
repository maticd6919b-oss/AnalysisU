"""
Конфигурации для тестов.
"""

import json
from pathlib import Path


# ============================================================================
# Конфигурации адаптеров
# ============================================================================

CSV_ADAPTER_CONFIG = {
    "file_path": "test_data.csv",
    "timestamp_column": "timestamp",
    "value_columns": ["roll", "pitch", "yaw"],
    "rate_columns": ["roll_rate", "pitch_rate", "yaw_rate"],
    "delimiter": ",",
    "skip_rows": 0,
    "time_format": "unix"
}

MOCK_ADAPTER_CONFIG = {
    "data_source": "generator",
    "num_samples": 100,
    "include_errors": True,
    "error_probability": 0.1,
    "noise_level": 0.1,
    "sample_rate": 100
}

SIMPLEBGC_ADAPTER_CONFIG = {
    "log_file": "test_log.bin",
    "parser_type": "simplebgc",
    "byte_order": "little",
    "message_format": {
        "header": "FF",
        "length": 32,
        "checksum": True
    },
    "field_mapping": {
        "imu_angle_roll": "roll",
        "imu_angle_pitch": "pitch",
        "imu_angle_yaw": "yaw",
        "imu_gyro_roll": "roll_rate",
        "imu_gyro_pitch": "pitch_rate",
        "imu_gyro_yaw": "yaw_rate"
    }
}

ARDUPLOT_ADAPTER_CONFIG = {
    "tlog_file": "test.tlog",
    "message_types": ["ATT", "IMU", "RATE"],
    "field_mapping": {
        "ATT.Roll": "roll",
        "ATT.Pitch": "pitch",
        "ATT.Yaw": "yaw",
        "IMU.GyrX": "roll_rate",
        "IMU.GyrY": "pitch_rate",
        "IMU.GyrZ": "yaw_rate"
    },
    "time_field": "TimeUS",
    "time_scale": 1e-6
}


# ============================================================================
# Конфигурации анализаторов
# ============================================================================

LEVEL1_ANALYZER_CONFIG = {
    "name": "Level1SAUAnalyzer",
    "thresholds": {
        "max_angle_error": 5.0,
        "max_rate_error": 10.0,
        "max_accel_error": 20.0,
        "warning_threshold": 0.7,
        "critical_threshold": 0.9
    },
    "metrics": [
        "mean_error",
        "max_error",
        "std_error",
        "error_exceedance"
    ],
    "output_format": "dict"
}

LEVEL2_ANALYZER_CONFIG = {
    "name": "Level2Analyzer",
    "thresholds": {
        "frequency_range": [0.1, 10.0],
        "max_amplitude": 2.0,
        "min_snr": 3.0,
        "resonance_threshold": 0.8
    },
    "fft_params": {
        "window": "hann",
        "overlap": 0.5,
        "detrend": "linear"
    },
    "output_format": "dict"
}

LEVEL3_ANALYZER_CONFIG = {
    "name": "Level3Analyzer",
    "thresholds": {
        "max_correlation_error": 0.3,
        "min_correlation": 0.7,
        "lag_threshold": 0.1
    },
    "correlation_method": "pearson",
    "max_lag_samples": 100,
    "output_format": "dict"
}

LEVEL4_ANALYZER_CONFIG = {
    "name": "Level4Analyzer",
    "thresholds": {
        "max_phase_error": 30.0,
        "max_gain_error": 3.0,
        "stability_margin": 0.5
    },
    "transfer_function": {
        "order": 2,
        "sampling_rate": 100
    },
    "output_format": "dict"
}

LEVEL5_ANALYZER_CONFIG = {
    "name": "Level5Analyzer",
    "thresholds": {
        "adaptation_time": 5.0,
        "max_overshoot": 20.0,
        "settling_time": 2.0
    },
    "adaptation_method": "pid",
    "pid_params": {
        "kp": 1.0,
        "ki": 0.1,
        "kd": 0.01
    },
    "output_format": "dict"
}

LEVEL6_ANALYZER_CONFIG = {
    "name": "Level6Analyzer",
    "thresholds": {
        "min_confidence": 0.6,
        "max_diagnostic_time": 10.0,
        "severity_thresholds": {
            "low": 0.3,
            "medium": 0.6,
            "high": 0.8
        }
    },
    "diagnostic_methods": [
        "decision_tree",
        "rule_based",
        "statistical"
    ],
    "output_format": "dict"
}


# ============================================================================
# Конфигурации интегратора
# ============================================================================

INTEGRATOR_CONFIG = {
    "name": "AnalysisIntegrator",
    "levels": [1, 2, 3, 4, 5, 6],
    "weighting": {
        "level1": 0.15,
        "level2": 0.15,
        "level3": 0.15,
        "level4": 0.15,
        "level5": 0.20,
        "level6": 0.20
    },
    "aggregation_method": "weighted_average",
    "confidence_threshold": 0.7,
    "output_format": "detailed"
}


# ============================================================================
# Конфигурации диагностики
# ============================================================================

DIAGNOSTIC_CONFIG = {
    "name": "DiagnosticEngine",
    "rules": [
        {
            "name": "sensor_drift",
            "condition": "trend(roll_error) > 0.1",
            "severity": "medium",
            "recommendation": "Проверить калибровку датчиков"
        },
        {
            "name": "motor_stall",
            "condition": "motor_current > 2.0 AND abs(error) > 5.0",
            "severity": "high",
            "recommendation": "Проверить двигатель на заклинивание"
        },
        {
            "name": "vibration",
            "condition": "std(high_freq_component) > 0.5",
            "severity": "low",
            "recommendation": "Проверить балансировку"
        }
    ],
    "confidence_calculation": "weighted",
    "output_format": "structured"
}


# ============================================================================
# Утилиты для работы с конфигурациями
# ============================================================================

def save_config_to_file(config, file_path):
    """Сохраняет конфигурацию в JSON файл."""
    with open(file_path, 'w') as f:
        json.dump(config, f, indent=2)
    return file_path


def load_config_from_file(file_path):
    """Загружает конфигурацию из JSON файла."""
    with open(file_path, 'r') as f:
        return json.load(f)


def create_test_configs_directory(base_dir):
    """Создает директорию с тестовыми конфигурациями."""
    base_dir = Path(base_dir)
    base_dir.mkdir(exist_ok=True)
    
    # Сохраняем все конфигурации
    configs = {
        "csv_adapter.json": CSV_ADAPTER_CONFIG,
        "mock_adapter.json": MOCK_ADAPTER_CONFIG,
        "simplebgc_adapter.json": SIMPLEBGC_ADAPTER_CONFIG,
        "ardupilot_adapter.json": ARDUPLOT_ADAPTER_CONFIG,
        "level1_analyzer.json": LEVEL1_ANALYZER_CONFIG,
        "level2_analyzer.json": LEVEL2_ANALYZER_CONFIG,
        "level3_analyzer.json": LEVEL3_ANALYZER_CONFIG,
        "level4_analyzer.json": LEVEL4_ANALYZER_CONFIG,
        "level5_analyzer.json": LEVEL5_ANALYZER_CONFIG,
        "level6_analyzer.json": LEVEL6_ANALYZER_CONFIG,
        "integrator.json": INTEGRATOR_CONFIG,
        "diagnostic.json": DIAGNOSTIC_CONFIG
    }
    
    saved_files = []
    for filename, config in configs.items():
        file_path = base_dir / filename
        save_config_to_file(config, file_path)
        saved_files.append(str(file_path))
    
    return saved_files


# ============================================================================
# Конфигурации для конкретных тестовых сценариев
# ============================================================================

UNIT_TEST_CONFIG = {
    "test_timeout": 30,
    "memory_limit_mb": 512,
    "cpu_limit_percent": 50,
    "log_level": "INFO",
    "coverage_enabled": True,
    "parallel_tests": False
}

INTEGRATION_TEST_CONFIG = {
    "test_timeout": 120,
    "memory_limit_mb": 1024,
    "cpu_limit_percent": 80,
    "log_level": "DEBUG",
    "coverage_enabled": True,
    "parallel_tests": True,
    "max_parallel": 4
}

SYSTEM_TEST_CONFIG = {
    "test_timeout": 300,
    "memory_limit_mb": 2048,
    "cpu_limit_percent": 90,
    "log_level": "DEBUG",
    "coverage_enabled": False,
    "parallel_tests": False,
    "data_volume": "large",
    "performance_thresholds": {
        "max_response_time": 5.0,
        "min_throughput": 100,
        "max_memory_growth": "10%"
    }
}

PERFORMANCE_TEST_CONFIG = {
    "test_timeout": 600,
    "memory_limit_mb": 4096,
    "cpu_limit_percent": 100,
    "log_level": "WARNING",
    "coverage_enabled": False,
    "parallel_tests": False,
    "iterations": 10,
    "warmup_iterations": 3,
    "metrics": [
        "execution_time",
        "memory_usage",
        "cpu_usage",
        "throughput"
    ]
}


# ============================================================================
# Экспортируемые конфигурации
# ============================================================================

ALL_CONFIGS = {
    "adapters": {
        "csv": CSV_ADAPTER_CONFIG,
        "mock": MOCK_ADAPTER_CONFIG,
        "simplebgc": SIMPLEBGC_ADAPTER_CONFIG,
        "ardupilot": ARDUPLOT_ADAPTER_CONFIG
    },
    "analyzers": {
        "level1": LEVEL1_ANALYZER_CONFIG,
        "level2": LEVEL2_ANALYZER_CONFIG,
        "level3": LEVEL3_ANALYZER_CONFIG,
        "level4": LEVEL4_ANALYZER_CONFIG,
        "level5": LEVEL5_ANALYZER_CONFIG,
        "level6": LEVEL6_ANALYZER_CONFIG
    },
    "integration": INTEGRATOR_CONFIG,
    "diagnostic": DIAGNOSTIC_CONFIG,
    "test_types": {
        "unit": UNIT_TEST_CONFIG,
        "integration": INTEGRATION_TEST_CONFIG,
        "system": SYSTEM_TEST_CONFIG,
        "performance": PERFORMANCE_TEST_CONFIG
    }
}