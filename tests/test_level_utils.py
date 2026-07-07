#!/usr/bin/env python3
"""
Утилиты для тестирования уровней анализа.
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
from gimbal_analyze.analysis.adaptive_analyzer import create_all_adaptive_analyzers
from gimbal_analyze.analysis.quality_validator_v2 import DataQualityValidatorV2

def setup_test_logging(level_name):
    """Настройка логгирования для теста."""
    log_dir = project_root / "logs"
    log_dir.mkdir(exist_ok=True)
    log_file = log_dir / f"test_level_{level_name}_full.log"
    
    # Очистка существующих обработчиков
    for handler in logging.root.handlers[:]:
        logging.root.removeHandler(handler)
    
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
    
    logger = logging.getLogger(__name__)
    logger.info(f"Загрузка данных KlinLog из {bin_file}")
    
    adapter = DataAdapterFactory.create_adapter(str(bin_file))
    if adapter is None:
        raise RuntimeError("Не удалось создать адаптер для файла")
    
    data = adapter.load_data(str(bin_file))
    logger.info(f"Данные загружены: {data.shape[0]} строк, {data.shape[1]} колонок")
    
    # Логируем первые несколько колонок
    if len(data.columns) > 0:
        logger.info(f"Первые 10 колонок: {list(data.columns)[:10]}")
    
    return data

def create_integrator(data, paradigm="tracking"):
    """Создание интегратора анализа с настройками для KlinLog."""
    integrator = AnalysisIntegrator(
        data=data,
        use_klinlog_field_mapper=True,
        enable_attack_filtering=False,
        use_adaptive_analyzers=True,
        paradigm=paradigm,
        force_analyze=True
    )
    return integrator

def analyze_level(integrator, level_name):
    """Анализ указанного уровня с полной статистикой."""
    logger = logging.getLogger(__name__)
    logger.info(f"=== АНАЛИЗ УРОВНЯ {level_name.upper()} ===")
    
    # Получаем анализатор для уровня
    analyzer = integrator.analyzers.get(level_name)
    if analyzer is None:
        logger.error(f"Анализатор {level_name} не найден")
        return None
    
    logger.info(f"Тип анализатора: {type(analyzer).__name__}")
    
    # Проверяем покрытие данных
    coverage = analyzer.get_data_coverage()
    logger.info(f"Покрытие данных {level_name}: {coverage:.2%}")
    
    # Проверяем возможность анализа
    can_analyze = analyzer.can_analyze()
    logger.info(f"Может анализировать {level_name}: {can_analyze}")
    
    if not can_analyze:
        logger.warning(f"Анализатор {level_name} не может выполнить анализ из-за недостаточного покрытия данных")
        return None
    
    # Выполняем анализ
    logger.info(f"Выполнение анализа {level_name}...")
    results = analyzer.analyze()
    
    if results is None:
        logger.error(f"Анализ {level_name} вернул None")
        return None
    
    logger.info(f"Результаты анализа {level_name}: {results}")
    
    # Детальная статистика по метрикам
    if hasattr(analyzer, 'metrics'):
        metrics = analyzer.metrics
        logger.info(f"Метрики {level_name}: {list(metrics.keys())}")
        for metric_name, metric_config in metrics.items():
            logger.info(f"  {metric_name}: {metric_config}")
    
    # Статистика по данным после фильтрации
    if hasattr(analyzer, 'filtered_data') and analyzer.filtered_data is not None:
        filtered_data = analyzer.filtered_data
        logger.info(f"Данные после фильтрации {level_name}: {filtered_data.shape[0]} строк")
        if not filtered_data.empty:
            # Определяем ключевые поля для уровня
            key_fields = get_key_fields_for_level(level_name)
            logger.info(f"Статистика по ключевым полям {level_name}:")
            for field in key_fields:
                if field in filtered_data.columns:
                    stats = filtered_data[field].describe()
                    logger.info(f"    {field}: mean={stats['mean']:.4f}, std={stats['std']:.4f}, min={stats['min']:.4f}, max={stats['max']:.4f}")
    
    return results

def get_key_fields_for_level(level_name):
    """Возвращает список ключевых полей для указанного уровня."""
    fields_map = {
        'l1': ['error_yaw_raw', 'error_pitch_raw', 'tracking_status',
               'imu_angle_yaw', 'target_angle_yaw', 'imu_angle_pitch', 'target_angle_pitch'],
        'l2': ['gyro_data_yaw', 'gyro_data_pitch', 'gyro_data_roll',
               'acc_data_x', 'acc_data_y', 'acc_data_z'],
        'l3': ['control_output_yaw', 'control_output_pitch', 'control_output_roll',
               'imu_angle_yaw', 'imu_angle_pitch', 'imu_angle_roll'],
        'l4': ['forcing_total', 'forcing_ratio_yaw', 'forcing_ratio_pitch',
               'prop_output', 'diff_output', 'sum_output'],
        'l5': ['tracking_error_roll', 'tracking_error_pitch', 'tracking_error_yaw',
               'tracking_correlation_score', 'los_rate'],
        'l6': ['tracking_error_roll', 'tracking_error_pitch', 'tracking_error_yaw',
               'tracking_status', 'tracking_correlation_score']
    }
    return fields_map.get(level_name, [])

def generate_report(results, integrator, level_name, output_file):
    """Генерация отчёта в файл."""
    logger = logging.getLogger(__name__)
    logger.info(f"Генерация отчёта для уровня {level_name} в {output_file}")
    
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"=== ОТЧЁТ ПО ТЕСТУ УРОВНЯ {level_name.upper()} ===\n")
        f.write(f"Время теста: {pd.Timestamp.now()}\n\n")
        
        # Информация о данных
        data = integrator.data
        f.write(f"Размер данных: {data.shape[0]} строк, {data.shape[1]} колонок\n")
        if 'timestamp' in data.columns:
            f.write(f"Диапазон времени: {data['timestamp'].min():.2f} - {data['timestamp'].max():.2f} сек\n")
        
        # Качество данных
        quality_validator = DataQualityValidatorV2(data)
        quality_score = quality_validator.evaluate()
        f.write(f"Оценка качества данных: {quality_score:.3f}\n")
        
        # Покрытие уровней
        f.write("\n--- ПОКРЫТИЕ УРОВНЕЙ ---\n")
        for level in ['l1', 'l2', 'l3', 'l4', 'l5', 'l6']:
            analyzer = integrator.analyzers.get(level)
            if analyzer:
                coverage = analyzer.get_data_coverage()
                can = analyzer.can_analyze()
                f.write(f"  {level.upper()}: покрытие={coverage:.2%}, может анализировать={can}\n")
        
        # Результаты уровня
        f.write(f"\n--- РЕЗУЛЬТАТЫ {level_name.upper()} ---\n")
        if results:
            for key, value in results.items():
                if isinstance(value, (int, float)):
                    f.write(f"  {key}: {value:.6f}\n")
                else:
                    f.write(f"  {key}: {value}\n")
        else:
            f.write("  Результаты отсутствуют\n")
        
        # Статистика по полям уровня
        f.write(f"\n--- СТАТИСТИКА ПОЛЕЙ {level_name.upper()} ---\n")
        analyzer = integrator.analyzers.get(level_name)
        if analyzer and hasattr(analyzer, 'filtered_data') and analyzer.filtered_data is not None:
            filtered_data = analyzer.filtered_data
            fields = get_key_fields_for_level(level_name)
            for field in fields:
                if field in filtered_data.columns:
                    series = filtered_data[field]
                    f.write(f"  {field}:\n")
                    f.write(f"    count={series.count()}, mean={series.mean():.6f}, std={series.std():.6f}\n")
                    f.write(f"    min={series.min():.6f}, 25%={series.quantile(0.25):.6f}, 50%={series.quantile(0.5):.6f}\n")
                    f.write(f"    75%={series.quantile(0.75):.6f}, max={series.max():.6f}\n")
        
        f.write("\n=== КОНЕЦ ОТЧЁТА ===\n")
    
    logger.info(f"Отчёт сохранён в {output_file}")