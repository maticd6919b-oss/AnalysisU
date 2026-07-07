#!/usr/bin/env python3
"""
Проверка подготовки данных (внутренних переменных) для расчёта метрик.
Загружает лог KlinLog, интегрирует через DataIntegrator и проверяет наличие
стандартных полей, необходимых для анализа уровней L1-L6.
"""
import sys
import pandas as pd
import numpy as np
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator

def main():
    print("=" * 80)
    print("ПРОВЕРКА ПОДГОТОВКИ ДАННЫХ ДЛЯ РАСЧЁТА МЕТРИК")
    print("=" * 80)
    
    # Пути к данным
    messages_xml = "test_logs/custom_log/messages.xml"
    gimbal_bin = "test_logs/custom_log/gimbal.bin"
    
    if not Path(messages_xml).exists():
        print(f"❌ Файл messages.xml не найден: {messages_xml}")
        return
    if not Path(gimbal_bin).exists():
        print(f"❌ Файл gimbal.bin не найден: {gimbal_bin}")
        return
    
    print(f"📂 Загрузка данных KlinLog:")
    print(f"   messages.xml: {messages_xml}")
    print(f"   gimbal.bin: {gimbal_bin}")
    
    # Загрузка через адаптер
    adapter = KlinLogAdapter(messages_xml_path=messages_xml)
    df_raw = adapter.load(gimbal_bin)
    
    print(f"✅ Загружено {len(df_raw)} записей, {len(df_raw.columns)} полей")
    print(f"   Первые поля: {list(df_raw.columns)[:10]}...")
    
    # Проверка временных меток
    time_col = None
    for col in df_raw.columns:
        if 'time' in col.lower() or 'timestamp' in col.lower():
            time_col = col
            break
    if time_col:
        print(f"   Временная колонка: {time_col}")
        print(f"   Диапазон значений: {df_raw[time_col].min()} - {df_raw[time_col].max()}")
    
    # Интеграция через DataIntegrator
    print("\n🔧 Интеграция данных через DataIntegrator...")
    integrator = DataIntegrator(
        time_alignment_method="intersection",
        target_frequency=10.0,
        interpolation_method="linear"
    )
    
    # Используем заданное опорное время (пример: 2025-08-01 12:10:00 UTC)
    # Это время должно быть получено из конфигурации или синхронизации с другими логами
    # Для теста используем автоматическое определение
    source_reference_times = None  # Можно задать, например: {'klin_log': 1743588600.0}
    
    unified_df = integrator.integrate_sources(
        dataframes={'klin_log': df_raw},
        source_reference_times=source_reference_times
    )
    
    print(f"✅ Интеграция завершена:")
    print(f"   Объединённых записей: {len(unified_df)}")
    print(f"   Стандартных полей: {len(unified_df.columns)}")
    
    if len(unified_df) == 0:
        print("❌ Нет данных после интеграции")
        return
    
    # Проверка наличия ключевых стандартных полей
    print("\n🔍 ПРОВЕРКА НАЛИЧИЯ СТАНДАРТНЫХ ПОЛЕЙ:")
    print("-" * 40)
    
    # Список ожидаемых стандартных полей (из документации accurate_variable_mapping_v3.md)
    expected_fields = [
        'timestamp',
        'roll_angle', 'pitch_angle', 'yaw_angle',
        'roll_rate', 'pitch_rate', 'yaw_rate',
        'roll_accel', 'pitch_accel', 'yaw_accel',
        'roll_target', 'pitch_target', 'yaw_target',
        'roll_error', 'pitch_error', 'yaw_error',
        'roll_control', 'pitch_control', 'yaw_control',
        'tracker_offset_x', 'tracker_offset_y',
        'attack_state', 'tracking_state',
        'imu_temperature', 'voltage',
        'pid_p', 'pid_i', 'pid_d',
        'filtered_roll', 'filtered_pitch', 'filtered_yaw'
    ]
    
    available_fields = list(unified_df.columns)
    missing_fields = []
    present_fields = []
    
    for field in expected_fields:
        if field in available_fields:
            present_fields.append(field)
        else:
            missing_fields.append(field)
    
    print(f"✅ Присутствуют ({len(present_fields)}):")
    for field in present_fields[:15]:  # Покажем первые 15
        non_null = unified_df[field].notna().sum()
        total = len(unified_df)
        coverage = non_null / total * 100 if total > 0 else 0
        print(f"   {field}: {non_null}/{total} ({coverage:.1f}%)")
    if len(present_fields) > 15:
        print(f"   ... и ещё {len(present_fields) - 15} полей")
    
    if missing_fields:
        print(f"\n⚠️  Отсутствуют ({len(missing_fields)}):")
        for field in missing_fields[:15]:
            print(f"   {field}")
        if len(missing_fields) > 15:
            print(f"   ... и ещё {len(missing_fields) - 15} полей")
    
    # Проверка качества данных
    print("\n📊 КАЧЕСТВО ДАННЫХ:")
    print("-" * 40)
    
    # Процент заполненности
    total_cells = len(unified_df) * (len(unified_df.columns) - 1)  # исключаем timestamp
    non_null_cells = 0
    for col in unified_df.columns:
        if col == 'timestamp':
            continue
        non_null_cells += unified_df[col].notna().sum()
    
    completeness = non_null_cells / total_cells * 100 if total_cells > 0 else 0
    print(f"   Полнота данных: {completeness:.1f}% ({non_null_cells}/{total_cells} ячеек)")
    
    # Временной диапазон
    if 'timestamp' in unified_df.columns:
        t_min = unified_df['timestamp'].min()
        t_max = unified_df['timestamp'].max()
        duration = t_max - t_min
        print(f"   Временной диапазон: {t_min:.1f} - {t_max:.1f} сек")
        print(f"   Длительность: {duration:.1f} сек")
        if duration > 0:
            freq = len(unified_df) / duration
            print(f"   Средняя частота: {freq:.1f} Гц")
    
    # Проверка пригодности для анализа уровней
    print("\n🎯 ПРИГОДНОСТЬ ДЛЯ АНАЛИЗА УРОВНЕЙ:")
    print("-" * 40)
    
    # Уровень L1 (САУ) требует: углы, ошибки, управляющие сигналы
    l1_required = ['roll_angle', 'pitch_angle', 'yaw_angle', 
                   'roll_error', 'pitch_error', 'yaw_error',
                   'roll_control', 'pitch_control', 'yaw_control']
    l1_missing = [f for f in l1_required if f not in available_fields]
    if not l1_missing:
        print("✅ Уровень L1 (САУ): все необходимые поля присутствуют")
    else:
        print(f"⚠️  Уровень L1 (САУ): отсутствуют поля: {', '.join(l1_missing)}")
    
    # Уровень L2 (ПИД) требует: коэффициенты ПИД, ошибки, производные
    l2_required = ['pid_p', 'pid_i', 'pid_d', 'roll_error', 'pitch_error', 'yaw_error']
    l2_missing = [f for f in l2_required if f not in available_fields]
    if not l2_missing:
        print("✅ Уровень L2 (ПИД): все необходимые поля присутствуют")
    else:
        print(f"⚠️  Уровень L2 (ПИД): отсутствуют поля: {', '.join(l2_missing)}")
    
    # Уровень L3 (трекинг) требует: смещения трекера, состояние трекинга
    l3_required = ['tracker_offset_x', 'tracker_offset_y', 'tracking_state']
    l3_missing = [f for f in l3_required if f not in available_fields]
    if not l3_missing:
        print("✅ Уровень L3 (трекинг): все необходимые поля присутствуют")
    else:
        print(f"⚠️  Уровень L3 (трекинг): отсутствуют поля: {', '.join(l3_missing)}")
    
    # Уровень L4 (атака) требует: состояние атаки
    l4_required = ['attack_state']
    l4_missing = [f for f in l4_required if f not in available_fields]
    if not l4_missing:
        print("✅ Уровень L4 (атака): все необходимые поля присутствуют")
    else:
        print(f"⚠️  Уровень L4 (атака): отсутствуют поля: {', '.join(l4_missing)}")
    
    # Генерация отчёта интеграции
    print("\n📋 ОТЧЁТ ИНТЕГРАЦИИ:")
    print("-" * 40)
    report = integrator.get_integration_report()
    # Выведем только первые 30 строк отчёта
    report_lines = report.split('\n')
    for line in report_lines[:30]:
        print(line)
    
    print("\n" + "=" * 80)
    print("ПРОВЕРКА ЗАВЕРШЕНА")
    print("=" * 80)

if __name__ == "__main__":
    main()