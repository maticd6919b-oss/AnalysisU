#!/usr/bin/env python3
"""
Тестирование синхронизации данных Klin Logger.
Загружает несколько файлов .bin и интегрирует их с помощью DataIntegrator.
"""
import sys
import os
import pandas as pd
import logging

# Добавляем путь к проекту
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator, integrate_multiple_logs
from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_single_adapter():
    """Тестирование загрузки одного файла Klin Logger."""
    print("=" * 80)
    print("ТЕСТИРОВАНИЕ АДАПТЕРА KlinLoggerAdapter")
    print("=" * 80)
    
    # Путь к файлу gimbal.bin (скопирован в test_logs/custom_logger_logs)
    klin_logger_dir = "test_logs/custom_logger_logs"
    gimbal_file = os.path.join(klin_logger_dir, "gimbal.bin")
    
    if not os.path.exists(gimbal_file):
        print(f"Файл не найден: {gimbal_file}")
        return
    
    print(f"Загрузка файла: {gimbal_file}")
    
    try:
        adapter = DataAdapterFactory.create_adapter(gimbal_file)
        print(f"Создан адаптер: {adapter.__class__.__name__}")
        
        df = adapter.load(gimbal_file)
        print(f"Загружено записей: {len(df)}")
        print(f"Колонки: {list(df.columns)}")
        
        if len(df) > 0:
            print("\nПервые 5 записей:")
            print(df.head())
            
            # Проверка временных меток
            if 'timestamp' in df.columns:
                print(f"\nДиапазон времени: {df['timestamp'].min():.3f} - {df['timestamp'].max():.3f} сек")
                print(f"Длительность: {df['timestamp'].max() - df['timestamp'].min():.3f} сек")
                if df['timestamp'].max() > df['timestamp'].min():
                    print(f"Частота дискретизации (приблизительно): {len(df) / (df['timestamp'].max() - df['timestamp'].min()):.1f} Гц")
        
        return df
        
    except Exception as e:
        print(f"Ошибка загрузки файла: {e}")
        import traceback
        traceback.print_exc()
        return None

def test_multiple_files():
    """Тестирование интеграции нескольких файлов Klin Logger."""
    print("\n" + "=" * 80)
    print("ТЕСТИРОВАНИЕ ИНТЕГРАЦИИ НЕСКОЛЬКИХ ФАЙЛОВ Klin Logger")
    print("=" * 80)
    
    klin_logger_dir = "test_logs/custom_logger_logs"
    
    # Определяем файлы для интеграции
    filepaths = {
        'gimbal': os.path.join(klin_logger_dir, "gimbal.bin"),
        'tracking': os.path.join(klin_logger_dir, "tracking.bin"),
        # Можно добавить другие файлы
        # 'frames': os.path.join(klin_logger_dir, "frames.bin"),
    }
    
    # Проверяем существование файлов
    for name, path in filepaths.items():
        if not os.path.exists(path):
            print(f"Файл {name} не найден: {path}")
            return
    
    print(f"Интеграция файлов: {list(filepaths.keys())}")
    
    try:
        # Используем функцию integrate_multiple_logs
        unified_df = integrate_multiple_logs(
            filepaths,
            time_alignment_method="intersection",
            target_frequency=10.0
        )
        
        print(f"\nРезультат интеграции:")
        print(f"  Записей: {len(unified_df)}")
        print(f"  Полей: {len(unified_df.columns)}")
        
        if len(unified_df) > 0:
            print(f"\nПервые 5 записей объединённого DataFrame:")
            print(unified_df.head())
            
            print(f"\nДоступные поля после маппинга:")
            for col in unified_df.columns:
                non_null = unified_df[col].notna().sum()
                total = len(unified_df)
                percentage = (non_null / total * 100) if total > 0 else 0
                print(f"  {col}: {non_null}/{total} заполнено ({percentage:.1f}%)")
            
            # Анализ качества данных
            from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator
            integrator = DataIntegrator()
            quality = integrator.analyze_data_quality(unified_df)
            
            print(f"\nАнализ качества данных:")
            print(f"  Всего записей: {quality.get('total_records', 0)}")
            print(f"  Всего полей: {quality.get('total_fields', 0)}")
            
            completeness = quality.get('data_completeness', {})
            if completeness:
                print(f"  Полнота данных: {completeness.get('completeness_rate', 0)*100:.1f}%")
            
            # Визуализация временных рядов (опционально)
            try:
                import matplotlib.pyplot as plt
                
                # Выбираем несколько полей для визуализации
                plot_fields = []
                for field in ['actual_yaw', 'actual_pitch', 'target_x', 'target_y']:
                    if field in unified_df.columns and unified_df[field].notna().sum() > 0:
                        plot_fields.append(field)
                
                if plot_fields and 'timestamp' in unified_df.columns:
                    fig, axes = plt.subplots(len(plot_fields), 1, figsize=(12, 3*len(plot_fields)))
                    if len(plot_fields) == 1:
                        axes = [axes]
                    
                    for i, field in enumerate(plot_fields):
                        axes[i].plot(unified_df['timestamp'], unified_df[field], label=field)
                        axes[i].set_ylabel(field)
                        axes[i].grid(True, alpha=0.3)
                        axes[i].legend()
                    
                    axes[-1].set_xlabel('Время (сек)')
                    plt.suptitle('Синхронизированные данные Klin Logger')
                    plt.tight_layout()
                    plt.savefig('klin_logger_sync_plot.png', dpi=150)
                    print(f"\nГрафик сохранён в klin_logger_sync_plot.png")
                    plt.close()
                    
            except ImportError:
                print("Matplotlib не установлен, пропускаем визуализацию")
        
        return unified_df
        
    except Exception as e:
        print(f"Ошибка интеграции: {e}")
        import traceback
        traceback.print_exc()
        return None

