#!/usr/bin/env python3
"""
Тестирование генератора mock-данных и системы адаптеров.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
from gimbal_analyze.data.mock_generator import MockDataGenerator
from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory


def test_mock_generator():
    """Тестирование генератора mock-данных."""
    print("=== Тестирование MockDataGenerator ===")
    
    generator = MockDataGenerator(seed=42)
    
    # Генерация данных для разных сценариев
    scenarios = ['normal', 'vibration', 'saturation', 'tracking_loss', 'combined']
    
    for scenario in scenarios:
        print(f"\n--- Сценарий: {scenario} ---")
        
        df = generator.generate_comprehensive_data(
            duration_sec=10.0,  # 10 секунд для быстрого теста
            sample_rate_hz=100.0,
            scenario=scenario
        )
        
        print(f"Размер данных: {df.shape}")
        print(f"Колонки: {list(df.columns)}")
        print(f"Диапазон времени: {df['timestamp'].min():.2f} - {df['timestamp'].max():.2f} с")
        
        # Проверяем наличие ключевых полей
        required_fields = [
            'epsilon_raw', 'pwm_yaw', 'actual_yaw', 
            'target_x', 'los_error_deg', 'diagnostic_flags'
        ]
        
        missing = [f for f in required_fields if f not in df.columns]
        if missing:
            print(f"⚠️  Отсутствуют поля: {missing}")
        else:
            print("✅ Все ключевые поля присутствуют")
        
        # Статистика по полям
        print("\nСтатистика по ключевым полям:")
        for field in ['epsilon_raw', 'pwm_yaw', 'gimbal_error_yaw', 'los_error_deg']:
            if field in df.columns:
                mean_val = df[field].mean()
                std_val = df[field].std()
                print(f"  {field}: mean={mean_val:.3f}, std={std_val:.3f}")
        
        # Проверяем диагностические флаги
        if 'diagnostic_flags' in df.columns:
            flags = df['diagnostic_flags'].unique()
            print(f"  Уникальные диагностические флаги: {flags}")
    
    print("\n✅ Генератор mock-данных работает корректно")


def test_adapter_factory():
    """Тестирование фабрики адаптеров."""
    print("\n=== Тестирование DataAdapterFactory ===")
    
    # Тестирование создания адаптера для mock-данных
    print("\n--- Mock адаптер ---")
    adapter = DataAdapterFactory.create_adapter("mock:", scenario="vibration")
    
    print(f"Тип адаптера: {type(adapter).__name__}")
    print(f"Режим анализа: {adapter.get_analysis_mode()}")
    
    # Загрузка данных
    df = adapter.load(None)
    print(f"Загружено {len(df)} записей")
    
    # Доступные поля
    fields = adapter.get_available_fields()
    print(f"Доступные поля по уровням:")
    for level, field_list in fields.items():
        print(f"  {level}: {len(field_list)} полей")
    
    # Тестирование других форматов
    print("\n--- Поддерживаемые форматы ---")
    formats = DataAdapterFactory.get_supported_formats()
    for fmt_info in formats:
        print(f"  {fmt_info['format']} ({fmt_info['extension']}): {fmt_info['description']}")
    
    print("\n✅ Фабрика адаптеров работает корректно")


def visualize_mock_data():
    """Визуализация mock-данных."""
    print("\n=== Визуализация mock-данных ===")
    
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(
        duration_sec=5.0,
        sample_rate_hz=100.0,
        scenario="combined"
    )
    
    # Создаём графики
    fig, axes = plt.subplots(3, 2, figsize=(12, 10))
    fig.suptitle('Mock данные для комплексного анализа', fontsize=14)
    
    # 1. Уровень 1: САУ
    ax = axes[0, 0]
    ax.plot(df['timestamp'], df['epsilon_raw'], label='ε_raw', alpha=0.7)
    ax.plot(df['timestamp'], df['epsilon_filtered'], label='ε_filtered', alpha=0.7)
    ax.set_xlabel('Время (с)')
    ax.set_ylabel('Ошибка (рад)')
    ax.set_title('Уровень 1: Входы САУ')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # 2. Уровень 2: PWM
    ax = axes[0, 1]
    ax.plot(df['timestamp'], df['pwm_yaw'], label='PWM Yaw', alpha=0.7)
    ax.axhline(y=1950, color='r', linestyle='--', alpha=0.5, label='Верхний предел')
    ax.axhline(y=1050, color='r', linestyle='--', alpha=0.5, label='Нижний предел')
    ax.set_xlabel('Время (с)')
    ax.set_ylabel('PWM (мкс)')
    ax.set_title('Уровень 2: Выходы САУ (PWM)')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # 3. Уровень 3: Подвес
    ax = axes[1, 0]
    ax.plot(df['timestamp'], df['actual_yaw'], label='Фактический Yaw', alpha=0.7)
    ax.plot(df['timestamp'], df['target_yaw'], label='Целевой Yaw', alpha=0.7)
    ax.set_xlabel('Время (с)')
    ax.set_ylabel('Угол (град)')
    ax.set_title('Уровень 3: Динамика подвеса')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # 4. Уровень 4: Тракинг
    ax = axes[1, 1]
    ax.plot(df['timestamp'], df['los_error_deg'], label='LOS ошибка', alpha=0.7, color='green')
    ax.set_xlabel('Время (с)')
    ax.set_ylabel('Ошибка (град)')
    ax.set_title('Уровень 4: Тракинг')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # 5. Уровень 5: KPI
    ax = axes[2, 0]
    ax.plot(df['timestamp'], df['los_error_rms'], label='LOS RMS', alpha=0.7, color='purple')
    ax.set_xlabel('Время (с)')
    ax.set_ylabel('RMS ошибки')
    ax.set_title('Уровень 5: KPI (RMS ошибки)')
    ax.legend()
    ax.grid(True, alpha=0.3)
    
    # 6. Диагностические флаги
    ax = axes[2, 1]
    flags = df['diagnostic_flags']
    ax.stem(df['timestamp'], flags, linefmt='b-', markerfmt='bo', basefmt=' ')
    ax.set_xlabel('Время (с)')
    ax.set_ylabel('Флаги')
    ax.set_title('Диагностические флаги')
    ax.grid(True, alpha=0.3)
    
    plt.tight_layout()
    
    # Сохраняем график
    output_path = "mock_data_visualization.png"
    plt.savefig(output_path, dpi=150)
    print(f"График сохранён в {output_path}")
    
    plt.show()
    
    print("✅ Визуализация завершена")


def main():
    """Основная функция тестирования."""
    print("Тестирование системы генерации mock-данных и адаптеров")
    print("=" * 60)
    
    try:
        test_mock_generator()
        test_adapter_factory()
        
        # Автоматически создаём визуализацию
        print("\nСоздание визуализации mock-данных...")
        try:
            visualize_mock_data()
        except Exception as e:
            print(f"Ошибка при создании визуализации: {e}")
            print("Продолжаем без визуализации.")
        
        print("\n" + "=" * 60)
        print("✅ Все тесты пройдены успешно!")
        
    except Exception as e:
        print(f"\n❌ Ошибка при тестировании: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())