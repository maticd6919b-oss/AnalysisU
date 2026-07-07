#!/usr/bin/env python3
"""
Отладка интеграции данных для набора логов.
"""

import sys
import os
import pandas as pd
import numpy as np
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def debug_integration():
    """Отладка интеграции данных."""
    print("=" * 80)
    print("ОТЛАДКА ИНТЕГРАЦИИ ДАННЫХ")
    print("=" * 80)
    
    # Загружаем данные напрямую
    from gimbal_analyze.data.adapters.ardupilot_adapter import ArduPilotAdapter
    from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
    
    # 1. Загрузка ArduPilot BIN
    print("\n1. ЗАГРУЗКА ARDUPILOT BIN")
    ardupilot_adapter = ArduPilotAdapter()
    ardupilot_path = "test_logs/full_test_logset/00000006.BIN"
    df_ardupilot = ardupilot_adapter.load(ardupilot_path)
    
    if df_ardupilot is None or df_ardupilot.empty:
        print("❌ Не удалось загрузить ArduPilot данные")
        return
    
    print(f"   ✅ Загружено записей: {len(df_ardupilot)}")
    print(f"   ✅ Поля: {list(df_ardupilot.columns)[:10]}...")
    
    # 2. Загрузка KlinLog
    print("\n2. ЗАГРУЗКА KLINLOG")
    messages_xml_path = "test_logs/custom_log/messages.xml"
    klin_log_path = "test_logs/full_test_logset/gimbal_bak_2.bin"
    
    klin_adapter = KlinLogAdapter(messages_xml_path=messages_xml_path)
    df_klin = klin_adapter.load(klin_log_path)
    
    if df_klin is None or df_klin.empty:
        print("❌ Не удалось загрузить KlinLog данные")
        return
    
    print(f"   ✅ Загружено записей: {len(df_klin)}")
    print(f"   ✅ Поля: {list(df_klin.columns)[:10]}...")
    
    # 3. Преобразование в стандартный формат
    print("\n3. ПРЕОБРАЗОВАНИЕ В СТАНДАРТНЫЙ ФОРМАТ")
    df_klin_standard = klin_adapter.transform_to_standard_format()
    
    if df_klin_standard is None or df_klin_standard.empty:
        print("❌ Не удалось преобразовать KlinLog в стандартный формат")
        return
    
    print(f"   ✅ Стандартных записей: {len(df_klin_standard)}")
    print(f"   ✅ Стандартные поля: {list(df_klin_standard.columns)}")
    
    # 4. Создание источников для интегратора
    print("\n4. СОЗДАНИЕ ИСТОЧНИКОВ ДЛЯ ИНТЕГРАТОРА")
    sources = {
        'ardupilot': df_ardupilot,
        'klin_log': df_klin_standard
    }
    
    print(f"   ✅ Источники: {list(sources.keys())}")
    for name, df in sources.items():
        print(f"   • {name}: {len(df)} записей, {len(df.columns)} полей")
    
    # 5. Интеграция данных
    print("\n5. ИНТЕГРАЦИЯ ДАННЫХ")
    from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator
    
    integrator = DataIntegrator()
    
    try:
        df_integrated = integrator.integrate_sources(sources)
        
        if df_integrated is None:
            print("❌ Интегратор вернул None")
            return
        
        if df_integrated.empty:
            print("❌ Интегрированный DataFrame пуст")
            print("   Проверка шагов интегратора...")
            
            # Проверяем внутренние шаги
            print("   • Проверка нормализации времени...")
            from gimbal_analyze.data.synchronization.time_normalizer import TimeNormalizer
            normalizer = TimeNormalizer()
            
            for source_name, df in sources.items():
                print(f"     {source_name}: временные метки {df['timestamp'].iloc[0]} - {df['timestamp'].iloc[-1]}")
                df_normalized = normalizer.normalize_timestamps(df.copy())
                print(f"       нормализовано: {df_normalized['timestamp'].iloc[0]} - {df_normalized['timestamp'].iloc[-1]}")
            
            print("   • Проверка маппинга полей...")
            from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3
            mapper = FieldMapperV3()
            
            for source_name, df in sources.items():
                print(f"     {source_name}:")
                source_type = mapper.detect_source_type(df)
                print(f"       тип источника: {source_type}")
                df_mapped = mapper.map_fields(df, source_type)
                print(f"       маппировано полей: {len(df_mapped.columns)}")
                print(f"       поля: {list(df_mapped.columns)[:5]}...")
            
            print("   • Проверка создания унифицированного DataFrame...")
            unified_df = mapper.create_unified_dataframe(sources)
            print(f"       унифицировано записей: {len(unified_df)}")
            print(f"       унифицировано полей: {len(unified_df.columns)}")
            
            if len(unified_df) > 0:
                print("   ✅ Унифицированный DataFrame создан успешно")
                print(f"   • Первые 5 записей:")
                print(unified_df.head())
                print(f"   • Столбцы: {list(unified_df.columns)}")
            else:
                print("   ❌ Унифицированный DataFrame пуст")
                
        else:
            print(f"   ✅ Интегрировано записей: {len(df_integrated)}")
            print(f"   ✅ Интегрировано полей: {len(df_integrated.columns)}")
            print(f"   • Первые 5 записей:")
            print(df_integrated.head())
            print(f"   • Столбцы: {list(df_integrated.columns)}")
            
    except Exception as e:
        print(f"❌ Ошибка при интеграции: {e}")
        import traceback
        traceback.print_exc()
    
    print("\n" + "=" * 80)
    print("ОТЛАДКА ЗАВЕРШЕНА")
    print("=" * 80)

if __name__ == "__main__":
    debug_integration()