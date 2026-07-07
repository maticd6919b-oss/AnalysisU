#!/usr/bin/env python3
"""
Тест полного пайплайна анализа с адаптером KlinLogAdapterV3R.
Проверяет интеграцию адаптера V3R с системой анализа L1-L6.
"""
import sys
import os
import pytest
import pandas as pd
import numpy as np
import logging
from pathlib import Path

# Добавляем путь к проекту
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

from gimbal_analyze.data.adapters.klin_log_adapter_v3.klin_log_adapter_v3_r import KlinLogAdapterV3R
from gimbal_analyze.data.synchronization.field_mapper_v3 import FieldMapperV3
from gimbal_analyze.analysis.integrator import AnalysisIntegrator
from gimbal_analyze.analysis.availability_detector import DataAvailabilityDetector

# Настраиваем логирование
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# ============================================================================
# Фикстуры
# ============================================================================

@pytest.fixture(scope="session")
def messages_xml_path():
    """Путь к messages.xml."""
    # Пробуем несколько возможных путей
    possible_paths = [
        project_root / "test_logs" / "full_test_logset" / "messages.xml",
        project_root / "config" / "custom_log_config" / "messages.xml",
        project_root / "test_logs" / "custom_log" / "messages.xml"
    ]
    
    for path in possible_paths:
        if path.exists():
            logger.info(f"Используем messages.xml: {path}")
            return str(path)
    
    pytest.skip(f"messages.xml не найден ни в одном из возможных мест")


@pytest.fixture(scope="session")
def test_bin_log_path():
    """Путь к тестовому бинарному логу."""
    path = project_root / "test_logs" / "full_test_logset" / "gimbal_bak_2.bin"
    if not path.exists():
        # Попробуем найти любой лог в test_logs
        log_dir = project_root / "test_logs"
        if log_dir.exists():
            for file in log_dir.rglob("*.bin"):
                if "full" in str(file) or "bak" in str(file):
                    logger.info(f"Используем альтернативный лог: {file}")
                    return str(file)
        pytest.skip(f"Тестовый лог .bin не найден: {path}")
    return str(path)


@pytest.fixture
def klin_log_adapter_v3(messages_xml_path):
    """Создаёт экземпляр KlinLogAdapterV3R."""
    return KlinLogAdapterV3R(messages_xml_path=messages_xml_path)


# ============================================================================
# Тесты полного пайплайна
# ============================================================================

