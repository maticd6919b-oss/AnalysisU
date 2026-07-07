#!/usr/bin/env python3
"""
Тестирование анализа с реальными логами Klin Logger после добавления маппинга полей.
"""
import sys
import os
sys.path.insert(0, '.')

from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
from gimbal_analyze.data.synchronization.field_mapper import FieldMapper
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
import pandas as pd
import logging

logging.basicConfig(level=logging.INFO)

def test_klin_logger_analysis():
    # Путь к реальному логу Klin Logger
    log_path = "test_logs/4 01.08.2025 12-10-48.bin"
    if not os.path.exists(log_path):
        print(f"Файл лога не найден: {log_path}")
        # Используем mock-данные для теста
        from gimbal_analyze.data.mock_generator import MockDataGenerator
        generator = MockDataGenerator(seed=42)
        df = generator.generate_comprehensive_data(duration_sec=5.0)
        print("Используются mock-данные")
    else:
        print(f"Загрузка лога Klin Logger: {log_path}")
        adapter = DataAdapterFactory.create_adapter(log_path)
        df = adapter.load(log_path)
        print(f"Загружено {len(df)} записей")
        print(f"Исходные поля: {list(df.columns)}")
    
    # Применяем маппинг полей
    field_mapper = FieldMapper()
    df_mapped = field_mapper.map_fields(df)
    print(f"После маппинга поля: {list(df_mapped.columns)}")
    
    # Проверяем наличие стандартных полей
    standard_fields = ['epsilon_raw', 'epsilon_filtered', 'actual_yaw', 'target_yaw', 'pwm_yaw']
    for field in standard_fields:
        if field in df_mapped.columns:
            print(f"  {field}: присутствует")
        else:
            print(f"  {field}: отсутствует")
    
    # Запускаем анализ
    print("\nЗапуск комплексного анализа...")
    integrator = AnalysisIntegrator(paradigm="attack")
    try:
        result = integrator.analyze_all(df_mapped)
        print(f"Анализ успешно завершён. Общий скор: {result.overall_score:.2%}")
        print(f"Уровней проанализировано: {len(result.levels)}")
        for level in result.levels:
            print(f"  Уровень {level.level}: {level.name} - {level.overall_score:.2%} ({'Пройден' if level.passed else 'Не пройден'})")
        
        # Проверяем диагностику
        if hasattr(result, 'diagnostic_result') and result.diagnostic_result:
            print(f"Диагностика: найдено {len(result.diagnostic_result.diagnoses)} проблем")
        else:
            print("Диагностика не выполнена или проблем не найдено")
        
        return True
    except Exception as e:
        print(f"Ошибка анализа: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_klin_logger_analysis()
    sys.exit(0 if success else 1)