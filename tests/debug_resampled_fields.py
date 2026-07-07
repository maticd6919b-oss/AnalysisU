#!/usr/bin/env python3
"""
Отладка полей после ресемплинга.
"""
import sys
import os
sys.path.insert(0, '.')

import pandas as pd
import numpy as np
import logging

logging.basicConfig(level=logging.DEBUG)

from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
from gimbal_analyze.data.synchronization.time_normalizer import TimeNormalizer

def test_resampled_fields():
    """Тестирование полей после ресемплинга."""
    print("=== Тестирование полей после ресемплинга ===")
    
    # Загружаем данные через KlinLogAdapter
    messages_xml_path = "test_logs/custom_log/messages.xml"
    bin_log_path = "test_logs/custom_log/gimbal.bin"
    
    adapter = KlinLogAdapter(messages_xml_path=messages_xml_path)
    df = adapter.load(bin_log_path)
    
    print(f"Загружено {len(df)} записей, {len(df.columns)} полей")
    print(f"Первые 10 полей: {list(df.columns)[:10]}")
    
    # Нормализация времени
    time_normalizer = TimeNormalizer()
    normalized_df = time_normalizer.normalize_timestamps(df, target_format="relative")
    print(f"\nПосле нормализации: {len(normalized_df)} записей, {len(normalized_df.columns)} полей")
    
    # Выравнивание временных диапазонов (один источник)
    aligned_dfs = time_normalizer.align_time_ranges({'klin_log': normalized_df}, method="intersection")
    aligned_df = aligned_dfs['klin_log']
    print(f"После выравнивания: {len(aligned_df)} записей, {len(aligned_df.columns)} полей")
    
    # Ресемплинг
    resampled_dfs = time_normalizer.resample_to_common_frequency(
        {'klin_log': aligned_df},
        target_frequency=10.0,
        method="linear"
    )
    resampled_df = resampled_dfs['klin_log']
    print(f"После ресемплинга: {len(resampled_df)} записей, {len(resampled_df.columns)} полей")
    print(f"Поля после ресемплинга: {list(resampled_df.columns)}")
    
    # Проверим, какие поля содержат NaN
    print("\nПоля с количеством не-NaN значений:")
    for col in resampled_df.columns:
        non_null = resampled_df[col].notna().sum()
        total = len(resampled_df)
        if non_null < total:
            print(f"  {col}: {non_null}/{total} ({non_null/total*100:.1f}%)")
    
    # Проверим, есть ли поля, которые исчезли после ресемплинга
    original_fields = set(df.columns)
    resampled_fields = set(resampled_df.columns)
    missing_fields = original_fields - resampled_fields
    print(f"\nПропущенные поля после ресемплинга: {len(missing_fields)}")
    if missing_fields:
        print(f"Примеры: {list(missing_fields)[:10]}")
    
    # Проверим, почему маппинг даёт только 3 поля
    from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3
    mapper = FieldMapperV3()
    
    # Маппинг исходного DataFrame
    mapped_original = mapper.map_fields(df)
    print(f"\nМаппинг исходного DataFrame: {len(mapped_original)} полей")
    print(f"Стандартные поля: {list(mapped_original.columns)}")
    
    # Маппинг ресемплированного DataFrame
    mapped_resampled = mapper.map_fields(resampled_df)
    print(f"\nМаппинг ресемплированного DataFrame: {len(mapped_resampled)} полей")
    print(f"Стандартные поля: {list(mapped_resampled.columns)}")
    
    # Проверим detect_source_type для ресемплированного DataFrame
    source_type = mapper.detect_source_type(list(resampled_df.columns))
    print(f"\nТип источника для ресемплированного DataFrame: {source_type}")
    
    # Проверим, какие поля маппятся
    print("\nМаппинг полей KlinLog:")
    for source_field, target_field in mapper.klin_log_mapping.items():
        if source_field in resampled_df.columns:
            print(f"  {source_field} -> {target_field}")

if __name__ == "__main__":
    test_resampled_fields()