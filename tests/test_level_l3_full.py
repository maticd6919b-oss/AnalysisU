#!/usr/bin/env python3
"""
Полный тест уровня L3 (Динамика) для данных KlinLog.
Имитирует вызов из GUI, загружает реальные данные, запускает интегратор с адаптивными анализаторами,
выполняет анализ уровня L3 и выводит полную статистику в файл.
"""
import sys
import os
import logging
import pandas as pd
import numpy as np
from pathlib import Path

# Добавляем корневую директорию проекта в путь
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from gimbal_analyze.data.adapters.base_adapter import DataAdapterFactory
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.analysis.quality_validator_v2 import DataQualityValidatorV2

def setup_test_logging():
    """Настройка логгирования для теста."""
    log_dir = project_root / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / "test_level_l3_full.log"
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        handlers=[
            logging.FileHandler(log_file, mode='w'),
            logging.StreamHandler(sys.stdout)
        ]
    )
    return logging.getLogger(__name__)

def load_klinlog_data():
    """Загрузка реальных данных KlinLog."""
    log_dir = project_root / "test_logs" / "full_test_logset"
    bin_file = log_dir / "gimbal_bak_2.bin"
    xml_file = log_dir / "messages.xml"
    
    if not bin_file.exists():
        raise FileNotFoundError(f"Binary file not found: {bin_file}")
    if not xml_file.exists():
        raise FileNotFoundError(f"XML file not found: {xml_file}")
    
    logger.info(f"Загрузка данных KlinLog из {bin_file}")
    adapter = DataAdapterFactory.create_adapter(str(bin_file))
    if adapter is None:
        raise RuntimeError("Не удалось создать адаптер для файла")
    
    data = adapter.load(str(bin_file))
    logger.info(f"Данные загружены: {data.shape[0]} строк, {data.shape[1]} колонок")
    logger.info(f"Колонки: {list(data.columns)[:20]}...")
    return data

def create_integrator():
    """Создание интегратора анализа с настройками для KlinLog."""
    integrator = AnalysisIntegrator(
        use_klinlog_field_mapper=True,
        enable_attack_filtering=False,
        use_adaptive_analyzers=True,
        paradigm="tracking",  # Используем парадигму трекинга для KlinLog
        use_klinlog_processor=False
    )
    return integrator

def analyze_level_l3(integrator, data):
    """Анализ уровня L3 с полной статистикой."""
    logger.info("=== АНАЛИЗ УРОВНЯ L3 (Динамика) ===")
    
    # Выполняем анализ всех уровней с принудительным анализом
    logger.info("Запуск анализа всех уровней с force_analyze=True...")
    result = integrator.analyze_all(data, force_analyze=True)
    
    # Извлекаем результат L3
    level3_result = None
    for level in result.levels:
        if level.level == 3:
            level3_result = level
            break
    
    if level3_result is None:
        logger.error("Результат L3 не найден в результатах анализа")
        return None
    
    logger.info(f"Результат L3: общий скор {level3_result.overall_score:.2%}, пройдено {sum(m.passed for m in level3_result.metrics)}/{len(level3_result.metrics)} метрик")
    
    # Детальная статистика по метрикам
    logger.info(f"Метрики L3:")
    for metric in level3_result.metrics:
        status = "✅" if metric.passed else "❌"
        logger.info(f"  {status} {metric.name}: {metric.value:.4f} {metric.unit} (порог {metric.threshold:.4f})")
    
    # Получаем анализатор для L3 для дополнительной статистики
    analyzer = integrator.analyzers.get('level3')
    if analyzer:
        # Проверяем возможность анализа (если есть метод)
        if hasattr(analyzer, 'can_analyze'):
            can_analyze = analyzer.can_analyze()
            logger.info(f"Может анализировать L3: {can_analyze}")
        
        # Статистика по данным после фильтрации
        if hasattr(analyzer, 'filtered_data') and analyzer.filtered_data is not None:
            filtered_data = analyzer.filtered_data
            logger.info(f"Данные после фильтрации: {filtered_data.shape[0]} строк")
            if not filtered_data.empty:
                logger.info(f"Статистика по ключевым полям:")
                key_fields = ['control_output_yaw', 'control_output_pitch', 'control_output_roll',
                             'imu_angle_yaw', 'imu_angle_pitch', 'imu_angle_roll']
                for field in key_fields:
                    if field in filtered_data.columns:
                        stats = filtered_data[field].describe()
                        logger.info(f"    {field}: mean={stats['mean']:.4f}, std={stats['std']:.4f}, min={stats['min']:.4f}, max={stats['max']:.4f}")
    
    return level3_result

