#!/usr/bin/env python3
"""
Тестирование интегратора анализаторов.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.data.mock_generator import MockDataGenerator


def test_integrator():
    """Тестирование интегратора анализаторов."""
    print("=== Тестирование AnalysisIntegrator ===")
    
    # Генерируем тестовые данные
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(
        duration_sec=5.0,
        sample_rate_hz=100.0,
        scenario="normal"
    )
    
    print(f"Сгенерировано {len(df)} записей")
    print(f"Колонки: {list(df.columns)}")
    
    # Тестируем парадигму сопровождения
    print("\n--- Парадигма сопровождения (tracking) ---")
    integrator_tracking = AnalysisIntegrator(paradigm="tracking")
    result_tracking = integrator_tracking.analyze_all(df)
    
    print(f"Общий скор: {result_tracking.overall_score:.2%}")
    print(f"Готовность к атаке: {result_tracking.attack_readiness}")
    print(f"Количество уровней: {len(result_tracking.levels)}")
    
    for level in result_tracking.levels:
        print(f"  Уровень {level.level}: {level.name} - {level.overall_score:.2%} ({'ПРОЙДЕНО' if level.passed else 'НЕ ПРОЙДЕНО'})")
    
    # Тестируем парадигму атаки
    print("\n--- Парадигма атаки (attack) ---")
    integrator_attack = AnalysisIntegrator(paradigm="attack")
    result_attack = integrator_attack.analyze_all(df)
    
    print(f"Общий скор: {result_attack.overall_score:.2%}")
    print(f"Готовность к атаке: {result_attack.attack_readiness}")
    
    # Проверяем, что парадигма атаки имеет более строгие требования
    assert result_attack.overall_score <= result_tracking.overall_score, \
        f"Парадигма атаки должна иметь более низкий скор: {result_attack.overall_score} > {result_tracking.overall_score}"
    
    # Генерируем отчёт
    print("\n--- Генерация отчёта ---")
    report = integrator_attack.generate_comprehensive_report(result_attack)
    
    # Проверяем, что отчёт содержит ключевые разделы
    assert "ИТОГОВЫЙ ОТЧЁТ" in report
    assert "РЕКОМЕНДАЦИИ" in report
    assert "РЕКОМЕНДАЦИИ" in report
    
    print("Отчёт сгенерирован успешно")
    print(f"Длина отчёта: {len(report)} символов")
    
    # Экспорт результатов
    print("\n--- Экспорт результатов ---")
    
    # В формате JSON
    json_data = integrator_attack.export_results(result_attack, format="json")
    assert "overall_score" in json_data
    assert "levels" in json_data
    print(f"JSON данные: {len(json_data['levels'])} уровней")
    
    # В формате DataFrame
    df_results = integrator_attack.export_results(result_attack, format="dataframe")
    print(f"DataFrame: {len(df_results)} строк, {len(df_results.columns)} колонок")
    
    # Тестируем граничные случаи
    print("\n--- Граничные случаи ---")
    
    # Пустые данные
    df_empty = pd.DataFrame()
    try:
        result_empty = integrator_attack.analyze_all(df_empty)
        print(f"Пустые данные: обработано, уровней: {len(result_empty.levels)}")
    except Exception as e:
        print(f"Пустые данные: ошибка - {e}")
    
    # Минимальные данные
    df_min = pd.DataFrame({
        'timestamp': [0.0, 0.1, 0.2],
        'epsilon_raw': [0.1, 0.2, 0.15],
        'epsilon_filtered': [0.05, 0.15, 0.1]
    })
    try:
        result_min = integrator_attack.analyze_all(df_min)
        print(f"Минимальные данные: обработано, общий скор: {result_min.overall_score:.2%}")
    except Exception as e:
        print(f"Минимальные данные: ошибка - {e}")
    
    print("\n✅ Все тесты интегратора пройдены успешно!")
    return True


def test_different_scenarios():
    """Тестирование разных сценариев."""
    print("\n=== Тестирование разных сценариев ===")
    
    generator = MockDataGenerator(seed=42)
    scenarios = ['normal', 'vibration', 'saturation', 'tracking_loss', 'combined']
    
    for scenario in scenarios:
        print(f"\nСценарий: {scenario}")
        df = generator.generate_comprehensive_data(
            duration_sec=3.0,
            scenario=scenario
        )
        
        integrator = AnalysisIntegrator(paradigm="attack")
        result = integrator.analyze_all(df)
        
        print(f"  Общий скор: {result.overall_score:.2%}")
        print(f"  Готовность к атаке: {result.attack_readiness}")
        
        # Проверяем, что анализ не падает
        assert isinstance(result.overall_score, float)
        assert isinstance(result.attack_readiness, bool)
    
    print("\n✅ Тестирование сценариев завершено")


def main():
    """Основная функция тестирования."""
    print("Тестирование интегратора анализаторов")
    print("=" * 60)
    
    try:
        test_integrator()
        test_different_scenarios()
        
        print("\n" + "=" * 60)
        print("✅ Все тесты интегратора пройдены успешно!")
        
    except Exception as e:
        print(f"\n❌ Ошибка при тестировании: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())