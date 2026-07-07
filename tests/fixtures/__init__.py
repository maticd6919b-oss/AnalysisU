"""
Фикстуры и тестовые данные для проекта GimbalAnalyze.

Этот модуль содержит:
- Предопределенные тестовые данные
- Фабрики для создания тестовых объектов
- Утилиты для загрузки и сохранения тестовых данных
"""

import json
import pandas as pd
import numpy as np
from pathlib import Path
from datetime import datetime, timedelta


# ============================================================================
# Константы для тестов
# ============================================================================

TEST_SAMPLE_RATE = 100  # Гц
TEST_DURATION = 10.0    # секунд
TEST_NUM_SAMPLES = int(TEST_SAMPLE_RATE * TEST_DURATION)

# Стандартные имена полей
STANDARD_FIELDS = [
    'timestamp',
    'roll', 'pitch', 'yaw',
    'roll_rate', 'pitch_rate', 'yaw_rate',
    'roll_accel', 'pitch_accel', 'yaw_accel',
    'roll_target', 'pitch_target', 'yaw_target',
    'roll_error', 'pitch_error', 'yaw_error',
    'motor_current_roll', 'motor_current_pitch', 'motor_current_yaw',
    'temperature',
    'voltage',
    'status'
]

# Типы ошибок
ERROR_TYPES = [
    'sensor_drift',
    'motor_stall',
    'communication_loss',
    'vibration',
    'calibration_error',
    'temperature_drift',
    'power_supply_issue'
]


# ============================================================================
# Функции для генерации тестовых данных
# ============================================================================

def generate_sine_wave(frequency, amplitude, phase=0, num_samples=TEST_NUM_SAMPLES, sample_rate=TEST_SAMPLE_RATE):
    """Генерирует синусоидальный сигнал."""
    t = np.arange(num_samples) / sample_rate
    return amplitude * np.sin(2 * np.pi * frequency * t + phase)


def generate_step_signal(step_time, initial_value=0, final_value=1, 
                         num_samples=TEST_NUM_SAMPLES, sample_rate=TEST_SAMPLE_RATE):
    """Генерирует ступенчатый сигнал."""
    t = np.arange(num_samples) / sample_rate
    signal = np.full(num_samples, initial_value)
    step_index = int(step_time * sample_rate)
    if step_index < num_samples:
        signal[step_index:] = final_value
    return signal


def generate_noise(noise_level, num_samples=TEST_NUM_SAMPLES):
    """Генерирует нормальный шум."""
    return np.random.normal(0, noise_level, num_samples)


def create_normal_operation_data(num_samples=TEST_NUM_SAMPLES, sample_rate=TEST_SAMPLE_RATE):
    """Создает данные для нормальной работы стабилизатора."""
    t = np.arange(num_samples) / sample_rate
    
    # Основные сигналы
    roll = 5.0 * np.sin(2 * np.pi * 0.5 * t) + generate_noise(0.1, num_samples)
    pitch = 3.0 * np.sin(2 * np.pi * 0.3 * t + np.pi/4) + generate_noise(0.1, num_samples)
    yaw = 2.0 * np.sin(2 * np.pi * 0.2 * t + np.pi/2) + generate_noise(0.1, num_samples)
    
    # Производные (грубое приближение)
    roll_rate = np.gradient(roll) * sample_rate
    pitch_rate = np.gradient(pitch) * sample_rate
    yaw_rate = np.gradient(yaw) * sample_rate
    
    # Целевые значения (немного отстают)
    roll_target = 5.0 * np.sin(2 * np.pi * 0.5 * (t - 0.05))
    pitch_target = 3.0 * np.sin(2 * np.pi * 0.3 * (t - 0.05) + np.pi/4)
    yaw_target = 2.0 * np.sin(2 * np.pi * 0.2 * (t - 0.05) + np.pi/2)
    
    # Ошибки
    roll_error = roll_target - roll
    pitch_error = pitch_target - pitch
    yaw_error = yaw_target - yaw
    
    # Токи двигателей (пропорциональны ошибкам)
    motor_current_roll = 0.5 * roll_error + generate_noise(0.05, num_samples)
    motor_current_pitch = 0.5 * pitch_error + generate_noise(0.05, num_samples)
    motor_current_yaw = 0.5 * yaw_error + generate_noise(0.05, num_samples)
    
    # Другие параметры
    temperature = 25.0 + 5.0 * np.sin(2 * np.pi * 0.01 * t)
    voltage = 12.0 + 0.5 * np.sin(2 * np.pi * 0.02 * t)
    status = np.full(num_samples, 1)  # Нормальный статус
    
    # Собираем в DataFrame
    data = {
        'timestamp': t + datetime.now().timestamp(),
        'roll': roll,
        'pitch': pitch,
        'yaw': yaw,
        'roll_rate': roll_rate,
        'pitch_rate': pitch_rate,
        'yaw_rate': yaw_rate,
        'roll_accel': np.gradient(roll_rate) * sample_rate,
        'pitch_accel': np.gradient(pitch_rate) * sample_rate,
        'yaw_accel': np.gradient(yaw_rate) * sample_rate,
        'roll_target': roll_target,
        'pitch_target': pitch_target,
        'yaw_target': yaw_target,
        'roll_error': roll_error,
        'pitch_error': pitch_error,
        'yaw_error': yaw_error,
        'motor_current_roll': motor_current_roll,
        'motor_current_pitch': motor_current_pitch,
        'motor_current_yaw': motor_current_yaw,
        'temperature': temperature,
        'voltage': voltage,
        'status': status
    }
    
    return pd.DataFrame(data)


