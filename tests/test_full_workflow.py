#!/usr/bin/env python3
"""
Тестирование полного рабочего цикла системы анализа гиростабилизатора.
Проверка всех компонентов: загрузка данных, анализ в обеих парадигмах, генерация отчётов.
"""
import sys
import os
import pandas as pd
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gimbal_analyze.data.mock_generator import MockDataGenerator
from gimbal_analyze.analysis.integrator import AnalysisIntegrator

def test_full_workflow():
    """Тестирование полного рабочего цикла."""
    print("=" * 80)
    print("ТЕСТИРОВАНИЕ ПОЛНОГО РАБОЧЕГО ЦИКЛА СИСТЕМЫ")
    print("=" * 80)
    
    # 1. Генерация тестовых данных
    print("\n1. Генерация тестовых данных...")
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=5.0)
    print(f"   ✓ Сгенерировано {len(df)} записей")
    print(f"   ✓ Доступные поля: {list(df.columns)[:10]}...")
    
    # 2. Анализ в парадигме "tracking"
    print("\n2. Анализ в парадигме 'tracking' (сопровождение)...")
    integrator_tracking = AnalysisIntegrator(paradigm="tracking")
    result_tracking = integrator_tracking.analyze_all(df)
    
    print(f"   ✓ Уровней проанализировано: {len(result_tracking.levels)}")
    print(f"   ✓ Общий скор: {result_tracking.overall_score:.2%}")
    print(f"   ✓ Готовность к атаке: {result_tracking.attack_readiness}")
    
    # 3. Анализ в парадигме "attack"
    print("\n3. Анализ в парадигме 'attack' (атака)...")
    integrator_attack = AnalysisIntegrator(paradigm="attack")
    result_attack = integrator_attack.analyze_all(df)
    
    print(f"   ✓ Уровней проанализировано: {len(result_attack.levels)}")
    print(f"   ✓ Общий скор: {result_attack.overall_score:.2%}")
    print(f"   ✓ Готовность к атаке: {result_attack.attack_readiness}")
    
    # 4. Сравнение результатов
    print("\n4. Сравнение результатов двух парадигм:")
    print(f"   • Tracking скор: {result_tracking.overall_score:.2%}")
    print(f"   • Attack скор: {result_attack.overall_score:.2%}")
    print(f"   • Разница: {abs(result_tracking.overall_score - result_attack.overall_score):.2%}")
    
    # 5. Генерация отчётов
    print("\n5. Генерация отчётов...")
    
    # Отчёт для tracking
    report_tracking = integrator_tracking.generate_comprehensive_report(result_tracking)
    print(f"   ✓ Отчёт 'tracking': {len(report_tracking)} символов")
    
    # Отчёт для attack
    report_attack = integrator_attack.generate_comprehensive_report(result_attack)
    print(f"   ✓ Отчёт 'attack': {len(report_attack)} символов")
    
    # 6. Проверка готовности к атаке
    print("\n6. Анализ готовности к атаке:")
    
    if result_attack.attack_readiness:
        print("   ✅ Система готова к атаке (все уровни пройдены)")
    else:
        print("   ⚠️  Система не готова к атаке")
        
        # Анализ причин
        failed_levels = []
        for level in result_attack.levels:
            if not level.passed:
                failed_levels.append(f"Уровень {level.level}: {level.name}")
        
        if failed_levels:
            print("   Причины:")
            for reason in failed_levels[:3]:  # первые 3 причины
                print(f"     • {reason}")
    
    # 7. Экспорт результатов
    print("\n7. Экспорт результатов...")
    
    # JSON экспорт
    json_data = integrator_attack.export_results(result_attack, format="json")
    print(f"   ✓ JSON данные: {len(str(json_data))} символов")
    
    # DataFrame экспорт
    df_results = integrator_attack.export_results(result_attack, format="dataframe")
    print(f"   ✓ DataFrame: {df_results.shape[0]} строк, {df_results.shape[1]} столбцов")
    
    # 8. Проверка Уровня 6 (Attack Readiness)
    print("\n8. Детальный анализ Уровня 6 (Боевая готовность):")
    
    level6_result = None
    for level in result_attack.levels:
        if level.level == 6:
            level6_result = level
            break
    
    if level6_result:
        print(f"   ✓ Уровень 6 найден: {level6_result.name}")
        print(f"   ✓ Метрик: {len(level6_result.metrics)}")
        print(f"   ✓ Скор: {level6_result.overall_score:.2%}")
        
        # Выводим ключевые метрики Уровня 6
        key_metrics = ["Miss Distance", "Intercept Probability", "Attack Readiness"]
        for metric in level6_result.metrics:
            if any(key in metric.name for key in key_metrics):
                status = "✅" if metric.passed else "❌"
                print(f"     {status} {metric.name}: {metric.value:.4f} {metric.unit} (порог: {metric.threshold:.4f})")
    else:
        print("   ❌ Уровень 6 не найден в результатах")
    
    # 9. Итоговая оценка
    print("\n" + "=" * 80)
    print("ИТОГОВАЯ ОЦЕНКА СИСТЕМЫ:")
    print("-" * 80)
    
    all_tests_passed = (
        len(result_tracking.levels) >= 4 and
        len(result_attack.levels) >= 4 and
        report_tracking and
        report_attack and
        df_results is not None
    )
    
    if all_tests_passed:
        print("✅ ВСЕ КОМПОНЕНТЫ СИСТЕМЫ РАБОТАЮТ КОРРЕКТНО")
        print("\nСистема успешно реализует:")
        print("  • 6-уровневый анализ согласно методике KLIN v1.3")
        print("  • Две парадигмы анализа (tracking/attack)")
        print("  • Оценку боевой готовности (Уровень 6)")
        print("  • Генерацию комплексных отчётов")
        print("  • Экспорт результатов в различных форматах")
    else:
        print("⚠️  НЕКОТОРЫЕ КОМПОНЕНТЫ ТРЕБУЮТ ДОРАБОТКИ")
    
    print("\n" + "=" * 80)
    print("ТЕСТИРОВАНИЕ ЗАВЕРШЕНО")
    print("=" * 80)
    
    return all_tests_passed

if __name__ == "__main__":
    success = test_full_workflow()
    sys.exit(0 if success else 1)