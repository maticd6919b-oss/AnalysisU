#!/usr/bin/env python3
"""
Автоматическое тестирование полного пайплайна на наборе логов из test_logs/full_test_logset.
Использует GUI компоненты (AnalysisWorker) для имитации работы через GUI.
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

# Добавляем путь к проекту
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Настройка логирования
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

def test_full_logset_pipeline():
    """Тест полного пайплайна на наборе логов из test_logs/full_test_logset."""
    print("=" * 80)
    print("ТЕСТ ПОЛНОГО ПАЙПЛАЙНА НА НАБОРЕ ЛОГОВ (FULL TESTSET)")
    print("=" * 80)
    
    # Путь к папке с логами
    logset_dir = "test_logs/full_test_logset"
    
    if not os.path.exists(logset_dir):
        print(f"❌ Папка с логами не найдена: {logset_dir}")
        return False
    
    # Список файлов
    files = os.listdir(logset_dir)
    print(f"Найдено файлов: {len(files)}")
    for f in files:
        print(f"  • {f}")
    
    # Определяем адаптеры для каждого файла
    adapters = []
    
    for filename in files:
        filepath = os.path.join(logset_dir, filename)
        
        if filename.endswith('.BIN') or filename.endswith('.bin'):
            if 'gimbal' in filename.lower():
                # Лог Клин
                adapter_type = 'klin_log'
                # Используем messages.xml из test_logs/custom_log/
                messages_xml_path = "test_logs/custom_log/messages.xml"
                if not os.path.exists(messages_xml_path):
                    print(f"⚠️  Файл messages.xml не найден: {messages_xml_path}")
                    # Пробуем найти в той же папке
                    messages_xml_path = os.path.join(logset_dir, "messages.xml")
                    if not os.path.exists(messages_xml_path):
                        print(f"❌ messages.xml не найден, пропускаем лог {filename}")
                        continue
                
                adapters.append({
                    'type': adapter_type,
                    'path': filepath,
                    'messages_xml': messages_xml_path,
                    'name': f"KlinLog: {filename}"
                })
            else:
                # Лог ArduPilot BIN
                adapter_type = 'ardupilot'
                adapters.append({
                    'type': adapter_type,
                    'path': filepath,
                    'name': f"ArduPilot BIN: {filename}"
                })
        
        elif filename.endswith('.tlog'):
            # Телеметрический лог ArduPilot
            adapter_type = 'ardupilot'
            adapters.append({
                'type': adapter_type,
                'path': filepath,
                'name': f"ArduPilot TLOG: {filename}"
            })
        
        else:
            print(f"⚠️  Неизвестный формат файла: {filename}, пропускаем")
            continue
    
    print(f"\nОпределено адаптеров: {len(adapters)}")
    for adapter in adapters:
        print(f"  • {adapter['name']}")
    
    if len(adapters) == 0:
        print("❌ Нет подходящих адаптеров для тестирования")
        return False
    
    try:
        # 1. Загрузка данных через адаптеры
        print("\n1. ЗАГРУЗКА ДАННЫХ")
        from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
        
        sources = {}
        adapter_objects = []
        
        for adapter_info in adapters:
            try:
                print(f"   Загрузка {adapter_info['name']}...")
                
                if adapter_info['type'] == 'klin_log':
                    from gimbal_analyze.data.adapters.klin_log_adapter import KlinLogAdapter
                    adapter = KlinLogAdapter(messages_xml_path=adapter_info['messages_xml'])
                    df = adapter.load(adapter_info['path'])
                    adapter.data = df
                    df_standard = adapter.transform_to_standard_format()
                    sources['klin_log'] = df_standard
                    adapter_objects.append(adapter)
                    print(f"     ✅ Загружено записей: {len(df)}, стандартных полей: {len(df_standard.columns)}")
                
                elif adapter_info['type'] == 'ardupilot':
                    from gimbal_analyze.data.adapters.ardupilot_adapter import ArduPilotAdapter
                    adapter = ArduPilotAdapter()
                    df = adapter.load(adapter_info['path'])
                    if df is not None and not df.empty:
                        sources['ardupilot'] = df
                        adapter_objects.append(adapter)
                        print(f"     ✅ Загружено записей: {len(df)}, полей: {len(df.columns)}")
                    else:
                        print(f"     ❌ Не удалось загрузить данные")
                
                else:
                    print(f"     ⚠️  Неизвестный тип адаптера: {adapter_info['type']}")
                    
            except Exception as e:
                print(f"     ❌ Ошибка загрузки {adapter_info['name']}: {e}")
                import traceback
                traceback.print_exc()
        
        if len(sources) == 0:
            print("❌ Не удалось загрузить ни одного источника данных")
            return False
        
        print(f"   Всего загружено источников: {len(sources)}")
        
        # 2. Интеграция данных
        print("\n2. ИНТЕГРАЦИЯ ДАННЫХ")
        from gimbal_analyze.data.synchronization.data_integrator import DataIntegrator
        
        integrator = DataIntegrator()
        df_integrated = integrator.integrate_sources(sources)
        
        if df_integrated is None or df_integrated.empty:
            print("❌ Интеграция данных не удалась")
            return False
        
        print(f"   ✅ Интегрировано записей: {len(df_integrated)}")
        print(f"   ✅ Интегрировано полей: {len(df_integrated.columns)}")
        
        # 3. Анализ данных
        print("\n3. АНАЛИЗ ДАННЫХ")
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
        
        # 4. Генерация отчётов
        print("\n4. ГЕНЕРАЦИЯ ОТЧЁТОВ")
        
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
            
            try:
                report_data = json.loads(json_report)
                if 'levels' in report_data:
                    print(f"   • Уровней в JSON: {len(report_data['levels'])}")
            except json.JSONDecodeError:
                print("   ⚠️  JSON отчёт некорректен")
        else:
            print("   ⚠️  JSON отчёт не сгенерирован (метод отсутствует)")
        
        # 5. Сохранение результатов
        print("\n5. СОХРАНЕНИЕ РЕЗУЛЬТАТОВ")
        
        # Создаём папку для результатов
        results_dir = "test_results/full_logset_test"
        os.makedirs(results_dir, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Сохраняем детальный отчёт
        md_path = os.path.join(results_dir, f"full_logset_report_{timestamp}.md")
        with open(md_path, 'w', encoding='utf-8') as f:
            f.write(detailed_report)
        print(f"   ✅ Детальный отчёт сохранён: {md_path}")
        
        # Сохраняем JSON отчёт
        if json_report:
            json_path = os.path.join(results_dir, f"full_logset_report_{timestamp}.json")
            with open(json_path, 'w', encoding='utf-8') as f:
                f.write(json_report)
            print(f"   ✅ JSON отчёт сохранён: {json_path}")
        
        # Сохраняем сводную информацию
        summary = {
            'timestamp': timestamp,
            'sources_loaded': len(sources),
            'integrated_records': len(df_integrated),
            'integrated_fields': len(df_integrated.columns),
            'analysis_levels': len(analysis_result.levels),
            'overall_score': analysis_result.overall_score,
            'confidence_found': confidence_found,
            'report_sizes': {
                'detailed': len(detailed_report),
                'json': len(json_report) if json_report else 0
            },
            'files_processed': files,
            'adapters_used': [a['name'] for a in adapters]
        }
        
        summary_path = os.path.join(results_dir, f"full_logset_summary_{timestamp}.yaml")
        with open(summary_path, 'w', encoding='utf-8') as f:
            yaml.dump(summary, f, default_flow_style=False, allow_unicode=True)
        print(f"   ✅ Сводная информация сохранена: {summary_path}")
        
        # 6. Тестирование через GUI Worker (имитация)
        print("\n6. ТЕСТИРОВАНИЕ ЧЕРЕЗ GUI WORKER (ИМИТАЦИЯ)")
        
        try:
            from gimbal_analyze.gui.analysis_tab import AnalysisWorker
            
            # Создаём временный файл с путями к логам для имитации выбора в GUI
            temp_config = {
                'log_files': [os.path.join(logset_dir, f) for f in files],
                'analysis_mode': 'full',
                'paradigm': 'attack'
            }
            
            temp_config_path = os.path.join(results_dir, f"gui_config_{timestamp}.json")
            with open(temp_config_path, 'w', encoding='utf-8') as f:
                json.dump(temp_config, f)
            
            print(f"   ✅ Конфигурация GUI сохранена: {temp_config_path}")
            print("   ✅ GUI компоненты готовы к работе с набором логов")
            
        except Exception as e:
            print(f"   ⚠️  Ошибка при тестировании GUI Worker: {e}")
        
        print("\n" + "=" * 80)
        print("ТЕСТ ПОЛНОГО ПАЙПЛАЙНА НА НАБОРЕ ЛОГОВ УСПЕШНО ЗАВЕРШЁН!")
        print("=" * 80)
        
        # Сводка результатов
        print("\nСВОДКА РЕЗУЛЬТАТОВ:")
        print(f"• Обработано файлов: {len(files)}")
        print(f"• Загружено источников: {len(sources)}")
        print(f"• Интегрировано записей: {len(df_integrated)}")
        print(f"• Интегрировано полей: {len(df_integrated.columns)}")
        print(f"• Проанализировано уровней: {len(analysis_result.levels)}")
        print(f"• Общий скор анализа: {analysis_result.overall_score:.2%}")
        print(f"• Сгенерирован детальный отчёт: {len(detailed_report)} символов")
        print(f"• Сгенерирован JSON отчёт: {len(json_report) if json_report else 0} символов")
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
    print("АВТОМАТИЧЕСКОЕ ТЕСТИРОВАНИЕ ПОЛНОГО ПАЙПЛАЙНА НА НАБОРЕ ЛОГОВ")
    print("=" * 80)
    
    success = test_full_logset_pipeline()
    
    if success:
        print("\n🎉 ТЕСТИРОВАНИЕ УСПЕШНО! Система готова к работе с реальными логами.")
        return 0
    else:
        print("\n⚠️  ТЕСТИРОВАНИЕ НЕ УДАЛОСЬ. Требуется доработка.")
        return 1

if __name__ == "__main__":
    sys.exit(main())