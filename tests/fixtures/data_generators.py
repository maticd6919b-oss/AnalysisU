"""
Утилиты для генерации тестовых данных.
"""

import numpy as np
import pandas as pd
from datetime import datetime, timedelta
from pathlib import Path
import json
import csv
import tempfile


# ============================================================================
# Базовые генераторы сигналов
# ============================================================================

class SignalGenerator:
    """Базовый класс для генерации сигналов."""
    
    def __init__(self, sample_rate=100, duration=10):
        """
        Инициализация генератора.
        
        Args:
            sample_rate: Частота дискретизации (Гц)
            duration: Длительность сигнала (секунды)
        """
        self.sample_rate = sample_rate
        self.duration = duration
        self.num_samples = int(sample_rate * duration)
        self.time = np.arange(self.num_samples) / sample_rate
    
    def sine_wave(self, frequency, amplitude, phase=0):
        """Генерирует синусоидальный сигнал."""
        return amplitude * np.sin(2 * np.pi * frequency * self.time + phase)
    
    def cosine_wave(self, frequency, amplitude, phase=0):
        """Генерирует косинусоидальный сигнал."""
        return amplitude * np.cos(2 * np.pi * frequency * self.time + phase)
    
    def square_wave(self, frequency, amplitude, duty_cycle=0.5):
        """Генерирует прямоугольный сигнал."""
        period = 1.0 / frequency
        t_mod = np.mod(self.time, period)
        return np.where(t_mod < period * duty_cycle, amplitude, -amplitude)
    
    def triangle_wave(self, frequency, amplitude):
        """Генерирует треугольный сигнал."""
        period = 1.0 / frequency
        t_mod = np.mod(self.time, period)
        return 2 * amplitude / period * np.abs(t_mod - period/2) - amplitude
    
    def sawtooth_wave(self, frequency, amplitude):
        """Генерирует пилообразный сигнал."""
        period = 1.0 / frequency
        t_mod = np.mod(self.time, period)
        return 2 * amplitude / period * t_mod - amplitude
    
    def white_noise(self, amplitude):
        """Генерирует белый шум."""
        return np.random.normal(0, amplitude, self.num_samples)
    
    def pink_noise(self, amplitude):
        """Генерирует розовый шум (1/f)."""
        white = np.random.normal(0, 1, self.num_samples)
        fft = np.fft.rfft(white)
        freq = np.fft.rfftfreq(self.num_samples, 1/self.sample_rate)
        freq[0] = 1  # Избегаем деления на ноль
        fft /= np.sqrt(freq)
        pink = np.fft.irfft(fft, n=self.num_samples)
        return amplitude * pink / np.std(pink)
    
    def brownian_noise(self, amplitude):
        """Генерирует броуновский шум (1/f²)."""
        white = np.random.normal(0, 1, self.num_samples)
        brown = np.cumsum(white)
        return amplitude * brown / np.std(brown)
    
    def chirp_signal(self, f0, f1, amplitude):
        """Генерирует линейный чирп-сигнал."""
        t = self.time
        k = (f1 - f0) / self.duration
        phase = 2 * np.pi * (f0 * t + 0.5 * k * t**2)
        return amplitude * np.sin(phase)
    
    def impulse(self, position, amplitude):
        """Генерирует импульс в указанной позиции."""
        signal = np.zeros(self.num_samples)
        idx = int(position * self.sample_rate)
        if 0 <= idx < self.num_samples:
            signal[idx] = amplitude
        return signal
    
    def step(self, position, initial_value, final_value):
        """Генерирует ступенчатый сигнал."""
        signal = np.full(self.num_samples, initial_value)
        idx = int(position * self.sample_rate)
        if 0 <= idx < self.num_samples:
            signal[idx:] = final_value
        return signal
    
    def ramp(self, start_value, end_value):
        """Генерирует линейно нарастающий сигнал."""
        return np.linspace(start_value, end_value, self.num_samples)
    
    def combine_signals(self, signals, weights=None):
        """Комбинирует несколько сигналов."""
        if weights is None:
            weights = np.ones(len(signals))
        combined = np.zeros(self.num_samples)
        for signal, weight in zip(signals, weights):
            combined += weight * signal
        return combined


