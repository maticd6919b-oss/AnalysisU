"""
Утилиты масштабирования данных для коррекции скачков.
"""
import json
import os
import pandas as pd
import numpy as np
import logging
from typing import Dict, Optional, List

logger = logging.getLogger(__name__)

# Загружаем конфигурации масштабирования
SCALING_FACTORS_PATH = os.path.join(os.path.dirname(__file__), '..', 'analysis', 'quality_validator_v2', 'scaling_factors.json')
FIELD_SCALING_MAPPING_PATH = os.path.join(os.path.dirname(__file__), '..', 'analysis', 'quality_validator_v2', 'field_scaling_mapping.json')

def load_scaling_configs() -> tuple[Dict, Dict]:
    """Загрузка конфигураций масштабирования."""
    scaling_factors = {}
    field_mapping = {}
    
    try:
        with open(SCALING_FACTORS_PATH, 'r') as f:
            scaling_factors = json.load(f)
        logger.info(f"Загружено {len(scaling_factors)} коэффициентов масштабирования")
    except Exception as e:
        logger.warning(f"Не удалось загрузить scaling_factors.json: {e}")
        scaling_factors = {}
    
    try:
        with open(FIELD_SCALING_MAPPING_PATH, 'r') as f:
            field_mapping = json.load(f)
        logger.info(f"Загружено {len(field_mapping)} маппингов полей")
    except Exception as e:
        logger.warning(f"Не удалось загрузить field_scaling_mapping.json: {e}")
        field_mapping = {}
    
    return scaling_factors, field_mapping

# Глобальные кэши
_SCALING_FACTORS, _FIELD_SCALING_MAPPING = load_scaling_configs()

def get_scaling_factor(field_name: str) -> Optional[float]:
    """
    Получение коэффициента масштабирования для поля.
    
    Args:
        field_name: имя поля (например, 'IMU_ANGLE_YAW')
    
    Returns:
        Коэффициент масштабирования или None, если не найден.
    """
    # Проверяем маппинг
    scaling_type = _FIELD_SCALING_MAPPING.get(field_name)
    if scaling_type is None:
        # Попробуем найти поле в нижнем регистре
        scaling_type = _FIELD_SCALING_MAPPING.get(field_name.lower())
    
    if scaling_type is None:
        return None
    
    # Получаем коэффициент
    factor = _SCALING_FACTORS.get(scaling_type)
    return factor

def scale_series(series: pd.Series, factor: Optional[float] = None) -> pd.Series:
    """
    Масштабирование ряда.
    
    Args:
        series: исходный ряд
        factor: коэффициент масштабирования (если None, будет определён автоматически)
    
    Returns:
        Масштабированный ряд.
    """
    if factor is None:
        factor = get_scaling_factor(series.name)
    
    if factor is None or factor == 1.0:
        return series
    
    logger.debug(f"Масштабирование поля {series.name} с коэффициентом {factor}")
    return series * factor

def scale_dataframe(df: pd.DataFrame, fields: Optional[List[str]] = None) -> pd.DataFrame:
    """
    Масштабирование указанных полей DataFrame.
    
    Args:
        df: исходный DataFrame
        fields: список полей для масштабирования (если None, масштабируются все поля с известными коэффициентами)
    
    Returns:
        Масштабированный DataFrame.
    """
    df_scaled = df.copy()
    
    if fields is None:
        fields = df.columns.tolist()
    
    scaled_count = 0
    for field in fields:
        if field not in df.columns:
            continue
        
        factor = get_scaling_factor(field)
        if factor is not None and factor != 1.0:
            df_scaled[field] = df[field] * factor
            scaled_count += 1
    
    if scaled_count > 0:
        logger.info(f"Масштабировано {scaled_count} полей")
    
    return df_scaled

def unscale_series(series: pd.Series, factor: Optional[float] = None) -> pd.Series:
    """
    Обратное масштабирование ряда.
    
    Args:
        series: масштабированный ряд
        factor: коэффициент масштабирования (если None, будет определён автоматически)
    
    Returns:
        Ряд в исходных единицах.
    """
    if factor is None:
        factor = get_scaling_factor(series.name)
    
    if factor is None or factor == 1.0:
        return series
    
    logger.debug(f"Обратное масштабирование поля {series.name} с коэффициентом {factor}")
    return series / factor

def unscale_dataframe(df: pd.DataFrame, fields: Optional[List[str]] = None) -> pd.DataFrame:
    """
    Обратное масштабирование указанных полей DataFrame.
    
    Args:
        df: масштабированный DataFrame
        fields: список полей для обратного масштабирования (если None, обрабатываются все поля с известными коэффициентами)
    
    Returns:
        DataFrame в исходных единицах.
    """
    df_unscaled = df.copy()
    
    if fields is None:
        fields = df.columns.tolist()
    
    unscaled_count = 0
    for field in fields:
        if field not in df.columns:
            continue
        
        factor = get_scaling_factor(field)
        if factor is not None and factor != 1.0:
            df_unscaled[field] = df[field] / factor
            unscaled_count += 1
    
    if unscaled_count > 0:
        logger.info(f"Обратно масштабировано {unscaled_count} полей")
    
    return df_unscaled

def get_scaled_wrap_value(field_name: str, raw_wrap_value: float) -> float:
    """
    Получение значения wrap-around в масштабированных единицах.
    
    Args:
        field_name: имя поля
        raw_wrap_value: значение wrap-around в сырых единицах
    
    Returns:
        Значение wrap-around в масштабированных единицах.
    """
    factor = get_scaling_factor(field_name)
    if factor is None:
        return raw_wrap_value
    
    return raw_wrap_value * factor

def detect_scaling_type(field_name: str) -> Optional[str]:
    """
    Определение типа масштабирования для поля.
    
    Args:
        field_name: имя поля
    
    Returns:
        Тип масштабирования (например, 'angle_simplebgc') или None.
    """
    return _FIELD_SCALING_MAPPING.get(field_name)

if __name__ == "__main__":
    # Тестирование
    logging.basicConfig(level=logging.INFO)
    
    # Пример
    test_df = pd.DataFrame({
        'IMU_ANGLE_YAW': [0, 1000, 2000, 3000],
        'GYRO_DATA_YAW': [0, 500, 1000, 1500],
        'unknown_field': [1, 2, 3, 4]
    })
    
    print("Исходные данные:")
    print(test_df)
    
    scaled_df = scale_dataframe(test_df)
    print("\nМасштабированные данные:")
    print(scaled_df)
    
    # Проверка коэффициентов
    for field in test_df.columns:
        factor = get_scaling_factor(field)
        scaling_type = detect_scaling_type(field)
        print(f"{field}: тип={scaling_type}, коэффициент={factor}")