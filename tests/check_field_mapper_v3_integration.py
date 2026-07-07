#!/usr/bin/env python3
"""
Проверка интеграции FieldMapperV3 в полном пайплайне анализа.
"""
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator
from gimbal_analyze.analysis.integrator import AnalysisIntegrator

def test_klin_log_pipeline():
    """Тестирование полного пайплайна с логом Klin."""
    print("=" * 80)
    print("ПРОВЕРКА ИНТЕГРАЦИИ FieldMapperV3 В ПОЛНОМ ПАЙПЛАЙНЕ")
    print("=" * 80)
    
    # Путь к тестовому логу
    log_path = "test_logs/custom_log/gimbal.bin"
    
    if not os.path.exists(log_path):
        print(f"❌ Файл лога не найден: {log_path}")
        return False
    
    print(f"📂 Лог: {log_path}")
    
    try:
        # 1. Загрузка данных через KlinLogAdapter
        print("\n1. Загрузка данных через KlinLogAdapter...")
        adapter = KlinLogAdapter()
        df_raw = adapter.load(log_path)
        print(f"   Загружено записей: {len(df_raw)}")
        print(f"   Полей: {len(df_raw.columns)}")
        print(f"   Пример полей: {list(df_raw.columns)[:5]}")
        
        # 2. Маппинг полей через DataIntegrator (который использует FieldMapperV3)
        print("\n2. Маппинг полей через DataIntegrator...")
        integrator = DataIntegrator()
        # DataIntegrator.integrate_sources ожидает словарь {имя: DataFrame}
        # Передадим один источник
        unified_df = integrator.integrate_sources({'klin_log': df_raw})
        print(f"   После интеграции записей: {len(unified_df)}")
        print(f"   Стандартных полей: {len(unified_df.columns)}")
        print(f"   Пример стандартных полей: {list(unified_df.columns)[:10]}")
        
        # 3. Проверка наличия ключевых полей из accurate_variable_mapping_v3
        expected_fields = [
            'epsilon_raw', 'epsilon_filtered', 'epsilon_dot',
            'actual_yaw', 'actual_pitch', 'actual_roll',
            'target_yaw', 'target_pitch', 'target_roll',
            'pwm_yaw', 'pwm_aileron', 'pwm_elevator',
            'gyro_pitch_bgc', 'gyro_roll_bgc', 'gyry_ap'
        ]
        missing = [f for f in expected_fields if f not in unified_df.columns]
        if missing:
            print(f"   ⚠️  Отсутствуют ожидаемые поля: {missing}")
        else:
            print("   ✅ Все ключевые поля присутствуют")
        
        # 4. Анализ данных через AnalysisIntegrator
        print("\n3. Анализ данных через AnalysisIntegrator...")
        analysis_integrator = AnalysisIntegrator(paradigm="attack", enable_reduced_analyze=True)
        result = analysis_integrator.analyze_all(unified_df, use_reduced_mode=True)
        
        if result is None:
            print("   ❌ Анализ не дал результатов")
            return False
        
        print(f"   Уровней проанализировано: {len(result.levels)}")
        print(f"   Общий скор: {result.overall_score:.2%}")
        
        # 5. Генерация отчёта
        print("\n4. Генерация отчёта...")
        report = analysis_integrator.generate_comprehensive_report(result)
        # Сохраним отчёт для проверки
        report_path = "test_results/field_mapper_v3_integration_report.md"
        os.makedirs(os.path.dirname(report_path), exist_ok=True)
        with open(report_path, 'w', encoding='utf-8') as f:
            f.write(report)
        print(f"   Отчёт сохранён: {report_path}")
        
        print("\n" + "=" * 80)
        print("✅ ИНТЕГРАЦИЯ УСПЕШНА")
        print("=" * 80)
        return True
        
    except Exception as e:
        print(f"\n❌ Ошибка при проверке интеграции: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    success = test_klin_log_pipeline()
    sys.exit(0 if success else 1)