def test_field_mapping():
    """Тестирование маппинга полей Klin Logger."""
    print("\n" + "=" * 80)
    print("ТЕСТИРОВАНИЕ МАППИНГА ПОЛЕЙ Klin Logger")
    print("=" * 80)
    
    from gimbal_analyze.data.synchronization.field_mapper import FieldMapper
    
    # Загружаем данные через адаптер
    klin_logger_dir = "test_logs/custom_logger_logs"
    gimbal_file = os.path.join(klin_logger_dir, "gimbal.bin")
    
    if not os.path.exists(gimbal_file):
        print(f"Файл не найден: {gimbal_file}")
        return
    
    adapter = DataAdapterFactory.create_adapter(gimbal_file)
    df = adapter.load(gimbal_file)
    
    if df.empty:
        print("Не удалось загрузить данные")
        return
    
    print(f"Исходные поля ({len(df.columns)}): {list(df.columns)}")
    
    # Создаём маппер
    mapper = FieldMapper()
    
    # Определяем тип источника
    source_type = mapper.detect_source_type(list(df.columns))
    print(f"Определённый тип источника: {source_type}")
    
    # Маппим поля
    mapped_df = mapper.map_fields(df)
    print(f"Стандартные поля после маппинга ({len(mapped_df.columns)}): {list(mapped_df.columns)}")
    
    # Получаем доступные категории полей
    categories = mapper.get_available_standard_fields(df)
    print("\nКатегории полей:")
    for category, fields in categories.items():
        if fields:
            print(f"  {category}: {len(fields)} полей")
            if len(fields) <= 10:
                print(f"    {', '.join(fields)}")

def main():
    """Основная функция тестирования."""
    print("ТЕСТИРОВАНИЕ СИНХРОНИЗАЦИИ ДАННЫХ Klin Logger")
    print("=" * 80)
    
    # Тест 1: Загрузка одного файла
    df_gimbal = test_single_adapter()
    
    # Тест 2: Маппинг полей
    test_field_mapping()
    
    # Тест 3: Интеграция нескольких файлов
    unified_df = test_multiple_files()
    
    print("\n" + "=" * 80)
    print("ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")
    print("=" * 80)
    
    if unified_df is not None and not unified_df.empty:
        print(f"✅ Синхронизация данных Klin Logger успешно выполнена")
        print(f"   Результат: {len(unified_df)} записей, {len(unified_df.columns)} полей")
        return True
    else:
        print(f"⚠️  Синхронизация данных не удалась")
        return False

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)