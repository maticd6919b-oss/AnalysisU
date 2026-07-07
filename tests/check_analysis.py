#!/usr/bin/env python3
"""
Проверка анализа данных - почему анализаторы не возвращают уровни.
"""

import sys
import os
import pandas as pd
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

def check_analysis():
    """Проверка анализа данных."""
    print("=" * 80)
    print("ПРОВЕРКА АНАЛИЗА ДАННЫХ")
    print("=" * 80)
    
    # Загружаем данные
    from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
    
    klin_log_path = "test_logs/full_test_logset/gimbal_bak_2.bin"
    messages_xml_path = "test_logs/custom_log/messages.xml"
    
    adapter = KlinLogAdapter(messages_xml_path=messages_xml_path)
    df_raw = adapter.load(klin_log_path)
    df_standard = adapter.transform_to_standard_format()
    
    print(f"Загружено записей: {len(df_standard)}")
    print(f"Поля: {list(df_standard.columns)}")
    
    # Проверяем наличие необходимых полей для анализа
    required_fields = {
        'L1': ['actual_roll', 'actual_pitch', 'actual_yaw'],
        'L2': ['epsilon_raw_yaw', 'epsilon_raw_pitch', 'pwm_roll', 'pwm_pitch', 'pwm_yaw'],
        'L4': ['target_x', 'target_y', 'target_detected'],
        'L5': ['frame_roll', 'frame_pitch', 'frame_yaw'],
        'L6': ['pid_proportional', 'pid_integral', 'pid_derivative']
    }
    
    print("\nПРОВЕРКА НАЛИЧИЯ ПОЛЕЙ:")
    available_fields = set(df_standard.columns)
    
    for level, fields in required_fields.items():
        missing = [f for f in fields if f not in available_fields]
        if missing:
            print(f"  • {level}: отсутствуют поля {missing}")
        else:
            print(f"  • {level}: все поля присутствуют")
    
    # Проверяем данные на NaN
    print("\nПРОВЕРКА ДАННЫХ НА NaN:")
    nan_counts = df_standard.isna().sum()
    nan_fields = nan_counts[nan_counts > 0]
    
    if len(nan_fields) > 0:
        print(f"  • Поля с NaN значениями: {len(nan_fields)}")
        for field, count in nan_fields.head(10).items():
            print(f"    - {field}: {count} NaN ({count/len(df_standard)*100:.1f}%)")
    else:
        print("  • NaN значений не обнаружено")
    
    # Проверяем статистику данных
    print("\nСТАТИСТИКА ДАННЫХ:")
    numeric_cols = df_standard.select_dtypes(include=[np.number]).columns
    for col in numeric_cols[:10]:  # Первые 10 числовых колонок
        if col in df_standard.columns:
            print(f"  • {col}: min={df_standard[col].min():.3f}, max={df_standard[col].max():.3f}, mean={df_standard[col].mean():.3f}")
    
    # Проверяем работу анализаторов по отдельности
    print("\nПРОВЕРКА АНАЛИЗАТОРОВ:")
    
    # L1 Анализатор
    try:
        from gimbal_analyze.analysis.level1 import Level1Analyzer
        analyzer_l1 = Level1Analyzer()
        result_l1 = analyzer_l1.analyze(df_standard)
        print(f"  • L1 Анализатор: {'успешно' if result_l1 else 'не удалось'}")
        if result_l1:
            print(f"    - Уровень: {result_l1.level}")
            print(f"    - Скор: {result_l1.score:.2%}")
            print(f"    - Метрики: {len(result_l1.metrics)}")
    except Exception as e:
        print(f"  • L1 Анализатор: ошибка - {e}")
    
    # L2 Анализатор
    try:
        from gimbal_analyze.analysis.level2 import Level2ControlAnalyzer
        analyzer_l2 = Level2ControlAnalyzer()
        result_l2 = analyzer_l2.analyze(df_standard)
        print(f"  • L2 Анализатор: {'успешно' if result_l2 else 'не удалось'}")
        if result_l2:
            print(f"    - Уровень: {result_l2.level}")
            print(f"    - Скор: {result_l2.score:.2%}")
    except Exception as e:
        print(f"  • L2 Анализатор: ошибка - {e}")
    
    # L4 Анализатор
    try:
        from gimbal_analyze.analysis.level4 import Level4TrackingAnalyzer
        analyzer_l4 = Level4TrackingAnalyzer()
        result_l4 = analyzer_l4.analyze(df_standard)
        print(f"  • L4 Анализатор: {'успешно' if result_l4 else 'не удалось'}")
        if result_l4:
            print(f"    - Уровень: {result_l4.level}")
            print(f"    - Скор: {result_l4.score:.2%}")
    except Exception as e:
        print(f"  • L4 Анализатор: ошибка - {e}")
    
    # L5 Анализатор
    try:
        from gimbal_analyze.analysis.level5 import Level5BallisticAnalyzer
        analyzer_l5 = Level5BallisticAnalyzer()
        result_l5 = analyzer_l5.analyze(df_standard)
        print(f"  • L5 Анализатор: {'успешно' if result_l5 else 'не удалось'}")
        if result_l5:
            print(f"    - Уровень: {result_l5.level}")
            print(f"    - Скор: {result_l5.score:.2%}")
    except Exception as e:
        print(f"  • L5 Анализатор: ошибка - {e}")
    
    # L6 Анализатор
    try:
        from gimbal_analyze.analysis.level6 import Level6AttackReadinessAnalyzer
        analyzer_l6 = Level6AttackReadinessAnalyzer()
        result_l6 = analyzer_l6.analyze(df_standard)
        print(f"  • L6 Анализатор: {'успешно' if result_l6 else 'не удалось'}")
        if result_l6:
            print(f"    - Уровень: {result_l6.level}")
            print(f"    - Скор: {result_l6.score:.2%}")
    except Exception as e:
        print(f"  • L6 Анализатор: ошибка - {e}")
    
    # Проверка AnalysisIntegrator
    print("\nПРОВЕРКА ANALYSIS INTEGRATOR:")
    try:
        from gimbal_analyze.analysis.integrator import AnalysisIntegrator
        
        integrator = AnalysisIntegrator(paradigm="attack")
        print(f"  • Интегратор создан: {integrator}")
        
        # Проверяем метод analyze_all
        result = integrator.analyze_all(df_standard)
        print(f"  • analyze_all: {'успешно' if result else 'не удалось'}")
        
        if result:
            print(f"    - Уровней: {len(result.levels)}")
            print(f"    - Общий скор: {result.overall_score:.2%}")
            
            for level_result in result.levels:
                print(f"    • Уровень {level_result.level}: скор={level_result.score:.2%}, метрик={len(level_result.metrics)}")
        else:
            print("    - Результат None")
            
    except Exception as e:
        print(f"  • Ошибка AnalysisIntegrator: {e}")
        import traceback
        traceback.print_exc()
    
    print("\n" + "=" * 80)
    print("ПРОВЕРКА ЗАВЕРШЕНА")
    print("=" * 80)

if __name__ == "__main__":
    check_analysis()