def generate_report(results, integrator, data, output_file):
    """Генерация отчёта в файл."""
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write("=== ОТЧЁТ ПО ТЕСТУ УРОВНЯ L3 ===\n")
        f.write(f"Время теста: {pd.Timestamp.now()}\n\n")
        
        # Информация о данных
        f.write(f"Размер данных: {data.shape[0]} строк, {data.shape[1]} колонок\n")
        if 'timestamp' in data.columns:
            f.write(f"Диапазон времени: {data['timestamp'].min():.2f} - {data['timestamp'].max():.2f} сек\n")
        
        # Качество данных
        quality_validator = DataQualityValidatorV2()
        quality_result = quality_validator.validate(data)
        if isinstance(quality_result, dict) and 'score' in quality_result:
            quality_score = quality_result.get('score', 0.0)
        else:
            quality_score = 0.0
        f.write(f"Оценка качества данных: {quality_score:.3f}\n")
        
        # Покрытие уровней (используем адаптивные анализаторы)
        f.write("\n--- ПОКРЫТИЕ УРОВНЕЙ ---\n")
        if hasattr(integrator, 'adaptive_analyzers') and integrator.adaptive_analyzers:
            for level_num, analyzer in integrator.adaptive_analyzers.items():
                if hasattr(analyzer, 'get_data_coverage'):
                    coverage = analyzer.get_data_coverage()
                    can = analyzer.can_analyze()
                    f.write(f"  L{level_num}: покрытие={coverage:.2%}, может анализировать={can}\n")
                else:
                    f.write(f"  L{level_num}: анализатор не поддерживает покрытие\n")
        else:
            f.write("  Адаптивные анализаторы не доступны\n")
        
        # Результаты L3
        f.write("\n--- РЕЗУЛЬТАТЫ L3 ---\n")
        if results:
            if hasattr(results, 'metrics'):
                for metric in results.metrics:
                    status = "✅" if metric.passed else "❌"
                    f.write(f"  {status} {metric.name}: {metric.value:.4f} {metric.unit} (порог {metric.threshold:.4f})\n")
                f.write(f"  Общий скор L3: {results.overall_score:.2%}\n")
            else:
                for key, value in results.items():
                    if isinstance(value, (int, float)):
                        f.write(f"  {key}: {value:.6f}\n")
                    else:
                        f.write(f"  {key}: {value}\n")
        else:
            f.write("  Результаты отсутствуют\n")
        
        # Статистика по полям L3 (из обработанных данных)
        f.write("\n--- СТАТИСТИКА ПОЛЕЙ L3 ---\n")
        key_fields = ['control_output_yaw', 'control_output_pitch', 'control_output_roll',
                     'imu_angle_yaw', 'imu_angle_pitch', 'imu_angle_roll',
                     'gyro_data_yaw', 'gyro_data_pitch', 'gyro_data_roll']
        for field in key_fields:
            if field in data.columns:
                series = data[field]
                f.write(f"  {field}:\n")
                f.write(f"    count={series.count()}, mean={series.mean():.6f}, std={series.std():.6f}\n")
                f.write(f"    min={series.min():.6f}, 25%={series.quantile(0.25):.6f}, 50%={series.quantile(0.5):.6f}\n")
                f.write(f"    75%={series.quantile(0.75):.6f}, max={series.max():.6f}\n")
        
        f.write("\n=== КОНЕЦ ОТЧЁТА ===\n")
    
    logger.info(f"Отчёт сохранён в {output_file}")

def main():
    """Основная функция теста."""
    global logger
    logger = setup_test_logging()
    
    logger.info("Запуск полного теста уровня L3 для KlinLog данных")
    
    try:
        # 1. Загрузка данных
        data = load_klinlog_data()
        
        # 2. Создание интегратора
        integrator = create_integrator()
        
        # 3. Анализ уровня L3
        results = analyze_level_l3(integrator, data)
        
        # 4. Генерация отчёта
        report_dir = project_root / "test_results"
        report_dir.mkdir(exist_ok=True)
        report_file = report_dir / "test_level_l3_report.txt"
        generate_report(results, integrator, data, report_file)
        
        # 5. Вывод сводки
        if results:
            logger.info("Тест уровня L3 завершён успешно")
            logger.info(f"Результаты: {results}")
            logger.info(f"Отчёт сохранён в {report_file}")
        else:
            logger.warning("Тест уровня L3 завершён, но результаты отсутствуют")
        
        return 0 if results else 1
        
    except Exception as e:
        logger.exception(f"Ошибка при выполнении теста уровня L3: {e}")
        return 1

if __name__ == "__main__":
    sys.exit(main())