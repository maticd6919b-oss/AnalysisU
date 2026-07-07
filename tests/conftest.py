"""
Конфигурация pytest для проекта GimbalAnalyze.

Этот файл содержит общие фикстуры и настройки для всех тестов.
"""

import os
import sys
import tempfile
import json
import pytest
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta

# Добавляем путь к проекту для импорта модулей
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from gimbal_analyze.data.mock_generator import MockDataGenerator
from gimbal_analyze.data.adapters.mock_adapter import MockAdapter
from gimbal_analyze.data.adapters.csv_adapter import CSVAdapter
from gimbal_analyze.analysis.level1 import Level1Analyzer
from gimbal_analyze.analysis.level2 import Level2ControlAnalyzer
# Level3Analyzer не существует, используем заглушку
# from gimbal_analyze.analysis.level3 import Level3Analyzer
from gimbal_analyze.analysis.level4 import Level4TrackingAnalyzer
from gimbal_analyze.analysis.level5 import Level5BallisticAnalyzer
from gimbal_analyze.analysis.level6 import Level6AttackReadinessAnalyzer


# ============================================================================
# Фикстуры для тестовых данных
# ============================================================================

@pytest.fixture(scope="session")
def project_root_path():
    """Возвращает путь к корню проекта."""
    return project_root


@pytest.fixture(scope="session")
def test_data_dir():
    """Возвращает путь к директории с тестовыми данными."""
    return project_root / "tests" / "fixtures"