def create_error_operation_data(num_samples=TEST_NUM_SAMPLES, sample_rate=TEST_SAMPLE_RATE):
    """Создает данные с ошибками для тестирования диагностики."""
    df = create_normal_operation_data(num_samples, sample_rate)
    
    # Вводим ошибки
    t = np.arange(num_samples) / sample_rate
    
    # Дрейф датчика (постепенное увеличение ошибки)
    drift_start = int(0.3 * num_samples)
    drift = np.zeros(num_samples)
    drift[drift_start:] = 0.01 * (t[drift_start:] - t[drift_start])
    df['roll'] += drift
    df['roll_error'] = df['roll_target'] - df['roll']
    
    # Застревание двигателя (резкое изменение тока)
    stall_start = int(0.5 * num_samples)
    stall_duration = int(0.1 * num_samples)
    df.loc[stall_start:stall_start+stall_duration, 'motor_current_pitch'] *= 3.0
    
    # Потеря связи (нулевые значения)
    comm_loss_start = int(0.7 * num_samples)
    comm_loss_duration = int(0.05 * num_samples)
    df.loc[comm_loss_start:comm_loss_start+comm_loss_duration, 'status'] = 0
    
    # Вибрация (высокочастотный шум)
    vibration_start = int(0.8 * num_samples)
    vibration = generate_noise(0.5, num_samples - vibration_start)
    df.loc[vibration_start:, 'roll'] += vibration
    df.loc[vibration_start:, 'pitch'] += vibration
    df.loc[vibration_start:, 'yaw'] += vibration
    
    return df


def create_extreme_operation_data(num_samples=TEST_NUM_SAMPLES, sample_rate=TEST_SAMPLE_RATE):
    """Создает данные для экстремальных условий работы."""
    df = create_normal_operation_data(num_samples, sample_rate)
    
    # Увеличиваем амплитуды
    df['roll'] *= 3.0
    df['pitch'] *= 3.0
    df['yaw'] *= 3.0
    
    # Увеличиваем скорости
    df['roll_rate'] *= 2.0
    df['pitch_rate'] *= 2.0
    df['yaw_rate'] *= 2.0
    
    # Добавляем больше шума
    noise_level = 0.3
    for col in ['roll', 'pitch', 'yaw', 'roll_rate', 'pitch_rate', 'yaw_rate']:
        df[col] += generate_noise(noise_level, num_samples)
    
    # Изменяем температуру и напряжение
    df['temperature'] += 20.0  # Перегрев
    df['voltage'] -= 2.0       # Падение напряжения
    
    # Добавляем множественные ошибки
    df = create_error_operation_data(num_samples, sample_rate)
    
    return df


# ============================================================================
# Фабрики для тестовых объектов
# ============================================================================

