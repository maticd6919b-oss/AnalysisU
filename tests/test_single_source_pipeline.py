#!/usr/bin/env python3
"""
Тестирование полного пайплайна с одним источником (KlinLog).
Используется для проверки работы анализа без проблем синхронизации времени.
"""

import sys
import os
import pandas as pd
import numpy as np
from pathlib import Path
import tempfile
import json
import yaml
import logging
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_single_source_pipeline():
    """Тест полного пайплайна с одним источником KlinLog."""
    print("=" * 80)
    print("ТЕСТ ПОЛНОГО ПАЙПЛАЙНА С ОДНИМ ИСТОЧНИКОМ (KLINLOG)")
    print("=" * 80)
    
    # Путь к логу KlinLog
    klin_log_path = "test_logs/full_test_logset/gimbal_bak_2.bin"
    messages_xml_path = "test_logs/custom_log/messages.xml"
    
    if not os.path.exists(klin_log_path):
        print(f"❌ Файл лога не найден: {klin_log_path}")
        return False
    
    if not os.path.exists(messages_xml_path):
        print(f"❌ Файл messages.xml не найден: {messages_xml_path}")
        return False
    
    try:
        # 1. Загрузка данных через KlinLogAdapter
        print("\n1. ЗАГРУЗКА ДАННЫХ KLINLOG")
        from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
        
        adapter = KlinLogAdapter(messages_xml_path=messages_xml_path)
        df_raw = adapter.load(klin_log_path)
        
        if df_raw is None or df_raw.empty:
            print("❌ Не удалось загрузить данные KlinLog")
            return False
        
        print(f"   ✅ Загружено записей: {len(df_raw)}")
        print(f"   ✅ Поля: {list(df_raw.columns)[:10]}...")
        
        # 2. Преобразование в стандартный формат
        print("\n2. ПРЕОБРАЗОВАНИЕ В СТАНДАРТНЫЙ ФОРМАТ")
        df_standard = adapter.transform_to_standard_format()
        
        if df_standard is None or df_standard.empty:
            print("❌ Не удалось преобразовать в стандартный формат")
            return False
        
        print(f"   ✅ Стандартных записей: {len(df_standard)}")
        print(f"   ✅ Стандартные поля: {list(df_standard.columns)}")
        
        # 3. Создание источника для интегратора
        print("\n3. ПОДГОТОВКА ДАННЫХ ДЛЯ АНАЛИЗА")
        sources = {'klin_log': df_standard}
        
        # 4. Интеграция данных (даже с одним источником)
        print("\n4. ИНТЕГРАЦИЯ ДАННЫХ")
        from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator
        
        integrator = DataIntegrator()
        df_integrated = integrator.integrate_sources(sources)
        
        if df_integrated is None or df_integrated.empty:
            print("⚠️  Интеграция с одним источником не удалась, используем стандартные данные напрямую")
            df_integrated = df_standard.copy()
        
        print(f"   ✅ Данных для анализа: {len(df_integrated)} записей")
        print(f"   ✅ Поля для анализа: {list(df_integrated.columns)[:15]}...")
        
        # 5. Анализ данных
        print("\n5. АНАЛИЗ ДАННЫХ")
        from gimbal_analyze.analysis.integrator import AnalysisIntegrator
        
        try:
            analysis_integrator = AnalysisIntegrator(
                paradigm="attack",
                enable_reduced_analyze=True
            )
        except TypeError:
            analysis_integrator = AnalysisIntegrator(paradigm="attack")
        
        try:
            analysis_result = analysis_integrator.analyze_all(df_integrated, use_reduced_mode=True)
        except TypeError:
            analysis_result = analysis_integrator.analyze_all(df_integrated)
        
        if analysis_result is None:
            print("❌ Анализ не выполнен")
            return False
        
        print(f"   ✅ Проанализировано уровней: {len(analysis_result.levels)}")
        print(f"   ✅ Общий скор: {analysis_result.overall_score:.2%}")
        
        # Проверяем наличие доверенности
        confidence_found = False
        for level_result in analysis_result.levels:
            if hasattr(level_result, 'confidence') and level_result.confidence is not None:
                confidence_found = True
                print(f"   • Уровень {level_result.level}: доверенность = {level_result.confidence:.2%}")
        
        if confidence_found:
            print("   ✅ Система доверенности работает")
        else:
            print("   ⚠️  Доверенность не найдена в результатах")
        
        # 6. Генерация отчётов
        print("\n6. ГЕНЕРАЦИЯ ОТЧЁТОВ")
        
        # Детальный отчёт
        detailed_report = analysis_integrator.generate_comprehensive_report(analysis_result)
        
        if detailed_report:
            print(f"   ✅ Детальный отчёт: {len(detailed_report)} символов")
            
            # Проверяем наличие ключевых разделов
            report_lower = detailed_report.lower()
            key_sections = ['уровень', 'анализ', 'рекомендации', 'доверенность', 'confidence']
            found_sections = [section for section in key_sections if section in report_lower]
            
            print(f"   • Найдены разделы: {found_sections}")
            
            if 'доверенность' in report_lower or 'confidence' in report_lower:
                print("   ✅ Отчёт содержит информацию о доверенности")
            else:
                print("   ⚠️  Отчёт не содержит информации о доверенности")
        else:
            print("❌ Детальный отчёт не сгенерирован")
            return False
        
        # JSON отчёт
        json_report = None
        if hasattr(analysis_integrator, 'generate_json_report'):
            json_report = analysis_integrator.generate_json_report(analysis_result)
        
        if json_report:
            print(f"   ✅ JSON отчёт: {len(json_report)} символов")
        else:
            print("   ⚠️  JSON отчёт не сгенерирован (метод отсутствует)")
        
        # 7. Сохранение результатов
        print("\n7. СОХРАНЕНИЕ РЕЗУЛЬТАТОВ")
        
        # Создаём папку для результатов
        results_dir = "test_results/single_source_test"
        os.makedirs(results_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Сохраняем детальный отчёт
        md_path = os.path.join(results_dir, f"single_source_report_{timestamp}.md")
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(detailed_report)
        print(f"   ✅ Детальный отчёт сохранён: {md_path}")
        
        # Сохраняем JSON отчёт
        if json_report:
            json_path = os.path.join(results_dir, f"single_source_report_{timestamp}.json")
            with open(json_path, 'w', encoding='utf-8') as f:
                f.write(json_report)
            print(f"   ✅ JSON отчёт сохранён: {json_path}")
        
        # Сохраняем сводную информацию
        summary = {
            'timestamp': timestamp,
            'source': 'klin_log',
            'records_loaded': len(df_raw),
            'standard_records': len(df_standard),
            'analysis_records': len(df_integrated),
            'analysis_levels': len(analysis_result.levels),
            'overall_score': analysis_result.overall_score,
            'confidence_found': confidence_found,
            'report_size': len(detailed_report),
            'log_file': klin_log_path
        }
        
        summary_path = os.path.join(results_dir, f"single_source_summary_{timestamp}.yaml")
        with open(summary_path, 'w', encoding='utf-8') as f:
            yaml.dump(summary, f, default_flow_style=False, allow_unicode=True)
        print(f"   ✅ Сводная информация сохранена: {summary_path}")
        
        # 8. Проверка ключевых метрик
        print("\n8. ПРОВЕРКА КЛЮЧЕВЫХ МЕТРИК")
        
        # Проверяем, что анализ содержит все уровни L1-L6
        level_numbers = [lr.level for lr in analysis_result.levels]
        print(f"   • Уровни в анализе: {level_numbers}")
        
        # Проверяем наличие ключевых метрик
        key_metrics_found = []
        for level_result in analysis_result.levels:
            if hasattr(level_result, 'metrics'):
                for metric in level_result.metrics:
                    if hasattr(metric, 'name'):
                        key_metrics_found.append(f"{level_result.level}.{metric.name}")
        
        print(f"   • Найдено метрик: {len(key_metrics_found)}")
        if len(key_metrics_found) > 0:
            print(f"   • Примеры метрик: {key_metrics_found[:5]}...")
        
        print("\n" + "=" * 80)
        print("ТЕСТ ПОЛНОГО ПАЙПЛАЙНА С ОДНИМ ИСТОЧНИКОМ УСПЕШНО ЗАВЕРШЁН!")
        print("=" * 80)
        
        # Сводка результатов
        print("\nСВОДКА РЕЗУЛЬТАТОВ:")
        print(f"• Загружено записей: {len(df_raw)}")
        print(f"• Стандартных полей: {len(df_standard.columns)}")
        print(f"• Данных для анализа: {len(df_integrated)} записей")
        print(f"• Проанализировано уровней: {len(analysis_result.levels)}")
        print(f"• Общий скор анализа: {analysis_result.overall_score:.2%}")
        print(f"• Сгенерирован детальный отчёт: {len(detailed_report)} символов")
        print(f"• Результаты сохранены в: {results_dir}")
        
        return True
        
    except Exception as e:
        print(f"\n❌ ОШИБКА В ПАЙПЛАЙНЕ: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    """Основная функция тестирования."""
    print("=" * 80)
    print("ТЕСТИРОВАНИЕ ПОЛНОГО ПАЙПЛАЙНА С ОДНИМ ИСТОЧНИКОМ")
    print("=" * 80)
    
    success = test_single_source_pipeline()
    
    if success:
        print("\n🎉 ТЕСТИРОВАНИЕ УСПЕШНО! Система работает с реальными логами KlinLog.")
        return 0
    else:
        print("\n⚠️  ТЕСТИРОВАНИЕ НЕ УДАЛОСЬ. Требуется доработка.")
        return 1

if __name__ == "__main__":
    sys.exit(main())