@pytest.fixture(scope="session")
def temp_dir():
    """Создает временную директорию для тестов."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture(scope="session")
def mock_generator():
    """Создает экземпляр MockDataGenerator для генерации тестовых данных."""
    return MockDataGenerator()


@pytest.fixture(scope="function")
def sample_mock_data(mock_generator):
    """Генерирует небольшой набор мок-данных для тестов."""
    df = mock_generator.generate_comprehensive_data(
        duration_sec=1.0,  # 100 samples at 100 Hz
        sample_rate_hz=100.0,
        scenario="normal"
    )
    # Convert DataFrame to list of dicts for compatibility
    return df.to_dict('records')


@pytest.fixture(scope="function")
def sample_mock_dataframe(sample_mock_data):
    """Возвращает мок-данные в виде DataFrame."""
    return pd.DataFrame(sample_mock_data)


@pytest.fixture(scope="function")
def mock_adapter(sample_mock_data):
    """Создает MockAdapter с тестовыми данными."""
    return MockAdapter(data=sample_mock_data)


@pytest.fixture(scope="function")
def csv_adapter(temp_dir):
    """Создает CSVAdapter с временным файлом."""
    csv_path = temp_dir / "test_data.csv"
    
    # Создаем тестовые данные
    data = {
        'timestamp': [datetime.now().timestamp() + i for i in range(10)],
        'roll': [0.1 * i for i in range(10)],
        'pitch': [0.2 * i for i in range(10)],
        'yaw': [0.3 * i for i in range(10)],
        'roll_rate': [0.01 * i for i in range(10)],
        'pitch_rate': [0.02 * i for i in range(10)],
        'yaw_rate': [0.03 * i for i in range(10)],
    }
    df = pd.DataFrame(data)
    df.to_csv(csv_path, index=False)
    
    return CSVAdapter(file_path=str(csv_path))


@pytest.fixture(scope="session")
def thresholds_config():
    """Загружает конфигурацию пороговых значений."""
    config_path = project_root / "gimbal_analyze" / "analysis" / "config" / "thresholds.json"
    if config_path.exists():
        with open(config_path, 'r') as f:
            return json.load(f)
    else:
        # Возвращаем значения по умолчанию
        return {
            "level1": {
                "max_angle_error": 5.0,
                "max_rate_error": 10.0,
                "max_accel_error": 20.0
            },
            "level2": {
                "frequency_range": [0.1, 10.0],
                "max_amplitude": 2.0,
                "min_snr": 3.0
            },
            "level3": {
                "max_correlation_error": 0.3,
                "min_correlation": 0.7
            },
            "level4": {
                "max_phase_error": 30.0,
                "max_gain_error": 3.0
            },
            "level5": {
                "adaptation_time": 5.0,
                "max_overshoot": 20.0
            },
            "level6": {
                "min_confidence": 0.6,
                "max_diagnostic_time": 10.0
            }
        }


# ============================================================================
# Фикстуры для анализаторов
# ============================================================================

@pytest.fixture(scope="function")
def level1_analyzer(thresholds_config):
    """Создает экземпляр Level1Analyzer."""
    return Level1Analyzer(thresholds=thresholds_config.get("level1", {}))


@pytest.fixture(scope="function")
def level2_analyzer(thresholds_config):
    """Создает экземпляр Level2ControlAnalyzer."""
    return Level2ControlAnalyzer(thresholds=thresholds_config.get("level2", {}))


# Level3Analyzer не существует, временно закомментируем
# @pytest.fixture(scope="function")
# def level3_analyzer(thresholds_config):
#     """Создает экземпляр Level3Analyzer."""
#     return Level3Analyzer(thresholds=thresholds_config.get("level3", {}))


@pytest.fixture(scope="function")
def level4_analyzer(thresholds_config):
    """Создает экземпляр Level4TrackingAnalyzer."""
    return Level4TrackingAnalyzer(thresholds=thresholds_config.get("level4", {}))


@pytest.fixture(scope="function")
def level5_analyzer(thresholds_config):
    """Создает экземпляр Level5BallisticAnalyzer."""
    return Level5BallisticAnalyzer(thresholds=thresholds_config.get("level5", {}))


@pytest.fixture(scope="function")
def level6_analyzer(thresholds_config):
    """Создает экземпляр Level6AttackReadinessAnalyzer."""
    return Level6AttackReadinessAnalyzer(thresholds=thresholds_config.get("level6", {}))


# ============================================================================
# Фикстуры для тестовых сценариев
# ============================================================================

@pytest.fixture(scope="function")
def normal_operation_data(mock_generator):
    """Генерирует данные для нормальной работы стабилизатора."""
    df = mock_generator.generate_comprehensive_data(
        duration_sec=2.0,  # 200 samples at 100 Hz
        sample_rate_hz=100.0,
        scenario="normal"
    )
    return df.to_dict('records')


@pytest.fixture(scope="function")
def error_operation_data(mock_generator):
    """Генерирует данные с ошибками для тестирования диагностики."""
    df = mock_generator.generate_comprehensive_data(
        duration_sec=2.0,
        sample_rate_hz=100.0,
        scenario="combined"  # combined includes errors
    )
    return df.to_dict('records')


@pytest.fixture(scope="function")
def extreme_operation_data(mock_generator):
    """Генерирует данные для экстремальных условий работы."""
    df = mock_generator.generate_comprehensive_data(
        duration_sec=1.5,
        sample_rate_hz=100.0,
        scenario="combined"  # combined includes multiple error types
    )
    return df.to_dict('records')


# ============================================================================
# Вспомогательные функции
# ============================================================================

def pytest_configure(config):
    """Конфигурация pytest при запуске."""
    # Регистрируем пользовательские маркеры
    config.addinivalue_line(
        "markers", "unit: Модульные тесты отдельных компонентов"
    )
    config.addinivalue_line(
        "markers", "integration: Интеграционные тесты взаимодействия компонентов"
    )
    config.addinivalue_line(
        "markers", "gui: GUI тесты (требуют установленного Qt)"
    )
    config.addinivalue_line(
        "markers", "system: Системные тесты полного рабочего процесса"
    )
    config.addinivalue_line(
        "markers", "slow: Медленные тесты (требуют значительного времени выполнения)"
    )
    
    # Настраиваем логирование
    import logging
    logging.basicConfig(
        level=logging.WARNING,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
    )


def pytest_collection_modifyitems(config, items):
    """Модифицирует коллекцию тестов при сборе."""
    # Пропускаем GUI тесты, если не установлен Qt
    try:
        import PyQt5
        has_qt = True
    except ImportError:
        has_qt = False
    
    if not has_qt:
        skip_gui = pytest.mark.skip(reason="Требуется PyQt5 для GUI тестов")
        for item in items:
            if "gui" in item.keywords:
                item.add_marker(skip_gui)


def pytest_addoption(parser):
    """Добавляет пользовательские опции командной строки."""
    parser.addoption(
        "--run-slow",
        action="store_true",
        default=False,
        help="Запускать медленные тесты"
    )
    parser.addoption(
        "--run-gui",
        action="store_true",
        default=False,
        help="Запускать GUI тесты"
    )
    parser.addoption(
        "--real-data",
        action="store_true",
        default=False,
        help="Использовать реальные данные для тестов"
    )


def pytest_runtest_setup(item):
    """Настройка перед запуском теста."""
    # Пропускаем медленные тесты, если не указана опция --run-slow
    if "slow" in item.keywords and not item.config.getoption("--run-slow"):
        pytest.skip("Требуется опция --run-slow для запуска медленных тестов")
    
    # Пропускаем GUI тесты, если не указана опция --run-gui
    if "gui" in item.keywords and not item.config.getoption("--run-gui"):
        pytest.skip("Требуется опция --run-gui для запуска GUI тестов")


# ============================================================================
# Фикстуры для тестов производительности
# ============================================================================

@pytest.fixture(scope="function")
def performance_data_large(mock_generator):
    """Генерирует большой набор данных для тестов производительности."""
    df = mock_generator.generate_comprehensive_data(
        duration_sec=100.0,  # 10000 samples at 100 Hz
        sample_rate_hz=100.0,
        scenario="normal"
    )
    return df.to_dict('records')


@pytest.fixture(scope="function")
def performance_data_huge(mock_generator):
    """Генерирует очень большой набор данных для нагрузочного тестирования."""
    df = mock_generator.generate_comprehensive_data(
        duration_sec=500.0,  # 50000 samples at 100 Hz
        sample_rate_hz=100.0,
        scenario="combined"
    )
    return df.to_dict('records')


# ============================================================================
# Фикстуры для тестов совместимости
# ============================================================================

@pytest.fixture(scope="session")
def supported_file_formats():
    """Возвращает список поддерживаемых форматов файлов."""
    return ['.csv', '.json', '.log', '.bin', '.tlog']


@pytest.fixture(scope="function")
def sample_file_formats(temp_dir, mock_generator):
    """Создает тестовые файлы разных форматов."""
    df = mock_generator.generate_comprehensive_data(
        duration_sec=0.5,  # 50 samples at 100 Hz
        sample_rate_hz=100.0,
        scenario="normal"
    )
    
    files = {}
    
    # CSV
    csv_path = temp_dir / "test.csv"
    df.to_csv(csv_path, index=False)
    files['csv'] = str(csv_path)
    
    # JSON
    json_path = temp_dir / "test.json"
    df.to_json(json_path, orient='records')
    files['json'] = str(json_path)
    
    # Log (текстовый)
    log_path = temp_dir / "test.log"
    with open(log_path, 'w') as f:
        for i, row in df.iterrows():
            f.write(f"{row['timestamp']:.3f} | Roll: {row['roll']:.3f} | Pitch: {row['pitch']:.3f}\n")
    files['log'] = str(log_path)
    
    return files