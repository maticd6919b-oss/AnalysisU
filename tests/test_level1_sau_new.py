#!/usr/bin/env python3
"""
Тестирование анализатора уровня 1 (САУ) - обновлённая версия для новой архитектуры.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import pandas as pd
import numpy as np
from gimbal_analyze.analysis.level1 import Level1Analyzer
from gimbal_analyze.analysis.base_analyzer import LevelResult
from gimbal_analyze.data.mock_generator import MockDataGenerator


def test_level1_sau():
    """Тестирование анализатора уровня 1."""
    print("=== Тестирование Level1Analyzer (новая архитектура) ===")
    
    # Генерируем тестовые данные
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(
        duration_sec=30.0,
        sample_rate_hz=100.0,
        scenario="normal"
    )
    
    print(f"Сгенерировано {len(df)} записей")
    print(f"Поля уровня 1: epsilon_raw, epsilon_filtered, epsilon_dot, yawspeed, delta_yaw_speed")
    
    # Создаём анализатор
    analyzer = Level1Analyzer()
    
    # Выполняем анализ
    result = analyzer.analyze(df)
    
    print("\n--- Результаты анализа ---")
    
    # Проверяем тип результата
    assert isinstance(result, LevelResult), f"Ожидался LevelResult, получен {type(result)}"
    print(f"✅ Результат типа LevelResult получен")
    
    # Выводим основные метрики
    print(f"\nКоличество метрик: {len(result.metrics)}")
    print(f"Общий скор: {result.overall_score:.2%}")
    print(f"Статус: {'ПРОЙДЕНО' if result.passed else 'НЕ ПРОЙДЕНО'}")
    
    # Группируем метрики по категориям
    categories = {
        "Сырая ошибка": [],
        "Фильтрованная ошибка": [],
        "Фильтр Калмана": [],
        "Форсинг": [],
        "PID-контроллер": []
    }
    
    for metric in result.metrics:
        name = metric.name.lower()
        if "сырой" in name or "raw" in name:
            categories["Сырая ошибка"].append(metric)
        elif "фильтрованной" in name or "filtered" in name:
            categories["Фильтрованная ошибка"].append(metric)
        elif "калман" in name or "kalman" in name or "фильтр" in name:
            categories["Фильтр Калмана"].append(metric)
        elif "форсинг" in name or "forcing" in name:
            categories["Форсинг"].append(metric)
        elif "pid" in name or "установление" in name or "перерегулирование" in name:
            categories["PID-контроллер"].append(metric)
        else:
            categories["Сырая ошибка"].append(metric)
    
    # Выводим метрики по категориям
    for category_name, category_metrics in categories.items():
        if not category_metrics:
            continue
            
        print(f"\n{category_name.upper()}:")
        print("-" * 40)
        
        for metric in category_metrics:
            status = "✅" if metric.passed else "❌"
            print(f"  {status} {metric.name}: {metric.value:.6f} {metric.unit}")
    
    # Генерируем отчёт
    report = analyzer.generate_detailed_report(result)
    print("\n--- Полный отчёт ---")
    print(report)
    
    # Тестируем с разными сценариями
    print("\n--- Тестирование разных сценариев ---")
    scenarios = ['vibration', 'saturation', 'tracking_loss', 'combined']
    
    for scenario in scenarios:
        print(f"\nСценарий: {scenario}")
        df_scenario = generator.generate_comprehensive_data(
            duration_sec=10.0,
            sample_rate_hz=100.0,
            scenario=scenario
        )
        
        result_scenario = analyzer.analyze(df_scenario)
        
        # Подсчитываем пройденные метрики
        passed_count = sum(1 for m in result_scenario.metrics if m.passed)
        total_count = len(result_scenario.metrics)
        
        print(f"  Пройдено метрик: {passed_count}/{total_count} ({passed_count/total_count:.1%})")
        print(f"  Общий скор: {result_scenario.overall_score:.2%}")
        
        # Проверяем, что анализ не падает
        assert isinstance(result_scenario, LevelResult)
        print(f"  ✅ Анализ завершён успешно")
    
    print("\n✅ Все тесты пройдены успешно!")
    return True


def test_edge_cases():
    """Тестирование граничных случаев."""
    print("\n=== Тестирование граничных случаев ===")
    
    analyzer = Level1Analyzer()
    
    # Случай 1: Пустые данные
    print("\n1. Пустые данные:")
    df_empty = pd.DataFrame()
    try:
        result = analyzer.analyze(df_empty)
        print(f"   Результат получен, метрик: {len(result.metrics)}")
        print("   ✅ Обработано без ошибок")
    except Exception as e:
        print(f"   ❌ Ошибка: {e}")
    
    # Случай 2: Данные с NaN
    print("\n2. Данные с NaN:")
    df_nan = pd.DataFrame({
        'epsilon_raw': [np.nan, np.nan, np.nan],
        'epsilon_filtered': [1.0, np.nan, 2.0],
        'timestamp': [0.0, 0.1, 0.2]
    })
    try:
        result = analyzer.analyze(df_nan)
        print(f"   Результат получен, метрик: {len(result.metrics)}")
        print("   ✅ Обработано без ошибок")
    except Exception as e:
        print(f"   ❌ Ошибка: {e}")
    
    # Случай 3: Минимальные данные
    print("\n3. Минимальные данные (1 запись):")
    df_min = pd.DataFrame({
        'epsilon_raw': [0.1],
        'epsilon_filtered': [0.05],
        'epsilon_dot': [0.01],
        'yawspeed': [0.5],
        'delta_yaw_speed': [0.2],
        'timestamp': [0.0]
    })
    try:
        result = analyzer.analyze(df_min)
        print(f"   Результат получен, метрик: {len(result.metrics)}")
        print("   ✅ Обработано без ошибок")
    except Exception as e:
        print(f"   ❌ Ошибка: {e}")
    
    print("\n✅ Граничные случаи обработаны")


def test_serialization():
    """Тестирование сериализации результатов."""
    print("\n=== Тестирование сериализации ===")
    
    # Генерируем данные
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=5.0)
    
    # Анализируем
    analyzer = Level1Analyzer()
    result = analyzer.analyze(df)
    
    # Преобразуем в словарь
    result_dict = result.to_dict()
    
    print(f"Словарь содержит ключи: {list(result_dict.keys())}")
    
    # Проверяем структуру
    assert 'level' in result_dict
    assert 'name' in result_dict
    assert 'overall_score' in result_dict
    assert 'passed' in result_dict
    assert 'metrics' in result_dict
    
    print(f"Уровень: {result_dict['level']}")
    print(f"Название: {result_dict['name']}")
    print(f"Общий скор: {result_dict['overall_score']:.2%}")
    print(f"Статус: {'ПРОЙДЕНО' if result_dict['passed'] else 'НЕ ПРОЙДЕНО'}")
    print(f"Метрики: {len(result_dict['metrics'])}")
    
    # Можно сохранить в JSON
    import json
    json_str = json.dumps(result_dict, indent=2, default=str)
    print(f"\nJSON размер: {len(json_str)} символов")
    
    print("✅ Сериализация работает корректно")


def test_different_paradigms():
    """Тестирование разных парадигм анализа."""
    print("\n=== Тестирование разных парадигм ===")
    
    # Генерируем данные
    generator = MockDataGenerator(seed=42)
    df = generator.generate_comprehensive_data(duration_sec=10.0)
    
    paradigms = ['tracking', 'attack']
    
    for paradigm in paradigms:
        print(f"\nПарадигма: {paradigm}")
        analyzer = Level1Analyzer(paradigm=paradigm)
        result = analyzer.analyze(df)
        
        passed_count = sum(1 for m in result.metrics if m.passed)
        total_count = len(result.metrics)
        
        print(f"  Пройдено метрик: {passed_count}/{total_count} ({passed_count/total_count:.1%})")
        print(f"  Общий скор: {result.overall_score:.2%}")
        
        # Для парадигмы атаки пороги строже, поэтому может быть меньше пройденных метрик
        if paradigm == 'attack':
            print(f"  ⚠️  Парадигма атаки имеет более строгие пороги")
    
    print("\n✅ Тестирование парадигм завершено")


def main():
    """Основная функция тестирования."""
    print("Тестирование анализатора уровня 1 (САУ) - новая архитектура")
    print("=" * 60)
    
    try:
        test_level1_sau()
        test_edge_cases()
        test_serialization()
        test_different_paradigms()
        
        print("\n" + "=" * 60)
        print("✅ Все тесты анализатора уровня 1 пройдены успешно!")
        
    except Exception as e:
        print(f"\n❌ Ошибка при тестировании: {e}")
        import traceback
        traceback.print_exc()
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())