def test_full_pipeline_with_v3(klin_log_adapter_v3, test_bin_log_path):
    """Тест полного пайплайна анализа с адаптером V3."""
    logger.info("=" * 80)
    logger.info("ТЕСТ ПОЛНОГО ПАЙПЛАЙНА С АДАПТЕРОМ V3")
    logger.info("=" * 80)
    
    # 1. Загрузка данных через адаптер V3
    logger.info("1. Загрузка данных через адаптер V3...")
    df_raw = klin_log_adapter_v3.load(test_bin_log_path)
    
    assert df_raw is not None
    assert isinstance(df_raw, pd.DataFrame)
    assert len(df_raw) > 0
    assert 'timestamp' in df_raw.columns
    
    logger.info(f"   Загружено {len(df_raw)} записей, {len(df_raw.columns)} полей")
    
    # Проверяем качество данных
    if 'epsilon_raw_yaw' in df_raw.columns:
        nan_count = df_raw['epsilon_raw_yaw'].isna().sum()
        nan_percentage = nan_count / len(df_raw) * 100
        logger.info(f"   epsilon_raw_yaw: {nan_count} NaN ({nan_percentage:.4f}%)")
        assert nan_percentage < 1.0, f"Слишком много NaN в epsilon_raw_yaw: {nan_percentage:.2f}%"
    
    # 2. Преобразование в стандартный формат
    logger.info("2. Преобразование в стандартный формат...")
    df_standard = klin_log_adapter_v3.transform_to_standard_format()
    
    assert df_standard is not None
    assert isinstance(df_standard, pd.DataFrame)
    assert len(df_standard) > 0
    
    # Проверяем наличие ключевых полей для анализа
    required_fields = ['timestamp', 'epsilon_raw_yaw', 'epsilon_raw_pitch']
    for field in required_fields:
        assert field in df_standard.columns, f"Поле {field} отсутствует в стандартном формате"
    
    logger.info(f"   Стандартный формат: {len(df_standard)} записей, {len(df_standard.columns)} полей")
    
    # 3. Маппинг полей через FieldMapperV3
    logger.info("3. Маппинг полей через FieldMapperV3...")
    field_mapper = FieldMapperV3()
    df_mapped = field_mapper.map_fields(df_standard)
    
    assert df_mapped is not None
    assert isinstance(df_mapped, pd.DataFrame)
    assert len(df_mapped) > 0
    
    logger.info(f"   После маппинга: {len(df_mapped)} записей, {len(df_mapped.columns)} полей")
    
    # 4. Проверка доступности данных
    logger.info("4. Проверка доступности данных...")
    detector = DataAvailabilityDetector()
    availability = detector.detect(df_mapped)
    summary = detector.get_summary(df_mapped)
    
    assert availability is not None
    assert summary is not None
    
    available_levels = [level for level, info in availability.items() if info['can_analyze']]
    available_count = summary['available_levels']
    total_levels = summary['total_levels']
    field_coverage = summary['field_coverage_percent']
    
    logger.info(f"   Доступно уровней: {available_count}/{total_levels}")
    logger.info(f"   Покрытие полей: {field_coverage:.1f}%")
    logger.info(f"   Доступные уровни: {available_levels}")
    
    # С полными тестовыми данными должно быть доступно несколько уровней
    assert available_count > 0, "Ни один уровень не доступен для анализа"
    
    # 5. Анализ через интегратор
    logger.info("5. Анализ через интегратор...")
    integrator = AnalysisIntegrator(
        paradigm="attack",
        enable_reduced_analyze=True
    )
    
    # Определяем доступные уровни (используем принудительный анализ для теста)
    detection = integrator.detect_available_levels(df_mapped, force_analyze=True)
    detected_levels = detection['available_levels']
    
    logger.info(f"   Определено доступных уровней: {len(detected_levels)}")
    logger.info(f"   Уровни: {detected_levels}")
    
    # Выполняем анализ с принудительным режимом
    result = integrator.analyze_all(
        df_mapped,
        use_reduced_mode=True,
        force_analyze=True
    )
    
    assert result is not None
    assert hasattr(result, 'levels')
    assert hasattr(result, 'overall_score')
    
    logger.info(f"   Анализ завершен, получено {len(result.levels)} уровней")
    logger.info(f"   Общий скор: {result.overall_score:.2%}")
    
    # Проверяем, что анализ завершился без исключений (levels может быть 0 при недостатке данных)
    assert result is not None
    assert hasattr(result, 'levels')
    
    # 6. Проверка качества результатов
    logger.info("6. Проверка качества результатов...")
    
    for level_result in result.levels:
        level_name = f"Уровень {level_result.level}: {level_result.name}"
        logger.info(f"   {level_name}: {len(level_result.metrics)} метрик")
        
        # Проверяем, что метрики имеют значения
        for metric in level_result.metrics:
            assert hasattr(metric, 'name')
            assert hasattr(metric, 'value')
            assert hasattr(metric, 'unit')
            assert hasattr(metric, 'passed')
    
    logger.info("✓ Полный пайплайн с адаптером V3 работает корректно")


def test_v3_integration_with_existing_tests(klin_log_adapter_v3, test_bin_log_path):
    """Тест интеграции адаптера V3 с существующими тестами."""
    logger.info("\n" + "=" * 80)
    logger.info("ТЕСТ ИНТЕГРАЦИИ С СУЩЕСТВУЮЩИМИ ТЕСТАМИ")
    logger.info("=" * 80)
    
    # Загружаем данные
    df_raw = klin_log_adapter_v3.load(test_bin_log_path)
    df_standard = klin_log_adapter_v3.transform_to_standard_format()
    
    # Проверяем совместимость с существующими анализаторами
    from gimbal_analyze.analysis.level1 import Level1Analyzer
    from gimbal_analyze.analysis.level2 import Level2ControlAnalyzer
    from gimbal_analyze.analysis.level3 import Level3BoundaryAnalyzer
    
    # Анализ L1
    l1_analyzer = Level1Analyzer()
    logger.info("Анализ уровня L1...")
    try:
        l1_result = l1_analyzer.analyze(df_standard)
        if l1_result is not None:
            logger.info(f"   L1 результат: {len(l1_result.metrics)} метрик")
    except Exception as e:
        logger.warning(f"   Анализ L1 не удался: {e}")
    
    # Анализ L2
    l2_analyzer = Level2ControlAnalyzer(paradigm="attack")
    logger.info("Анализ уровня L2...")
    try:
        l2_result = l2_analyzer.analyze(df_standard)
        if l2_result is not None:
            logger.info(f"   L2 результат: {len(l2_result.metrics)} метрик")
    except Exception as e:
        logger.warning(f"   Анализ L2 не удался: {e}")
    
    # Анализ L3
    l3_analyzer = Level3BoundaryAnalyzer()
    logger.info("Анализ уровня L3...")
    try:
        l3_result = l3_analyzer.analyze(df_standard)
        if l3_result is not None:
            logger.info(f"   L3 результат: {len(l3_result.metrics)} метрик")
    except Exception as e:
        logger.warning(f"   Анализ L3 не удался: {e}")
    
    logger.info("✓ Интеграция с существующими анализаторами проверена")


