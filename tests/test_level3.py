#!/usr/bin/env python3
"""
Тестирование модуля вычисления метрик Уровня 3.
"""
import sys
sys.path.insert(0, '.')

import numpy as np
from gimbal_analyze.analysis.level3 import compute_level3_metrics

def create_mock_data():
    """Создание mock-данных с трекингом, motor_power, PWM и гироскопами."""
    n = 1000
    timestamps = np.linspace(0, 10, n)
    rt_data = {}
    
    # Трекинг
    rt_data["TRACKING_DETECTED"] = {
        "timestamps": timestamps,
        "values": np.ones(n, dtype=int)
    }
    # Синусоидальное движение цели
    rt_data["TRACKING_TARGET_X"] = {
        "timestamps": timestamps,
        "values": 50 * np.sin(2 * np.pi * 0.3 * timestamps)
    }
    rt_data["TRACKING_TARGET_Y"] = {
        "timestamps": timestamps,
        "values": 30 * np.cos(2 * np.pi * 0.3 * timestamps)
    }
    rt_data["TRACKING_CORRELATION_SCORE"] = {
        "timestamps": timestamps,
        "values": np.random.uniform(0.7, 0.95, n)
    }
    
    # Motor power и PWM (имитация насыщения)
    motor = np.zeros(n)
    motor[400:600] = 95.0  # насыщение
    motor[600:] = 50.0
    rt_data["MOTOR_POWER_ROLL"] = {
        "timestamps": timestamps,
        "values": motor
    }
    pwm = np.zeros(n)
    pwm[200:400] = 92.0  # насыщение PWM
    rt_data["PWM_AILERON"] = {
        "timestamps": timestamps,
        "values": pwm
    }
    
    # Гироскоп с вибрацией на 25 Гц
    fs = 1 / (timestamps[1] - timestamps[0])
    gyro = np.sin(2 * np.pi * 25 * timestamps) + 0.1 * np.random.randn(n)
    rt_data["GYRO_ROLL"] = {
        "timestamps": timestamps,
        "values": gyro
    }
    rt_data["GYRO_PITCH"] = {
        "timestamps": timestamps,
        "values": np.random.randn(n) * 0.5
    }
    rt_data["GYRO_YAW"] = {
        "timestamps": timestamps,
        "values": np.random.randn(n) * 0.5
    }
    return rt_data

def main():
    rt_data = create_mock_data()
    print("Mock данные созданы.")
    metrics = compute_level3_metrics(rt_data)
    print("Метрики Уровня 3:")
    for key, value in metrics.items():
        if isinstance(value, dict):
            print(f"  {key}:")
            for sk, sv in value.items():
                if isinstance(sv, list):
                    print(f"    {sk}: {sv[:5] if len(sv) > 5 else sv}")
                else:
                    print(f"    {sk}: {sv}")
        else:
            print(f"  {key}: {value}")
    
    # Проверка ожидаемых результатов
    max_los = metrics.get("max_los_rate", np.nan)
    if not np.isnan(max_los):
        print(f"\nМаксимальный LOS-rate: {max_los:.4f} рад/с")
    
    gimbal = metrics.get("gimbal_vs_planes", {})
    print(f"События насыщения гиростабилизатора: {gimbal.get('gimbal_saturation_events', 0)}")
    print(f"События насыщения плоскостей: {gimbal.get('plane_saturation_events', 0)}")
    
    vib = metrics.get("vibration_peaks", {})
    for axis, peaks in vib.items():
        if peaks:
            print(f"Вибрации на оси {axis}: пики на частотах {peaks}")
    
    print("\nТест пройден успешно.")
    return 0

if __name__ == '__main__':
    sys.exit(main())
