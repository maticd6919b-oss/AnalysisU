#!/usr/bin/env python3
"""
Отладка проблемы с create_unified_dataframe, возвращающим пустой DataFrame.
"""
import sys
import os
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import logging

logging.basicConfig(level=logging.DEBUG)

from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3
from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator

def test_create_unified_dataframe():
    """Тестирование create_unified_dataframe с одним источником."""
    print("=== Тестирование create_unified_dataframe ===")
    
    # Загружаем данные через KlinLogAdapter
    messages_xml_path = "test_logs/custom_log/messages.xml"
    bin_log_path = "test_logs/custom_log/gimbal.bin"
    
    adapter = KlinLogAdapter(messages_xml_path=messages_xml_path)
    df = adapter.load(bin_log_path)
    
    print(f"Загружено {len(df)} записей, {len(df.columns)} полей")
    print(f"Первые 5 полей: {list(df.columns)[:5]}")
    
    # Создаём FieldMapperV3
    mapper = FieldMapperV3()
    
    # Определяем тип источника
    source_type = mapper.detect_source_type(list(df.columns))
    print(f"Определённый тип источника: {source_type}")
    
    # Маппим поля
    mapped_df = mapper.map_fields(df)
    print(f"После маппинга: {len(mapped_df)} записей, {len(mapped_df.columns)} полей")
    print(f"Стандартные поля: {list(mapped_df.columns)}")
    
    # Тестируем create_unified_dataframe с одним источником
    dataframes = {'klin_log': df}
    unified_df = mapper.create_unified_dataframe(dataframes)
    
    print(f"\nРезультат create_unified_dataframe:")
    print(f"  Записей: {len(unified_df)}")
    print(f"  Полей: {len(unified_df.columns)}")
    print(f"  Пустой? {unified_df.empty}")
    
    if not unified_df.empty:
        print(f"  Доступные поля: {list(unified_df.columns)}")
        print(f"  Первые 3 записи:")
        print(unified_df.head(3))
    else:
        print("  DataFrame пуст!")
        
        # Отладочная информация
        print("\n=== Отладочная информация ===")
        
        # Проверяем priority_order
        priority_order = mapper.config.get_source_priority_order()
        print(f"priority_order из конфигурации: {priority_order}")
        
        # Проверяем mapped_dfs
        mapped_dfs = {}
        for name, df in dataframes.items():
            mapped_df = mapper.map_fields(df)
            mapped_dfs[name] = mapped_df
            print(f"  {name}: {len(df.columns)} -> {len(mapped_df.columns)} полей")
        
        # Проверяем логику в create_unified_dataframe
        print(f"\nКоличество mapped_dfs: {len(mapped_dfs)}")
        print(f"Ключи mapped_dfs: {list(mapped_dfs.keys())}")
        
        # Проверяем, есть ли source_name в priority_order
        for source_name in priority_order:
            if source_name in mapped_dfs:
                print(f"  {source_name} есть в mapped_dfs")
            else:
                print(f"  {source_name} нет в mapped_dfs")
        
        # Проверяем, что unified_df остаётся None
        unified_df_debug = None
        for source_name in priority_order:
            if source_name not in mapped_dfs:
                continue
            df = mapped_dfs[source_name]
            if unified_df_debug is None:
                unified_df_debug = df.copy()
                print(f"  Инициализирован unified_df из {source_name} с {len(df)} записями")
            else:
                print(f"  Объединяем с {source_name}")
        
        if unified_df_debug is None:
            print("  unified_df остался None после цикла")
        else:
            print(f"  unified_df создан с {len(unified_df_debug)} записями")

def test_data_integrator():
    """Тестирование DataIntegrator с одним источником."""
    print("\n=== Тестирование DataIntegrator ===")
    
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
        print(f"  Доступные поля: {list(unified_df.columns)}")
        print(f"  Первые 3 записи:")
        print(unified_df.head(3))
    else:
        print("  DataFrame пуст!")
        
        # Получаем отчёт
        report = integrator.get_integration_report()
        print("\nОтчёт об интеграции:")
        print(report)

if __name__ == "__main__":
    test_create_unified_dataframe()
    test_data_integrator()