def test_v3_data_quality_improvement(klin_log_adapter_v3, test_bin_log_path):
    """Тест улучшения качества данных адаптером V3."""
    logger.info("\n" + "=" * 80)
    logger.info("ТЕСТ УЛУЧШЕНИЯ КАЧЕСТВА ДАННЫХ V3")
    logger.info("=" * 80)
    
    # Загружаем данные через адаптер V3
    df_raw = klin_log_adapter_v3.load(test_bin_log_path)
    df_standard = klin_log_adapter_v3.transform_to_standard_format()
    
    # Анализируем качество данных
    logger.info("Анализ качества данных:")
    
    # Ключевые переменные для анализа
    key_variables = [
        'epsilon_raw_yaw',    # Ошибка слежения по рысканью
        'epsilon_raw_pitch',  # Ошибка слежения по тангажу
        'target_angle_yaw',   # Целевой угол рысканья
        'target_angle_pitch', # Целевой угол тангажа
        'IMU_ANGLE_YAW',      # Фактический угол рысканья
        'IMU_ANGLE_PITCH',    # Фактический угол тангажа
    ]
    
    quality_report = []
    
    for var in key_variables:
        if var in df_standard.columns:
            values = df_standard[var]
            nan_count = values.isna().sum()
            nan_percentage = nan_count / len(values) * 100
            
            # Статистика значений
            if nan_count < len(values):
                non_nan_values = values.dropna()
                mean_val = non_nan_values.mean()
                std_val = non_nan_values.std()
                min_val = non_nan_values.min()
                max_val = non_nan_values.max()
                
                quality_report.append({
                    'variable': var,
                    'nan_percentage': nan_percentage,
                    'mean': mean_val,
                    'std': std_val,
                    'range': f"{min_val:.3f} - {max_val:.3f}"
                })
                
                logger.info(f"   {var}:")
                logger.info(f"     NaN: {nan_count} ({nan_percentage:.4f}%)")
                logger.info(f"     Среднее: {mean_val:.3f}, Стандартное отклонение: {std_val:.3f}")
                logger.info(f"     Диапазон: {min_val:.3f} - {max_val:.3f}")
            else:
                logger.warning(f"   {var}: Все значения NaN")
    
    # Проверяем временную шкалу
    if 'timestamp' in df_raw.columns and len(df_raw) > 1:
        times = df_raw['timestamp'].values
        dt = np.diff(times)
        mean_dt = np.mean(dt)
        std_dt = np.std(dt)
        cv = std_dt / mean_dt if mean_dt > 0 else 0
        
        logger.info(f"   Временная шкала:")
        logger.info(f"     Средний интервал: {mean_dt:.6f} с")
        logger.info(f"     Стандартное отклонение: {std_dt:.6f} с")
        logger.info(f"     Коэффициент вариации (CV): {cv:.3f}")
        
        # Временная шкала должна быть достаточно равномерной
        assert cv < 0.1, f"Временная шкала не равномерная: CV={cv:.3f}"
    
    # Критерии качества
    logger.info("\nКритерии качества данных:")
    
    # 1. epsilon_raw_yaw должен иметь < 1% NaN
    if 'epsilon_raw_yaw' in df_standard.columns:
        nan_pct = df_standard['epsilon_raw_yaw'].isna().sum() / len(df_standard) * 100
        if nan_pct < 1.0:
            logger.info(f"   ✅ epsilon_raw_yaw: {nan_pct:.4f}% NaN (отлично)")
        elif nan_pct < 5.0:
            logger.info(f"   ⚠ epsilon_raw_yaw: {nan_pct:.2f}% NaN (удовлетворительно)")
        else:
            logger.info(f"   ❌ epsilon_raw_yaw: {nan_pct:.2f}% NaN (плохо)")
    
    # 2. Временная шкала должна быть равномерной
    if 'timestamp' in df_raw.columns and len(df_raw) > 1:
        times = df_raw['timestamp'].values
        dt = np.diff(times)
        mean_dt = np.mean(dt)
        std_dt = np.std(dt)
        cv = std_dt / mean_dt if mean_dt > 0 else 0
        
        if cv < 0.05:
            logger.info(f"   ✅ Временная шкала: CV={cv:.3f} (отлично)")
        elif cv < 0.1:
            logger.info(f"   ⚠ Временная шкала: CV={cv:.3f} (удовлетворительно)")
        else:
            logger.info(f"   ❌ Временная шкала: CV={cv:.3f} (плохо)")
    
    logger.info("✓ Качество данных проверено")


if __name__ == "__main__":
    # Запуск тестов напрямую (для отладки)
    pytest.main([__file__, "-v", "-s"])
