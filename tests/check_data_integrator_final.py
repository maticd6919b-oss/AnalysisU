#!/usr/bin/env python3
"""
Проверка корректности работы DataIntegrator с новым форматом логов KlinLog.
"""
import sys
import os
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import logging

logging.basicConfig(level=logging.INFO)

from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator

def test_data_integrator_full():
    """Полная проверка DataIntegrator с KlinLog."""
    print("=== Проверка DataIntegrator с KlinLog ===")
    
    # Загружаем данные через KlinLogAdapter
    messages_xml_path = "test_logs/custom_log/messages.xml"
    bin_log_path = "test_logs/custom_log/gimbal.bin"
    
    adapter = KlinLogAdapter(messages_xml_path=messages_xml_path)
    df = adapter.load(bin_log_path)
    
    print(f"Загружено {len(df)} записей, {len(df.columns)} полей")
    
    # Создаём DataIntegrator
    integrator = DataIntegrator(
        time_alignment_method="intersection",
        target_frequency=10.0,
        interpolation_method="linear"
    )
    
    # Интегрируем один источник
    dataframes = {'klin_log': df}
    unified_df = integrator.integrate_sources(dataframes)
    
    print(f"\nРезультат integrate_sources:")
    print(f"  Записей: {len(unified_df)}")
    print(f"  Полей: {len(unified_df.columns)}")
    print(f"  Пустой? {unified_df.empty}")
    
    if not unified_df.empty:
        print(f"\nДоступные поля:")
        for col in unified_df.columns:
            non_null = unified_df[col].notna().sum()
            total = len(unified_df)
            print(f"  {col}: {non_null}/{total} заполнено ({non_null/total*100:.1f}%)")
        
        print(f"\nПервые 5 записей:")
        print(unified_df.head())
        
        # Проверяем наличие ключевых полей для анализа уровней L1-L6
        required_fields = [
            'timestamp',
            'target_x', 'target_y', 'tracking_status',  # L1
            'error_yaw_filtered', 'error_pitch_filtered',  # L2
            'pid_output_yaw', 'pid_output_pitch',  # L3
            'forcing_sum', 'forcing_prop',  # L4
            'attack_state',  # L6
            'gyro_x', 'gyro_y', 'gyro_z',  # датчики
            'acc_roll', 'acc_pitch', 'acc_yaw',
        ]
        
        print(f"\nПроверка ключевых полей:")
        missing_fields = []
        for field in required_fields:
            if field in unified_df.columns:
                non_null = unified_df[field].notna().sum()
                print(f"  {field}: присутствует ({non_null} не-NaN)")
            else:
                missing_fields.append(field)
                print(f"  {field}: ОТСУТСТВУЕТ")
        
        if missing_fields:
            print(f"\n⚠️  Отсутствуют ключевые поля: {missing_fields}")
        else:
            print(f"\n✅ Все ключевые поля присутствуют")
        
        # Анализ качества данных
        quality = integrator.analyze_data_quality(unified_df)
        print(f"\nАнализ качества данных:")
        print(f"  Всего записей: {quality.get('total_records', 0)}")
        print(f"  Всего полей: {quality.get('total_fields', 0)}")
        completeness = quality.get('data_completeness', {})
        if completeness:
            print(f"  Полнота данных: {completeness.get('completeness_rate', 0)*100:.1f}%")
        
        # Получаем отчёт
        report = integrator.get_integration_report()
        print(f"\nОтчёт об интеграции (первые 30 строк):")
        lines = report.split('\n')
        for line in lines[:30]:
            print(line)
        
        # Проверяем, что данные пригодны для анализа уровней L1-L6
        print(f"\n=== Проверка пригодности данных для анализа уровней L1-L6 ===")
        
        # Уровень L1: Трекинг
        l1_fields = ['target_x', 'target_y', 'tracking_status']
        l1_present = all(f in unified_df.columns for f in l1_fields)
        print(f"Уровень L1 (Трекинг): {'✅' if l1_present else '❌'}")
        
        # Уровень L2: Фильтрация
        l2_fields = ['error_yaw_filtered', 'error_pitch_filtered']
        l2_present = all(f in unified_df.columns for f in l2_fields)
        print(f"Уровень L2 (Фильтрация): {'✅' if l2_present else '❌'}")
        
        # Уровень L3: ПИД-регулятор
        l3_fields = ['pid_output_yaw', 'pid_output_pitch']
        l3_present = all(f in unified_df.columns for f in l3_fields)
        print(f"Уровень L3 (ПИД-регулятор): {'✅' if l3_present else '❌'}")
        
        # Уровень L4: Форсинг
        l4_fields = ['forcing_sum', 'forcing_prop']
        l4_present = all(f in unified_df.columns for f in l4_fields)
        print(f"Уровень L4 (Форсинг): {'✅' if l4_present else '❌'}")
        
        # Уровень L6: Диагностика
        l6_fields = ['attack_state']
        l6_present = all(f in unified_df.columns for f in l6_fields)
        print(f"Уровень L6 (Диагностика): {'✅' if l6_present else '❌'}")
        
        # Датчики
        sensor_fields = ['gyro_x', 'gyro_y', 'gyro_z', 'acc_roll', 'acc_pitch', 'acc_yaw']
        sensor_present = all(f in unified_df.columns for f in sensor_fields)
        print(f"Датчики (IMU): {'✅' if sensor_present else '❌'}")
        
        overall = l1_present and l2_present and l3_present and l4_present and l6_present and sensor_present
        if overall:
            print(f"\n✅ Данные полностью пригодны для комплексного анализа уровней L1-L6!")
        else:
            print(f"\n⚠️  Данные частично пригодны, отсутствуют некоторые поля.")
        
        # Сохраняем результат для дальнейшего использования
        output_path = "test_results/integrated_klin_log.csv"
        os.makedirs(os.path.dirname(output_path), exist_ok=True)
        unified_df.to_csv(output_path, index=False)
        print(f"\nРезультат сохранён в {output_path}")
        
    else:
        print("❌ DataFrame пуст после интеграции!")
        
        # Получаем отчёт для диагностики
        report = integrator.get_integration_report()
        print(f"\nОтчёт об интеграции:")
        print(report)

if __name__ == "__main__":
    test_data_integrator_full()