class TestDataFactory:
    """Фабрика для создания тестовых данных."""
    
    @staticmethod
    def create_dataframe(fields=None, num_samples=100):
        """Создает DataFrame с тестовыми данными."""
        if fields is None:
            fields = STANDARD_FIELDS
        
        data = {}
        t = np.arange(num_samples) / TEST_SAMPLE_RATE
        
        for field in fields:
            if field == 'timestamp':
                data[field] = datetime.now().timestamp() + t
            elif field in ['roll', 'pitch', 'yaw']:
                freq = 0.5 if field == 'roll' else 0.3 if field == 'pitch' else 0.2
                amp = 5.0 if field == 'roll' else 3.0 if field == 'pitch' else 2.0
                data[field] = amp * np.sin(2 * np.pi * freq * t) + generate_noise(0.1, num_samples)
            elif field.endswith('_rate'):
                base_field = field.replace('_rate', '')
                if base_field in data:
                    data[field] = np.gradient(data[base_field]) * TEST_SAMPLE_RATE
                else:
                    data[field] = generate_noise(0.05, num_samples)
            elif field.endswith('_error'):
                base_field = field.replace('_error', '')
                target_field = f"{base_field}_target"
                if base_field in data and target_field in data:
                    data[field] = data[target_field] - data[base_field]
                else:
                    data[field] = generate_noise(0.02, num_samples)
            elif field.startswith('motor_current_'):
                data[field] = 0.1 + 0.05 * np.sin(2 * np.pi * 0.1 * t) + generate_noise(0.01, num_samples)
            elif field == 'temperature':
                data[field] = 25.0 + 2.0 * np.sin(2 * np.pi * 0.01 * t)
            elif field == 'voltage':
                data[field] = 12.0 + 0.2 * np.sin(2 * np.pi * 0.02 * t)
            elif field == 'status':
                data[field] = np.ones(num_samples)
            else:
                data[field] = np.zeros(num_samples)
        
        return pd.DataFrame(data)
    
    @staticmethod
    def create_mock_adapter_data(num_samples=100):
        """Создает данные в формате MockAdapter."""
        df = TestDataFactory.create_dataframe(num_samples=num_samples)
        return df.to_dict('records')
    
    @staticmethod
    def create_csv_data(file_path, num_samples=100):
        """Создает CSV файл с тестовыми данными."""
        df = TestDataFactory.create_dataframe(num_samples=num_samples)
        df.to_csv(file_path, index=False)
        return file_path


# ============================================================================
# Утилиты для работы с фикстурами
# ============================================================================

def load_fixture(fixture_name):
    """Загружает фикстуру из файла."""
    fixture_dir = Path(__file__).parent
    fixture_path = fixture_dir / f"{fixture_name}.json"
    
    if fixture_path.exists():
        with open(fixture_path, 'r') as f:
            return json.load(f)
    else:
        raise FileNotFoundError(f"Фикстура {fixture_name} не найдена")


def save_fixture(fixture_name, data):
    """Сохраняет данные как фикстуру."""
    fixture_dir = Path(__file__).parent
    fixture_path = fixture_dir / f"{fixture_name}.json"
    
    with open(fixture_path, 'w') as f:
        json.dump(data, f, indent=2, default=str)
    
    return fixture_path


def get_expected_results(analyzer_name, level):
    """Возвращает ожидаемые результаты для анализатора."""
    expected_dir = Path(__file__).parent / "expected_results"
    result_file = expected_dir / f"{analyzer_name}_level{level}_expected.json"
    
    if result_file.exists():
        with open(result_file, 'r') as f:
            return json.load(f)
    else:
        # Возвращаем базовые ожидания
        return {
            "status": "success",
            "metrics": {},
            "diagnostics": [],
            "recommendations": []
        }


# ============================================================================
# Предопределенные фикстуры
# ============================================================================

# Экземпляры фабрик
data_factory = TestDataFactory()

# Предопределенные наборы данных
NORMAL_OPERATION_DF = create_normal_operation_data(200)
ERROR_OPERATION_DF = create_error_operation_data(200)
EXTREME_OPERATION_DF = create_extreme_operation_data(200)

# Предопределенные конфигурации
DEFAULT_THRESHOLDS = {
    "level1": {
        "max_angle_error": 5.0,
        "max_rate_error": 10.0,
        "max_accel_error": 20.0,
        "warning_threshold": 0.7,
        "critical_threshold": 0.9
    },
    "level2": {
        "frequency_range": [0.1, 10.0],
        "max_amplitude": 2.0,
        "min_snr": 3.0,
        "resonance_threshold": 0.8
    },
    "level3": {
        "max_correlation_error": 0.3,
        "min_correlation": 0.7,
        "lag_threshold": 0.1
    },
    "level4": {
        "max_phase_error": 30.0,
        "max_gain_error": 3.0,
        "stability_margin": 0.5
    },
    "level5": {
        "adaptation_time": 5.0,
        "max_overshoot": 20.0,
        "settling_time": 2.0
    },
    "level6": {
        "min_confidence": 0.6,
        "max_diagnostic_time": 10.0,
        "severity_thresholds": {
            "low": 0.3,
            "medium": 0.6,
            "high": 0.8
        }
    }
}