"""
Генератор mock-данных для тестирования комплексного анализа.
Создаёт реалистичные данные для всех 5 уровней анализа.
"""
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class MockDataGenerator:
    """Генератор тестовых данных для комплексного анализа."""
    
    def __init__(self, seed: int = 42):
        """
        Инициализация генератора.
        
        Args:
            seed: Seed для случайных чисел
        """
        self.seed = seed
        np.random.seed(seed)
        
    def generate_comprehensive_data(
        self, 
        duration_sec: float = 60.0,
        sample_rate_hz: float = 100.0,
        scenario: str = "normal"
    ) -> pd.DataFrame:
        """
        Генерация комплексных данных для всех 5 уровней.
        
        Args:
            duration_sec: Длительность данных в секундах
            sample_rate_hz: Частота дискретизации (Гц)
            scenario: Сценарий данных
                - 'normal': нормальная работа
                - 'vibration': проблемы с вибрациями
                - 'saturation': насыщение PWM
                - 'tracking_loss': потери тракинга
                - 'combined': комбинированные проблемы
                
        Returns:
            DataFrame с данными для комплексного анализа
        """
        n_samples = int(duration_sec * sample_rate_hz)
        time = np.linspace(0, duration_sec, n_samples)
        
        # Базовые параметры в зависимости от сценария
        params = self._get_scenario_params(scenario)
        
        # Генерация данных для каждого уровня
        data = {}
        
        # 1. Уровень 1: Входы САУ
        data.update(self._generate_sau_data(time, params))
        
        # 2. Уровень 2: Выходы САУ (PWM)
        data.update(self._generate_pwm_data(time, data, params))
        
        # 3. Уровень 3: Динамика самолёта + подвес
        data.update(self._generate_dynamics_data(time, data, params))
        
        # 4. Уровень 4: Тракинг
        data.update(self._generate_tracking_data(time, data, params))
        
        # 5. Уровень 5: KPI (вычисляемые поля)
        data.update(self._generate_kpi_data(time, data, params))
        
        # Создаём DataFrame
        df = pd.DataFrame(data)
        df['timestamp'] = time
        df['tx2_time_us'] = time * 1e6  # Микросекунды
        
        logger.info(f"Сгенерировано {len(df)} samples для сценария '{scenario}'")
        logger.info(f"Поля: {list(df.columns)}")
        
        return df
    
    def _get_scenario_params(self, scenario: str) -> Dict[str, float]:
        """Получение параметров для сценария."""
        base_params = {
            # Уровень 1: САУ
            'epsilon_amplitude': 0.05,  # амплитуда ошибки (рад)
            'epsilon_frequency': 0.5,   # частота ошибки (Гц)
            'kalman_gain': 0.3,         # коэффициент Калмана
            'forcing_strength': 0.8,    # сила форсинга
            'pid_settling_time': 0.15,  # время установления PID (с)
            
            # Уровень 2: PWM
            'pwm_saturation_prob': 0.02,  # вероятность насыщения
            'pwm_jitter_level': 10.0,     # уровень джиттера
            'control_noise': 0.01,        # шум управления
            
            # Уровень 3: Динамика
            'gimbal_error_mean': 0.5,     # средняя ошибка подвеса (град)
            'gimbal_error_std': 0.3,      # СКО ошибки подвеса
            'motor_saturation_prob': 0.03, # вероятность насыщения мотора
            'vibration_level': 2.0,       # уровень вибраций
            'suppression_ratio': 8.0,     # коэффициент подавления
            
            # Уровень 4: Тракинг
            'tracking_loss_prob': 0.01,   # вероятность потери цели
            'correlation_mean': 0.85,     # средняя корреляция
            'los_rate_mean': 3.0,         # средний LOS-rate (град/с)
            'frame_rate': 30.0,           # частота кадров
        }
        
        # Модификации для разных сценариев
        if scenario == "normal":
            return base_params
            
        elif scenario == "vibration":
            params = base_params.copy()
            params['vibration_level'] = 15.0
            params['suppression_ratio'] = 3.0
            params['gimbal_error_mean'] = 1.5
            return params
            
        elif scenario == "saturation":
            params = base_params.copy()
            params['pwm_saturation_prob'] = 0.15
            params['motor_saturation_prob'] = 0.20
            params['gimbal_error_mean'] = 2.5
            return params
            
        elif scenario == "tracking_loss":
            params = base_params.copy()
            params['tracking_loss_prob'] = 0.10
            params['correlation_mean'] = 0.4
            params['los_rate_mean'] = 8.0
            return params
            
        elif scenario == "combined":
            params = base_params.copy()
            params['vibration_level'] = 12.0
            params['suppression_ratio'] = 4.0
            params['pwm_saturation_prob'] = 0.08
            params['tracking_loss_prob'] = 0.05
            params['gimbal_error_mean'] = 2.0
            return params
            
        else:
            logger.warning(f"Неизвестный сценарий '{scenario}'. Используется 'normal'.")
            return base_params
    
    def _generate_sau_data(self, time: np.ndarray, params: Dict) -> Dict[str, np.ndarray]:
        """Генерация данных уровня 1: Входы САУ."""
        n = len(time)
        
        # Базовая ошибка (синусоида + шум)
        epsilon_raw = (
            params['epsilon_amplitude'] * np.sin(2 * np.pi * params['epsilon_frequency'] * time) +
            0.1 * params['epsilon_amplitude'] * np.random.randn(n)
        )
        
        # Фильтрованная ошибка (Калман)
        kalman_gain = params['kalman_gain']
        epsilon_filtered = kalman_gain * epsilon_raw + (1 - kalman_gain) * np.roll(epsilon_raw, 1)
        epsilon_filtered[0] = epsilon_raw[0]
        
        # Производная ошибки
        epsilon_dot = np.gradient(epsilon_filtered, time)
        
        # Yaw speed и форсинг
        yawspeed = 0.5 * np.sin(2 * np.pi * 0.2 * time) + 0.1 * np.random.randn(n)
        delta_yaw_speed = params['forcing_strength'] * epsilon_dot + 0.05 * np.random.randn(n)
        
        return {
            'epsilon_raw': epsilon_raw,
            'epsilon_filtered': epsilon_filtered,
            'epsilon_dot': epsilon_dot,
            'yawspeed': yawspeed,
            'delta_yaw_speed': delta_yaw_speed,
            'control_signal': epsilon_filtered * 1000,  # Упрощённо
        }
    
    def _generate_pwm_data(self, time: np.ndarray, prev_data: Dict, params: Dict) -> Dict[str, np.ndarray]:
        """Генерация данных уровня 2: Выходы САУ (PWM)."""
        n = len(time)
        
        # Базовые значения PWM (1500 - нейтраль, 1000-2000 диапазон)
        pwm_base = 1500.0
        
        # PWM yaw (зависит от ошибки)
        control_signal = prev_data.get('control_signal', np.zeros(n))
        pwm_yaw = pwm_base + 400 * np.tanh(control_signal / 1000)
        
        # PWM aileron и elevator (меньшие изменения)
        pwm_aileron = pwm_base + 200 * np.sin(2 * np.pi * 0.1 * time)
        pwm_elevator = pwm_base + 150 * np.cos(2 * np.pi * 0.15 * time)
        
        # Добавляем насыщение
        saturation_mask = np.random.rand(n) < params['pwm_saturation_prob']
        pwm_yaw[saturation_mask] = np.where(
            pwm_yaw[saturation_mask] > pwm_base,
            1950 + 50 * np.random.randn(np.sum(saturation_mask)),
            1050 + 50 * np.random.randn(np.sum(saturation_mask))
        )
        
        # Добавляем джиттер
        jitter = params['pwm_jitter_level'] * np.random.randn(n)
        pwm_yaw += jitter
        pwm_aileron += 0.5 * jitter
        pwm_elevator += 0.3 * jitter
        
        # Ограничиваем диапазон
        pwm_yaw = np.clip(pwm_yaw, 1000, 2000)
        pwm_aileron = np.clip(pwm_aileron, 1000, 2000)
        pwm_elevator = np.clip(pwm_elevator, 1000, 2000)
        
        return {
            'pwm_yaw': pwm_yaw,
            'pwm_aileron': pwm_aileron,
            'pwm_elevator': pwm_elevator,
        }
    
    def _generate_dynamics_data(self, time: np.ndarray, prev_data: Dict, params: Dict) -> Dict[str, np.ndarray]:
        """Генерация данных уровня 3: Динамика самолёта + подвес."""
        n = len(time)
        
        # Ориентация самолёта
        roll = 5.0 * np.sin(2 * np.pi * 0.05 * time)  # ±5 градусов
        pitch = 3.0 * np.cos(2 * np.pi * 0.08 * time)  # ±3 градуса
        yaw = 10.0 * np.sin(2 * np.pi * 0.03 * time)   # ±10 градусов
        
        # Команды подвесу (немного отстают от ориентации)
        target_yaw = yaw + 2.0 * np.sin(2 * np.pi * 0.1 * time)
        target_roll = roll * 0.5
        target_pitch = pitch * 0.5
        
        # Фактическое положение подвеса (с ошибкой)
        gimbal_error = params['gimbal_error_mean'] + params['gimbal_error_std'] * np.random.randn(n)
        sbgc_actual_yaw = target_yaw + gimbal_error * np.random.randn(n) / 10
        sbgc_actual_roll = target_roll + 0.5 * gimbal_error * np.random.randn(n) / 10
        sbgc_actual_pitch = target_pitch + 0.3 * gimbal_error * np.random.randn(n) / 10
        
        # Мощность моторов
        motor_power_base = 50.0  # 50% в нормальном режиме
        motor_power_pitch = motor_power_base + 20 * np.abs(np.sin(2 * np.pi * 0.2 * time))
        motor_power_roll = motor_power_base + 15 * np.abs(np.cos(2 * np.pi * 0.25 * time))
        
        # Насыщение моторов
        saturation_mask = np.random.rand(n) < params['motor_saturation_prob']
        motor_power_pitch[saturation_mask] = 95 + 5 * np.random.randn(np.sum(saturation_mask))
        motor_power_roll[saturation_mask] = 90 + 10 * np.random.randn(np.sum(saturation_mask))
        
        # Ограничиваем мощность 0-100%
        motor_power_pitch = np.clip(motor_power_pitch, 0, 100)
        motor_power_roll = np.clip(motor_power_roll, 0, 100)
        
        # Данные гироскопов (вибрации)
        vibration_freq = 5.0  # Гц
        gyro_pitch_bgc = params['vibration_level'] * np.sin(2 * np.pi * vibration_freq * time)
        gyro_roll_bgc = 0.8 * params['vibration_level'] * np.cos(2 * np.pi * vibration_freq * time)
        gyry_ap = gyro_pitch_bgc / params['suppression_ratio']  # Подавленные вибрации
        
        # Добавляем шум
        noise_level = 0.1
        gyro_pitch_bgc += noise_level * np.random.randn(n)
        gyro_roll_bgc += noise_level * np.random.randn(n)
        gyry_ap += 0.5 * noise_level * np.random.randn(n)
        
        return {
            'roll': roll,
            'pitch': pitch,
            'yaw': yaw,
            'target_yaw': target_yaw,
            'target_roll': target_roll,
            'target_pitch': target_pitch,
            'sbgc_actual_yaw': sbgc_actual_yaw,
            'sbgc_actual_roll': sbgc_actual_roll,
            'sbgc_actual_pitch': sbgc_actual_pitch,
            'motor_power_pitch': motor_power_pitch,
            'motor_power_roll': motor_power_roll,
            'gyro_pitch_bgc': gyro_pitch_bgc,
            'gyro_roll_bgc': gyro_roll_bgc,
            'gyry_ap': gyry_ap,
            'gimbal_error_yaw': sbgc_actual_yaw - target_yaw,
        }
    
    def _generate_tracking_data(self, time: np.ndarray, prev_data: Dict, params: Dict) -> Dict[str, np.ndarray]:
        """Генерация данных уровня 4: Тракинг."""
        n = len(time)
        
        # Положение цели в кадре (960x540 - центр)
        # Цель движется по сложной траектории
        target_x = 960 + 300 * np.sin(2 * np.pi * 0.05 * time)
        target_y = 540 + 200 * np.cos(2 * np.pi * 0.07 * time)
        
        # Потери цели
        target_detected = np.ones(n, dtype=bool)
        loss_mask = np.random.rand(n) < params['tracking_loss_prob']
        target_detected[loss_mask] = False
        
        # Когда цель не обнаружена, координаты NaN
        target_x[loss_mask] = np.nan
        target_y[loss_mask] = np.nan
        
        # коэффициент корреляции
        correlation_base = params['correlation_mean']
        correlation_score = correlation_base + 0.2 * np.sin(2 * np.pi * 0.1 * time)
        correlation_score = np.clip(correlation_score, 0, 1)
        
        # Ухудшаем корреляцию при потерях
        correlation_score[loss_mask] *= 0.3
        
        # LOS угол и скорость
        los_angle = np.arctan2(target_y - 540, target_x - 960)
        los_rate = np.abs(np.gradient(los_angle, time)) * 180 / np.pi  # град/с
        
        # Добавляем шум к LOS-rate
        los_rate += 0.5 * np.random.randn(n)
        los_rate = np.maximum(los_rate, 0)
        
        # Ошибка LOS (пиксели -> градусы)
        los_error_px = np.sqrt((target_x - 960)**2 + (target_y - 540)**2)
        los_error_deg = los_error_px * (70/1920) * (180/np.pi)  # FOV 70°
        
        return {
            'target_x': target_x,
            'target_y': target_y,
            'target_detected': target_detected,
            'correlation_score': correlation_score,
            'los_angle': los_angle,
            'los_rate': los_rate,
            'los_error_px': los_error_px,
            'los_error_deg': los_error_deg,
        }
    
    def _generate_kpi_data(self, time: np.ndarray, prev_data: Dict, params: Dict) -> Dict[str, np.ndarray]:
        """Генерация вычисляемых полей уровня 5: KPI."""
        n = len(time)
        
        # RMS ошибки (скользящее окно)
        window_size = 100  # 1 секунда при 100 Гц
        
        # LOS error RMS
        los_error_deg = prev_data.get('los_error_deg', np.zeros(n))
        los_error_rms = np.zeros(n)
        for i in range(n):
            start = max(0, i - window_size // 2)
            end = min(n, i + window_size // 2)
            segment = los_error_deg[start:end]
            if len(segment) > 0:
                squared = segment**2
                finite = squared[np.isfinite(squared)]
                los_error_rms[i] = np.sqrt(finite.mean()) if finite.size > 0 else 0.0
            else:
                los_error_rms[i] = 0.0
        
        # Gimbal error RMS
        gimbal_error_yaw = prev_data.get('gimbal_error_yaw', np.zeros(n))
        gimbal_error_rms = np.zeros(n)
        for i in range(n):
            start = max(0, i - window_size // 2)
            end = min(n, i + window_size // 2)
            segment = gimbal_error_yaw[start:end]
            if len(segment) > 0:
                squared = segment**2
                finite = squared[np.isfinite(squared)]
                gimbal_error_rms[i] = np.sqrt(finite.mean()) if finite.size > 0 else 0.0
            else:
                gimbal_error_rms[i] = 0.0
        
        # PWM saturation ratio
        pwm_yaw = prev_data.get('pwm_yaw', np.full(n, 1500.0))
        pwm_saturation = ((pwm_yaw > 1950) | (pwm_yaw < 1050)).astype(float)
        
        # Tracking reliability
        target_detected = prev_data.get('target_detected', np.ones(n, dtype=bool))
        tracking_reliability = np.zeros(n)
        for i in range(n):
            start = max(0, i - window_size)
            end = i + 1
            segment = target_detected[start:end]
            if len(segment) > 0:
                tracking_reliability[i] = np.mean(segment)
            else:
                tracking_reliability[i] = 1.0
        
        # Vibration suppression ratio
        gyro_pitch_bgc = prev_data.get('gyro_pitch_bgc', np.zeros(n))
        gyry_ap = prev_data.get('gyry_ap', np.zeros(n))
        suppression_ratio = np.zeros(n)
        for i in range(n):
            if abs(gyro_pitch_bgc[i]) > 1e-6:
                suppression_ratio[i] = abs(gyro_pitch_bgc[i]) / (abs(gyry_ap[i]) + 1e-6)
            else:
                suppression_ratio[i] = 1.0
        
        # Control effort (интеграл от квадрата управления)
        control_signal = prev_data.get('control_signal', np.zeros(n))
        control_effort = np.zeros(n)
        for i in range(1, n):
            dt = time[i] - time[i-1]
            control_effort[i] = control_effort[i-1] + (control_signal[i]**2) * dt
        
        # Нормализуем control effort
        if n > 0 and control_effort[-1] > 0:
            control_effort = control_effort / control_effort[-1]
        
        # Диагностические флаги
        diagnostic_flags = np.zeros(n, dtype=int)
        
        # Флаг 1: Высокая ошибка LOS (> 2 градуса)
        diagnostic_flags[los_error_deg > 2.0] |= 1
        
        # Флаг 2: Потеря тракинга
        diagnostic_flags[~target_detected] |= 2
        
        # Флаг 3: Насыщение PWM
        diagnostic_flags[pwm_saturation > 0] |= 4
        
        # Флаг 4: Низкое подавление вибраций (< 5)
        diagnostic_flags[suppression_ratio < 5.0] |= 8
        
        # Флаг 5: Высокий LOS-rate (> 10 град/с)
        los_rate = prev_data.get('los_rate', np.zeros(n))
        diagnostic_flags[los_rate > 10.0] |= 16
        
        return {
            'los_error_rms': los_error_rms,
            'gimbal_error_rms': gimbal_error_rms,
            'pwm_saturation_ratio': pwm_saturation,
            'tracking_reliability': tracking_reliability,
            'suppression_ratio': suppression_ratio,
            'control_effort': control_effort,
            'diagnostic_flags': diagnostic_flags,
        }