# ============================================================================
# Генераторы данных для стабилизатора
# ============================================================================

class GimbalDataGenerator(SignalGenerator):
    """Генератор данных для стабилизатора."""
    
    def __init__(self, sample_rate=100, duration=10):
        super().__init__(sample_rate, duration)
        self.base_time = datetime.now().timestamp()
    
    def generate_normal_operation(self):
        """Генерирует данные для нормальной работы."""
        # Основные углы
        roll = self.sine_wave(0.5, 5.0) + self.white_noise(0.1)
        pitch = self.sine_wave(0.3, 3.0, np.pi/4) + self.white_noise(0.1)
        yaw = self.sine_wave(0.2, 2.0, np.pi/2) + self.white_noise(0.1)
        
        # Скорости (производные)
        roll_rate = np.gradient(roll) * self.sample_rate
        pitch_rate = np.gradient(pitch) * self.sample_rate
        yaw_rate = np.gradient(yaw) * self.sample_rate
        
        # Ускорения (вторые производные)
        roll_accel = np.gradient(roll_rate) * self.sample_rate
        pitch_accel = np.gradient(pitch_rate) * self.sample_rate
        yaw_accel = np.gradient(yaw_rate) * self.sample_rate
        
        # Целевые значения (с небольшой задержкой)
        roll_target = self.sine_wave(0.5, 5.0, -0.05)
        pitch_target = self.sine_wave(0.3, 3.0, np.pi/4 - 0.05)
        yaw_target = self.sine_wave(0.2, 2.0, np.pi/2 - 0.05)
        
        # Ошибки
        roll_error = roll_target - roll
        pitch_error = pitch_target - pitch
        yaw_error = yaw_target - yaw
        
        # Токи двигателей (пропорциональны ошибкам + шум)
        motor_current_roll = 0.5 * roll_error + self.white_noise(0.05)
        motor_current_pitch = 0.5 * pitch_error + self.white_noise(0.05)
        motor_current_yaw = 0.5 * yaw_error + self.white_noise(0.05)
        
        # Температура и напряжение
        temperature = 25.0 + 5.0 * self.sine_wave(0.01, 1.0)
        voltage = 12.0 + 0.5 * self.sine_wave(0.02, 1.0)
        
        # Статус (всегда нормальный)
        status = np.ones(self.num_samples)
        
        # Временные метки
        timestamps = self.base_time + self.time
        
        return {
            'timestamp': timestamps,
            'roll': roll,
            'pitch': pitch,
            'yaw': yaw,
            'roll_rate': roll_rate,
            'pitch_rate': pitch_rate,
            'yaw_rate': yaw_rate,
            'roll_accel': roll_accel,
            'pitch_accel': pitch_accel,
            'yaw_accel': yaw_accel,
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
    
    def generate_with_errors(self, error_types=None, error_probability=0.1):
        """
        Генерирует данные с ошибками.
        
        Args:
            error_types: Список типов ошибок
            error_probability: Вероятность возникновения ошибки
        """
        if error_types is None:
            error_types = ['sensor_drift', 'motor_stall', 'communication_loss', 'vibration']
        
        data = self.generate_normal_operation()
        
        # Применяем ошибки
        for error_type in error_types:
            if error_type == 'sensor_drift':
                self._apply_sensor_drift(data, error_probability)
            elif error_type == 'motor_stall':
                self._apply_motor_stall(data, error_probability)
            elif error_type == 'communication_loss':
                self._apply_communication_loss(data, error_probability)
            elif error_type == 'vibration':
                self._apply_vibration(data, error_probability)
            elif error_type == 'calibration_error':
                self._apply_calibration_error(data, error_probability)
            elif error_type == 'temperature_drift':
                self._apply_temperature_drift(data, error_probability)
            elif error_type == 'power_supply_issue':
                self._apply_power_supply_issue(data, error_probability)
        
        return data
    
    def _apply_sensor_drift(self, data, probability):
        """Применяет дрейф датчика."""
        if np.random.random() < probability:
            # Линейный дрейф
            drift_start = np.random.randint(0, self.num_samples // 2)
            drift = np.zeros(self.num_samples)
            drift[drift_start:] = 0.01 * (self.time[drift_start:] - self.time[drift_start])
            
            # Применяем к случайному каналу
            channel = np.random.choice(['roll', 'pitch', 'yaw'])
            data[channel] += drift
            data[f'{channel}_error'] = data[f'{channel}_target'] - data[channel]
    
    def _apply_motor_stall(self, data, probability):
        """Применяет застревание двигателя."""
        if np.random.random() < probability:
            stall_start = np.random.randint(self.num_samples // 3, 2 * self.num_samples // 3)
            stall_duration = np.random.randint(10, 100)  # 0.1-1 секунда
            
            # Увеличиваем ток и ошибку
            channel = np.random.choice(['roll', 'pitch', 'yaw'])
            end_idx = min(stall_start + stall_duration, self.num_samples)
            data[f'motor_current_{channel}'][stall_start:end_idx] *= 3.0
            data[f'{channel}_error'][stall_start:end_idx] *= 2.0
    
    def _apply_communication_loss(self, data, probability):
        """Применяет потерю связи."""
        if np.random.random() < probability:
            loss_start = np.random.randint(self.num_samples // 2, 3 * self.num_samples // 4)
            loss_duration = np.random.randint(20, 200)  # 0.2-2 секунды
            
            # Устанавливаем статус в 0 (ошибка)
            end_idx = min(loss_start + loss_duration, self.num_samples)
            data['status'][loss_start:end_idx] = 0
            
            # Добавляем шум в данные
            for channel in ['roll', 'pitch', 'yaw', 'roll_rate', 'pitch_rate', 'yaw_rate']:
                data[channel][loss_start:end_idx] = 0
    
    def _apply_vibration(self, data, probability):
        """Применяет вибрацию."""
        if np.random.random() < probability:
            vib_start = np.random.randint(self.num_samples // 4, 3 * self.num_samples // 4)
            vib_duration = np.random.randint(50, 500)  # 0.5-5 секунд
            
            # Высокочастотный шум
            end_idx = min(vib_start + vib_duration, self.num_samples)
            vibration = self.white_noise(0.5)[:end_idx-vib_start]
            
            for channel in ['roll', 'pitch', 'yaw']:
                data[channel][vib_start:end_idx] += vibration
    
    def _apply_calibration_error(self, data, probability):
        """Применяет ошибку калибровки."""
        if np.random.random() < probability:
            # Постоянное смещение
            offset = np.random.uniform(-2.0, 2.0)
            channel = np.random.choice(['roll', 'pitch', 'yaw'])
            data[channel] += offset
            data[f'{channel}_error'] = data[f'{channel}_target'] - data[channel]
    
    def _apply_temperature_drift(self, data, probability):
        """Применяет температурный дрейф."""
        if np.random.random() < probability:
            # Экспоненциальный рост температуры
            drift = 10.0 * (1 - np.exp(-self.time / 5.0))
            data['temperature'] += drift
    
    def _apply_power_supply_issue(self, data, probability):
        """Применяет проблемы с питанием."""
        if np.random.random() < probability:
            # Падение напряжения с пульсациями
            voltage_drop = 2.0 * self.square_wave(10.0, 1.0)
            data['voltage'] -= voltage_drop
    
    def to_dataframe(self, data_dict):
        """Преобразует словарь данных в DataFrame."""
        return pd.DataFrame(data_dict)
    
    def to_csv(self, data_dict, file_path):
        """Сохраняет данные в CSV файл."""
        df = self.to_dataframe(data_dict)
        df.to_csv(file_path, index=False)
        return file_path
    
    def to_json(self, data_dict, file_path):
        """Сохраняет данные в JSON файл."""
        # Конвертируем массивы numpy в списки
        json_data = {}
        for key, value in data_dict.items():
            if isinstance(value, np.ndarray):
                json_data[key] = value.tolist()
            else:
                json_data[key] = value
        
        with open(file_path, 'w') as f:
            json.dump(json_data, f, indent=2)
        
        return file_path


# ============================================================================
# Фабрика тестовых данных
# ============================================================================

class TestDataFactory:
    """Фабрика для создания различных типов тестовых данных."""
    
    @staticmethod
    def create_small_dataset(num_samples=100):
        """Создает небольшой набор данных для быстрых тестов."""
        generator = GimbalDataGenerator(sample_rate=10, duration=num_samples/10)
        return generator.generate_normal_operation()
    
    @staticmethod
    def create_medium_dataset(num_samples=1000):
        """Создает средний набор данных для стандартных тестов."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        return generator.generate_normal_operation()
    
    @staticmethod
    def create_large_dataset(num_samples=10000):
        """Создает большой набор данных для нагрузочных тестов."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        return generator.generate_normal_operation()
    
    @staticmethod
    def create_error_dataset(error_types=None, num_samples=1000):
        """Создает набор данных с ошибками."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        return generator.generate_with_errors(error_types, error_probability=0.2)
    
    @staticmethod
    def create_extreme_dataset(num_samples=5000):
        """Создает набор данных для экстремальных условий."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        data = generator.generate_normal_operation()
        
        # Увеличиваем амплитуды
        for channel in ['roll', 'pitch', 'yaw']:
            data[channel] *= 3.0
            data[f'{channel}_rate'] *= 2.0
        
        # Добавляем множественные ошибки
        error_data = generator.generate_with_errors(
            error_types=['sensor_drift', 'motor_stall', 'vibration', 'power_supply_issue'],
            error_probability=0.3
        )
        
        # Комбинируем
        for key in data.keys():
            if key in error_data:
                data[key] = 0.7 * data[key] + 0.3 * error_data[key]
        
        return data
    
    @staticmethod
    def create_performance_dataset(num_samples=50000):
        """Создает очень большой набор данных для тестов производительности."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        return generator.generate_normal_operation()
    
    @staticmethod
    def create_realistic_dataset(num_samples=2000):
        """Создает реалистичный набор данных, имитирующий реальную работу."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        
        # Комбинируем нормальную работу с редкими ошибками
        normal_data = generator.generate_normal_operation()
        error_data = generator.generate_with_errors(
            error_types=['sensor_drift', 'vibration'],
            error_probability=0.05
        )
        
        # Плавно смешиваем
        for key in normal_data.keys():
            if key in error_data:
                # Добавляем небольшую долю ошибок
                normal_data[key] = 0.95 * normal_data[key] + 0.05 * error_data[key]
        
        return normal_data
    
    @staticmethod
    def create_dataset_for_level(level, num_samples=1000):
        """Создает набор данных, оптимизированный для тестирования конкретного уровня."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        
        if level == 1:
            # Для L1: четкие ошибки стабилизации
            data = generator.generate_normal_operation()
            # Добавляем ступенчатые изменения
            data['roll'][500:700] += 10.0
            data['pitch'][300:400] -= 8.0
            
        elif level == 2:
            # Для L2: резонансные частоты
            data = generator.generate_normal_operation()
            # Добавляем резонанс на 2 Гц
            resonance = generator.sine_wave(2.0, 3.0)
            data['roll'] += resonance
            data['pitch'] += 0.5 * resonance
            
        elif level == 3:
            # Для L3: корреляционные зависимости
            data = generator.generate_normal_operation()
            # Создаем сильную корреляцию между каналами
            data['pitch'] = 0.8 * data['roll'] + 0.2 * data['pitch']
            data['yaw'] = 0.6 * data['roll'] + 0.4 * data['yaw']
            
        elif level == 4:
            # Для L4: фазовые сдвиги
            data = generator.generate_normal_operation()
            # Добавляем фазовый сдвиг между target и actual
            phase_shift = np.pi/6  # 30 градусов
            data['roll_target'] = generator.sine_wave(0.5, 5.0, phase_shift)
            data['pitch_target'] = generator.sine_wave(0.3, 3.0, np.pi/4 + phase_shift)
            
        elif level == 5:
            # Для L5: адаптивные изменения
            data = generator.generate_normal_operation()
            # Меняем параметры системы во времени
            time_factor = generator.time / generator.duration
            data['roll'] *= (1 + 0.5 * time_factor)
            data['pitch'] *= (1 - 0.3 * time_factor)
            
        elif level == 6:
            # Для L6: комплексные ошибки для диагностики
            data = generator.generate_with_errors(
                error_types=['sensor_drift', 'motor_stall', 'communication_loss', 'vibration'],
                error_probability=0.15
            )
            
        else:
            data = generator.generate_normal_operation()
        
        return data


# ============================================================================
# Утилиты для работы с файлами
# ============================================================================

class FileGenerator:
    """Генератор тестовых файлов разных форматов."""
    
    @staticmethod
    def create_csv_file(file_path, num_samples=1000, include_header=True):
        """Создает CSV файл с тестовыми данными."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        data = generator.generate_normal_operation()
        df = pd.DataFrame(data)
        
        df.to_csv(file_path, index=False, header=include_header)
        return file_path
    
    @staticmethod
    def create_json_file(file_path, num_samples=1000):
        """Создает JSON файл с тестовыми данными."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        data = generator.generate_normal_operation()
        
        # Конвертируем numpy arrays в списки
        json_data = {}
        for key, value in data.items():
            if isinstance(value, np.ndarray):
                json_data[key] = value.tolist()
            else:
                json_data[key] = value
        
        with open(file_path, 'w') as f:
            json.dump(json_data, f, indent=2)
        
        return file_path
    
    @staticmethod
    def create_log_file(file_path, num_samples=1000, format='simple'):
        """Создает лог-файл с тестовыми данными."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        data = generator.generate_normal_operation()
        
        with open(file_path, 'w') as f:
            if format == 'simple':
                # Простой текстовый формат
                for i in range(min(100, num_samples)):  # Ограничиваем размер
                    timestamp = data['timestamp'][i]
                    roll = data['roll'][i]
                    pitch = data['pitch'][i]
                    yaw = data['yaw'][i]
                    f.write(f"{timestamp:.3f} | Roll: {roll:.3f} | Pitch: {pitch:.3f} | Yaw: {yaw:.3f}\n")
            elif format == 'detailed':
                # Подробный формат с заголовком
                f.write("# Gimbal Status Log\n")
                f.write("# Time, Roll, Pitch, Yaw, RollRate, PitchRate, YawRate, Status\n")
                for i in range(min(200, num_samples)):
                    values = [data[field][i] for field in
                             ['timestamp', 'roll', 'pitch', 'yaw',
                              'roll_rate', 'pitch_rate', 'yaw_rate', 'status']]
                    line = ", ".join(f"{v:.3f}" if isinstance(v, float) else str(v) for v in values)
                    f.write(line + "\n")
        
        return file_path
    
    @staticmethod
    def create_binary_file(file_path, num_samples=1000):
        """Создает бинарный файл с тестовыми данными (упрощенный формат)."""
        generator = GimbalDataGenerator(sample_rate=100, duration=num_samples/100)
        data = generator.generate_normal_operation()
        
        # Сохраняем как numpy binary
        np.savez_compressed(
            file_path,
            timestamp=data['timestamp'],
            roll=data['roll'],
            pitch=data['pitch'],
            yaw=data['yaw'],
            roll_rate=data['roll_rate'],
            pitch_rate=data['pitch_rate'],
            yaw_rate=data['yaw_rate']
        )
        
        return file_path


# ============================================================================
# Экспортируемые утилиты
# ============================================================================

# Экземпляры генераторов для удобного использования
signal_gen = SignalGenerator()
gimbal_gen = GimbalDataGenerator()
data_factory = TestDataFactory()
file_gen = FileGenerator()

# Предопределенные наборы данных (ленивая загрузка)
def get_small_test_data():
    """Возвращает небольшой набор тестовых данных."""
    return TestDataFactory.create_small_dataset(100)

def get_medium_test_data():
    """Возвращает средний набор тестовых данных."""
    return TestDataFactory.create_medium_dataset(1000)

def get_large_test_data():
    """Возвращает большой набор тестовых данных."""
    return TestDataFactory.create_large_dataset(10000)

def get_error_test_data():
    """Возвращает набор данных с ошибками."""
    return TestDataFactory.create_error_dataset(num_samples=1000)

def get_extreme_test_data():
    """Возвращает набор данных для экстремальных условий."""
    return TestDataFactory.create_extreme_dataset(5000)

def get_level_test_data(level):
    """Возвращает набор данных для тестирования конкретного уровня."""
    return TestDataFactory.create_dataset_for_level(level, 1000)